# SPDX-License-Identifier: GPL-3.0-or-later
import unittest
import fakes
import headset as H
from hid import DeviceError


class Wired(H.WiredHeadset):
    """A G PRO X in software: function 0x8300 has number 5."""
    level, broken, feature = 0, False, 5

    def __init__(self):
        self.index, self.replies, self.log = 1, [], []

    def __exit__(self, *_):
        pass

    def receive(self, timeout):
        return self.replies.pop(0) if self.replies else None

    def send(self, d):
        fi, fn, p = d[2], d[3] >> 4, d[4:]
        out = b""
        if fi == 0:
            out = bytes([self.feature if p[:2] == b"\x83\x00" else 0])
        elif fn == 0:
            out = bytes([self.level])
        elif fn == 1:
            self.log.append(p[0])
            if not self.broken:
                self.level = p[0]
        self.replies.append((bytes([0x11, 1, fi, d[3]]) + out).ljust(20, b"\0"))


class Sidetone(unittest.TestCase):
    def test_set_and_read(self):
        with Wired() as h:
            self.assertEqual((h.state(), h.log), ({"sidetone": 0}, []))
            for v in (100, 1, 0):
                h.set_sidetone(v)
                self.assertEqual(h.state(), {"sidetone": v})

    def test_out_of_range_is_not_sent(self):
        with Wired() as h:
            for v in (-1, 101):
                self.assertRaises(DeviceError, h.set_sidetone, v)
            self.assertEqual(h.log, [])

    def test_not_saved(self):
        with Wired() as h:
            h.broken = True
            self.assertRaises(DeviceError, h.set_sidetone, 5)

    def test_without_the_function(self):
        h = Wired()
        h.feature = 0
        self.assertRaises(DeviceError, h.setup)


def model(name):
    class Model:
        MODEL, here, works, log = name, True, True, []

        @classmethod
        def present(cls):
            return cls.here

        def __enter__(self):
            if not self.works:
                raise DeviceError(name + " is off")
            return self

        def __exit__(self, *_):
            pass

        def state(self):
            return {"sidetone": 1}

        def set_sidetone(self, level):
            self.log.append(level)
    Model.log = []
    return Model


class Choice(unittest.TestCase):
    def setUp(self):
        import app
        from PySide6.QtCore import QCoreApplication
        self.qt = QCoreApplication.instance() or QCoreApplication([])
        self.a, self.b = model("A"), model("B")
        self.d = app.HeadsetDevice()
        self.d.MODELS = (self.a, self.b)
        app.solaar_sync.conflict = lambda: False

    def run_(self, op="", **args):
        self.d._work(op, args)
        return self.d.model, self.d.models, self.d.error, self.d.state.get("model")

    def test_first_that_answers(self):
        self.assertEqual(self.run_(), ("A", ["A", "B"], "", "A"))
        self.d.wanted, self.a.works = "", False
        self.assertEqual(self.run_(), ("B", ["A", "B"], "", "B"))

    def test_the_choice_is_kept(self):
        self.run_()
        self.assertEqual(self.run_("select", model="B")[0], "B")
        self.assertEqual(self.run_()[0], "B")
        self.b.works = False                    # no silent jump to another headset, and no settings of the old one
        self.run_("select", model="A")
        self.assertEqual(self.run_("select", model="B"), ("B", ["A", "B"], "B is off", None))

    def test_a_change_never_reaches_another_headset(self):
        self.run_("select", model="B")
        self.b.here = False
        self.assertTrue(self.run_("set_sidetone", level=9)[2])
        self.assertEqual((self.a.log, self.b.log), ([], []))
        self.assertEqual(self.run_()[0], "A")

    def test_nothing_connected(self):
        self.a.here = self.b.here = False
        self.assertEqual(self.run_()[:2], ("", []))
        self.assertTrue(self.d.error)


if __name__ == "__main__":
    unittest.main()
