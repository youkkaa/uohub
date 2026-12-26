# SPDX-License-Identifier: GPL-3.0-or-later
"""Live camera picture for the window: frames go straight from the Linux driver (V4L2, Motion JPEG).

The device is open only while the preview is on, and frames are never stored anywhere.
"""
import errno, fcntl, mmap, os, select, struct, threading, time, traceback
from PySide6.QtCore import Property, QBuffer, QByteArray, QIODevice, QRectF, QSize, Qt, Signal, Slot
from PySide6.QtGui import QImageReader
from PySide6.QtQuick import QQuickPaintedItem

S_FMT, S_PARM, REQBUFS, QUERYBUF = 0xC0D05605, 0xC0CC5616, 0xC0145608, 0xC0585609
QBUF, DQBUF, STREAMON, STREAMOFF = 0xC058560F, 0xC0585611, 0x40045612, 0x40045613
SIZES, INTERVALS = 0xC02C564A, 0xC034564B
MJPG = int.from_bytes(b"MJPG", "little")
CAPTURE, MMAP, BUFFERS, ERROR = 1, 1, 4, 0x40


def modes(fd):
    """[{"width", "lines", "rates": [60, 30, ...]}], the best first."""
    out = []
    for i in range(100):
        b = bytearray(struct.pack("III", i, MJPG, 0).ljust(44, b"\0"))
        try:
            fcntl.ioctl(fd, SIZES, b)
        except OSError:
            break
        kind, w, h = struct.unpack_from("III", b, 8)
        if kind != 1 or h < 480:                       # only exact sizes, and nothing tiny
            continue
        rates = set()
        for j in range(100):
            b = bytearray(struct.pack("IIIII", j, MJPG, w, h, 0).ljust(52, b"\0"))
            try:
                fcntl.ioctl(fd, INTERVALS, b)
            except OSError:
                break
            kind, num, den = struct.unpack_from("III", b, 16)
            if kind == 1 and num:
                rates.add(round(den / num))
        rates = sorted((r for r in rates if r >= 15), reverse=True)
        if rates:
            out.append({"width": w, "lines": h, "rates": rates})
    return sorted(out, key=lambda m: (-m["lines"], -m["width"]))


class Stream:
    """An open camera that sends JPEG frames. Close it to turn the camera off."""

    def __init__(self, node, width, height, rate):
        self.fd, self.maps = os.open(node, os.O_RDWR | os.O_NONBLOCK), []
        try:
            fmt = bytearray(struct.pack("IIIIII", CAPTURE, 0, width, height, MJPG, 1).ljust(208, b"\0"))
            fcntl.ioctl(self.fd, S_FMT, fmt)
            if struct.unpack_from("III", fmt, 8) != (width, height, MJPG):
                raise OSError(errno.EINVAL, "format")
            fcntl.ioctl(self.fd, S_PARM, bytearray(struct.pack("IIIII", CAPTURE, 0, 0, 1, rate).ljust(204, b"\0")))
            req = bytearray(struct.pack("III", BUFFERS, CAPTURE, MMAP).ljust(20, b"\0"))
            fcntl.ioctl(self.fd, REQBUFS, req)
            for i in range(struct.unpack_from("I", req)[0]):
                b = self.buffer(i)
                fcntl.ioctl(self.fd, QUERYBUF, b)
                offset, length = struct.unpack_from("I", b, 64)[0], struct.unpack_from("I", b, 72)[0]
                self.maps.append(mmap.mmap(self.fd, length, mmap.MAP_SHARED, mmap.PROT_READ, offset=offset))
                fcntl.ioctl(self.fd, QBUF, self.buffer(i))
            fcntl.ioctl(self.fd, STREAMON, struct.pack("I", CAPTURE))
        except BaseException:
            self.close()
            raise

    @staticmethod
    def buffer(i):
        b = bytearray(88)
        struct.pack_into("II", b, 0, i, CAPTURE)
        struct.pack_into("I", b, 60, MMAP)
        return b

    def read(self, timeout):
        """The next frame, or None if nothing came."""
        if not select.select([self.fd], [], [], timeout)[0]:
            return None
        b = self.buffer(0)
        try:
            fcntl.ioctl(self.fd, DQBUF, b)
        except BlockingIOError:
            return None
        i, _, used, flags = struct.unpack_from("IIII", b)
        data = None if flags & ERROR or not used else self.maps[i][:used]
        fcntl.ioctl(self.fd, QBUF, self.buffer(i))
        return data

    def close(self):
        try:
            fcntl.ioctl(self.fd, STREAMOFF, struct.pack("I", CAPTURE))
        except OSError:
            pass
        for m in self.maps:
            m.close()
        os.close(self.fd)


class CameraView(QQuickPaintedItem):
    changed = Signal()
    _frame = Signal(object, object)
    _failed = Signal(object, str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._node, self._on, self._mirror = "", False, True
        self._lines, self._rate, self._modes = 1080, 60, []
        self._error, self._measured, self._stalled = "", 0, False
        self.worker = self.stop_flag = self.image = None
        self.waiting = False                           # a picture is on its way to the window
        self._frame.connect(self._show, Qt.QueuedConnection)
        self._failed.connect(self._fail, Qt.QueuedConnection)

    modes = Property("QVariantList", lambda s: s._modes, notify=changed)
    lines = Property(int, lambda s: s._lines, notify=changed)
    rate = Property(int, lambda s: s._rate, notify=changed)
    error = Property(str, lambda s: s._error, notify=changed)            # "", "busy" or "failed"
    measured = Property(int, lambda s: s._measured, notify=changed)
    stalled = Property(bool, lambda s: s._stalled, notify=changed)

    def _set_node(self, v):
        if v != self._node:
            self.stop()
            self._node, self._modes = v, []
            if v:
                try:
                    fd = os.open(v, os.O_RDWR | os.O_NONBLOCK)
                    try:
                        self._modes = modes(fd)
                    finally:
                        os.close(fd)
                except OSError:
                    pass
            self.choose(self._lines, self._rate)
    node = Property(str, lambda s: s._node, _set_node, notify=changed)

    def _set_on(self, v):
        if v != self._on:
            (self.start if v else self.stop)()
    on = Property(bool, lambda s: s._on, _set_on, notify=changed)

    def _set_mirror(self, v):
        self._mirror = v
        self.changed.emit()
        self.update()
    mirror = Property(bool, lambda s: s._mirror, _set_mirror, notify=changed)

    @Slot(int, int)
    def choose(self, lines, rate):
        """Picture quality; the nearest possible one if the camera cannot do exactly that."""
        if self._modes:
            m = min(self._modes, key=lambda m: abs(m["lines"] - lines))
            lines, rate = m["lines"], min(m["rates"], key=lambda r: abs(r - rate))
        again = self._on and (lines, rate) != (self._lines, self._rate)
        if again:
            self.stop()
        self._lines, self._rate = lines, rate
        if again:
            self.start()
        self.changed.emit()

    def start(self):
        m = next((m for m in self._modes if m["lines"] == self._lines), None)
        self._error, self._measured, self._stalled, self.waiting = "", 0, False, False
        if not m:
            self._error = "failed"
            return self.changed.emit()
        self._on, self.stop_flag = True, threading.Event()
        self.worker = threading.Thread(target=self._work, daemon=True,
                                       args=(self.stop_flag, self._node, m["width"], m["lines"], self._rate))
        self.worker.start()
        self.changed.emit()

    @Slot()
    def stop(self):
        if self.worker:
            self.stop_flag.set()
            self.worker.join(3)
        self.worker, self.image = None, None
        if self._on:
            self._on = False
            self.changed.emit()
        self.update()

    def _work(self, stop, node, width, height, rate):
        stream = None
        try:
            for attempt in range(5):                   # the previous stream may need a moment to go away
                try:
                    stream = Stream(node, width, height, rate)
                    break
                except OSError as e:
                    if e.errno != errno.EBUSY or attempt == 4:
                        raise
                    if stop.wait(0.2):
                        return
            count, since, last = 0, time.monotonic(), time.monotonic()
            while not stop.is_set():
                data, now = stream.read(0.2), time.monotonic()
                if data:
                    count, last = count + 1, now
                    if not self.waiting:               # the window is slower than the camera: skip, do not queue
                        self.waiting = True
                        self._frame.emit(stop, self._decode(data))
                if now - since >= 1:
                    self._frame.emit(stop, (round(count / (now - since)), now - last > 4))
                    count, since = 0, now
        except OSError as e:
            self._failed.emit(stop, "busy" if e.errno == errno.EBUSY else "failed")
        except Exception:
            traceback.print_exc()
            self._failed.emit(stop, "failed")
        finally:
            if stream:
                stream.close()

    def _decode(self, data):
        buf = QBuffer()
        buf.setData(QByteArray(data))
        buf.open(QIODevice.ReadOnly)
        reader = QImageReader(buf, b"jpeg")
        size, window = reader.size(), self.window()
        scale = window.effectiveDevicePixelRatio() if window else 1
        want = QSize(int(self.width() * scale), int(self.height() * scale))
        if size.isValid() and want.isValid() and want.width() < size.width():
            reader.setScaledSize(size.scaled(want, Qt.KeepAspectRatio))
        return reader.read()

    @Slot(object, object)
    def _show(self, stop, what):
        if stop is not self.stop_flag or not self._on:
            return
        if isinstance(what, tuple):
            self._measured, self._stalled = what
            self.changed.emit()
        else:
            self.waiting = False
            if not what.isNull():
                self.image = what
                self.update()

    @Slot(object, str)
    def _fail(self, stop, error):
        if stop is self.stop_flag and self._on:
            self.stop()
            self._error = error
            self.changed.emit()

    def paint(self, p):
        image = self.image
        if not image:
            return
        size = image.size().scaled(QSize(int(self.width()), int(self.height())), Qt.KeepAspectRatio)
        if self._mirror:
            p.translate(self.width(), 0)
            p.scale(-1, 1)
        p.drawImage(QRectF((self.width() - size.width()) / 2, (self.height() - size.height()) / 2,
                           size.width(), size.height()), image)
