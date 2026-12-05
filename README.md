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

### 1. Find your controller's VID/PID (skip if using Flydigi Vader 5S)

The repository defaults to **Flydigi Vader 5S (`37d7:2801`)**. If you use another wired Xbox GIP controller, run `lsusb` to get its 4-digit hex `VID:PID` (for example `ID 045e:0b12` -> `VID=045e`, `PID=0b12`):

```bash
lsusb
```

### 2. Configure and install udev rules

> Note: Keep the `60-` filename prefix (must be `< 73`) so rules run before `73-seat-late.rules` and `uaccess` takes effect.

- **`udev/60-uhid-uaccess.rules`** (universal, no changes needed): grants the logged-in user `uaccess` permission on `/dev/uhid` and the virtual Xbox Series Bluetooth `hidraw` device (`0005:045E:0B13.*`), allowing `gip2uhid` and SDL HIDAPI to run without root.
- **`udev/60-gip-usb-uaccess.rules`** (controller-specific, defaults to `37d7:2801`):
  - **USB access rule (`TAG+="uaccess"`)**: grants user-space USB access to the controller. If using another controller, replace `37d7` / `2801` with your `VID` / `PID`.
  - **`xpad` auto-bind rule (`RUN+="... xpad/new_id"`)**: dynamically binds `37d7:2801` to `xpad` on plug-in so the controller still works normally when `gip2uhid` is not running. If your controller is already natively supported by `xpad` or `xone`, you can delete this line; otherwise, update `37d7` and `2801` in both `ATTRS` and `echo` to your `VID` / `PID`.

Install and reload the rules:

```bash
sudo cp udev/60-uhid-uaccess.rules /etc/udev/rules.d/
sudo cp udev/60-gip-usb-uaccess.rules /etc/udev/rules.d/
sudo udevadm control --reload-rules
sudo udevadm trigger --action=change
```

Unplug and replug your controller to apply the rules.

### 3. Run the bridge

- Flydigi Vader 5S (`37d7:2801`):
  ```bash
  python3 gip2uhid.py
  ```
- Other wired GIP controllers (pass your `VID` / `PID` in hex):
  ```bash
  python3 gip2uhid.py --vid <VID> --pid <PID>
  ```

Optional flags:
- `--vid 37d7 --pid 2801` — target USB VID/PID in hex (defaults to Flydigi Vader 5S)
- `--scale 1.0` — linear rumble multiplier
- `--full-range` — map Bluetooth `0..100` rumble values to GIP `0..127` full range (default: off)
- `--debug` — print incoming HID rumble packets

Press `Ctrl+C` to stop cleanly, stop rumble, destroy the virtual device, and re-attach the kernel driver.

## Steam / Proton Usage

1. Disable **Steam Input** in the game's **Properties → Controller**.
2. If you use a different controller (or want extra flags such as `--full-range`), add `--vid <VID> --pid <PID>` to the `python3 "$SCRIPT_DIR/gip2uhid.py"` line in `scripts/steam-wrapper.sh`.
3. Set Launch Options (example for `proton-cachyos`):

```bash
PROTON_USE_SDL=1 PROTON_NO_STEAMINPUT=1 SDL_JOYSTICK_HIDAPI=1 SDL_JOYSTICK_HIDAPI_XBOX=1 SDL_JOYSTICK_HIDAPI_XBOX_ONE=1 /path/to/gip2uhid/scripts/steam-wrapper.sh %command%
```
