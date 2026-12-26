# SPDX-License-Identifier: GPL-3.0-or-later
"""A mouse in software: enough of HID++ to exercise mouse.py without hardware."""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "src"))
import mouse as M

BASE = bytes.fromhex("03030000" "2003200302" "b004b00402" "4006400602" "6009600902" "800c800c02"
                     "00000000ff00ffffff" "14080c14080c" "3c002c01" "8001000180010002800100048001000880010010")
FACTORY = BASE.ljust(208, b"\xff") + bytes.fromhex(
    "03000000000000001f40000000" "03").ljust(47, b"\0")
FACTORY = FACTORY[:253] + b"\xff\xff"                       # factory profiles carry no CRC


class FakeMouse(M.Mouse):
    def __init__(self, memory=None, mode=1):
        self.index, self.mode, self.replies, self.log = 1, mode, [], []
        self.mem = memory or {s: b"\xff" * 255 for s in range(6)}
        self.cur = 0x0101 if self.mem[0][:4] == b"\xff" * 4 else 1
        self.clicks, self.fail_after = None, None
        self.reload()

    def __enter__(self):
        self.setup()
        return self

    def __exit__(self, *_):
        pass

    def sector(self, s):
        return FACTORY if s >> 8 else self.mem[s]

    def reload(self):
        self.clicks = [bytearray(self.sector(self.cur)[38 + i * 3:41 + i * 3]) for i in (0, 1)]

    def receive(self, timeout):
        return self.replies.pop(0) if self.replies else None

    def send(self, d):
        fi, fn, p = d[2], d[3] >> 4, d[4:]
        out = self.handle(fi, fn, p)
        head = bytes([0x11, 1, 0xFF, fi, d[3], out]) if isinstance(out, int) else bytes([0x11, 1, fi, d[3]]) + out
        self.replies.append(head.ljust(20, b"\0"))

    def handle(self, fi, fn, p):
        if fi == 0:
            return bytes([{0x8100: 1, 0x1B0C: 2, 0x1004: 3}.get(p[0] << 8 | p[1], 0)])
        if fi == 3:
            return b"\x33"
        if fi == 2:
            if fn == 2:
                return bytes([p[0]]) + self.clicks[p[0]]
            self.clicks[p[0]] = bytearray(p[1:4])
            return b""
        if fn == 0:
            return bytes.fromhex("01080105010510 00ff0a")
        if fn == 1:
            self.mode = p[0]
        elif fn == 2:
            return bytes([self.mode])
        elif fn == 3:
            self.cur = p[0] << 8 | p[1]
            self.reload()
        elif fn == 4:
            return self.cur.to_bytes(2, "big")
        elif fn == 5:
            o = p[2] << 8 | p[3]
            return self.sector(p[0] << 8 | p[1])[o:o + 16] if o + 16 <= 255 else 2
        elif fn == 6:
            self.to, self.buf = p[1], b""
        elif fn == 7:
            self.buf += p
        elif fn == 8:
            if self.fail_after is not None:
                self.fail_after -= 1
                if self.fail_after < 0:
                    return 5
            b = self.buf[:255]
            if not M.valid(b):
                return 2
            self.mem[self.to] = b
            self.log.append(self.to)
        return b""
