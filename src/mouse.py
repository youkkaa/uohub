# SPDX-License-Identifier: GPL-3.0-or-later
"""Logitech PRO X2 SUPERSTRIKE: profiles, DPI and buttons in the mouse memory (HID++ 2.0).

Mouse memory: sector 0 is the list of profiles, sectors 1-5 are the profiles, 255 bytes each.
A mouse that G HUB has never touched has an empty list and works from a read-only factory profile;
it is copied into sectors 1-5 on the first change.
Writing: read, change the needed bytes, recompute the CRC, write, read back and compare.
"""
import time
from hid import DeviceError, HidDevice
from i18n import translate

SLOTS, SIZE, FACTORY = 5, 255, 0x0101
DPI, CLICKS, NAME, NAME_LEN = 4, 38, 160, 24           # offsets in a profile; name length in characters
RANGES = ((100, 200, 1), (200, 500, 2), (500, 1000, 5), (1000, 2000, 10), (2000, 5000, 20), (5000, 10000, 50))
LIMITS = ((1, 10), (1, 5), (0, 5))                     # actuation point, rapid trigger, click haptics
TABLE = b"".join(bytes([0, s, s == 1, 0xFF]) for s in range(1, SLOTS + 1)).ljust(SIZE, b"\xff")


def snap_dpi(v):
    """The nearest value the sensor supports."""
    v = max(100, min(10000, int(v)))
    for a, z, step in RANGES:
        if v <= z:
            return a + round((v - a) / step) * step
    return v


def crc(b):
    c = 0xFFFF
    for x in b:
        c ^= x << 8
        for _ in range(8):
            c = ((c << 1) ^ 0x1021 if c & 0x8000 else c << 1) & 0xFFFF
    return c.to_bytes(2, "big")


def seal(b):
    return bytes(b[:SIZE - 2]) + crc(b[:SIZE - 2])


def valid(b):
    return b[-2:] == crc(b[:-2])


def clean_name(name):
    name = " ".join(str(name).split())
    while len(name.encode("utf-16-le")) > NAME_LEN * 2:
        name = name[:-1]
    return name.strip()


def get_name(b):
    raw = b[NAME:NAME + NAME_LEN * 2]
    if raw[:2] in (b"\xff\xff", b"\0\0"):
        return ""
    return raw.decode("utf-16-le", "ignore").split("\0")[0].rstrip("\uffff")


def set_name(b, name):
    raw = clean_name(name).encode("utf-16-le")
    b[NAME:NAME + NAME_LEN * 2] = raw.ljust(NAME_LEN * 2, b"\0") if raw else b"\xff" * NAME_LEN * 2


def get_clicks(b):
    return [[x >> 2 for x in b[CLICKS + i * 3:CLICKS + i * 3 + 3]] for i in (0, 1)]


def pack_clicks(values, old):
    """values: [[actuation, rapid trigger, haptics], ...]; the low bit of rapid trigger belongs to the firmware."""
    for button in values:
        for v, (lo, hi) in zip(button, LIMITS):
            if not lo <= v <= hi:
                raise DeviceError(translate("Device", "The button setting is out of range."))
    return [bytes([a << 2, (r << 2) | (o[1] & 1), h << 2]) for (a, r, h), o in zip(values, old)]


class Mouse(HidDevice):
    # cable; mouse behind the receiver; the receiver itself, for kernels that do not list its mouse
    HID_IDS = (("0000046D:0000C0A8", 0xFF), ("0000046D:000040BD", 0x01), ("0000046D:0000C54D", 0x01))
    MARK = b"\x85\x11"                                                         # long HID++ report

    def title(self):
        return translate("Device", "X2 SUPERSTRIKE mouse")

    def setup(self):
        self.profiles_f = self.feature(0x8100)
        self.clicks_f = self.feature(0x1B0C)
        self.battery_f = self.feature(0x1004)
        info = self.req(self.profiles_f, 0)
        if info[1] != 0x08 or info[3] != SLOTS or info[7:9] != SIZE.to_bytes(2, "big"):
            raise self.unknown()

    def unknown(self):
        return DeviceError(translate("Device", "Unknown mouse memory layout, nothing was changed."))

    def feature(self, code):
        i = self.req(0, 0, code >> 8, code & 255)[0]
        if not i:
            raise DeviceError(translate("Device", "The mouse does not support feature {code}.").format(code=f"{code:#06x}"))
        return i

    def req(self, fi, fn, *params):
        tag = (fn << 4) | self.SW
        self.drain()
        self.send(bytes([0x11, self.index, fi, tag]) + bytes(params).ljust(16, b"\0"))
        end = time.monotonic() + 1.5
        while time.monotonic() < end:
            r = self.receive(0.2)
            if not r or len(r) < 6 or r[0] not in (0x10, 0x11):
                continue
            if r[2] in (0xFF, 0x8F) and r[3] == fi and r[4] == tag:
                if r[2] == 0x8F:
                    raise DeviceError(translate("Device", "The mouse is asleep or off. Move it and try again."))
                raise DeviceError(translate("Device", "The mouse rejected the command (error {code}).").format(code=f"{r[5]:#x}"))
            if r[2] == fi and r[3] == tag:
                return r[4:]
        raise DeviceError(translate("Device", "The mouse does not answer. Move it and try again."))

    # --- memory ---
    def read_raw(self, sector):
        at = sector >> 8, sector & 255
        b = b"".join(self.req(self.profiles_f, 5, *at, 0, o)[:16] for o in range(0, 240, 16))
        return b + self.req(self.profiles_f, 5, *at, 0, SIZE - 16)[1:16]

    def read(self, sector):
        b = self.read_raw(sector)
        if not valid(b):
            raise DeviceError(translate("Device", "The mouse memory was read with an error, nothing was changed."))
        return b

    def write_raw(self, sector, b):
        assert 0 <= sector <= SLOTS and len(b) == SIZE and valid(b)
        self.req(self.profiles_f, 6, 0, sector, 0, 0, 0, SIZE)
        for o in range(0, SIZE, 16):
            self.req(self.profiles_f, 7, *b[o:o + 16])
        self.req(self.profiles_f, 8)
        time.sleep(0.2)

    def write(self, sector, new):
        """Write and compare. Puts the old content back on failure. True if anything changed."""
        old = self.read_raw(sector)
        if new == old:
            return False
        try:
            self.write_raw(sector, new)
            ok = self.read_raw(sector) == new
        except DeviceError:
            ok = False
        if not ok:
            try:
                if valid(old):
                    self.write_raw(sector, old)
                back = self.read_raw(sector) == old
            except DeviceError:
                back = False
            raise DeviceError(translate("Device", "Not saved, the previous settings are back.") if back else
                              translate("Device", "Not saved, and the previous settings could not be put back. Turn the mouse on and try again."))
        return True

    # --- state ---
    def table(self):
        """{slot: enabled}, or None if the mouse still works from the factory profile."""
        t = self.read_raw(0)
        if t[:4] == b"\xff" * 4:
            return None
        if not valid(t):
            raise DeviceError(translate("Device", "The mouse memory was read with an error, nothing was changed."))
        out = {t[i * 4 + 1]: t[i * 4 + 2] == 1 for i in range(SLOTS) if t[i * 4] == 0}
        if sorted(out) != list(range(1, SLOTS + 1)) or any(t[(s - 1) * 4 + 1] != s for s in out):
            raise self.unknown()
        return out

    def active(self):
        """Active slot, or 0 for the factory profile."""
        hi, lo = self.req(self.profiles_f, 4)[:2]
        return lo if hi == 0 and 1 <= lo <= SLOTS else 0

    def live_clicks(self):
        return [self.req(self.clicks_f, 2, i)[1:4] for i in (0, 1)]

    def describe(self, slot, b, active):
        return {"slot": slot, "name": get_name(b) or translate("Device", "Profile {n}").format(n=slot), "active": active,
                "dpi": int.from_bytes(b[DPI:DPI + 2], "little"), "clicks": get_clicks(b)}

    def state(self):
        on, active = self.table(), self.active()
        if on is None:
            profiles = [self.describe(1, self.read_raw(FACTORY), True)]
            active = 1
        else:
            profiles = [self.describe(s, self.read(s), s == active) for s in on if on[s] or s == active]
        cur = next((p for p in profiles if p["active"]), None) or self.describe(0, self.read_raw(FACTORY), True)
        return {"dpi": cur["dpi"], "clicks": [[x >> 2 for x in c] for c in self.live_clicks()],
                "active": active, "profiles": profiles, "free": SLOTS - len(profiles),
                "battery": self.req(self.battery_f, 1)[0]}

    # --- actions ---
    def prepare(self):
        """Before any change: profiles are on and live in writable memory. Returns {slot: enabled}."""
        if self.req(self.profiles_f, 2)[0] != 1:
            self.req(self.profiles_f, 1, 1)
        on = self.table()
        if on is None:
            factory = self.read_raw(FACTORY)
            if len(set(factory[:SIZE - 2])) < 4:
                raise self.unknown()
            for s in range(1, SLOTS + 1):
                self.write(s, seal(factory))
            self.write(0, seal(TABLE))                 # the list goes last: until then nothing has changed
            self.load(1)
            on = self.table()
        return on

    def load(self, slot):
        """Make the profile active (or re-read it) and check that the buttons follow it."""
        self.req(self.profiles_f, 3, 0, slot)
        time.sleep(0.2)
        if self.active() != slot:
            raise DeviceError(translate("Device", "The mouse did not switch the profile."))
        want, live = get_clicks(self.read(slot)), self.live_clicks()
        packed = pack_clicks(want, live)
        if packed != live:
            for i, v in enumerate(packed):
                self.req(self.clicks_f, 1, i, *v)
            if self.live_clicks() != packed:
                raise DeviceError(translate("Device", "The button settings were not applied."))

    def apply(self, dpi=None, clicks=None):
        if clicks is None:                             # before prepare(): it may reload the profile
            clicks = [[x >> 2 for x in c] for c in self.live_clicks()]
        self.prepare()
        slot = self.active()
        if not slot:
            raise DeviceError(translate("Device", "The factory profile cannot be changed. Turn on another one in the Profiles tab."))
        b = bytearray(self.read(slot))
        if dpi is not None:
            b[DPI:DPI + 4] = snap_dpi(dpi).to_bytes(2, "little") * 2
        old = [b[CLICKS + i * 3:CLICKS + i * 3 + 3] for i in (0, 1)]
        b[CLICKS:CLICKS + 6] = b"".join(pack_clicks(clicks, old))
        self.write(slot, seal(b))
        self.load(slot)

    def select(self, slot):
        if not self.prepare().get(slot):
            raise DeviceError(translate("Device", "This profile no longer exists."))
        self.load(slot)

    def set_enabled(self, slot, on):
        t = bytearray(self.read(0))
        t[(slot - 1) * 4 + 2] = 1 if on else 0
        self.write(0, seal(t))

    def create(self, name):
        """A new profile is a copy of the current one in a free slot; it becomes active at once."""
        on, active = self.prepare(), self.active()
        slot = next((s for s in on if not on[s] and s != active), None)
        if slot is None:
            raise DeviceError(translate("Device", "The mouse holds only 5 profiles. Delete one first."))
        b = bytearray(self.read(active) if active else seal(self.read_raw(FACTORY)))
        set_name(b, name)
        self.write(slot, seal(b))
        self.set_enabled(slot, True)
        self.load(slot)

    def rename(self, slot, name):
        self.prepare()
        b = bytearray(self.read(slot))
        set_name(b, name)
        if self.write(slot, seal(b)) and slot == self.active():
            self.load(slot)

    def delete(self, slot):
        on = self.prepare()
        rest = [s for s in on if on[s] and s != slot]
        if not rest:
            raise DeviceError(translate("Device", "The last profile cannot be deleted."))
        if self.active() == slot:
            self.load(rest[0])
        self.set_enabled(slot, False)
