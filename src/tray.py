# SPDX-License-Identifier: GPL-3.0-or-later
"""The start of UOhub and its icon in the system tray.

    uohub           opens the window and leaves the icon in the tray
    uohub --tray    only the icon, for the start of the system

The window (app.py) is a separate program: while it is closed it takes no memory.
"""
import os, sys
import background

HERE = os.path.dirname(os.path.abspath(__file__))
WINDOW, TRAY = [sys.executable, "-B", os.path.join(HERE, "app.py")], [sys.executable, "-B", os.path.join(HERE, "tray.py"), "--tray"]


def open_window():
    from PySide6.QtCore import QProcess
    QProcess.startDetached(WINDOW[0], WINDOW[1:])       # a second copy shows the window of the first one and ends


def main(args):
    wanted = background.plasma() and background.keep_in_tray()
    if "--tray" not in args:
        if not wanted or background.tell("tray"):
            os.execv(WINDOW[0], WINDOW)
        open_window()
    elif not wanted:
        return 0

    from PySide6.QtGui import QIcon
    from PySide6.QtWidgets import QApplication, QMenu, QSystemTrayIcon
    from i18n import install_translation, translate
    app = QApplication(sys.argv[:1])
    app.setApplicationName("uohub")
    app.setDesktopFileName("uohub")
    app.setQuitOnLastWindowClosed(False)
    install_translation(app)
    only = background.Only("tray", app)
    if not only.first:
        return 0
    only.heard.connect(lambda text: app.quit() if text == "quit" else None)

    def leave():
        background.tell("window", "quit")
        app.quit()

    def updated(still_there):
        icon.hide()
        if still_there:
            os.execv(TRAY[0], TRAY)
        app.quit()

    menu = QMenu()
    menu.addAction(QIcon.fromTheme("uohub"), translate("Tray", "Open UOhub"), open_window)
    menu.addSeparator()
    menu.addAction(QIcon.fromTheme("application-exit"), translate("Tray", "Quit"), leave)
    icon = QSystemTrayIcon(QIcon.fromTheme("uohub-symbolic", QIcon.fromTheme("input-mouse-symbolic")), app)
    icon.setToolTip("UOhub")
    icon.setContextMenu(menu)
    icon.activated.connect(lambda why: open_window() if why != QSystemTrayIcon.ActivationReason.Context else None)
    icon.show()
    background.follow_updates(app, os.path.join(HERE, "tray.py"), updated)
    code = app.exec()
    only.deaf()
    icon.hide()
    return code


if __name__ == "__main__":
    import signal
    signal.signal(signal.SIGTERM, signal.SIG_DFL)
    sys.exit(main(sys.argv[1:]))
