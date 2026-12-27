# SPDX-License-Identifier: GPL-3.0-or-later
"""Logitech headsets.

PRO X 2 LIGHTSPEED: the equalizer, microphone and power settings inside the headset (Centurion protocol). The computer talks to the USB receiver, which forwards messages to the headset over a "bridge".
Along with the band gains the headset needs ready-made filter coefficients.

G PRO X, wired: sidetone and microphone noise reduction (HID++ 2.0). The chip and its memory are in the USB adapter,
the headset itself is a plain 3.5 mm one; the value survives unplugging. It has an equalizer function too (0x8310)
and keeps the gains, but the sound does not change (checked by ear), so the app does not offer it.
"""
import math, struct, time
from hid import DeviceError, HidDevice
from i18n import translate

REPORT, FRAME = 0x51, 64
FIRST, NEXT = 56, 60                  # message bytes that fit into the first and the following frames
LIVE, SAVED = 0x00, 0x80              # the running equalizer and its copy that survives power-off


class Rejected(DeviceError):
    """The headset understood the question and said no."""


class Options:
    """Small settings that are one number each: self.options = {name: (limit, read, write)}."""
    def options_state(self):
        return {k: min(read(), limit) for k, (limit, read, _) in self.options.items()}

    def set_options(self, **values):
        for k, v in values.items():
            limit, read, write = self.options.get(k) or (-1, None, None)
            if not 0 <= v <= limit:                    # headsets themselves accept more
                raise DeviceError(translate("Device", "The headset setting is out of range."))
            if read() == v:
                continue
            write(v)
            if read() != v:
                raise DeviceError(translate("Device", "The headset did not save the setting. Try again."))


def peaking(freq, gain, q, rate):
    """Peaking filter from the Audio EQ Cookbook (R. Bristow-Johnson)."""
    a, w = 10 ** (gain / 40), 2 * math.pi * freq / rate
    alpha, c = math.sin(w) / (2 * q), math.cos(w)
    n = 1 + alpha / a
    return (1 + alpha * a) / n, -2 * c / n, (1 - alpha * a) / n, -2 * c / n, (1 - alpha / a) / n


def fixed(value, bits):
    """Fixed-point number, 24 significant bits; the high word goes first."""
    v = max(-(1 << 31), min((1 << 31) - 1, round(value * (1 << bits)))) & 0xFFFFFF00
    return v >> 16, v & 0xFFFF


def coefficients(kind, bands, rate):
    filters = [peaking(f, g, max(q, 0.1), rate) for f, g, q in bands]
    scale = max(1.0, *(abs(f[0]) for f in filters)) * 1.19      # headroom against clipping
    words = [len(bands)]
    for b0, b1, b2, a1, a2 in filters:
        for v, bits in ((b0 / scale, 31), (b1 / scale, 30), (b2 / scale, 31), (a1, 30), (a2, 31)):
            words += fixed(v, bits)
    words += fixed(scale, 26)
    return struct.pack(f"<BBH{len(words)}H", kind, 0, len(words), *words)


def eq_payload(slot, bands):
    p = bytes([slot, len(bands)]) + b"".join(struct.pack(">HbB", *b) for b in bands)
    p += bytes.fromhex("055ae300") + bytes.fromhex("030e0002000000")     # constant headers
    return p + coefficients(1, bands, 48000) + coefficients(2, bands, 16000)


class Headset(Options, HidDevice):
    MODEL = "PRO X 2 LIGHTSPEED"
    HID_IDS = (("0000046D:00000AF7", 0),)

    def title(self):
        return translate("Device", "PRO X 2 LIGHTSPEED headset")

    def setup(self):
        self.bridge = self.dongle(0, 0, 0x00, 0x03)[0]
        if not self.bridge:
            raise DeviceError(translate("Device", "Unknown version of the headset receiver."))
        self.eq_f = self.feature(0x0636)
        self.battery_f = self.feature(0x0104)
        self.options = {}
        # sidetone; microphone noise reduction; minutes without sound before the headset turns itself off, 0 is never
        for name, code, limit, prefix in (("sidetone", 0x0604, 100, b"\x01"), ("noise", 0x0602, 1, b""), ("off", 0x0108, 255, b"")):
            if i := self.simple(code):
                self.options[name] = (limit, lambda i=i, at=2 * len(prefix): self.req(i, 0)[at],
                                      lambda v, i=i, prefix=prefix: self.req(i, 1, prefix + bytes([v])))

    def frame(self, body, flags=0):
        self.send((bytes([REPORT, len(body) + 1, flags]) + body).ljust(FRAME, b"\0"))

    def dongle(self, fi, fn, *params):
        tag = fn << 4 | self.SW
        self.drain()
        self.frame(bytes([fi, tag, *params]))
        end = time.monotonic() + 1
        while time.monotonic() < end:
            r = self.receive(0.2)
            if r and r[0] == REPORT and r[3] == fi and r[4] == tag:
                return r[5:2 + r[1]]
        raise DeviceError(translate("Device", "The headset receiver does not answer. Plug it in again."))

    def req(self, fi, fn, params=b"", timeout=2):
        tag = fn << 4 | self.SW
        msg = bytes([0, fi, tag]) + params
        head = bytes([self.bridge, 1 << 4 | self.SW]) + len(msg).to_bytes(2, "big")
        self.drain()
        parts = [msg[:FIRST]] + [msg[i:i + NEXT] for i in range(FIRST, len(msg), NEXT)]
        for i, part in enumerate(parts):
            self.frame(head + part if i == 0 else part, i << 1 | (i < len(parts) - 1))
        end = time.monotonic() + timeout
        while time.monotonic() < end:
            r = self.receive(0.2)
            if not r or r[0] != REPORT or r[3] != self.bridge or r[4] != 1 << 4 or r[7] != 0:
                continue
            if r[8] == 0xFF and r[9] == fi and r[10] == tag:
                raise Rejected(translate("Device", "The headset rejected the command (error {code}).").format(code=f"{r[11]:#x}"))
            if r[8] == fi and r[9] == tag:
                return r[10:2 + r[1]]
        raise DeviceError(translate("Device", "The headset does not answer. Turn it on and try again."))

    def feature(self, code):
        i = self.req(0, 0, code.to_bytes(2, "big"))[0]
        if not i:
            raise DeviceError(translate("Device", "The headset does not support feature {code}.").format(code=f"{code:#06x}"))
        return i

    def simple(self, code):
        """The number of a function, or 0 if there is none or its version has another message layout."""
        try:
            r = self.req(0, 0, code.to_bytes(2, "big"))
        except Rejected:
            return 0
        return r[0] if r[2] == 1 else 0

    def bands(self, slot=LIVE):
        r = self.req(self.eq_f, 1, bytes([slot]))
        n = r[1]
        if not 1 <= n <= 10 or len(r) < 2 + n * 4:
            raise DeviceError(translate("Device", "The headset sent an equalizer the app does not understand."))
        return [struct.unpack_from(">HbB", r, 2 + i * 4) for i in range(n)]

    def state(self):
        info = self.req(self.eq_f, 0)
        lo, hi = struct.unpack("bb", info[2:4])
        b = self.bands()
        return {"freqs": [x[0] for x in b], "gains": [x[1] for x in b], "min": lo, "max": hi,
                "battery": self.req(self.battery_f, 0)[0], **self.options_state()}

    def set_gains(self, gains):
        old = self.bands()
        lo, hi = struct.unpack("bb", self.req(self.eq_f, 0)[2:4])
        if len(gains) != len(old) or not all(lo <= g <= hi for g in gains):
            raise DeviceError(translate("Device", "The equalizer setting is out of range."))
        new = [(f, int(g), q) for (f, _, q), g in zip(old, gains)]
        for slot in (LIVE, SAVED):
            self.req(self.eq_f, 2, eq_payload(slot, new))
        if self.bands(LIVE) != new or self.bands(SAVED) != new:
            raise DeviceError(translate("Device", "The headset did not save the equalizer. Try again."))


class WiredHeadset(Options, HidDevice):
    MODEL = "G PRO X"
    HID_IDS = (("0000046D:00000AAA", 1),)
    MARK = b"\x85\x11"                                # long HID++ report

    def title(self):
        return translate("Device", "G PRO X headset")

    def lost(self):
        return DeviceError(translate("Device", "Connection lost: {device}. Check the cable.").format(device=self.title()))

    def setup(self):
        sidetone, eq = (self.req(0, 0, 0x83, x)[0] for x in (0x00, 0x10))
        if not sidetone:
            raise DeviceError(translate("Device", "The headset does not support feature {code}.").format(code="0x8300"))
        self.options = {"sidetone": (100, lambda: self.req(sidetone, 0)[0], lambda v: self.req(sidetone, 1, v))}
        if eq:                                          # microphone noise reduction is a part of the equalizer function
            self.options["noise"] = (1, lambda: self.req(eq, 4)[0], lambda v: self.req(eq, 5, v))

    def req(self, fi, fn, *params):
        tag = fn << 4 | self.SW
        self.drain()
        self.send(bytes([0x11, self.index, fi, tag]) + bytes(params).ljust(16, b"\0"))
        end = time.monotonic() + 1.5
        while time.monotonic() < end:
            r = self.receive(0.2)
            if not r or len(r) < 6 or r[0] != 0x11:
                continue
            if r[2] in (0xFF, 0x8F) and r[3] == fi and r[4] == tag:
                raise Rejected(translate("Device", "The headset rejected the command (error {code}).").format(code=f"{r[5]:#x}"))
            if r[2] == fi and r[3] == tag:
                return r[4:]
        raise DeviceError(translate("Device", "The headset does not answer. Plug it in again."))

    def state(self):
        return self.options_state()


MODELS = (Headset, WiredHeadset)
