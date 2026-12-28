#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Settings window for the PRO X2 SUPERSTRIKE mouse, Logitech headsets and webcams."""
import os, subprocess, sys, time, traceback
from concurrent.futures import ThreadPoolExecutor
os.environ.setdefault("QT_QUICK_CONTROLS_STYLE", "org.kde.desktop")
# Draw in the main thread: the preview is painted by Python, and a separate drawing thread could deadlock with it
os.environ["QSG_RENDER_LOOP"] = "basic"
from PySide6.QtCore import Property, QCoreApplication, QFileSystemWatcher, QObject, QProcess, QStandardPaths, QTimer, QUrl, Signal, Slot
from PySide6.QtGui import QDesktopServices, QGuiApplication, QIcon, QWindow
from PySide6.QtQml import QQmlApplicationEngine, qmlRegisterType
from PySide6.QtWidgets import QApplication
import access as access_rule
import background
import micicon
import report as device_report
import solaar_sync
from camera import Camera
from headset import MODELS
from hid import AccessDenied, DeviceError
from i18n import install_translation, translate
from mouse import Mouse, snap_dpi
from preview import CameraView
from version import HOME, SUPPORT, VERSION

HERE = os.path.dirname(os.path.abspath(__file__))


class Device(QObject):
    """Background queue of device actions. They run one at a time, and the state is read after each."""
    changed = Signal()
    _done = Signal(object, str, bool, bool)
    DRIVER = None
    MERGE = ()                                  # for these actions only the latest value matters

    def __init__(self):
        super().__init__()
        self.pool = ThreadPoolExecutor(1)
        self._state, self._error = {}, ""
        self._busy = self._solaar = self._denied = False
        self.queue = []
        self._done.connect(self._finish)

    state = Property("QVariantMap", lambda s: s._state, notify=changed)
    ready = Property(bool, lambda s: bool(s._state), notify=changed)
    busy = Property(bool, lambda s: s._busy, notify=changed)
    error = Property(str, lambda s: s._error, notify=changed)
    solaar = Property(bool, lambda s: s._solaar, notify=changed)
    denied = Property(bool, lambda s: s._denied, notify=changed)

    def push(self, op, **args):
        if op in self.MERGE and self.queue and self.queue[-1][0] == op:
            self.queue[-1][1].update(args)
        else:
            self.queue.append((op, args))
        if not self._busy:
            self._next()

    def _next(self):
        self._busy = True
        self.changed.emit()
        self.pool.submit(self._work, *self.queue.pop(0))

    def _work(self, op, args):
        state, error, solaar, denied = None, "", False, False
        try:
            with self.DRIVER() as device:
                if op:
                    try:
                        getattr(device, op)(**args)
                    except DeviceError as e:
                        error = str(e)
                state = device.state()
        except DeviceError as e:
            error, denied = error or str(e), isinstance(e, AccessDenied)
        except Exception as e:
            traceback.print_exc()
            error = translate("Device", "Unexpected error: {text}").format(text=e)
        try:
            solaar = solaar_sync.conflict()
        except Exception:
            traceback.print_exc()
        self._done.emit(state, error, solaar, denied)

    @Slot(object, str, bool, bool)
    def _finish(self, state, error, solaar, denied):
        self._error, self._solaar, self._denied, self._busy = error, solaar, denied, False
        if state:
            self._state = state
        if error:
            self.queue.clear()
        if self.queue:
            self._next()
        else:
            self.changed.emit()

    @Slot()
    def refresh(self):
        if not self._busy:
            self.push("")


class MouseDevice(Device):
    DRIVER, MERGE = Mouse, ("apply",)

    @Slot(int, result=int)
    def snap(self, v):
        return snap_dpi(v)

    @Slot(int)
    def setDpi(self, v):
        self.push("apply", dpi=snap_dpi(v))

    @Slot("QVariantList")
    def setClicks(self, v):
        """[actuation L, R, rapid trigger L, R, haptics L, R]"""
        v = [int(x) for x in v]
        self.push("apply", clicks=[[v[0], v[2], v[4]], [v[1], v[3], v[5]]])

    @Slot(int)
    def select(self, slot):
        self.push("select", slot=slot)

    @Slot(str)
    def create(self, name):
        self.push("create", name=name)

    @Slot(int, str)
    def rename(self, slot, name):
        self.push("rename", slot=slot, name=name)

    @Slot(int)
    def remove(self, slot):
        self.push("delete", slot=slot)


class HeadsetDevice(Device):
    """One of the connected headsets: the one the user picked, or the first that answers."""
    MERGE, MODELS = ("set_gains", "set_options"), MODELS

    def __init__(self):
        super().__init__()
        self._model, self._models = "", []      # set by the worker before it reports back
        self.wanted, self.writing = "", False   # only the worker uses these

    # a signal of its own: PySide crashes when a property names a signal of the parent class
    modelChanged = Signal()
    model = Property(str, lambda s: s._model, notify=modelChanged)
    models = Property("QStringList", lambda s: s._models, notify=modelChanged)

    def DRIVER(self):
        found = [m for m in self.MODELS if m.present()]
        names = [m.MODEL for m in found]
        if not found or self.writing and self.wanted not in names:      # a change must not reach another headset
            self._models, self._model, self.wanted = names, "", ""
            raise DeviceError(translate("Device", "Headset not found. Connect it and press Refresh."))
        chosen = found[names.index(self.wanted)] if self.wanted in names else found[0]
        if self.wanted not in names and len(found) > 1:
            for m in found:
                try:
                    with m():
                        chosen = m
                        break
                except DeviceError:
                    pass
        self._models, self._model, self.wanted = names, chosen.MODEL, chosen.MODEL
        return chosen()

    def _work(self, op, args):
        if op == "select":
            self.wanted, op, args = args["model"], "", {}
        self.writing = bool(op)
        super()._work(op, args)

    @Slot(object, str, bool, bool)
    def _finish(self, state, error, solaar, denied):
        if state:
            state["model"] = self._model
        elif self._state.get("model") != self._model:
            self._state = {}                    # do not show the settings of another headset
        self.modelChanged.emit()
        super()._finish(state, error, solaar, denied)

    @Slot(str)
    def select(self, model):
        self.push("select", model=model)

    @Slot(str, int)
    def setOption(self, key, value):
        """key: sidetone, noise (0 or 1) or off (minutes, 0 is never)"""
        self.push("set_options", **{key: value})

    @Slot("QVariantList")
    def setGains(self, v):
        self.push("set_gains", gains=[int(x) for x in v])


class CameraDevice(Device):
    DRIVER, MERGE = Camera, ("set",)

    @Slot()
    def refresh(self):
        self.push("sync")

    @Slot(str, int)
    def setControl(self, key, value):
        self.push("set", **{key: value})

    @Slot(str)
    def select(self, name):
        self.push("select", name=name)

    @Slot(str)
    def create(self, name):
        self.push("create", name=name)

    @Slot(str)
    def remove(self, name):
        self.push("delete", name=name)


class Access(QObject):
    """The "Allow access" button: installs the udev rule in the background."""
    changed = Signal()
    granted = Signal()
    _done = Signal(str)

    def __init__(self):
        super().__init__()
        self.pool = ThreadPoolExecutor(1)
        self._busy, self._error = False, ""
        self._done.connect(self._finish)

    busy = Property(bool, lambda s: s._busy, notify=changed)
    error = Property(str, lambda s: s._error, notify=changed)

    @Slot()
    def allow(self):
        if not self._busy:
            self._busy, self._error = True, ""
            self.changed.emit()
            self.pool.submit(self._work)

    def _work(self):
        error = ""
        try:
            access_rule.allow()
        except DeviceError as e:
            error = str(e)
        except Exception as e:
            traceback.print_exc()
            error = translate("Device", "Unexpected error: {text}").format(text=e)
        self._done.emit(error)

    @Slot(str)
    def _finish(self, error):
        self._busy, self._error = False, error
        self.changed.emit()
        if not error:
            self.granted.emit()


class MicIcon(QObject):
    """The icon in a corner of the screen: a user service that is switched on and off here.
    And the list of programs that use the microphone of the headset."""
    changed = Signal()
    programsChanged = Signal()
    _done = Signal(bool, str)

    def __init__(self):
        super().__init__()
        self.pool = ThreadPoolExecutor(1)
        self._available, self._values = micicon.available(), micicon.load()
        self._shown, self._error = self._available and self.enabled(), ""
        self._done.connect(self._finish)
        if self._shown:
            self.pool.submit(self.refresh)
        self.sound, self._programs = None, []

    available = Property(bool, lambda s: s._available, constant=True)
    listed = Property(bool, lambda s: micicon.tools(), constant=True)
    programs = Property("QVariantList", lambda s: s._programs, notify=programsChanged)
    shown = Property(bool, lambda s: s._shown, notify=changed)
    corner = Property(str, lambda s: s._values["corner"], notify=changed)
    always = Property(bool, lambda s: s._values["always"], notify=changed)
    error = Property(str, lambda s: s._error, notify=changed)

    @staticmethod
    def systemctl(*args):
        return subprocess.run(["systemctl", "--user", *args, micicon.SERVICE], capture_output=True, text=True)

    def enabled(self):
        try:
            return self.systemctl("is-enabled").returncode == 0
        except OSError:
            return False

    def refresh(self):
        """Versions before 0.4.1 do not notice an update: start the icon again if it is older than the installed file."""
        try:
            since = self.systemctl("show", "-p", "ActiveEnterTimestamp", "--timestamp=unix").stdout.strip().partition("=@")[2]
            if since.isdigit() and int(since) < int(os.stat(micicon.__file__).st_ctime):
                self.systemctl("try-restart")
        except OSError:
            pass

    @Slot(bool)
    def show(self, on):
        def work():
            try:
                r = self.systemctl("enable" if on else "disable", "--now")
                error = r.stderr.strip() if r.returncode else ""
            except OSError as e:
                error = str(e)
            self._done.emit(self.enabled(), error)
        self.pool.submit(work)

    @Slot(bool, str)
    def _finish(self, shown, error):
        self._shown, self._error = shown, error
        self.changed.emit()

    def _set(self, **values):
        self._values = {**self._values, **values}
        try:
            micicon.save(self._values)
            self._error = ""
        except OSError as e:
            self._error = str(e)
        self.changed.emit()

    @Slot(str)
    def setCorner(self, corner):
        self._set(corner=corner)

    @Slot(bool)
    def setAlways(self, always):
        self._set(always=always)

    @Slot()
    def watch(self):
        """The list of programs is needed only when the headset is on the screen."""
        if not self.sound:
            self.sound = micicon.Sound(self)
            self.sound.changed.connect(self._heard)
            QCoreApplication.instance().aboutToQuit.connect(self.sound.stop)

    def _heard(self):
        if self.sound.programs != self._programs:       # not a new list for every sound event
            self._programs = self.sound.programs
            self.programsChanged.emit()

    @Slot(str)
    def disconnectProgram(self, name):
        if self.sound:
            self.sound.disconnect_program(name)


class Background(QObject):
    """The two switches in the menu: the icon in the tray and the start with the system."""
    changed = Signal()

    available = Property(bool, lambda s: background.plasma(), constant=True)
    canStart = Property(bool, lambda s: background.can_autostart(), constant=True)
    tray = Property(bool, lambda s: background.keep_in_tray(), notify=changed)
    start = Property(bool, lambda s: background.autostart(), notify=changed)

    def _do(self, work):
        try:
            work()
        except OSError:
            traceback.print_exc()                       # the switch goes back by itself
        self.changed.emit()

    @Slot(bool)
    def setTray(self, on):
        def work():
            background.save_keep_in_tray(on)
            if not on:
                background.tell("tray", "quit")
            elif not background.tell("tray"):
                QProcess.startDetached(sys.executable, ["-B", os.path.join(HERE, "tray.py"), "--tray"])
        self._do(work)

    @Slot(bool)
    def setStart(self, on):
        self._do(lambda: background.set_autostart(on))


class Report(QObject):
    """The text for the author: collected in the background, shown, and only then copied or saved by the user."""
    changed = Signal()
    _done = Signal(str, str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.pool = ThreadPoolExecutor(1)
        self._busy, self._text, self._closed = False, "", ""
        self._done.connect(self._finish)

    busy = Property(bool, lambda s: s._busy, notify=changed)
    text = Property(str, lambda s: s._text, notify=changed)
    closed = Property(str, lambda s: s._closed, notify=changed)
    canAsk = Property(bool, lambda s: device_report.protected(), constant=True)
    version = Property(str, lambda s: VERSION, constant=True)
    support = Property(bool, lambda s: bool(SUPPORT), constant=True)

    def _start(self, work):
        if not self._busy:
            self._busy = True
            self.changed.emit()
            self.pool.submit(self._work, work)

    def _work(self, work):
        text, closed = self._text, self._closed
        try:
            text, closed = work()
        except Exception as e:
            traceback.print_exc()
            text = text or f"{type(e).__name__}: {e}"
        self._done.emit(text, closed)

    @Slot(str, str)
    def _finish(self, text, closed):
        self._busy, self._text, self._closed = False, text, closed
        self.changed.emit()

    @Slot()
    def collect(self):
        def work():
            text, closed = device_report.collect()
            return text, ", ".join(dict.fromkeys(closed))
        self._start(work)

    @Slot()
    def askPassword(self):
        def work():
            text = device_report.with_password(self._text)
            return (text, "") if text else (self._text, self._closed)
        self._start(work)

    @Slot()
    def copy(self):
        QGuiApplication.clipboard().setText(self._text)

    @Slot(result=str)
    def save(self):
        folder = QStandardPaths.writableLocation(QStandardPaths.DownloadLocation) or os.path.expanduser("~")
        path = os.path.join(folder, time.strftime("uohub-report-%Y-%m-%d-%H%M%S.txt"))
        try:
            with open(path, "w") as f:
                f.write(self._text + "\n")
        except OSError:
            traceback.print_exc()
            return ""
        return path

    @Slot(str)
    def open(self, page):
        QDesktopServices.openUrl(QUrl({"home": HOME, "support": SUPPORT}.get(page) or f"{HOME}/issues/new?template={page}.yml"))


def load(engine, mouse, headset, camera, access, report=None, mic_icon=None):
    qmlRegisterType(CameraView, "UOhub", 1, 0, "CameraView")
    access.granted.connect(mouse.refresh)
    access.granted.connect(headset.refresh)
    engine.rootContext().setContextProperty("report", report or Report(engine))
    engine.mic_icon = mic_icon or MicIcon()
    engine.rootContext().setContextProperty("micIcon", engine.mic_icon)
    engine.tray_icon = Background()
    engine.rootContext().setContextProperty("trayIcon", engine.tray_icon)
    engine.rootContext().setContextProperty("access", access)
    engine.rootContext().setContextProperty("camera", camera)
    engine.rootContext().setContextProperty("mouse", mouse)
    engine.rootContext().setContextProperty("headset", headset)
    engine.load(QUrl.fromLocalFile(os.path.join(HERE, "qml", "Main.qml")))


def look_again(app, devices, path="/dev"):
    """A device that was not found is looked for again when something is plugged in."""
    pause = QTimer(app, singleShot=True, interval=1500)     # the access rights come a moment later
    pause.timeout.connect(lambda: [d.refresh() for d in devices if d._error])
    watcher = QFileSystemWatcher([path], app)
    watcher.directoryChanged.connect(lambda _: pause.start())


if __name__ == "__main__":
    app = QApplication(sys.argv)
    app.setApplicationName("uohub")
    install_translation(app)
    app.setApplicationDisplayName(translate("App", "UOhub"))
    app.setDesktopFileName("uohub")
    app.setWindowIcon(QIcon.fromTheme("uohub", QIcon.fromTheme("input-mouse")))
    # the window may be open already: show it; if it is just closing, wait for its last write
    while True:
        only = background.Only("window", app)
        if only.first:
            break
        if background.tell("window", "show " + os.environ.get("XDG_ACTIVATION_TOKEN", "")):
            sys.exit(0)
        time.sleep(0.1)
    mouse, headset, camera, access = MouseDevice(), HeadsetDevice(), CameraDevice(), Access()
    engine = QQmlApplicationEngine()
    load(engine, mouse, headset, camera, access)
    if not engine.rootObjects():
        sys.exit(1)
    window = engine.rootObjects()[0]

    def heard(text):
        if text == "quit":
            window.close()
        elif text.startswith("show"):
            if text[5:]:
                os.environ["XDG_ACTIVATION_TOKEN"] = text[5:]       # without it Wayland does not let a window come forward
            if window.visibility() == QWindow.Visibility.Minimized:
                window.showNormal()
            window.raise_()
            window.requestActivate()
    only.heard.connect(heard)
    mouse.refresh()
    headset.refresh()
    camera.refresh()
    look_again(app, (mouse, headset, camera))
    code = app.exec()
    only.deaf()
    for d in (mouse, headset, camera):
        d.pool.shutdown(wait=True)              # let a running write finish when the window closes
    del engine
    sys.exit(code)
