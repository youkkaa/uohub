# UOhub

A small Linux app for Logitech devices, no G HUB needed:

- **PRO X2 SUPERSTRIKE** mouse: DPI, actuation point, rapid trigger and click haptics (for both buttons or for each one), up to 5 profiles in the mouse memory.
- **PRO X 2 LIGHTSPEED** headset: 5-band equalizer, sidetone (how loudly you hear your own voice), microphone noise reduction and automatic power-off, stored in the headset.
- **G PRO X** headset with its USB adapter: sidetone and microphone noise reduction, stored in the adapter.
- **Webcams** (tested with StreamCam): live preview with a choice of resolution and frame rate, zoom and position, focus, exposure, color, anti-flicker and your own modes.

Mouse and headset settings are written to the devices themselves, so they work in every program and after a reboot.
The mute button on the PRO X 2 LIGHTSPEED is known only to the headset, so the app can show a small microphone icon in a corner of the screen (Headset tab, off by default, KDE Plasma on Wayland). The same tab lists the programs that use this microphone and can disconnect them. Vesktop (Discord) with Krisp noise suppression does not close the previous microphone when you choose another one; while the icon is on, UOhub closes it.
To know the state it checks whether the microphone gives complete silence; the sound is not saved or sent anywhere.
In KDE Plasma the app starts with the system and waits in the tray: click the icon to open the window. Closing the window frees its memory, only the small tray icon stays. The menu at the top right has two switches for this: **Always keep in the tray** and **Start with the system**.

A webcam forgets its settings when unplugged, so the installed app puts them back when the camera connects.
Resolution and frame rate apply to the preview only: on Linux every program picks its own.
The interface is in English and Russian.

> Unofficial project, not affiliated with Logitech. It writes to the memory of your devices: every write is read back and compared, and undone if it did not succeed, but you use it at your own risk.

<p>
  <img src="docs/mouse.png" width="32%" alt="Mouse tab">
  <img src="docs/headset.png" width="32%" alt="Headset tab">
  <img src="docs/camera.png" width="32%" alt="Camera tab">
</p>

## Supported devices

| Device | Status | What works |
|---|---|---|
| PRO X2 SUPERSTRIKE mouse | ✅ Tested over the receiver and on the cable | DPI, buttons, profiles |
| PRO X 2 LIGHTSPEED headset | ✅ Tested over the receiver | Equalizer, sidetone, noise reduction, automatic power-off, microphone icon |
| G PRO X headset (wired) | ✅ Tested with its USB adapter (046d:0aaa); plugged straight into a 3.5 mm jack it has no settings | Sidetone, noise reduction. No equalizer: the headset keeps its settings, but the sound does not change |
| StreamCam | ✅ Tested | Preview, picture settings, modes |
| Other Logitech webcams | 🟡 Should work, not tested | Whatever the camera offers to the standard Linux driver |
| Other mice and headsets, keyboards, microphones, lights, wheels | ❌ Not supported | |

The app does not write to mice and headsets it does not know. For many other Logitech mice and keyboards try [Solaar](https://github.com/pwr-Solaar/Solaar),
for headsets [HeadsetControl](https://github.com/Sapd/HeadsetControl).

**Your device is not here, or is marked 🟡?** [Tell us about it](https://github.com/youkkaa/uohub/issues/new/choose).
A new device can be added only with the help of someone who owns it and is ready to test.
Install UOhub, open the menu at the top right and choose **Report or idea…**: it shows a text about your Logitech devices that makes adding them possible. The app only reads the devices for it and sends nothing by itself. There are no serial numbers in the report.

## Supported systems

| System | Status |
|---|---|
| CachyOS with KDE Plasma 6 (Wayland) | ✅ Tested |

It has not been tried on other systems yet. If it works on yours, please tell us.

## Installation

Open a terminal, paste this command (Ctrl+Shift+V) and press Enter. It downloads the package and installs it, so there is no need to download any files by hand:

```
curl -fLO --output-dir /tmp https://github.com/youkkaa/uohub/releases/download/v0.4.1/uohub-0.4.1-1-any.pkg.tar.zst && sudo pacman -U /tmp/uohub-0.4.1-1-any.pkg.tar.zst
```

That is all: the package includes the rule that gives access to the devices. If they are not found right away, unplug the receiver or the cable and plug it in again.
Open **UOhub** from the application menu.

To remove the app: `sudo pacman -Rs uohub`. Settings stored in the mouse and the headset stay there.

## If something is wrong

| What you see | What to do |
|---|---|
| The mouse or the headset is not found | Unplug its receiver or cable and plug it in again: the app looks for it by itself. A sleeping mouse has to be moved first, then press the refresh button at the top right |
| The camera is busy | Another program is using it: close it there, then turn the preview on again |
| The camera picture looks wrong | On the Camera tab choose **Default** in the Mode list: it brings back the factory settings |
| Something else | Menu at the top right, **Report or idea…**, or [tell us](https://github.com/youkkaa/uohub/issues/new/choose) |

## Development

    make run            # the window without the tray icon, from the source folder: needs Python 3, PySide6, Kirigami, qqc2-desktop-style
    make check          # tests, no devices needed
    make translations   # collect new texts into i18n/*.ts

Without the package the app shows an **Allow access** button on the first start: it asks for your password once and installs the udev rule.

A new language is a copy of `i18n/uohub_ru.ts` with another language code.

## Support

UOhub is free and stays free. If it helped you, you can [buy me a coffee on Ko-fi](https://ko-fi.com/youkkaa). A report, an idea or a star helps too.

## License

Copyright © 2026 youkkaa

[GPL-3.0-or-later](LICENSE): use, study, change and share the app freely; if you distribute a changed version, share its source code under the same license. There is no warranty.

## Thanks

The protocol details were checked against [Solaar](https://github.com/pwr-Solaar/Solaar),
[HeadsetControl](https://github.com/Sapd/HeadsetControl) and linux-superstrike (MIT).
