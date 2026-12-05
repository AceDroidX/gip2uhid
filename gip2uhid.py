#!/usr/bin/env python3
import argparse
import errno
import os
from pathlib import Path
import queue
import signal
import struct
import threading
import tomllib
import usb.core
import usb.util

UHID_DESTROY = 1
UHID_OUTPUT = 6
UHID_CREATE2 = 11
UHID_INPUT2 = 12
BUS_BLUETOOTH = 5
DEFAULT_CONFIG_PATH = Path(__file__).resolve().parent / "config.toml"


def build_xbox_ble_descriptor() -> bytes:
    """Construct standard Xbox Series Bluetooth HID descriptor (Reports 1, 2, 3)."""
    desc = bytearray()
    desc += bytes([0x05, 0x01, 0x09, 0x05, 0xA1, 0x01, 0x85, 0x01])
    for usages in ((0x30, 0x31), (0x32, 0x35)):
        desc += bytes([
            0x09, 0x01, 0xA1, 0x00,
            0x09, usages[0], 0x09, usages[1],
            0x15, 0x00, 0x27, 0xFF, 0xFF, 0x00, 0x00,
            0x95, 0x02, 0x75, 0x10, 0x81, 0x02, 0xC0,
        ])
    for usage in (0xC5, 0xC4):
        desc += bytes([
            0x05, 0x02, 0x09, usage,
            0x15, 0x00, 0x26, 0xFF, 0x03, 0x95, 0x01, 0x75, 0x0A, 0x81, 0x02,
            0x15, 0x00, 0x25, 0x00, 0x75, 0x06, 0x95, 0x01, 0x81, 0x03,
        ])
    desc += bytes([
        0x05, 0x01, 0x09, 0x39,
        0x15, 0x01, 0x25, 0x08, 0x35, 0x00, 0x46, 0x3B, 0x01,
        0x66, 0x14, 0x00, 0x75, 0x04, 0x95, 0x01, 0x81, 0x42,
        0x75, 0x04, 0x95, 0x01, 0x15, 0x00, 0x25, 0x00, 0x35, 0x00,
        0x45, 0x00, 0x65, 0x00, 0x81, 0x03,
    ])
    desc += bytes([
        0x05, 0x09, 0x19, 0x01, 0x29, 0x0F,
        0x15, 0x00, 0x25, 0x01, 0x75, 0x01, 0x95, 0x0F, 0x81, 0x02,
        0x15, 0x00, 0x25, 0x00, 0x75, 0x01, 0x95, 0x01, 0x81, 0x03,
    ])
    desc += bytes([
        0x05, 0x0C, 0x0A, 0x24, 0x02,
        0x15, 0x00, 0x25, 0x01, 0x95, 0x01, 0x75, 0x01, 0x81, 0x02,
        0x15, 0x00, 0x25, 0x00, 0x75, 0x07, 0x95, 0x01, 0x81, 0x03,
    ])
    desc += bytes([
        0x05, 0x0F, 0x09, 0x21, 0x85, 0x03, 0xA1, 0x02,
        0x09, 0x97, 0x15, 0x00, 0x25, 0x01, 0x75, 0x04, 0x95, 0x01, 0x91, 0x02,
        0x15, 0x00, 0x25, 0x00, 0x75, 0x04, 0x95, 0x01, 0x91, 0x03,
        0x09, 0x70, 0x15, 0x00, 0x25, 0x64, 0x75, 0x08, 0x95, 0x04, 0x91, 0x02,
        0x09, 0x50, 0x66, 0x01, 0x10, 0x55, 0x0E, 0x15, 0x00, 0x26, 0xFF, 0x00,
        0x75, 0x08, 0x95, 0x01, 0x91, 0x02,
        0x09, 0xA7, 0x15, 0x00, 0x26, 0xFF, 0x00, 0x75, 0x08, 0x95, 0x01, 0x91, 0x02,
        0x65, 0x00, 0x55, 0x00, 0x09, 0x7C, 0x15, 0x00, 0x26, 0xFF, 0x00,
        0x75, 0x08, 0x95, 0x01, 0x91, 0x02,
        0xC0, 0xC0,
    ])
    desc += bytes([
        0x05, 0x0C, 0x09, 0x01, 0x85, 0x02, 0xA1, 0x01,
        0x05, 0x0C, 0x0A, 0x23, 0x02,
        0x15, 0x00, 0x25, 0x01, 0x95, 0x01, 0x75, 0x01, 0x81, 0x02,
        0x15, 0x00, 0x25, 0x00, 0x75, 0x07, 0x95, 0x01, 0x81, 0x03,
        0xC0,
    ])
    return bytes(desc)


DPAD_MAP = {
    (0, 0, 0, 0): 0,
    (1, 0, 0, 0): 1,
    (1, 1, 0, 0): 2,
    (0, 1, 0, 0): 3,
    (0, 1, 1, 0): 4,
    (0, 0, 1, 0): 5,
    (0, 0, 1, 1): 6,
    (0, 0, 0, 1): 7,
    (1, 0, 0, 1): 8,
}


def gip_to_hid_report1(pkt: bytes, guide: int) -> bytes:
    btns, lt, rt, lx, ly, rx, ry = struct.unpack_from("<HHHhhhh", pkt, 4)
    lx_u = (lx + 32768) & 0xFFFF
    ly_u = (32767 - ly) & 0xFFFF
    rx_u = (rx + 32768) & 0xFFFF
    ry_u = (32767 - ry) & 0xFFFF

    dpad = DPAD_MAP.get((
        1 if (btns & 0x0100) else 0,
        1 if (btns & 0x0800) else 0,
        1 if (btns & 0x0200) else 0,
        1 if (btns & 0x0400) else 0,
    ), 0)

    b1 = 0
    if btns & 0x0010: b1 |= 0x01
    if btns & 0x0020: b1 |= 0x02
    if btns & 0x0040: b1 |= 0x08
    if btns & 0x0080: b1 |= 0x10
    if btns & 0x1000: b1 |= 0x40
    if btns & 0x2000: b1 |= 0x80

    b2 = 0
    if btns & 0x0008: b2 |= 0x04
    if btns & 0x0004: b2 |= 0x08
    if guide:         b2 |= 0x10
    if btns & 0x4000: b2 |= 0x20
    if btns & 0x8000: b2 |= 0x40

    return struct.pack("<BHHHHHHBBBB", 0x01, lx_u, ly_u, rx_u, ry_u, lt & 0x3FF, rt & 0x3FF, dpad, b1, b2, 0)


def scale_to_gip(val: int, scale: float, full_range: bool = False) -> int:
    v = min(100, max(0, val))
    if full_range:
        v = v * 127.0 / 100.0
    return min(127, max(0, int(round(v * scale))))


def parse_hex(val: str) -> int:
    parsed = int(str(val).strip(), 16)
    if not (0 <= parsed <= 0xFFFF):
        raise ValueError(f"USB ID out of range: {val}")
    return parsed


def _read_sysfs_text(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8", errors="replace").strip()
    except OSError:
        return ""


def scan_gip_devices(sysfs_root: Path = Path("/sys/bus/usb/devices")) -> list[dict]:
    """Scan Linux sysfs for wired Xbox GIP USB interfaces (Class ff / SubClass 47 / Protocol d0)."""
    if not sysfs_root.is_dir():
        return []
    devices: list[dict] = []
    seen: set[tuple[str, str]] = set()
    for entry in sorted(sysfs_root.iterdir(), key=lambda p: p.name):
        if ":" not in entry.name:
            continue
        cls = _read_sysfs_text(entry / "bInterfaceClass").lower()
        sub = _read_sysfs_text(entry / "bInterfaceSubClass").lower()
        proto = _read_sysfs_text(entry / "bInterfaceProtocol").lower()
        if (cls, sub, proto) != ("ff", "47", "d0"):
            continue
        dev_dir = entry.resolve().parent
        vid = _read_sysfs_text(dev_dir / "idVendor").lower()
        pid = _read_sysfs_text(dev_dir / "idProduct").lower()
        if len(vid) != 4 or len(pid) != 4:
            continue
        if (vid, pid) in seen:
            continue
        seen.add((vid, pid))
        driver_link = entry / "driver"
        driver = driver_link.resolve().name if driver_link.exists() else None
        devices.append({
            "vid": vid,
            "pid": pid,
            "manufacturer": _read_sysfs_text(dev_dir / "manufacturer"),
            "product": _read_sysfs_text(dev_dir / "product"),
            "driver": driver,
        })
    return devices


def load_config(path: Path | None = None) -> dict:
    cfg_path = DEFAULT_CONFIG_PATH if path is None else Path(path)
    if not cfg_path.is_file():
        return {}
    with cfg_path.open("rb") as f:
        return tomllib.load(f)


def resolve_options(args: argparse.Namespace, cfg: dict, sysfs_root: Path = Path("/sys/bus/usb/devices")):
    cfg_vid = str(cfg.get("vid", "")).strip()
    cfg_pid = str(cfg.get("pid", "")).strip()

    vid = args.vid if args.vid is not None else (parse_hex(cfg_vid) if cfg_vid else None)
    pid = args.pid if args.pid is not None else (parse_hex(cfg_pid) if cfg_pid else None)

    if (vid is None) != (pid is None):
        raise SystemExit("Both --vid and --pid must be specified together (in CLI or config.toml).")

    if vid is None and pid is None:
        detected = scan_gip_devices(sysfs_root)
        if not detected:
            raise SystemExit(
                "No wired Xbox GIP controller detected. Plug in a controller, run "
                "`python3 scripts/configure.py`, or pass --vid and --pid."
            )
        if len(detected) > 1:
            print("Multiple wired Xbox GIP controllers detected:")
            for d in detected:
                label = " ".join(x for x in (d["manufacturer"], d["product"]) if x) or "Unknown GIP Controller"
                print(f"  - {d['vid']}:{d['pid']} ({label})")
            print("Using the first one; specify --vid/--pid or edit config.toml to choose another.")
        chosen = detected[0]
        label = " ".join(x for x in (chosen["manufacturer"], chosen["product"]) if x) or "Unknown GIP Controller"
        print(f"Auto-detected GIP controller: {chosen['vid']}:{chosen['pid']} ({label})")
        vid = parse_hex(chosen["vid"])
        pid = parse_hex(chosen["pid"])

    scale = args.scale if args.scale is not None else float(cfg.get("scale", 1.0))
    full_range = args.full_range if args.full_range is not None else bool(cfg.get("full_range", False))
    return vid, pid, scale, full_range


def main():
    parser = argparse.ArgumentParser(description="Bridge wired Xbox GIP controller to virtual Xbox Series BLE HID via UHID.")
    parser.add_argument("--config", type=Path, default=None, help="Path to config.toml (default: <repo>/config.toml)")
    parser.add_argument("--vid", type=parse_hex, default=None, help="USB Vendor ID in hex (overrides config.toml / auto-detect)")
    parser.add_argument("--pid", type=parse_hex, default=None, help="USB Product ID in hex (overrides config.toml / auto-detect)")
    parser.add_argument("--scale", type=float, default=None, help="Linear rumble scale multiplier (default: config.toml or 1.0)")
    parser.add_argument(
        "--full-range",
        action=argparse.BooleanOptionalAction,
        default=None,
        help="Map Bluetooth 0..100 rumble values to GIP 0..127 full range (default: config.toml or off)",
    )
    parser.add_argument("--debug", action="store_true", help="Print incoming HID rumble reports")
    args = parser.parse_args()

    cfg = load_config(args.config)
    vid, pid, scale, full_range = resolve_options(args, cfg)

    dev = usb.core.find(idVendor=vid, idProduct=pid)
    if dev is None:
        raise SystemExit(f"USB device {vid:04x}:{pid:04x} not found.")

    detached = False
    try:
        if dev.is_kernel_driver_active(0):
            dev.detach_kernel_driver(0)
            detached = True
        usb.util.claim_interface(dev, 0)
    except usb.core.USBError as exc:
        if exc.errno == errno.EACCES:
            raise SystemExit(
                f"Permission denied accessing USB device {vid:04x}:{pid:04x}. "
                "Run `python3 scripts/configure.py` and `sudo ./scripts/install-udev.sh`, then replug the controller."
            ) from exc
        raise

    cfg_usb = dev.get_active_configuration()
    intf = cfg_usb[(0, 0)]
    ep_in = usb.util.find_descriptor(
        intf, custom_match=lambda e: usb.util.endpoint_direction(e.bEndpointAddress) == usb.util.ENDPOINT_IN
    )
    ep_out = usb.util.find_descriptor(
        intf, custom_match=lambda e: usb.util.endpoint_direction(e.bEndpointAddress) == usb.util.ENDPOINT_OUT
    )

    uhid_fd = os.open("/dev/uhid", os.O_RDWR)
    rd = build_xbox_ble_descriptor()
    uniq = f"{vid:04x}:{pid:04x}".encode()
    create_ev = struct.pack(
        "<I128s64s64sHHIIII4096s",
        UHID_CREATE2,
        b"Xbox Wireless Controller",
        b"uhid/gip2uhid",
        uniq,
        len(rd),
        BUS_BLUETOOTH,
        0x045E,
        0x0B13,
        0x0509,
        0,
        rd,
    )
    os.write(uhid_fd, create_ev)
    print(f"gip2uhid active for {vid:04x}:{pid:04x} -> virtual 045e:0b13 (Ctrl+C to stop)")

    running = True
    seq = 0
    guide_state = 0
    rumble_q = queue.SimpleQueue()

    def stop_handler(_sig, _frame):
        nonlocal running
        running = False
        rumble_q.put(None)

    signal.signal(signal.SIGINT, stop_handler)
    signal.signal(signal.SIGTERM, stop_handler)

    def send_gip_rumble(lt, rt, lg, rg, dur=0xFF, delay=0x00, loop=0xEB):
        nonlocal seq
        seq = (seq + 1) & 0xFF
        pkt = bytes([0x09, 0x00, seq, 0x09, 0x00, 0x0F, lt, rt, lg, rg, dur, delay, loop])
        try:
            ep_out.write(pkt)
        except usb.core.USBError:
            pass

    def rumble_sender_loop():
        while running:
            item = rumble_q.get()
            if item is None:
                break
            send_gip_rumble(*item)

    def uhid_output_loop():
        while running:
            try:
                buf = os.read(uhid_fd, 4376)
            except OSError:
                break
            if len(buf) < 4:
                continue
            ev_type = struct.unpack_from("<I", buf, 0)[0]
            if ev_type == UHID_OUTPUT and len(buf) >= 4 + 4096 + 3:
                size = struct.unpack_from("<H", buf, 4 + 4096)[0]
                rep = buf[4:4 + size]
                if len(rep) >= 6 and rep[0] == 0x03:
                    mask = rep[1]
                    lt = scale_to_gip(rep[2], scale, full_range) if (mask & 0x08 or mask == 0x0F) else 0
                    rt = scale_to_gip(rep[3], scale, full_range) if (mask & 0x04 or mask == 0x0F) else 0
                    lg = scale_to_gip(rep[4], scale, full_range) if (mask & 0x02 or mask == 0x0F) else 0
                    rg = scale_to_gip(rep[5], scale, full_range) if (mask & 0x01 or mask == 0x0F) else 0
                    if mask == 0:
                        lt = rt = lg = rg = 0
                    dur = rep[6] if len(rep) >= 7 else 0xFF
                    delay = rep[7] if len(rep) >= 8 else 0x00
                    loop = rep[8] if len(rep) >= 9 else 0xEB
                    if args.debug:
                        print(f"OUT mask={mask:#x} LT={lt:3d} RT={rt:3d} LG={lg:3d} RG={rg:3d} dur={dur} delay={delay} loop={loop}")
                    while rumble_q.qsize() > 4:
                        try:
                            rumble_q.get_nowait()
                        except queue.Empty:
                            break
                    rumble_q.put((lt, rt, lg, rg, dur, delay, loop))

    threading.Thread(target=rumble_sender_loop, daemon=True).start()
    threading.Thread(target=uhid_output_loop, daemon=True).start()

    try:
        while running:
            try:
                data = bytes(ep_in.read(64, timeout=50))
            except usb.core.USBTimeoutError:
                continue
            if not data:
                continue
            if data[0] == 0x20 and len(data) >= 18:
                rep1 = gip_to_hid_report1(data, guide_state)
                os.write(uhid_fd, struct.pack("<IH4096s", UHID_INPUT2, len(rep1), rep1))
            elif data[0] == 0x07 and len(data) >= 5:
                guide_state = 1 if (data[4] & 0x01) else 0
                rep2 = struct.pack("<BB", 0x02, guide_state)
                os.write(uhid_fd, struct.pack("<IH4096s", UHID_INPUT2, len(rep2), rep2))
    finally:
        running = False
        rumble_q.put(None)
        send_gip_rumble(0, 0, 0, 0)
        try:
            os.write(uhid_fd, struct.pack("<I", UHID_DESTROY))
            os.close(uhid_fd)
        except OSError:
            pass
        usb.util.release_interface(dev, 0)
        if detached:
            try:
                dev.attach_kernel_driver(0)
            except usb.core.USBError:
                pass
        print("Cleaned up and restored kernel driver.")


if __name__ == "__main__":
    main()
