# gip2uhid

English | [中文](README.zh-CN.md)

Userspace Linux bridge that exposes wired Xbox GIP controllers as a virtual Xbox Series Bluetooth HID device (`045e:0b13`) via `/dev/uhid`.

## Why?

- Wired Xbox GIP controllers (e.g. Flydigi Vader 5S `37d7:2801`) do not expose `/dev/hidraw*` nodes on Linux and are bound to kernel drivers (`xpad` / `xone`) using `evdev` (`ff-memless`), which lacks independent 4-motor Impulse Triggers.
- Many distro and Steam Runtime SDL builds do not enable `libusb` discovery, so SDL falls back to `evdev` and `Windows.Gaming.Input` trigger vibration is dropped.
- `gip2uhid` claims the USB GIP interface via `pyusb` and exposes a standard Xbox Series Bluetooth HID device via `/dev/uhid` (with `hidraw` + PID 4-motor rumble), allowing Wine/Proton + SDL HIDAPI to deliver native independent trigger feedback.

## Requirements

- Linux kernel with `uhid` support (`/dev/uhid`)
- Python 3 + `pyusb` (e.g. `sudo pacman -S python-pyusb` or `pip install -r requirements.txt`)

## Setup

1. Install the udev rules (note the `60-` prefix must run before `73-seat-late.rules` so `uaccess` applies):
   - `udev/60-uhid-uaccess.rules` — grants user access (`uaccess`) to `/dev/uhid` and the virtual Xbox Series Bluetooth `hidraw` device (`0005:045E:0B13.*`) so `gip2uhid` and SDL HIDAPI work without root.
   - `udev/60-gip-usb-uaccess.rules` — grants user USB access (`uaccess`) to the wired GIP controller (defaults to Flydigi Vader 5S `37d7:2801`) and dynamically binds it to `xpad` on plug-in via `new_id` so it works normally when `gip2uhid` is not running. Adjust `idVendor`/`idProduct` for other controllers (and omit the `xpad` line if your controller is already natively supported).
   ```bash
   sudo cp udev/60-uhid-uaccess.rules /etc/udev/rules.d/
   sudo cp udev/60-gip-usb-uaccess.rules /etc/udev/rules.d/
   sudo udevadm control --reload-rules
   sudo udevadm trigger --action=change
   ```
   Unplug and replug your controller.

2. Run the bridge:
   ```bash
   python3 gip2uhid.py
   ```
   Optional flags:
   - `--vid 37d7 --pid 2801` — target USB VID/PID in hex (defaults to Flydigi Vader 5S)
   - `--scale 1.0` — linear rumble multiplier
   - `--full-range` — map Bluetooth `0..100` rumble values to GIP `0..127` full range (default: off)
   - `--debug` — print incoming HID rumble packets

   Press `Ctrl+C` to stop cleanly and re-attach the kernel driver.

## Steam / Proton Usage

Disable **Steam Input** in the game's Controller properties, then set Launch Options (example for `proton-cachyos`):

```bash
PROTON_USE_SDL=1 PROTON_NO_STEAMINPUT=1 SDL_JOYSTICK_HIDAPI=1 SDL_JOYSTICK_HIDAPI_XBOX=1 SDL_JOYSTICK_HIDAPI_XBOX_ONE=1 /path/to/gip2uhid/scripts/steam-wrapper.sh %command%
```
