# SPDX-License-Identifier: GPL-3.0-or-later
"""Common part for Logitech devices: finding /dev/hidraw and exchanging messages."""
import errno, fcntl, glob, os, select, time
from pathlib import Path
from i18n import translate


class DeviceError(Exception):
    """An error whose text can be shown to the user."""


class AccessDenied(DeviceError):
    """The device is there, but the udev rule that lets the user open it is missing."""


class HidDevice:
    SW = 0x0D            # tag of our requests, so replies to other programs are not mistaken for ours
    HID_IDS = ()         # ("bus-independent vendor:product", device index), the preferred one first
    MARK = b""           # bytes that must be in the report descriptor of the right interface

    def __init__(self):
        self.fd = None
        denied = False
        for hid_id, index in self.HID_IDS:
            for h in sorted(glob.glob("/sys/class/hidraw/hidraw*")):
                try:
                    if hid_id not in Path(h, "device/uevent").read_text().upper():
                        continue
                    if self.MARK not in Path(h, "device/report_descriptor").read_bytes():
                        continue
                    self.fd = os.open("/dev/" + os.path.basename(h), os.O_RDWR | os.O_NONBLOCK)
                except PermissionError:
                    denied = True
                    continue
                except OSError:
                    continue
                self.index = index
                self.lock()
                return
            if denied:                         # do not fall back: a mouse on the cable is silent over the receiver
                raise AccessDenied(translate("Device", "Your system does not let the app talk to the {device} yet.").format(device=self.title()))
        raise DeviceError(translate("Device", "Not found: {device}. Check the USB receiver.").format(device=self.title()))

    @classmethod
    def present(cls):
        """Whether it is plugged in; nothing is opened or asked."""
        for h in glob.glob("/sys/class/hidraw/hidraw*"):
            try:
                text = Path(h, "device/uevent").read_text().upper()
            except OSError:
                continue
            if any(hid_id in text for hid_id, _ in cls.HID_IDS):
                return True
        return False

    def title(self):
        raise NotImplementedError

    def lock(self):
        """Two copies of the app must not write at the same time."""
        end = time.monotonic() + 5
        while True:
            try:
                return fcntl.flock(self.fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except OSError as e:
                if e.errno not in (errno.EAGAIN, errno.EACCES):
                    return
                if time.monotonic() > end:
                    os.close(self.fd)
                    raise DeviceError(translate("Device", "The device is busy in another window of the app."))
                time.sleep(0.05)

    def __enter__(self):
        try:
            self.setup()
        except BaseException:
            os.close(self.fd)
            raise
        return self

    def __exit__(self, *_):
        os.close(self.fd)

    def setup(self):
        pass

    def lost(self):
        return DeviceError(translate("Device", "Connection lost: {device}. Check the USB receiver.").format(device=self.title()))

    def send(self, data):
        try:
            os.write(self.fd, data)
        except OSError:
            raise self.lost()

    def receive(self, timeout):
        try:
            if select.select([self.fd], [], [], timeout)[0]:
                return os.read(self.fd, 64)
        except OSError:
            raise self.lost()
        return None

    def drain(self):
        while self.receive(0):
            pass
