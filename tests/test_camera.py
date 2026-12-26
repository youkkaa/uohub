# SPDX-License-Identifier: GPL-3.0-or-later
import json, os, tempfile, unittest
import fakes
import camera as C
from hid import DeviceError


class FakeCamera(C.Camera):
    """Behaves like StreamCam: values under an automatic switch cannot be written and drift by themselves."""
    INFO = {"focus_auto": (0, 1, 1, 1), "focus": (0, 255, 1, 0), "exposure_auto": (0, 3, 1, 3), "exposure": (3, 2047, 1, 250),
            "gain": (0, 255, 1, 0), "flicker": (0, 2, 1, 2), "white_auto": (0, 1, 1, 1), "white": (2000, 7500, 1, 4000),
            "zoom": (100, 400, 1, 100), "pan": (-36000, 36000, 3600, 0), "brightness": (0, 255, 1, 128)}

    def __init__(self, hw=None):
        self.id, self.name, self.node = "046d:0893", "StreamCam", "/dev/video0"
        self.hw = hw if hw is not None else {k: v[3] for k, v in self.INFO.items()}

    def __exit__(self, *_):
        pass

    def query(self):
        return {k: dict(zip(("min", "max", "step", "default"), v)) for k, v in self.INFO.items()}

    def get(self, k):
        return self.hw[k]

    def put(self, k, v):
        if k in C.MANUAL and self.hw[C.MANUAL[k][0]] != C.MANUAL[k][1]:
            raise DeviceError("inactive")
        self.hw[k] = v


class Camera(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.TemporaryDirectory()
        self.addCleanup(self.d.cleanup)
        C.CONFIG = os.path.join(self.d.name, "a", "camera.json")

    def test_replug_restores(self):
        with FakeCamera() as c:
            c.set(zoom=140, pan=5000)
            c.set(focus_auto=0)
            c.set(focus=70)
            self.assertEqual(c.hw["pan"], 3600)
        with FakeCamera() as c:
            c.restore()
            self.assertEqual([c.hw[k] for k in ("zoom", "pan", "focus_auto", "focus")], [140, 3600, 0, 70])

    def test_automatic_values_are_not_saved(self):
        with FakeCamera() as c:
            c.hw.update(gain=255, exposure=300, white=6500)
            c.set(brightness=140)
            saved = c.load()["current"]
            self.assertFalse({"gain", "exposure", "white", "focus"} & set(saved))
            c.set(exposure_auto=1)
            self.assertEqual(c.load()["current"]["exposure"], 300)

    def test_modes(self):
        with FakeCamera() as c:
            c.set(zoom=145, flicker=1)
            self.assertTrue(c.state()["changed"])
            c.create("  Стрим ")
            self.assertRaises(DeviceError, c.create, "Стрим")
            self.assertRaises(DeviceError, c.create, " ")
            c.set(brightness=90)
            c.select("")
            self.assertEqual((c.hw["zoom"], c.hw["brightness"], c.hw["flicker"]), (100, 128, 1))
            self.assertEqual((c.state()["mode"], c.state()["changed"]), ("", False))
            c.select("Стрим")
            self.assertEqual((c.hw["zoom"], c.hw["brightness"], c.state()["mode"]), (145, 90, "Стрим"))
            c.delete("Стрим")
            self.assertEqual((c.hw["zoom"], c.state()["mode"], c.state()["modes"]), (145, "", []))
            self.assertRaises(DeviceError, c.select, "Стрим")

    def test_mode_with_manual_values_back_to_auto(self):
        with FakeCamera() as c:
            c.set(exposure_auto=1, exposure=100, gain=30)
            c.create("a")
            c.select("")
            self.assertEqual(c.hw["exposure_auto"], 3)
            c.select("a")
            self.assertEqual([c.hw[k] for k in ("exposure_auto", "exposure", "gain")], [1, 100, 30])

    def test_bad_values_and_files(self):
        with FakeCamera() as c:
            self.assertRaises(DeviceError, c.set, zoom=900)
            os.makedirs(os.path.dirname(C.CONFIG), exist_ok=True)
            for text in ("{oops", "[]", '{"046d:0893": 5}', '{"046d:0893": {"modes": [], "mode": "x"}}'):
                with open(C.CONFIG, "w") as f:
                    f.write(text)
                c.restore()
                c.set(zoom=150)
                self.assertEqual(c.load()["current"]["zoom"], 150)

    def test_zoom_stops_where_the_picture_does(self):
        with FakeCamera() as c:
            c.store({"mode": "", "current": {"zoom": 400}, "modes": {"old": {"zoom": 300, "brightness": 90}}})
            c.restore()
            self.assertEqual((c.info["zoom"]["max"], c.hw["zoom"]), (270, 270))
            c.select("old")
            self.assertEqual((c.hw["zoom"], c.hw["brightness"]), (270, 90))
            self.assertRaises(DeviceError, c.set, zoom=280)

    def test_other_cameras_are_kept(self):
        with FakeCamera() as c:
            c.set(zoom=150)
        with FakeCamera() as c:
            c.id, c.info = "046d:085e", c.query()      # another model, without the StreamCam limit
            c.set(zoom=300)
        with open(C.CONFIG) as f:
            self.assertEqual({k: v["current"]["zoom"] for k, v in json.load(f).items()}, {"046d:0893": 150, "046d:085e": 300})


if __name__ == "__main__":
    unittest.main()
