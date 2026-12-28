# SPDX-License-Identifier: GPL-3.0-or-later
"""A small microphone icon in a corner of the screen, for the mute button on the PRO X 2 LIGHTSPEED headset.

The headset tells the computer nothing about that button, but a muted microphone gives exact digital silence,
while a live one always has at least a little noise, even in a quiet room with noise reduction on.
So this program looks at whether the samples are all zero. The sound itself is dropped at once and never saved.
It runs only when the user turned the icon on (uohub-mic.service), and by default it listens only while
another program uses the microphone.
"""
import array, json, os, shutil, sys
os.environ["QSG_RENDER_LOOP"] = "basic"
from PySide6.QtCore import Property, QFileSystemWatcher, QLibraryInfo, QObject, QProcess, QProcessEnvironment, QTimer, QUrl, Signal

HERE = os.path.dirname(os.path.abspath(__file__))
CONFIG = os.path.expanduser("~/.config/uohub/mic.json")
SERVICE = "uohub-mic.service"
UPDATED = 75                                    # exit code, see uohub-mic.service.in
CORNERS = ("top-left", "top-right", "bottom-left", "bottom-right")
DEFAULT = {"corner": "top-right", "always": False}
VENDOR, PRODUCT = "0x046d", "0x0af7"
FORGETFUL = ("vesktop",)                       # programs that do not close the previous microphone, see forgotten()
TOOLS = ("pactl", "pw-record", "pw-cli")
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


def tools():
    return all(shutil.which(t) for t in TOOLS)


def right_desktop(env=os.environ):
    """Only Plasma on Wayland: elsewhere the icon would be an ordinary window in the way."""
    return env.get("XDG_SESSION_TYPE") == "wayland" and "KDE" in env.get("XDG_CURRENT_DESKTOP", "").split(":")


def available():
    """The icon needs the installed service and the part of Plasma that draws over other windows."""
    qml = QLibraryInfo.path(QLibraryInfo.LibraryPath.QmlImportsPath)
    return (right_desktop() and tools() and os.path.isdir(os.path.join(qml, "org/kde/layershell"))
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
    """(name of the headset microphone or "", muted in the system, programs that use it) from the answers of pactl.
    A program is {"name", "icon", "streams"}, streams are the PipeWire ids of its recordings."""
    for s in sources:
        p = s.get("properties", {})
        if (p.get("device.vendor.id"), p.get("device.product.id")) == (VENDOR, PRODUCT) and not s["name"].endswith(".monitor"):
            break
    else:
        return "", False, []
    programs = {}
    for o in outputs:
        p = o.get("properties", {})
        # not our own recording, and not the level meter of the sound settings
        if o.get("source") != s["index"] or o.get("corked") or p.get("node.name") == NODE or p.get("resample.peaks") == "true":
            continue
        name = p.get("application.name") or p.get("application.process.binary") or p.get("node.name") or "?"
        one = programs.setdefault(name, {"name": name, "icon": p.get("application.icon_name", ""), "streams": []})
        if str(p.get("object.id", "")).isdigit():
            one["streams"].append(str(p["object.id"]))
    return s["name"], bool(s.get("mute")), sorted(programs.values(), key=lambda x: x["name"].lower())


def forgotten(known, sources, outputs):
    """(streams on real microphones, PipeWire ids of the recordings that a program forgot to close)

    Discord with Krisp noise suppression leaves the previous microphone open when another one is chosen. Only a stream
    that appeared since the last answer ("known", None at the start) proves that the older ones are left over:
    without it the program may be using any of them."""
    real = {s["index"] for s in sources if s.get("properties", {}).get("device.vendor.id") and not s["name"].endswith(".monitor")}
    outputs = sorted((o for o in outputs if o.get("source") in real and "index" in o), key=lambda o: o["index"])
    clients, ids = {}, []
    for o in outputs:
        if o.get("properties", {}).get("application.name") in FORGETFUL:
            clients.setdefault(o.get("client"), []).append(o)
    for streams in clients.values() if known is not None else ():
        if streams[-1]["index"] not in known:
            # what the program asked for, not where the stream is now: the system can move it to another microphone
            chosen = [o["properties"].get("target.object") for o in streams]
            ids += [o["properties"]["object.id"] for o, c in zip(streams, chosen) if c != chosen[-1] and "object.id" in o["properties"]]
    return {o["index"] for o in outputs}, ids


class Sound(QObject):
    """Follows the sound system: the headset microphone and the programs that use it."""
    changed = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.name, self.muted, self.programs = "", False, []
        self.known, self.tidy = None, False              # tidy: close the microphones that a program forgot
        self.answers, self.children, self.stopped = {}, [], False
        self.timer = QTimer(self, singleShot=True, interval=150)
        self.timer.timeout.connect(self.ask)
        self.follow()

    def run(self, program, args, read=None, done=None):
        p = QProcess(self)
        self.children.append(p)
        env = QProcessEnvironment.systemEnvironment()
        env.insert("LC_ALL", "C")
        p.setProcessEnvironment(env)
        p.setStandardErrorFile(QProcess.nullDevice())
        if read:
            p.readyReadStandardOutput.connect(lambda: read(bytes(p.readAllStandardOutput().data())))
        finished = [False]

        def end(*_):                            # a program that could not start does not send "finished"
            if not finished[0] and not self.stopped and p.state() == QProcess.ProcessState.NotRunning:
                finished[0] = True
                self.children.remove(p)
                if done:
                    done(p)
                p.deleteLater()
        p.finished.connect(end)
        p.errorOccurred.connect(end)
        p.start(program, args)
        return p

    def follow(self):
        if self.stopped:
            return
        self.timer.start()
        QTimer.singleShot(2000, self, self.ask)         # in case something changed before pactl began to listen
        self.run("pactl", ["subscribe"], self.heard, lambda _: QTimer.singleShot(3000, self, self.follow))

    def heard(self, data):
        if any(k in data for k in (b"on source", b"on server", b"on card")) and not self.timer.isActive():
            self.timer.start()

    def ask(self, then=None):
        answers = self.answers = {}

        def done(what, p):
            try:
                answers[what] = json.loads(bytes(p.readAllStandardOutput().data()) or b"[]")
            except ValueError:
                answers[what] = []
            if len(answers) == 2 and (answers is self.answers or then):
                self.name, self.muted, self.programs = examine(answers["sources"], answers["source-outputs"])
                self.known, ids = forgotten(self.known, answers["sources"], answers["source-outputs"])
                self.changed.emit()
                if self.tidy:
                    self.close(ids)
                if then:
                    then()
        for what in ("sources", "source-outputs"):
            self.run("pactl", ["-f", "json", "list", what], None, lambda p, what=what: done(what, p))

    def disconnect_program(self, name):
        """Close the recordings of one program from the headset microphone. The program keeps running."""
        def close():                                    # with a fresh answer: the ids are used again later
            for one in self.programs:
                if one["name"] == name:
                    self.close(one["streams"])
        self.ask(close)

    def close(self, ids):
        for i in ids:
            self.run("pw-cli", ["destroy", str(i)], None, lambda _: self.timer.start())

    def stop(self):
        self.stopped = True
        for p in list(self.children):
            p.kill()
            p.waitForFinished(500)


class Microphone(QObject):
    changed = Signal()

    def __init__(self, config=CONFIG):
        super().__init__()
        self.config = config
        self._corner, self.always = "", False
        self.detector, self.recorder, self.recording = Detector(), None, ""
        self.retry = QTimer(self, singleShot=True, interval=2000)
        self.retry.timeout.connect(self.listen)
        self.watcher = QFileSystemWatcher([os.path.dirname(config)], self)
        self.watcher.directoryChanged.connect(self.reload)
        self.sound = Sound(self)
        self.sound.tidy = True
        self.sound.changed.connect(self.listen)
        self.reload()

    corner = Property(str, lambda s: s._corner, notify=changed)
    shown = Property(bool, lambda s: bool(s.sound.name) and bool(s.sound.programs or s.always) and (s.sound.muted or s.detector.live is not None), notify=changed)
    live = Property(bool, lambda s: not s.sound.muted and s.detector.live is True, notify=changed)

    def reload(self, *_):
        c = load(self.config)
        self._corner, self.always = c["corner"], c["always"]
        self.listen()

    # --- the samples ---
    def listen(self):
        s = self.sound
        want = s.name if (s.programs or self.always) and not s.muted else ""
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
        self.recorder = self.sound.run("pw-record", ["--target", name, "-P", json.dumps({
            "node.name": NODE, "media.name": "Microphone icon", "application.name": "UOhub",
            "node.dont-reconnect": True, "node.dont-fallback": True, "node.dont-move": True}),
            "--raw", "--rate", "48000", "--channels", "1", "--format", "f32", "-"], read, done)


def installed(path=os.path.abspath(__file__)):
    """Changes when an update replaces this file, None when the app is removed."""
    try:
        s = os.stat(path)
        return s.st_ino, s.st_ctime_ns
    except OSError:
        return None


if __name__ == "__main__":
    import signal
    from PySide6.QtGui import QGuiApplication
    from PySide6.QtQml import QQmlApplicationEngine
    signal.signal(signal.SIGTERM, signal.SIG_DFL)
    if not right_desktop():                     # the service starts in every session of this user
        sys.exit(0)
    os.makedirs(os.path.dirname(CONFIG), exist_ok=True)
    version = installed()
    app = QGuiApplication(sys.argv)
    app.setApplicationName("uohub-mic")
    app.setQuitOnLastWindowClosed(False)
    microphone, engine = Microphone(), QQmlApplicationEngine()
    engine.rootContext().setContextProperty("microphone", microphone)
    engine.load(QUrl.fromLocalFile(os.path.join(HERE, "qml", "MicIcon.qml")))

    # after an update the service starts again with the new version, after a removal it ends
    def check():
        if installed() != version:
            app.exit(UPDATED if installed() else 0)
    pause = QTimer(singleShot=True, interval=3000)  # let the update finish
    pause.timeout.connect(check)
    files = QFileSystemWatcher([HERE])
    files.directoryChanged.connect(lambda _: pause.start())
    code = app.exec() if engine.rootObjects() else 1
    microphone.sound.stop()
    del engine
    sys.exit(code)
