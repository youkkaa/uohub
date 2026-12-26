# SPDX-License-Identifier: GPL-3.0-or-later
"""One-click access to the devices.

Linux keeps /dev/hidraw* for root until a udev rule says otherwise. Packages install the rule themselves;
when the app is run from a folder, the "Allow access" button does it through the system password prompt.
"""
import os, subprocess
from hid import DeviceError
from i18n import translate

NAME = "70-uohub.rules"
TARGET = "/etc/udev/rules.d/70-uohub-app.rules"      # another name: the same one would hide the rule of the package
# The rule text goes in through stdin: root never runs a file that a user could have changed.
SCRIPT = """set -e
umask 022
cat > "$1.new"
mv -f "$1.new" "$1"
udevadm control --reload
udevadm trigger --action=change --subsystem-match=hidraw
udevadm settle --timeout=5
"""


def rule_text():
    here = os.path.dirname(os.path.abspath(__file__))
    for path in (os.path.join(here, NAME), os.path.join(here, "..", "data", NAME)):
        if os.path.exists(path):
            with open(path) as f:
                return f.read()
    raise DeviceError(translate("Access", "The access rule file is missing. Reinstall the app."))


def allow(target=TARGET):
    try:
        r = subprocess.run(["pkexec", "/bin/sh", "-c", SCRIPT, "sh", target],
                           input=rule_text(), text=True, capture_output=True)
    except FileNotFoundError:
        raise DeviceError(translate("Access", "Could not ask for the password: pkexec (polkit) is not installed."))
    if r.returncode == 126:
        raise DeviceError(translate("Access", "Access was not allowed: the password prompt was closed."))
    if r.returncode == 127:
        raise DeviceError(translate("Access", "Access was not allowed: the system refused the request."))
    if r.returncode:
        print(r.stderr)
        raise DeviceError(translate("Access", "Could not install the access rule."))
