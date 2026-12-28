# SPDX-License-Identifier: GPL-3.0-or-later
import array, os, tempfile, unittest
import fakes
import micicon as I

ZERO, NOISE = bytes(I.PIECE), array.array("f", [0.0] * 4799 + [0.0001]).tobytes()


def source(index=5, product=I.PRODUCT, name="headset", mute=False):
    return {"index": index, "name": name, "mute": mute, "properties": {"device.vendor.id": I.VENDOR, "device.product.id": product}}


def output(source, name="Discord", corked=False, id=1, meter=False):
    p = {"node.name": name, "application.name": name, "object.id": str(id), **({"resample.peaks": "true"} if meter else {})}
    return {"index": id + 100, "source": source, "corked": corked, "properties": p}


class Detect(unittest.TestCase):
    def test_silence_and_noise(self):
        d = I.Detector()
        self.assertIsNone(d.feed(ZERO * 2))
        self.assertIs(d.feed(ZERO), False)
        self.assertIs(d.feed(NOISE), True)
        self.assertIs(d.feed(ZERO * 2), True)                   # a short gap is not a mute
        self.assertIs(d.feed(NOISE + ZERO * 2), True)
        self.assertIs(d.feed(ZERO), False)

    def test_any_portions(self):
        d, data = I.Detector(), NOISE + ZERO * 3
        states = [d.feed(data[i:i + 1000]) for i in range(0, len(data), 1000)]
        self.assertEqual((states[0], states[-1], True in states), (None, False, True))

    def test_negative_zero_is_silence(self):
        self.assertIs(I.Detector().feed(array.array("f", [-0.0] * 4800).tobytes() * 3), False)


class Examine(unittest.TestCase):
    def test_who_uses_it(self):
        s = [source(1, "0x0aaa", "other"), source(4, name="x.monitor"), source()]
        names = lambda *o: [p["name"] for p in I.examine(s, list(o))[2]]
        self.assertEqual(I.examine(s, []), ("headset", False, []))
        self.assertEqual(names(output(1), output(5, corked=True), output(5, I.NODE), output(5, meter=True)), [])
        self.assertEqual(names(output(5)), ["Discord"])
        self.assertEqual(I.examine([source(mute=True)], []), ("headset", True, []))
        self.assertEqual(I.examine(s[:2], [output(1)]), ("", False, []))
        # any program counts, also one that opened another microphone later
        self.assertEqual(names(output(5, id=1), output(1, id=2)), ["Discord"])
        self.assertEqual(names(output(5, "obs"), output(5)), ["Discord", "obs"])

    def test_streams_of_a_program(self):
        s = [source(1, "0x0aaa", "other"), source()]
        programs = I.examine(s, [output(5, id=11), output(1, id=12), output(5, id=13), output(5, "obs", id=14)])[2]
        self.assertEqual([p["streams"] for p in programs], [["11", "13"], ["14"]])      # never the one on another microphone

    def test_names(self):
        def name(**p):
            return I.examine([source()], [{"index": 1, "source": 5, "corked": False, "properties": p}])[2][0]
        self.assertEqual(name(**{"application.process.binary": "arecord", "node.name": "alsa"})["name"], "arecord")
        self.assertEqual(name(), {"name": "?", "icon": "", "streams": []})


class Forgotten(unittest.TestCase):
    S = [source(1, "0x0aaa", "other"), source(), {"index": 9, "name": "screen-share", "properties": {}}]

    def stream(self, id, target, on=None, name="vesktop", client="7"):
        o = output({"other": 1, "headset": 5, "screen-share": 9}[on or target], name, id=id)
        o["client"], o["properties"]["target.object"] = client, target
        return o

    def test_a_new_microphone_replaces_the_old_one(self):
        a, b = self.stream(1, "other"), self.stream(2, "headset")
        known, ids = I.forgotten(None, self.S, [a])
        self.assertEqual((known, ids), ({101}, []))
        self.assertEqual(I.forgotten(known, self.S, [b, a]), ({101, 102}, ["1"]))
        self.assertEqual(I.forgotten({101, 102}, self.S, [a, b])[1], [])                    # no news: any of them may be in use
        self.assertEqual(I.forgotten(None, self.S, [a, b])[1], [])                          # nor at the start

    def test_moved_by_the_system(self):
        a, b = self.stream(1, "other", on="headset"), self.stream(2, "headset")
        self.assertEqual(I.forgotten({101}, self.S, [a, b])[1], ["1"])

    def test_left_alone(self):
        a = self.stream(1, "other")
        for b in (self.stream(2, "other"), self.stream(2, "screen-share"), self.stream(2, "headset", client="8"), self.stream(2, "headset", name="obs")):
            self.assertEqual(I.forgotten({101}, self.S, [a, b])[1], [])
        self.assertEqual(I.forgotten({101}, self.S, [self.stream(1, "other", name="obs"), self.stream(2, "headset", name="obs")])[1], [])
        # not connected to anything yet: counted when it is
        late = dict(self.stream(2, "headset"), source=4294967295)
        known, ids = I.forgotten({101}, self.S, [a, late])
        self.assertEqual((known, ids), ({101}, []))
        self.assertEqual(I.forgotten(known, self.S, [a, self.stream(2, "headset")])[1], ["1"])


class Desktop(unittest.TestCase):
    def test_only_plasma_on_wayland(self):
        right = lambda session, desktop: I.right_desktop({"XDG_SESSION_TYPE": session, "XDG_CURRENT_DESKTOP": desktop})
        self.assertTrue(right("wayland", "KDE"))
        self.assertFalse(right("x11", "KDE") or right("wayland", "ubuntu:GNOME") or I.right_desktop({}))

    def test_an_update_is_noticed(self):
        with tempfile.TemporaryDirectory() as d:
            p = d + "/a.py"
            open(p, "w").close()
            before = I.installed(p)
            self.assertEqual(I.installed(p), before)
            open(p + ".new", "w").close()
            os.replace(p + ".new", p)
            self.assertNotEqual(I.installed(p), before)
            os.remove(p)
            self.assertIsNone(I.installed(p))


class Config(unittest.TestCase):
    def test_bad_files(self):
        with tempfile.TemporaryDirectory() as d:
            p = d + "/sub/mic.json"
            self.assertEqual(I.load(p), I.DEFAULT)
            I.save({"corner": "bottom-left", "always": True}, p)
            self.assertEqual(I.load(p), {"corner": "bottom-left", "always": True})
            for bad in ("", "[]", '{"corner": "middle", "always": "yes"}'):
                with open(p, "w") as f:
                    f.write(bad)
                self.assertEqual(I.load(p), I.DEFAULT)


if __name__ == "__main__":
    unittest.main()
