# SPDX-License-Identifier: GPL-3.0-or-later
import contextlib, io, json, os, tempfile, unittest
from unittest import mock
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

    def test_first_look_is_remembered(self):
        """Settings made in another program survive a replug even if nothing was changed in the window."""
        with FakeCamera() as c:
            c.hw["brightness"] = 133
            c.restore()                                # the udev service only reads the file
            self.assertFalse(os.path.exists(C.CONFIG))
            c.sync()
        with FakeCamera() as c:
            c.sync()
            self.assertEqual(c.hw["brightness"], 133)

    def test_change_right_after_replug_keeps_the_rest(self):
        with FakeCamera() as c:
            c.set(brightness=133, zoom=140)
        with FakeCamera() as c:                        # defaults again, and the service has not been here yet
            c.set(zoom=120)
            self.assertEqual((c.hw["brightness"], c.hw["zoom"]), (133, 120))
            self.assertEqual(c.load()["current"]["brightness"], 133)

    def test_one_refused_value_does_not_stop_the_others(self):
        class Picky(FakeCamera):
            def put(self, k, v):
                if k == "zoom":
                    raise DeviceError("refused")
                super().put(k, v)
        with FakeCamera() as c:
            c.set(brightness=133, zoom=140, flicker=1)
        with Picky() as c, contextlib.redirect_stderr(io.StringIO()):
            c.sync()
            self.assertEqual((c.hw["brightness"], c.hw["flicker"], c.hw["zoom"]), (133, 1, 100))
            c.set(brightness=90)
            self.assertEqual(c.hw["brightness"], 90)

    def test_unusable_saved_values_are_skipped(self):
        with FakeCamera() as c:
            c.store({"mode": "m", "modes": {"m": {"zoom": None, "brightness": 90}, "bad": 5},
                     "current": {"zoom": "big", "brightness": 133, "unknown": 1}})
            c.sync()
            self.assertEqual((c.hw["zoom"], c.hw["brightness"], c.state()["modes"]), (100, 133, ["m"]))
            c.select("m")
            self.assertEqual(c.hw["brightness"], 90)

    def test_service_restores_every_camera(self):
        seen, tries = [], []

        class Cam(FakeCamera):
            def __init__(self, id_=None):
                super().__init__()
                tries.append(id_)
                if len(tries) == 1:
                    raise DeviceError("no access yet")
                self.id = id_

            def restore(self):
                seen.append(self.id)
        with mock.patch.multiple(C, Camera=Cam, find=lambda: [("a", "046d:0893", "A"), ("b", "046d:085e", "B")]), \
                mock.patch.object(C.time, "sleep"):
            C.apply_saved()
        self.assertEqual(seen, ["046d:085e", "046d:0893", "046d:085e"])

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
