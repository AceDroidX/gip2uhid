# gip2uhid

English | [中文](README.zh-CN.md)

Userspace Linux bridge that exposes wired Xbox GIP controllers as a virtual Xbox Series Bluetooth HID device (`045e:0b13`) via `/dev/uhid`.

## Why?

- Wired Xbox GIP controllers (e.g. Flydigi Vader 5S `37d7:2801`) do not expose `/dev/hidraw*` nodes on Linux and are bound to kernel drivers (`xpad` / `xone`) using `evdev` (`ff-memless`), which lacks independent 4-motor Impulse Triggers.
- Many distro and Steam Runtime SDL builds do not enable `libusb` discovery, so SDL falls back to `evdev` and `Windows.Gaming.Input` trigger vibration is dropped.
- `gip2uhid` claims the USB GIP interface via `pyusb` and exposes a standard Xbox Series Bluetooth HID device via `/dev/uhid` (with `hidraw` + PID 4-motor rumble), allowing Wine/Proton + SDL HIDAPI to deliver native independent trigger feedback.

## Requirements

- Linux kernel with `uhid` support (`/dev/uhid`)
- Python 3.11+ and `pyusb` (e.g. `sudo pacman -S python-pyusb` or `pip install -r requirements.txt`)

## Setup

### 1. Detect controller and generate `config.toml`

Plug in your wired Xbox GIP controller and run the interactive configuration script (no root required):

```bash
python3 scripts/configure.py
```

It automatically scans USB GIP interfaces (`Class 0xFF / SubClass 0x47 / Protocol 0xD0`), lets you pick your controller (or enter VID/PID manually), recommends whether to enable `xpad` auto-binding based on whether a kernel driver is already attached, and saves your settings to `config.toml` (gitignored; see `config.example.toml` for all fields).

### 2. Install udev rules

Run the installer script to generate and install the udev rules from `config.toml`:

```bash
sudo ./scripts/install-udev.sh
```

This installs two rules into `/etc/udev/rules.d/` (keeping the `60-` prefix `< 73` so they run before `73-seat-late.rules` for `uaccess`):
- `60-uhid-uaccess.rules` — grants user access (`uaccess`) to `/dev/uhid` and the virtual Xbox Series Bluetooth `hidraw` device (`0005:045E:0B13.*`) so `gip2uhid` and SDL HIDAPI work without root.
- `60-gip-usb-uaccess.rules` — generated from `config.toml` (`vid`, `pid`, `xpad_bind`) to grant user-space USB access (`uaccess`) and optionally auto-bind `xpad` via `new_id` on plug-in.

> Tip: You can preview the generated rules without modifying `/etc/udev/rules.d/` via `./scripts/install-udev.sh --dry-run`. Reference rule files are also kept in `udev/` if you prefer manual installation.

Unplug and replug your controller to apply the rules.

### 3. Run the bridge

```bash
python3 gip2uhid.py
```

Configuration priority is **CLI flags > `config.toml` > auto-detect** (if neither CLI nor `config.toml` specifies `vid`/`pid`, `gip2uhid.py` automatically scans for a connected wired Xbox GIP controller).

Optional flags:
- `--config PATH` — custom `config.toml` path (default: `<repo>/config.toml`)
- `--vid VID --pid PID` — target USB VID/PID in hex (overrides `config.toml` / auto-detect)
- `--scale 1.0` — linear rumble multiplier
- `--full-range` / `--no-full-range` — map Bluetooth `0..100` rumble values to GIP `0..127` full range (default: `config.toml` or off)
- `--debug` — print incoming HID rumble packets

Press `Ctrl+C` to stop cleanly, stop rumble, destroy the virtual device, and re-attach the kernel driver.

## Steam / Proton Usage

1. Disable **Steam Input** in the game's **Properties → Controller**.
2. Set Launch Options (example for `proton-cachyos`; `steam-wrapper.sh` automatically reads `config.toml` or auto-detects your controller):

```bash
PROTON_USE_SDL=1 PROTON_NO_STEAMINPUT=1 SDL_JOYSTICK_HIDAPI=1 SDL_JOYSTICK_HIDAPI_XBOX=1 SDL_JOYSTICK_HIDAPI_XBOX_ONE=1 /path/to/gip2uhid/scripts/steam-wrapper.sh %command%
```

To pass per-game overrides without editing any files, set `GIP2UHID_ARGS` in Launch Options (e.g. `GIP2UHID_ARGS="--full-range --scale 1.2"`).
