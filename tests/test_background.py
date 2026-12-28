# SPDX-License-Identifier: GPL-3.0-or-later
import os, tempfile, time, unittest
from unittest import mock
import fakes
import background as B
from PySide6.QtCore import QCoreApplication

app = QCoreApplication.instance() or QCoreApplication([])


class Settings(unittest.TestCase):
    def test_tray(self):
        with tempfile.TemporaryDirectory() as d:
            p = d + "/sub/app.json"
            self.assertTrue(B.keep_in_tray(p))                              # on by default
            for on in (False, True):
                B.save_keep_in_tray(on, p)
                self.assertIs(B.keep_in_tray(p), on)
            for bad in ("", "[]", '{"tray": "no"}'):
                with open(p, "w") as f:
                    f.write(bad)
                self.assertTrue(B.keep_in_tray(p))

    def test_autostart(self):
        with tempfile.TemporaryDirectory() as home, tempfile.TemporaryDirectory() as system, \
                mock.patch.dict(os.environ, XDG_CONFIG_DIRS="/nowhere:" + system):
            self.assertFalse(B.autostart(home))                             # run from a folder: nothing is installed
            os.mkdir(system + "/autostart")
            open(os.path.join(system, B.AUTOSTART), "w").close()
            self.assertTrue(B.autostart(home))
            for on in (False, False, True, True, False):
                B.set_autostart(on, home)
                self.assertIs(B.autostart(home), on)

    def test_only_plasma(self):
        self.assertTrue(B.plasma({"XDG_CURRENT_DESKTOP": "KDE"}))
        self.assertFalse(B.plasma({"XDG_CURRENT_DESKTOP": "ubuntu:GNOME"}) or B.plasma({}))


class OneCopy(unittest.TestCase):
    def test_messages_and_the_end(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.dict(os.environ, XDG_RUNTIME_DIR=d):
            self.assertFalse(B.tell("window", "show"))
            open(B.place("window"), "w").close()                            # left by a crash
            a, heard = B.Only("window"), []
            a.heard.connect(heard.append)
            self.assertTrue(a.first)
            self.assertFalse(B.Only("window").first)
            self.assertTrue(B.Only("tray").first)
            self.assertTrue(B.tell("window", "show abc") and B.tell("window"))
            end = time.time() + 2
            while len(heard) < 2 and time.time() < end:
                app.processEvents()
            self.assertEqual(heard, ["show abc", ""])
            a.deaf()                                                        # ending: no messages, but still the only one
            self.assertFalse(B.tell("window") or B.Only("window").first)
            a.lock.close()
            self.assertTrue(B.Only("window").first)


class Updates(unittest.TestCase):
    def test_an_update_is_noticed(self):
        with tempfile.TemporaryDirectory() as d:
            p = d + "/a.py"
            open(p, "w").close()
            before = B.installed(p)
            self.assertEqual(B.installed(p), before)
            open(p + ".new", "w").close()
            os.replace(p + ".new", p)
            self.assertNotEqual(B.installed(p), before)
            os.remove(p)
            self.assertIsNone(B.installed(p))


if __name__ == "__main__":
    unittest.main()
