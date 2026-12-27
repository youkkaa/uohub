# SPDX-License-Identifier: GPL-3.0-or-later
import unittest
import fakes
import headset as H
from hid import DeviceError


class Wired(H.WiredHeadset):
    """A G PRO X in software: function 0x8300 has number 5, 0x8310 number 4."""
    broken, feature = False, 5

    def __init__(self):
        self.index, self.replies, self.log, self.value = 1, [], [], {5: 0, 4: 1}

    def __exit__(self, *_):
        pass

    def receive(self, timeout):
        return self.replies.pop(0) if self.replies else None

    def send(self, d):
        fi, fn, p = d[2], d[3] >> 4, d[4:]
        out = b""
        if fi == 0:
            out = bytes([{b"\x83\x00": self.feature, b"\x83\x10": 4}.get(bytes(p[:2]), 0)])
        elif (fi, fn) in ((5, 0), (4, 4)):
            out = bytes([self.value[fi]])
        elif (fi, fn) in ((5, 1), (4, 5)):
            self.log.append((fi, p[0]))
            if not self.broken:
                self.value[fi] = p[0]
        self.replies.append((bytes([0x11, 1, fi, d[3]]) + out).ljust(20, b"\0"))


class Options(unittest.TestCase):
    def test_set_and_read(self):
        with Wired() as h:
            self.assertEqual((h.state(), h.log), ({"sidetone": 0, "noise": 1}, []))
            for v in (100, 1, 0):
                h.set_options(sidetone=v)
                self.assertEqual(h.state(), {"sidetone": v, "noise": 1})
            h.set_options(noise=0)
            h.set_options(noise=0)                  # the same value is not written again
            self.assertEqual((h.state()["noise"], h.log), (0, [(5, 100), (5, 1), (5, 0), (4, 0)]))

    def test_out_of_range_is_not_sent(self):
        with Wired() as h:
            for bad in ({"sidetone": -1}, {"sidetone": 101}, {"noise": 2}, {"off": 5}):
                with self.assertRaises(DeviceError):
                    h.set_options(**bad)
            self.assertEqual(h.log, [])

    def test_not_saved(self):
        with Wired() as h:
            h.broken = True
            with self.assertRaises(DeviceError):
                h.set_options(sidetone=5)

    def test_without_the_function(self):
        h = Wired()
        h.feature = 0
        self.assertRaises(DeviceError, h.setup)


class Wireless(H.Headset):
    """The part of a PRO X 2 LIGHTSPEED behind the small settings: code -> [number, version, answer]."""
    def __init__(self):
        self.table = {0x0636: [9, 1, b""], 0x0104: [4, 2, b"\x48"], 0x0604: [7, 1, b"\1\1\0"], 0x0602: [8, 1, b"\1"], 0x0108: [6, 1, b"\x1e"]}
        self.log = []

    def dongle(self, *_):
        return b"\x05"

    def req(self, fi, fn, params=b"", timeout=2):
        if fi == 0:
            if not (row := self.table.get(int.from_bytes(params, "big"))):
                raise H.Rejected("no")
            return bytes([row[0], 0, row[1]])
        row = next(r for r in self.table.values() if r[0] == fi)
        if fn == 1:
            self.log.append((fi, params))
            row[2] = row[2][:-1] + params[-1:]
        return row[2]


class WirelessOptions(unittest.TestCase):
    def test_set_and_read(self):
        h = Wireless()
        h.setup()
        self.assertEqual(h.options_state(), {"sidetone": 0, "noise": 1, "off": 30})
        h.set_options(sidetone=40, noise=0, off=0)
        self.assertEqual(h.options_state(), {"sidetone": 40, "noise": 0, "off": 0})
        self.assertEqual(h.log, [(7, b"\1\x28"), (8, b"\0"), (6, b"\0")])

    def test_unknown_versions_are_left_alone(self):
        h = Wireless()
        h.table[0x0604][1], h.table[0x0108] = 2, None
        h.setup()
        self.assertEqual(h.options_state(), {"noise": 1})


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

        def set_options(self, **values):
            self.log.append(values)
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
        self.assertTrue(self.run_("set_options", sidetone=9)[2])
        self.assertEqual((self.a.log, self.b.log), ([], []))
        self.assertEqual(self.run_()[0], "A")

    def test_nothing_connected(self):
        self.a.here = self.b.here = False
        self.assertEqual(self.run_()[:2], ("", []))
        self.assertTrue(self.d.error)


if __name__ == "__main__":
    unittest.main()
