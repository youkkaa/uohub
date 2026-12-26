# SPDX-License-Identifier: GPL-3.0-or-later
"""Living next to Solaar.

Solaar puts its own saved values back whenever a device connects. For the settings this app manages
we mark them "ignore" in its file. While Solaar runs it overwrites the file, so we edit it only when
Solaar is closed.
"""
import os, shutil

CONFIG = os.path.expanduser("~/.config/solaar/config.yaml")
OURS = {
    "PRO X2 SUPERSTRIKE": ["onboard_profiles", "dpi_extended", "report_rate_extended"]
    + [f"analog-button-tuning_{k}-{i}" for k in ("actuation", "rapid-trigger", "haptics") for i in (0, 1)],
    "PRO X 2 LIGHTSPEED": ["headset-onboard-eq"],
}


def running():
    from gi.repository import Gio, GLib
    bus = Gio.bus_get_sync(Gio.BusType.SESSION)
    return bus.call_sync("org.freedesktop.DBus", "/org/freedesktop/DBus", "org.freedesktop.DBus", "NameHasOwner",
                         GLib.Variant("(s)", ("io.github.pwr_solaar.solaar",)), None, 0, 2000, None).unpack()[0]


def conflict(config=CONFIG):
    """True if Solaar may override our settings and has to be closed to fix that."""
    if not shutil.which("solaar") or not os.path.exists(config):
        return False
    import yaml
    with open(config) as f:
        data = yaml.safe_load(f)
    todo = [(d, n) for d in data or [] if isinstance(d, dict) for n in OURS.get(d.get("_NAME"), [])
            if (d.get("_sensitive") or {}).get(n) != "ignore"]
    if not todo:
        return False
    if running():
        return True
    for d, n in todo:
        d["_sensitive"] = {**(d.get("_sensitive") or {}), n: "ignore"}
    tmp = config + ".tmp"
    with open(tmp, "w") as f:
        yaml.safe_dump(data, f, default_flow_style=None, width=150)
    os.replace(tmp, config)
    return False
