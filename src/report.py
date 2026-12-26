# SPDX-License-Identifier: GPL-3.0-or-later
"""A text about the connected Logitech devices, for adding support or finding a mistake.

It is shown to the user first and never sent by itself. Devices are only read: nothing is written to their
memory, and serial numbers are never read. The report is in English for whoever will work with it.

"report.py --functions" prints only the function lists. The window runs it through the system password prompt
when a device is closed for ordinary programs, so it must work without the other files of the app.
"""
import errno, glob, os, platform, re, select, stat, subprocess, sys, time

SW = 0x0B                                              # tag of our requests; mouse.py and headset.py use another one
LONG, SIZE = b"\x85\x11", 20                           # long HID++ report: its mark in the descriptor and its length
ROOT, FEATURES, NAME = 0x0000, 0x0001, 0x0005
KINDS = {1: "audio", 3: "input", 8: "storage", 14: "video", 254: "service", 255: "vendor"}
HERE = os.path.abspath(__file__)


def read(path, default=""):
    try:
        with open(path, errors="replace") as f:
            return f.read().strip()
    except OSError:
        return default


# --- functions of a device (HID++ 2.0) ---
class Silent(Exception):
    """No such device behind the receiver, or it is asleep."""


class Old(Exception):
    """The device speaks the first version of the protocol."""


class Talk:
    def __init__(self, node):
        self.fd = os.open(node, os.O_RDWR | os.O_NONBLOCK)

    def close(self):
        os.close(self.fd)

    def write(self, data):
        os.write(self.fd, data)

    def receive(self, timeout):
        return os.read(self.fd, 64) if select.select([self.fd], [], [], timeout)[0] else None

    def ask(self, index, feature, function, params=b"", timeout=0.6):
        tag = function << 4 | SW
        while self.receive(0):
            pass
        self.write(bytes([0x11, index, feature, tag]) + params.ljust(SIZE - 4, b"\0"))
        end = time.monotonic() + timeout
        while (left := end - time.monotonic()) > 0:
            r = self.receive(left)
            if not r:
                break
            if len(r) < 6 or r[1] != index:
                continue
            if r[2] == feature and r[3] == tag:
                return r[4:]
            if r[2] == 0x8F and r[3] == feature and r[4] == tag:
                raise Old() if r[5] == 1 else Silent()          # 1: unknown command, so it is there but old
            if r[2] == 0xFF and r[3] == feature and r[4] == tag:
                raise ValueError(r[5])
        raise Silent()

    def functions(self, index):
        """(protocol, name, ["0x2201 v2 hidden", ...])"""
        r = self.ask(index, ROOT, 1, b"\0\0\x5a", 0.35)
        protocol, name = f"{r[0]}.{r[1]}", ""
        where = self.ask(index, ROOT, 0, NAME.to_bytes(2, "big"))[0]
        if where:
            length = min(self.ask(index, where, 0)[0], 60)
            while len(name) < length:
                part = self.ask(index, where, 1, bytes([len(name)]))[:length - len(name)]
                name += part.decode("ascii", "replace")
        table, out = self.ask(index, ROOT, 0, FEATURES.to_bytes(2, "big"))[0], []
        for i in range(1, self.ask(index, table, 0)[0] + 1 if table else 1):
            r = self.ask(index, table, 1, bytes([i]))
            flags = [n for bit, n in ((0x80, "obsolete"), (0x40, "hidden"), (0x20, "internal")) if r[2] & bit]
            out.append(" ".join([f"0x{r[0]:02X}{r[1]:02X} v{r[3]}", *flags]))
        return protocol, name.strip("\0 "), out


def hid_nodes():
    """[(node, "vendor:product", name, descriptor)] of Logitech devices."""
    out = []
    for h in sorted(glob.glob("/sys/class/hidraw/hidraw*"), key=lambda p: int(re.sub(r"\D", "", p) or 0)):
        info = dict(x.split("=", 1) for x in read(h + "/device/uevent").splitlines() if "=" in x)
        parts = info.get("HID_ID", "").split(":")
        if len(parts) != 3 or int(parts[1], 16) != 0x046D:
            continue
        try:
            with open(h + "/device/report_descriptor", "rb") as f:
                descriptor = f.read()
        except OSError:
            descriptor = b""
        out.append(("/dev/" + os.path.basename(h), "046d:" + parts[2][-4:].lower(), info.get("HID_NAME", ""), descriptor))
    return out


def functions(nodes, talk=Talk):
    """(lines, names of the devices that could not be opened)"""
    lines, closed, seen = [], [], set()
    # the devices themselves go before receivers, so a mouse is not listed twice
    for node, id_, name, descriptor in sorted(nodes, key=lambda n: "receiver" in n[2].lower()):
        if LONG not in descriptor:
            continue
        try:
            t = talk(node)
        except PermissionError:
            closed.append(name)
            continue
        except OSError as e:
            lines.append(f"{name} ({id_}): {errno.errorcode.get(e.errno, e.errno)}")
            continue
        found, receiver = False, "receiver" in name.lower()
        try:
            # twice: the first question may only wake the device up
            for index in (0xFF, 1, 2, 3, 4, 5, 6) if receiver else (1, 0xFF, 1, 0xFF):
                try:
                    protocol, title, items = t.functions(index)
                except Old:
                    line = f"{name} ({id_}), index {index}: HID++ 1.0"
                    lines += [line] if line not in lines else []
                    found = True
                    continue
                except (Silent, ValueError, IndexError):
                    continue
                found, key = True, (title, tuple(items))
                if key not in seen:
                    seen.add(key)
                    lines.append(f"{name} ({id_}), index {index}: {title or 'no name'}, HID++ {protocol}, {len(items)} functions")
                    lines += ["  " + ", ".join(items[i:i + 5]) for i in range(0, len(items), 5)]
                if not receiver:
                    break
        except OSError as e:
            lines.append(f"{name} ({id_}): {errno.errorcode.get(e.errno, e.errno)}")
        finally:
            t.close()
        if not found:
            lines.append(f"{name} ({id_}): no answer, asleep or off")
    return lines, closed


# --- what the system knows without asking the device ---
def system():
    release = dict(x.split("=", 1) for x in read("/etc/os-release").splitlines() if "=" in x)
    from version import VERSION
    return [f"UOhub {VERSION}",
            f"{release.get('PRETTY_NAME', 'Linux').strip(chr(34))}, kernel {platform.release()}",
            f"{os.environ.get('XDG_CURRENT_DESKTOP') or 'desktop unknown'}, {os.environ.get('XDG_SESSION_TYPE') or 'session unknown'}, Python {platform.python_version()}"]


def usb():
    out = []
    for d in sorted(glob.glob("/sys/bus/usb/devices/*")):
        if read(d + "/idVendor") != "046d":
            continue
        parts = []
        for i in sorted(glob.glob(d + "/" + os.path.basename(d) + ":*")):
            kind = int(read(i + "/bInterfaceClass", "0"), 16)
            driver = os.path.basename(os.path.realpath(i + "/driver")) if os.path.exists(i + "/driver") else "no driver"
            parts.append(f"{KINDS.get(kind, kind)} {read(i + '/bInterfaceSubClass')}/{read(i + '/bInterfaceProtocol')} {driver}")
        out.append(f"046d:{read(d + '/idProduct')} {read(d + '/product') or 'no name'}, version {read(d + '/bcdDevice')}")
        out.append("  " + "; ".join(parts))
    return out


def cameras():
    import camera, preview
    out = []
    for node, id_, name in camera.find():
        out.append(f"{name} ({id_})")
        try:
            with camera.Camera(id_) as c:
                out.append("  controls: " + ", ".join(f"{k} {i['min']}..{i['max']}/{i['step']} default {i['default']} now {c.get(k)}" for k, i in c.info.items()))
                out.append("  MJPEG: " + ", ".join(f"{m['width']}x{m['lines']} {'/'.join(map(str, m['rates']))}" for m in preview.modes(c.fd)))
        except camera.DeviceError as e:
            out.append(f"  {e}")
    return out


def collect():
    """(text, names of the devices whose functions need the password)"""
    nodes = hid_nodes()
    lines, closed = functions(nodes)
    parts = [("System", system()), ("USB devices", usb()), ("Functions", lines + [f"{n}: closed for programs" for n in closed]),
             ("Cameras", cameras()),
             ("Report descriptors", [f"{id_} {name}\n  {d.hex()}" for _, id_, name, d in nodes])]
    return "\n\n".join("\n".join([f"== {title}", *(body or ["none"])]) for title, body in parts), closed


def with_password(text):
    """The same text with the function lists read by the system administrator."""
    r = subprocess.run(["pkexec", sys.executable, "-I", "-B", HERE, "--functions"], capture_output=True, text=True)
    if r.returncode:
        return None
    head, _, rest = text.partition("== Functions\n")
    return head + "== Functions\n" + (r.stdout.strip() or "none") + "\n\n" + rest.partition("\n\n")[2]


def protected():
    """Whether only root can change this program: another one must not be run with the password."""
    return all(s.st_uid == 0 and not s.st_mode & (stat.S_IWGRP | stat.S_IWOTH)
               for s in (os.stat(p) for p in (HERE, os.path.dirname(HERE))))


if __name__ == "__main__":
    print("\n".join(functions(hid_nodes())[0]) if sys.argv[1:] == ["--functions"] else collect()[0])
