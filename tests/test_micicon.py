# SPDX-License-Identifier: GPL-3.0-or-later
import array, os, tempfile, unittest
import fakes
import micicon as I

ZERO, NOISE = bytes(I.PIECE), array.array("f", [0.0] * 4799 + [0.0001]).tobytes()


def source(index=5, product=I.PRODUCT, name="headset", mute=False):
    return {"index": index, "name": name, "mute": mute, "properties": {"device.vendor.id": I.VENDOR, "device.product.id": product}}


def output(source, name="Discord", corked=False, index=1, client="7", media="RecordStream"):
    return {"index": index, "client": client, "source": source, "corked": corked, "properties": {"node.name": name, "media.name": media}}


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
        self.assertEqual(I.examine(s, []), ("headset", False, False))
        self.assertEqual(I.examine(s, [output(1), output(5, corked=True), output(5, I.NODE)]), ("headset", False, False))
        self.assertEqual(I.examine(s, [output(5)]), ("headset", False, True))
        self.assertEqual(I.examine([source(mute=True)], []), ("headset", True, False))
        self.assertEqual(I.examine(s[:2], [output(1)]), ("", False, False))

    def test_browser_keeps_the_old_microphone(self):
        s = [source(1, "0x0aaa", "other"), source(), {"index": 9, "name": "screen-share", "properties": {}}]
        used = lambda *o: I.examine(s, list(o))[2]
        self.assertTrue(used(output(1, index=10), output(5, index=11)))
        self.assertFalse(used(output(5, index=10), output(1, index=11)))
        self.assertFalse(used(output(1, index=11), output(5, index=10)))                    # the order of the list does not matter
        self.assertTrue(used(output(5, index=10), output(9, index=11)))                     # the sound of a shared screen is not a microphone
        self.assertTrue(used(output(5, index=10), output(1, index=11, client="8")))         # another program
        self.assertTrue(used(output(5, index=10, media="OBS"), output(1, index=11, media="OBS")))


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
