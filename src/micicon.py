# SPDX-License-Identifier: GPL-3.0-or-later
"""A small microphone icon in a corner of the screen, for the mute button on the PRO X 2 LIGHTSPEED headset.

The headset tells the computer nothing about that button, but a muted microphone gives exact digital silence,
while a live one always has at least a little noise, even in a quiet room with noise reduction on.
So this program looks at whether the samples are all zero. The sound itself is dropped at once and never saved.
It runs only when the user turned the icon on (uohub-mic.service), and by default it listens only while
another program uses the microphone.
"""
import array, json, os, sys
os.environ["QSG_RENDER_LOOP"] = "basic"
from PySide6.QtCore import Property, QFileSystemWatcher, QLibraryInfo, QObject, QProcess, QProcessEnvironment, QTimer, QUrl, Signal

HERE = os.path.dirname(os.path.abspath(__file__))
CONFIG = os.path.expanduser("~/.config/uohub/mic.json")
SERVICE = "uohub-mic.service"
CORNERS = ("top-left", "top-right", "bottom-left", "bottom-right")
DEFAULT = {"corner": "top-right", "always": False}
VENDOR, PRODUCT = "0x046d", "0x0af7"
NODE = "uohub-mic"                              # the name of our own recording stream
PIECE = 4800 * 4                                # 0.1 s: 48 kHz, one channel, 32-bit float
PIECES = 3                                      # so many silent pieces in a row mean "muted"


def load(path=CONFIG):
    try:
        with open(path) as f:
            data = json.load(f)
    except (OSError, ValueError):
        data = {}
    data = data if isinstance(data, dict) else {}
    return {"corner": data.get("corner") if data.get("corner") in CORNERS else DEFAULT["corner"], "always": data.get("always") is True}


def save(values, path=CONFIG):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path + ".tmp", "w") as f:
        json.dump(values, f)
    os.replace(path + ".tmp", path)


def available():
    """The icon needs the installed service and the part of Plasma that draws over other windows."""
    qml = QLibraryInfo.path(QLibraryInfo.LibraryPath.QmlImportsPath)
    return (os.environ.get("XDG_SESSION_TYPE") == "wayland" and os.path.isdir(os.path.join(qml, "org/kde/layershell"))
            and any(os.path.exists(os.path.join(d, SERVICE)) for d in ("/usr/lib/systemd/user", "/usr/local/lib/systemd/user")))


class Detector:
    """Pieces of sound in, "is the microphone live" out: True, False or None while it is not known yet."""
    def __init__(self):
        self.rest, self.silent, self.live = b"", 0, None

    def feed(self, data):
        data = self.rest + data
        for i in range(0, len(data) - PIECE + 1, PIECE):
            if any(array.array("f", data[i:i + PIECE])):
                self.silent, self.live = 0, True
            else:
                self.silent += 1
                if self.silent >= PIECES:
                    self.live = False
        self.rest = data[len(data) // PIECE * PIECE:]
        return self.live


def examine(sources, outputs):
    """(name of the headset microphone or "", muted in the system, used by another program) from the answers of pactl"""
    real = {s["index"] for s in sources if s.get("properties", {}).get("device.vendor.id") and not s["name"].endswith(".monitor")}
    current = {}
    for o in sorted(outputs, key=lambda o: o.get("index", 0)):
        p = o.get("properties", {})
        if o.get("source") in real and not o.get("corked") and p.get("node.name") != NODE:
            # Discord in a browser engine often does not let go of the previous microphone after a switch:
            # of all its microphones only the one opened last counts. Other programs may really use several.
            browser = p.get("media.name") == "RecordStream" and o.get("client") is not None
            current[("client", o["client"]) if browser else ("stream", o.get("index"))] = o["source"]
    for s in sources:
        p = s.get("properties", {})
        if (p.get("device.vendor.id"), p.get("device.product.id")) == (VENDOR, PRODUCT) and not s["name"].endswith(".monitor"):
            return s["name"], bool(s.get("mute")), s["index"] in current.values()
    return "", False, False


class Microphone(QObject):
    changed = Signal()

    def __init__(self, config=CONFIG):
        super().__init__()
        self.config = config
        self._corner, self.always = "", False
        self.name, self.muted, self.used = "", False, False
        self.detector, self.recorder, self.recording = Detector(), None, ""
        self.answers = {}
        self.ask_timer = QTimer(self, singleShot=True, interval=150)
        self.ask_timer.timeout.connect(self.ask)
        self.retry = QTimer(self, singleShot=True, interval=2000)
        self.retry.timeout.connect(self.listen)
        self.watcher = QFileSystemWatcher([os.path.dirname(config)], self)
        self.watcher.directoryChanged.connect(self.reload)
        self.reload()
        self.follow()

    corner = Property(str, lambda s: s._corner, notify=changed)
    shown = Property(bool, lambda s: bool(s.name) and (s.used or s.always) and (s.muted or s.detector.live is not None), notify=changed)
    live = Property(bool, lambda s: not s.muted and s.detector.live is True, notify=changed)

    def reload(self, *_):
        c = load(self.config)
        self._corner, self.always = c["corner"], c["always"]
        self.listen()

    def run(self, program, args, read=None, done=None):
        p = QProcess(self)
        env = QProcessEnvironment.systemEnvironment()
        env.insert("LC_ALL", "C")
        p.setProcessEnvironment(env)
        p.setStandardErrorFile(QProcess.nullDevice())
        if read:
            p.readyReadStandardOutput.connect(lambda: read(bytes(p.readAllStandardOutput().data())))
        finished = [False]

        def end(*_):                            # a program that could not start does not send "finished"
            if not finished[0] and p.state() == QProcess.ProcessState.NotRunning:
                finished[0] = True
                if done:
                    done(p)
                p.deleteLater()
        p.finished.connect(end)
        p.errorOccurred.connect(end)
        p.start(program, args)
        return p

    # --- what the sound system says ---
    def follow(self):
        self.ask_timer.start()
        self.run("pactl", ["subscribe"], self.heard, lambda _: QTimer.singleShot(3000, self, self.follow))

    def heard(self, data):
        if any(k in data for k in (b"on source", b"on server", b"on card")) and not self.ask_timer.isActive():
            self.ask_timer.start()

    def ask(self):
        self.answers = {}
        for what in ("sources", "source-outputs"):
            self.run("pactl", ["-f", "json", "list", what], None, lambda p, what=what: self.answer(what, p))

    def answer(self, what, p):
        try:
            self.answers[what] = json.loads(bytes(p.readAllStandardOutput().data()) or b"[]")
        except ValueError:
            self.answers[what] = []
        if len(self.answers) == 2:
            self.name, self.muted, self.used = examine(self.answers["sources"], self.answers["source-outputs"])
            self.listen()

    # --- the samples ---
    def listen(self):
        want = self.name if self.name and (self.used or self.always) and not self.muted else ""
        if want != self.recording:
            self.recording = want
            if self.recorder:
                self.recorder.terminate()       # the next one starts when this one has ended
            elif want:
                self.start()
        elif want and not self.recorder and not self.retry.isActive():
            self.start()
        self.changed.emit()

    def start(self):
        self.detector = Detector()
        skip = [PIECE * 5]                      # the first half a second may be empty

        def read(data):
            cut = min(skip[0], len(data))
            skip[0] -= cut
            before = self.detector.live
            if self.recording and self.detector.feed(data[cut:]) is not before:
                self.changed.emit()

        def done(_):
            self.recorder, self.detector = None, Detector()
            self.retry.start(100 if self.recording != name else 2000)
            self.changed.emit()
        name = self.recording
        # never move to another microphone when this one is gone
        self.recorder = self.run("pw-record", ["--target", name, "-P", json.dumps({
            "node.name": NODE, "media.name": "Microphone icon", "application.name": "UOhub",
            "node.dont-reconnect": True, "node.dont-fallback": True, "node.dont-move": True}),
            "--raw", "--rate", "48000", "--channels", "1", "--format", "f32", "-"], read, done)


if __name__ == "__main__":
    import signal
    from PySide6.QtGui import QGuiApplication
    from PySide6.QtQml import QQmlApplicationEngine
    signal.signal(signal.SIGTERM, signal.SIG_DFL)
    os.makedirs(os.path.dirname(CONFIG), exist_ok=True)
    app = QGuiApplication(sys.argv)
    app.setApplicationName("uohub-mic")
    app.setQuitOnLastWindowClosed(False)
    microphone, engine = Microphone(), QQmlApplicationEngine()
    engine.rootContext().setContextProperty("microphone", microphone)
    engine.load(QUrl.fromLocalFile(os.path.join(HERE, "qml", "MicIcon.qml")))
    code = app.exec() if engine.rootObjects() else 1
    del engine
    sys.exit(code)
