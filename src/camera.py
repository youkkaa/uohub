# SPDX-License-Identifier: GPL-3.0-or-later
"""Logitech webcams (tested with StreamCam): picture settings through the standard Linux driver (V4L2).

The camera forgets its settings when it is unplugged, so they are kept in a file and put back when the camera
connects: "camera.py --apply" is started by udev, does its job and exits. A camera seen by the window for the first
time is remembered as it is, so there is always something to put back.
Resolution and frame rate are not here: on Linux every program picks them for itself.
"""
import fcntl, glob, json, os, struct, sys, time
from hid import DeviceError
from i18n import translate

QUERYCAP, QUERYCTRL, G_CTRL, S_CTRL = 0x80685600, 0xC0445624, 0xC008561B, 0xC008561C
CAPTURE, INACTIVE, DISABLED, NEXT = 0x1, 0x10, 0x1, 0x80000000
CONTROLS = {                                           # switches go before the values they unlock
    "focus_auto": 0x009A090C, "focus": 0x009A090A,
    "exposure_auto": 0x009A0901, "exposure": 0x009A0902, "gain": 0x00980913,
    "low_light": 0x009A0903, "backlight": 0x0098091C, "flicker": 0x00980918,
    "white_auto": 0x0098090C, "white": 0x0098091A,
    "zoom": 0x009A090D, "pan": 0x009A0908, "tilt": 0x009A0909,
    "brightness": 0x00980900, "contrast": 0x00980901, "saturation": 0x00980902, "sharpness": 0x0098091B,
}
MANUAL = {"focus": ("focus_auto", 0), "white": ("white_auto", 0),
          "exposure": ("exposure_auto", 1), "gain": ("exposure_auto", 1)}      # value: its switch in manual position
KEEP = ("flicker",)                                    # depends on the mains, not on taste: modes leave it alone
# StreamCam promises 4x at any resolution, but only cuts the picture out of its sensor: measured, the zoom stops
# at sensor / resolution, that is 1.2x in 1080p and 2.7x in 480p
SENSORS = {"046d:0893": (2304, 1296)}
SMALLEST = (640, 480)
CONFIG = os.path.join(os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config"),
                      "uohub", "camera.json")


def find():
    """[(node, "vendor:product", name)] of connected Logitech cameras."""
    out = []
    for d in sorted(glob.glob("/sys/class/video4linux/video*")):
        try:
            usb = os.path.join(os.path.realpath(d + "/device"), "..")
            vendor, product = (open_text(os.path.join(usb, n)) for n in ("idVendor", "idProduct"))
            if vendor == "046d" and open_text(d + "/index") == "0":
                out.append(("/dev/" + os.path.basename(d), f"{vendor}:{product}", open_text(d + "/name").split(":")[0]))
        except OSError:
            continue
    return out


def open_text(path):
    with open(path) as f:
        return f.read().strip()


def clean_name(name):
    return " ".join(str(name).split())[:24].strip()


class Camera:
    def __init__(self, id_=None):
        cameras = [c for c in find() if id_ in (None, c[1])]
        if not cameras:
            raise DeviceError(translate("Device", "No Logitech camera found. Plug it in and press Refresh."))
        self.node, self.id, self.name = cameras[0]
        try:
            self.fd = os.open(self.node, os.O_RDWR | os.O_NONBLOCK)
        except PermissionError:
            raise DeviceError(translate("Device", "The system does not let the app open the camera."))
        except OSError:
            raise self.lost()

    def __enter__(self):
        try:
            self.info = self.query()
            self.limit()
        except BaseException:
            os.close(self.fd)
            raise
        return self

    def __exit__(self, *_):
        os.close(self.fd)

    def lost(self):
        return DeviceError(translate("Device", "The camera does not answer. Plug it in again and press Refresh."))

    # --- driver ---
    def query(self):
        """{key: {min, max, step, default, inactive}} for the controls this camera has."""
        out = {}
        for key, cid in CONTROLS.items():
            b = bytearray(struct.pack("II32siiiiI2I", cid, 0, b"", 0, 0, 0, 0, 0, 0, 0))
            try:
                fcntl.ioctl(self.fd, QUERYCTRL, b)
            except OSError:
                continue
            _, _, _, lo, hi, step, default, flags, _, _ = struct.unpack("II32siiiiI2I", b)
            if not flags & DISABLED:
                out[key] = {"min": lo, "max": hi, "step": max(step, 1), "default": default}
        return out

    def limit(self):
        """Cut the zoom to what can ever change the picture; the window cuts it further for the chosen resolution."""
        if self.id in SENSORS and "zoom" in self.info:
            best = min(s / p for s, p in zip(SENSORS[self.id], SMALLEST))
            self.info["zoom"]["max"] = min(self.info["zoom"]["max"], int(best * 100))

    def fit(self, values):
        """Saved values may be from a version with wider ranges, or from a file edited by hand: only usable ones stay."""
        return {k: max(self.info[k]["min"], min(self.info[k]["max"], v))
                for k, v in values.items() if k in self.info and isinstance(v, int)}

    def get(self, key):
        b = bytearray(struct.pack("Ii", CONTROLS[key], 0))
        try:
            fcntl.ioctl(self.fd, G_CTRL, b)
        except OSError:
            raise self.lost()
        return struct.unpack("Ii", b)[1]

    def put(self, key, value):
        try:
            fcntl.ioctl(self.fd, S_CTRL, bytearray(struct.pack("Ii", CONTROLS[key], value)))
        except OSError:
            raise DeviceError(translate("Device", "The camera did not accept the setting."))

    # --- saved settings ---
    def load(self):
        try:
            with open(CONFIG) as f:
                all_ = json.load(f)
        except (OSError, ValueError):
            all_ = {}
        mine = all_.get(self.id) if isinstance(all_, dict) else None
        mine = mine if isinstance(mine, dict) else {}
        modes = mine.get("modes") if isinstance(mine.get("modes"), dict) else {}
        modes = {k: v for k, v in modes.items() if isinstance(v, dict)}
        current = mine.get("current") if isinstance(mine.get("current"), dict) else {}
        return {"mode": mine.get("mode") if mine.get("mode") in modes else "", "current": current, "modes": modes}

    def store(self, data):
        try:
            with open(CONFIG) as f:
                all_ = json.load(f)
        except FileNotFoundError:
            all_ = {}
        except (OSError, ValueError):                  # keep a damaged file for the user, start a new one
            all_ = {}
            try:
                os.replace(CONFIG, CONFIG + ".bad")
            except OSError:
                pass
        all_ = all_ if isinstance(all_, dict) else {}
        all_[self.id] = data
        try:
            os.makedirs(os.path.dirname(CONFIG), exist_ok=True)
            with open(CONFIG + ".tmp", "w") as f:
                json.dump(all_, f, ensure_ascii=False, indent=1)
            os.replace(CONFIG + ".tmp", CONFIG)
        except OSError:
            raise DeviceError(translate("Device", "Could not save the camera settings to a file."))

    # --- state and actions ---
    def values(self):
        """What is worth saving: values driven by the camera itself are left out."""
        now = {k: self.get(k) for k in self.info}
        return {k: v for k, v in now.items() if k not in MANUAL or now.get(MANUAL[k][0], MANUAL[k][1]) == MANUAL[k][1]}

    def defaults(self):
        return {k: i["default"] for k, i in self.info.items() if k not in KEEP}

    def write(self, values):
        for key in CONTROLS:                           # the order matters, see CONTROLS
            if key not in values or key not in self.info:
                continue
            i, v = self.info[key], values[key]
            if not isinstance(v, int) or not i["min"] <= v <= i["max"]:
                raise DeviceError(translate("Device", "The camera setting is out of range."))
            if key in MANUAL and MANUAL[key][0] in self.info and self.get(MANUAL[key][0]) != MANUAL[key][1]:
                continue
            v = i["min"] + round((v - i["min"]) / i["step"]) * i["step"]
            self.put(key, v)
            if self.get(key) != v:
                raise DeviceError(translate("Device", "The camera did not accept the setting."))

    def state(self):
        data, values = self.load(), {k: self.get(k) for k in self.info}
        plain = {k: v for k, v in self.defaults().items() if k not in MANUAL}
        return {"name": self.name, "node": self.node, "sensor": list(SENSORS.get(self.id, ())), "mode": data["mode"], "modes": sorted(data["modes"], key=str.lower),
                "changed": not data["mode"] and any(values[k] != v for k, v in plain.items()),
                "controls": {k: {**i, "value": values[k]} for k, i in self.info.items()}}

    def restore(self):
        """Put back the saved settings, for example after the camera was unplugged.

        One value the camera refuses must not stop the others: nobody could fix that from the window.
        """
        current = self.fit(self.load()["current"])
        for key in CONTROLS:
            if key in current and current[key] != self.get(key):
                try:
                    self.write({key: current[key]})
                except DeviceError as e:
                    print(f"{self.name}: {key} = {current[key]}: {e}", file=sys.stderr)

    def sync(self):
        """For the window: put back what is saved, or remember a camera that has nothing saved yet."""
        data = self.load()
        if data["current"]:
            self.restore()
        else:
            self.store({**data, "current": self.values()})

    def set(self, **values):
        self.restore()                                 # just plugged in again: its defaults must not replace the saved ones
        self.write(values)
        data = self.load()
        data["current"] = self.values()
        if data["mode"]:                               # like mouse profiles: changes go to the mode that is on
            data["modes"][data["mode"]] = {k: v for k, v in data["current"].items() if k not in KEEP}
        self.store(data)

    def select(self, name):
        """A saved mode, or the default settings when the name is empty."""
        data = self.load()
        if name and name not in data["modes"]:
            raise DeviceError(translate("Device", "This camera mode no longer exists."))
        self.write({**self.defaults(), **(self.fit(data["modes"][name]) if name else {})})
        self.store({**data, "mode": name, "current": self.values()})

    def create(self, name):
        data, name = self.load(), clean_name(name)
        if not name or name in data["modes"]:
            raise DeviceError(translate("Device", "A camera mode with this name already exists."))
        data["current"] = self.values()
        data["modes"][name] = {k: v for k, v in data["current"].items() if k not in KEEP}
        self.store({**data, "mode": name})

    def delete(self, name):
        data = self.load()
        data["modes"].pop(name, None)
        self.store({**data, "mode": "" if data["mode"] == name else data["mode"]})


def apply_saved():
    """For udev: the camera has just appeared, access to it may come a moment later."""
    for attempt in range(10):
        error, cameras = "no camera", find()
        for _, id_, _ in cameras:
            try:
                with Camera(id_) as c:
                    c.restore()
                error = "" if error == "no camera" else error
            except DeviceError as e:
                error = str(e)
        if not error:
            return
        time.sleep(0.5)
    print(error, file=sys.stderr)


if __name__ == "__main__" and sys.argv[1:] == ["--apply"]:
    apply_saved()
