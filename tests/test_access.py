# SPDX-License-Identifier: GPL-3.0-or-later
import os, stat, tempfile, unittest
from unittest import mock
import fakes
import access, hid, mouse
from hid import AccessDenied, DeviceError


def program(folder, name, text):
    p = os.path.join(folder, name)
    with open(p, "w") as f:
        f.write("#!/bin/sh\n" + text)
    os.chmod(p, 0o755)


class Button(unittest.TestCase):
    """pkexec and udevadm are replaced, so nothing in the system is touched."""
    def run_with(self, pkexec):
        with tempfile.TemporaryDirectory() as d:
            program(d, "pkexec", pkexec)
            program(d, "udevadm", f'echo "$@" >> {d}/log\n')
            target = os.path.join(d, "it's a rule.rules")
            with mock.patch.dict(os.environ, PATH=d + ":/usr/bin:/bin"):
                try:
                    access.allow(target)
                finally:
                    self.left = sorted(set(os.listdir(d)) - {"pkexec", "udevadm", "log"})
            with open(target) as f, open(d + "/log") as log:
                return f.read(), stat.S_IMODE(os.stat(target).st_mode), log.read().split("\n")[:-1]

    def test_installs_rule_and_reloads(self):
        text, mode, log = self.run_with('exec "$@"\n')
        self.assertEqual((text, mode), (access.rule_text(), 0o644))
        self.assertEqual([x.split()[0] for x in log], ["control", "trigger", "settle"])
        self.assertIn("c54d", text)

    def test_refusals(self):
        for code in (126, 127, 1):
            with self.assertRaises(DeviceError):
                self.run_with(f"exit {code}\n")
            self.assertEqual(self.left, [])


class Detection(unittest.TestCase):
    def test_denied_and_missing(self):
        with tempfile.TemporaryDirectory() as d:
            os.makedirs(d + "/hidraw7/device")
            with open(d + "/hidraw7/device/uevent", "w") as f:
                f.write("HID_ID=0003:0000046D:000040BD\n")
            with open(d + "/hidraw7/device/report_descriptor", "wb") as f:
                f.write(b"\x85\x11")
            with mock.patch.object(hid.glob, "glob", lambda p: [d + "/hidraw7"]), \
                 mock.patch.object(hid.os, "open", side_effect=PermissionError):
                self.assertRaises(AccessDenied, mouse.Mouse)
            with mock.patch.object(hid.glob, "glob", lambda p: []):
                with self.assertRaises(DeviceError) as e:
                    mouse.Mouse()
                self.assertNotIsInstance(e.exception, AccessDenied)


if __name__ == "__main__":
    unittest.main()
