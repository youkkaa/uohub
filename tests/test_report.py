# SPDX-License-Identifier: GPL-3.0-or-later
import os, stat, unittest
from unittest import mock
import fakes
import report as R

IDS = {R.ROOT: 0, R.FEATURES: 1, R.NAME: 2}
TABLE = [(0x0001, 0, 2), (0x0005, 0, 5), (0x2201, 0x40, 1)]
TITLE = b"G Test Mouse Wireless"


class Wire(R.Talk):
    """A receiver with one mouse at number 1; keeps every request to check that nothing is written to the device."""
    log = []

    def __init__(self, node):
        self.node, self.replies = node, []
        if node == "closed":
            raise PermissionError
        Wire.sleeping = getattr(Wire, "sleeping", 0)

    def close(self):
        pass

    def receive(self, timeout):
        return self.replies.pop(0) if self.replies else None

    def write(self, d):
        Wire.log.append((d[2], d[3] >> 4))
        index, fi, fn, p = d[1], d[2], d[3] >> 4, d[4:]
        if Wire.sleeping:
            Wire.sleeping -= 1
            return
        if index == 0xFF:
            return self.replies.append(bytes([0x10, index, 0x8F, fi, d[3], 1, 0]))
        if index != 1:
            return self.replies.append(bytes([0x10, index, 0x8F, fi, d[3], 8, 0]))
        if fi == 0:
            out = bytes([4, 2, p[2]]) if fn == 1 else bytes([IDS.get(p[0] << 8 | p[1], 0)])
        elif fi == 1:
            out = bytes([len(TABLE)]) if fn == 0 else TABLE[p[0] - 1][0].to_bytes(2, "big") + bytes(TABLE[p[0] - 1][1:])
        else:
            out = bytes([len(TITLE)]) if fn == 0 else TITLE[p[0]:p[0] + 16]
        self.replies += [b"\x11\x01\x05\x00somebody else", (bytes([0x11, index, fi, d[3]]) + out).ljust(20, b"\0")]


RECEIVER = ("r", "046d:c54d", "Logitech USB Receiver", R.LONG)
MOUSE = ("m", "046d:4099", "Logitech Test", R.LONG)


class Functions(unittest.TestCase):
    def setUp(self):
        Wire.log, Wire.sleeping = [], 0

    def test_lists_and_does_not_repeat(self):
        lines, closed = R.functions([RECEIVER, MOUSE], Wire)
        text = "\n".join(lines)
        self.assertEqual(closed, [])
        self.assertIn("Logitech Test (046d:4099), index 1: G Test Mouse Wireless, HID++ 4.2, 3 functions", text)
        self.assertIn("0x0001 v2, 0x0005 v5, 0x2201 v1 hidden", text)
        self.assertEqual(text.count("G Test Mouse"), 1)
        self.assertIn("index 255: HID++ 1.0", text)

    def test_only_reading_requests(self):
        R.functions([RECEIVER, MOUSE], Wire)
        self.assertLessEqual(set(Wire.log), {(0, 0), (0, 1), (1, 0), (1, 1), (2, 0), (2, 1)})

    def test_sleeping_device_is_asked_twice(self):
        Wire.sleeping = 2
        self.assertIn("3 functions", R.functions([MOUSE], Wire)[0][0])
        Wire.sleeping = 100
        self.assertEqual(R.functions([MOUSE], Wire)[0], ["Logitech Test (046d:4099): no answer, asleep or off"])

    def test_closed_and_other_protocols(self):
        lines, closed = R.functions([("closed", "046d:1", "Keyboard", R.LONG), ("x", "046d:2", "Headset", b"\x85\x51")], Wire)
        self.assertEqual((lines, closed), ([], ["Keyboard"]))

    def test_password_replaces_only_its_part(self):
        text = "== System\nA\n\n== Functions\nK: closed for programs\n\n== Cameras\nnone"
        done = mock.Mock(returncode=0, stdout="K: 5 functions\n")
        with mock.patch.object(R.subprocess, "run", return_value=done) as run:
            self.assertEqual(R.with_password(text), "== System\nA\n\n== Functions\nK: 5 functions\n\n== Cameras\nnone")
            self.assertEqual((run.call_args[0][0][0], run.call_args[0][0][2]), ("pkexec", "-I"))
        with mock.patch.object(R.subprocess, "run", return_value=mock.Mock(returncode=126)):
            self.assertIsNone(R.with_password(text))

    def test_no_password_for_a_program_the_user_can_change(self):
        for uid, mode, ok in ((0, 0o644, True), (1000, 0o644, False), (0, 0o664, False), (0, 0o646, False)):
            with mock.patch.object(R.os, "stat", return_value=mock.Mock(st_uid=uid, st_mode=stat.S_IFREG | mode)):
                self.assertEqual(R.protected(), ok)


if __name__ == "__main__":
    unittest.main()
