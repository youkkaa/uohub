# SPDX-License-Identifier: GPL-3.0-or-later
"""What the window, the tray icon and the microphone icon share: one copy of each, messages between them, and updates."""
import fcntl, json, os, socket, tempfile
from PySide6.QtCore import QFileSystemWatcher, QObject, QSocketNotifier, QTimer, Signal

HERE = os.path.dirname(os.path.abspath(__file__))
HOME_CONFIG = os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config")
CONFIG = os.path.join(HOME_CONFIG, "uohub", "app.json")
AUTOSTART = "autostart/uohub-tray.desktop"      # the package puts it into /etc/xdg, a file of the user hides it


# --- settings ---
def plasma(env=os.environ):
    """The tray was tried only there; GNOME, for example, has none."""
    return "KDE" in env.get("XDG_CURRENT_DESKTOP", "").split(":")


def keep_in_tray(path=CONFIG):
    try:
        with open(path) as f:
            data = json.load(f)
    except (OSError, ValueError):
        data = {}
    return not (isinstance(data, dict) and data.get("tray") is False)


def save_keep_in_tray(on, path=CONFIG):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path + ".tmp", "w") as f:
        json.dump({"tray": on}, f)
    os.replace(path + ".tmp", path)


def can_autostart():
    return any(os.path.exists(os.path.join(d, AUTOSTART)) for d in (os.environ.get("XDG_CONFIG_DIRS") or "/etc/xdg").split(":"))


def autostart(home=HOME_CONFIG):
    try:
        with open(os.path.join(home, AUTOSTART)) as f:
            return not any(line.strip().lower().replace(" ", "") == "hidden=true" for line in f)
    except OSError:
        return can_autostart()


def set_autostart(on, home=HOME_CONFIG):
    path = os.path.join(home, AUTOSTART)
    if on:
        if os.path.exists(path):
            os.remove(path)
    else:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w") as f:
            f.write("[Desktop Entry]\nType=Application\nName=UOhub\nHidden=true\n")


# --- one copy of a program ---
def place(who):
    return os.path.join(os.environ.get("XDG_RUNTIME_DIR") or tempfile.gettempdir(), "uohub-" + who)


def tell(who, text=""):
    """Send a message to the running copy; False when there is none."""
    try:
        with socket.socket(socket.AF_UNIX) as s:
            s.settimeout(1)
            s.connect(place(who))
            s.sendall(text.encode() or b" ")
            return True
    except OSError:
        return False


class Only(QObject):
    """The right to be the only copy, for as long as the program runs."""
    heard = Signal(str)

    def __init__(self, who, parent=None):
        super().__init__(parent)
        self.path, self.server = place(who), None
        self.lock = open(self.path + ".lock", "w")
        try:
            fcntl.flock(self.lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            self.lock.close()
            return
        if os.path.exists(self.path):               # left by a crash
            os.remove(self.path)
        self.server = socket.socket(socket.AF_UNIX)
        self.server.bind(self.path)
        self.server.listen()
        self.server.settimeout(1)
        self.notifier = QSocketNotifier(self.server.fileno(), QSocketNotifier.Type.Read, self)
        self.notifier.activated.connect(self.accept)

    @property
    def first(self):
        return self.server is not None

    def accept(self, *_):
        try:
            with self.server.accept()[0] as s:
                s.settimeout(1)
                text = s.recv(4096).decode(errors="replace").strip()
        except OSError:
            return
        self.heard.emit(text)

    def deaf(self):
        """The program is ending: a new copy must wait for it and not talk to it."""
        if self.server:
            self.notifier.setEnabled(False)
            self.server.close()
            if os.path.exists(self.path):
                os.remove(self.path)


# --- updates ---
def installed(path):
    """Changes when an update replaces the file, None when the app is removed."""
    try:
        s = os.stat(path)
        return s.st_ino, s.st_ctime_ns
    except OSError:
        return None


def follow_updates(parent, path, call):
    """call(True) after an update, call(False) after a removal of the app."""
    version = installed(path)

    def check():
        now = installed(path)
        if now != version:
            call(now is not None)
    pause = QTimer(parent, singleShot=True, interval=3000)      # let the update finish
    pause.timeout.connect(check)
    files = QFileSystemWatcher([os.path.dirname(path)], parent)
    files.directoryChanged.connect(lambda _: pause.start())
