# gip2uhid

[English](README.md) | 中文

用于在 Linux 用户态将有线 Xbox GIP 手柄桥接为虚拟 **Xbox Series 蓝牙 HID 手柄（`045e:0b13`）** 的轻量工具（基于 `pyusb` 与 `/dev/uhid`），从而在 Wine / Proton 下绕过内核 `ff-memless` 限制，启用原生的四马达独立扳机震动（Impulse Triggers）。

## 背景原理

- 有线 Xbox GIP 手柄（例如飞智黑武士 5S `37d7:2801`）在 Linux 下不暴露 `/dev/hidraw*` 节点，通常由内核驱动（`xpad` / `xone`）接管并走 `evdev`（`ff-memless`），不支持独立左右扳机马达控制。
- 许多发行版与 Steam Runtime 自带的 SDL 默认未启用 `libusb` 枚举，导致 Wine/Proton 退回到 `evdev`，游戏发出的 `Windows.Gaming.Input` 扳机震动指令无法下发到硬件。
- `gip2uhid` 通过 `pyusb` 直接接管 USB GIP 接口，并通过 `/dev/uhid` 虚拟出一个标准的 Xbox Series 蓝牙 HID 设备（自带 `hidraw` 与 4 通道 PID 震动报告 `0x03`），让 Wine/Proton + SDL HIDAPI 原生转发独立扳机震动。

## 环境要求

- 支持 `uhid` 的 Linux 内核（存在 `/dev/uhid`）
- Python 3.11+ 与 `pyusb`（例如 Arch/CachyOS 可执行 `sudo pacman -S python-pyusb`，或 `pip install -r requirements.txt`）

## 安装与配置

### 1. 扫描手柄并生成 `config.toml`

插入你的有线 Xbox GIP 手柄，运行交互式配置脚本（无需 root）：

```bash
python3 scripts/configure.py
```

脚本会自动扫描 USB GIP 接口特征（`Class 0xFF / SubClass 0x47 / Protocol 0xD0`），列出已识别的手柄供你选择（也支持手动输入或留空自动扫描），并根据当前是否已绑定内核驱动智能建议是否开启 `xpad_bind`，最终将配置保存到仓库根目录的 `config.toml`（已加入 `.gitignore`，完整字段说明见 `config.example.toml`）。

### 2. 一键安装 udev 规则

运行安装脚本，根据 `config.toml` 自动生成并安装 udev 规则：

```bash
sudo ./scripts/install-udev.sh
```

脚本会在 `/etc/udev/rules.d/` 安装两条规则（保持 `60-` 前缀小于 `73`，确保在 `73-seat-late.rules` 之前生效 `uaccess`）：
- `60-uhid-uaccess.rules`：为当前登录用户授予 `/dev/uhid` 以及虚拟 Xbox Series 蓝牙手柄对应 `hidraw` 设备（`0005:045E:0B13.*`）的访问权限（`uaccess`），使 `gip2uhid` 与 SDL HIDAPI 无需 root 即可运行。
- `60-gip-usb-uaccess.rules`：根据 `config.toml` 中的 `vid`、`pid`、`xpad_bind` 自动生成，授予用户态 USB 访问权限，并在开启 `xpad_bind` 时附加插入自动绑定 `xpad` 驱动的规则。

> 提示：执行 `./scripts/install-udev.sh --dry-run` 可在不修改系统文件的前提下预览将生成的规则内容；如需手动配置，仓库 `udev/` 目录下仍保留参考规则文件。

完成后重新插拔一次手柄使规则生效。

### 3. 运行桥接程序

```bash
python3 gip2uhid.py
```

参数优先级为 **命令行参数 > `config.toml` > 自动扫描**（若命令行和 `config.toml` 均未指定 `vid`/`pid`，`gip2uhid.py` 会自动扫描当前插入的有线 Xbox GIP 手柄）。

常用参数：
- `--config PATH`：指定配置文件路径（默认仓库根目录 `config.toml`）
- `--vid VID --pid PID`：指定目标 USB VID/PID（十六进制，覆盖 `config.toml` 与自动扫描）
- `--scale 1.0`：震动线性倍率（默认读取 `config.toml` 或 `1.0`）
- `--full-range` / `--no-full-range`：开关蓝牙 `0..100` 到 GIP `0..127` 满量程等比映射（默认读取 `config.toml` 或关闭）
- `--debug`：打印收到的 HID 震动报告详情

按 `Ctrl+C` 退出时会自动停止震动、销毁虚拟设备并重新挂回内核驱动。

## 在 Steam / Proton 中使用

1. 在 Steam 游戏 **属性 → 控制器** 中选择 **禁用 Steam 输入**。
2. 在 **启动选项** 中配置环境变量（以 `proton-cachyos` 为例，可将路径替换为你的实际仓库路径；`steam-wrapper.sh` 会自动读取 `config.toml` 或自动扫描手柄）：
   ```bash
   PROTON_USE_SDL=1 PROTON_NO_STEAMINPUT=1 SDL_JOYSTICK_HIDAPI=1 SDL_JOYSTICK_HIDAPI_XBOX=1 SDL_JOYSTICK_HIDAPI_XBOX_ONE=1 /path/to/gip2uhid/scripts/steam-wrapper.sh %command%
   ```
   `steam-wrapper.sh` 会在游戏启动前自动拉起 `gip2uhid.py`，并在游戏退出后自动清理恢复原驱动。如需为单个游戏临时覆盖参数，可在启动选项中附加 `GIP2UHID_ARGS`（例如 `GIP2UHID_ARGS="--full-range --scale 1.2"`），无需修改脚本。

## 开源协议

[MIT License](https://www.google.com/search?q=LICENSE)
