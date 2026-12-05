# gip2uhid

[English](README.md) | 中文

用于在 Linux 用户态将有线 Xbox GIP 手柄桥接为虚拟 **Xbox Series 蓝牙 HID 手柄（`045e:0b13`）** 的轻量工具（基于 `pyusb` 与 `/dev/uhid`），从而在 Wine / Proton 下绕过内核 `ff-memless` 限制，启用原生的四马达独立扳机震动（Impulse Triggers）。

## 背景原理

- 有线 Xbox GIP 手柄（例如飞智黑武士 5S `37d7:2801`）在 Linux 下不暴露 `/dev/hidraw*` 节点，通常由内核驱动（`xpad` / `xone`）接管并走 `evdev`（`ff-memless`），不支持独立左右扳机马达控制。
- 许多发行版与 Steam Runtime 自带的 SDL 默认未启用 `libusb` 枚举，导致 Wine/Proton 退回到 `evdev`，游戏发出的 `Windows.Gaming.Input` 扳机震动指令无法下发到硬件。
- `gip2uhid` 通过 `pyusb` 直接接管 USB GIP 接口，并通过 `/dev/uhid` 虚拟出一个标准的 Xbox Series 蓝牙 HID 设备（自带 `hidraw` 与 4 通道 PID 震动报告 `0x03`），让 Wine/Proton + SDL HIDAPI 原生转发独立扳机震动。

## 环境要求

- 支持 `uhid` 的 Linux 内核（存在 `/dev/uhid`）
- Python 3 与 `pyusb`（例如 Arch/CachyOS 可执行 `sudo pacman -S python-pyusb`，或 `pip install -r requirements.txt`）

## 安装与配置

1. **安装 udev 规则**（注意文件名前缀必须小于 `73`，确保在 `73-seat-late.rules` 之前触发 `uaccess`）：
   - `udev/60-uhid-uaccess.rules`：为当前登录用户授予 `/dev/uhid` 以及虚拟 Xbox Series 蓝牙手柄对应 `hidraw` 设备（`0005:045E:0B13.*`）的访问权限（`uaccess`），使 `gip2uhid` 与 SDL HIDAPI 无需 root 即可运行。
   - `udev/60-gip-usb-uaccess.rules`：为有线 GIP 手柄（默认飞智黑武士 5S `37d7:2801`）授予用户态 USB 访问权限，并在插入时自动加载 `xpad` 并通过 `new_id` 绑定驱动（以便未运行 `gip2uhid` 时手柄也能正常使用）。如使用其他型号手柄，请修改其中的 `idVendor` 和 `idProduct`（若内核已原生支持，可删除 `xpad` 绑定行）。
   ```bash
   sudo cp udev/60-uhid-uaccess.rules /etc/udev/rules.d/
   sudo cp udev/60-gip-usb-uaccess.rules /etc/udev/rules.d/
   sudo udevadm control --reload-rules
   sudo udevadm trigger --action=change
   ```
   完成后重新插拔一次手柄。

2. **手动运行测试**：
   ```bash
   python3 gip2uhid.py
   ```
   常用参数：
   - `--vid 37d7 --pid 2801`：指定目标 USB VID/PID（十六进制，默认飞智黑武士 5S）
   - `--scale 1.0`：震动线性倍率（默认 `1.0`）
   - `--full-range`：开启蓝牙 `0..100` 到 GIP `0..127` 满量程等比映射（默认关闭，不映射）
   - `--debug`：打印收到的 HID 震动报告详情

   按 `Ctrl+C` 退出时会自动停止震动、销毁虚拟设备并重新挂回内核驱动。

## 在 Steam / Proton 中使用

1. 在 Steam 游戏 **属性 → 控制器** 中选择 **禁用 Steam 输入**。
2. 在 **启动选项** 中配置环境变量（以 `proton-cachyos` 为例，可将路径替换为你的实际仓库路径）：
   ```bash
   PROTON_USE_SDL=1 PROTON_NO_STEAMINPUT=1 SDL_JOYSTICK_HIDAPI=1 SDL_JOYSTICK_HIDAPI_XBOX=1 SDL_JOYSTICK_HIDAPI_XBOX_ONE=1 /path/to/gip2uhid/scripts/steam-wrapper.sh %command%
   ```
   `steam-wrapper.sh` 会在游戏启动前自动拉起 `gip2uhid.py`，并在游戏退出后自动清理恢复原驱动。

## 开源协议

[MIT License](https://www.google.com/search?q=LICENSE)
