# Changelog

All notable changes to NOVA are documented here.
The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and NOVA uses
[Semantic Versioning](https://semver.org/). Each release lists the archive's SHA-256 and the
loader API level it requires.

## [NOVA-WD-Installer 1.0] - 2026-12-11

安装程序自身的版本。从这一版起产品名是 **NOVA-WD-Installer**（上一版叫 NOVA-WD-ZH）。
发行包 = 原生外壳 + Python 引擎 + Python 3.12 运行时 + libusb，**不含任何 NOVA 发行包**。

### Changed
- **不再内置 NOVA 发行包**：`installer/data/nova/` 清空，`tools/release/build_installers.py` 不再校验和拷贝载荷，
  `paths.bundled_nova()` 改为 `paths.external_nova()`（只认 `GX80_NOVA_ZIP`）。NOVA 发行版比安装程序更新得频繁，
  分开发布后换发行版不必重新打包安装器。
- **卡步骤现场选择发行包**：最后一步（「清理存储卡」）会问「要把哪个 NOVA 发行版放到卡上？」。
  原生界面弹出文件选择（`选择文件…`），选中后先按 `NOVA-MANIFEST.json` 校验版本与 loader API 是否匹配这台相机，
  再写到卡上；`暂时不放 NOVA` 可以跳过，之后自己把 `NOVA-*.zip` 复制到卡上，相机照样能用。
  命令行用 `--nova ZIP`（或 `GX80_NOVA_ZIP`）直接指定；`prepare-card --for final --nova ZIP` 同理。
  连选三次不可用文件后自动跳过，不会陷入文件选择循环。
- **版本与产物名**：`__product__ = "NOVA-WD-Installer"`，`__version__ = "1.0"`；
  产物 `NOVA-WD-Installer_v1.0-<platform>.zip`，窗口标题 `NOVA-WD-Installer v1.0`。
- 包内 `README.txt` 与 `developer/INSTALLER.md` 说明「不带发行包、最后一步会询问」。

## [NOVA-WD-ZH 1.0.1] - 2026-12-11

中文版安装程序（本仓库 zh-cn 分支构建）。相机载荷换成 **nova-WD-zh v1.0.0**（中文版 NOVA 固件）
`NOVA-1.0.0.zip`，SHA-256 `d864b6a169096040341ff447514547754fc0ea7180269d6aa48b8aa3238508e0`，
loader API level `1`，固件 1.2 / 1.3（卡内分派，`NOVA12.BIN` + `NOVA13.BIN`）。

### Fixed
- **载荷清单与实际内容不一致**：`NOVA-WD-zh_V1.0.zip` 里的 `NOVA-MANIFEST.json` 记的是旧的
  `NOVA12.BIN` / `NOVA13.BIN` / `NOVALANG.BIN` / `README.txt` 大小与哈希，`nova_card.py` 会以
  「archive verification FAILED」拒绝安装。已按实际内容重算清单并重新打包，`nova_card.py verify` 全项通过。

### Changed
- **安装程序界面全部中文化**：原生外壳（Avalonia）与 Python 引擎的每一句用户可见文案都改为中文，包括屏幕标题、
  编号步骤、按钮、复选框、提示条、错误与「现在该怎么做」帮助屏。专有名词保留：NOVA、LUMIX、Panasonic、
  GX80 / DMC-GX85 / GX7MK2、USB、SD、MENU / SET、PLAYBACK、AF/AE LOCK、REGION-UNLOCK.md。
- **内置思源黑体 SC**（Source Han Sans SC，OFL）：常规 + 粗体随程序分发，不依赖系统装没装中文字体。
- **发布包自带 Python 3.12 运行时与 libusb**：目标机器不需要安装任何东西。

## [1.0.0] - 2026-12-02

Initial public release.

Archive: `NOVA-1.0.0.zip`, SHA-256 `844a89cff973cfb0728ef96784239b20aaf9ec9bffdf9740c5217d0f8461cc8c`, loader API level `1`

### Added
- **Film simulations, LUTs & V-Log L**: real-time film looks with fine grain, user `.cube` 3D LUTs (`LUTS\*.CUB`),
  V-Log L, and **Film WB** (`Film WB`, `WB warmth`, `WB tint`) for characteristic per-film linear white-balance shifts
  before the 3D LUT so Auto WB does not wash out warm/tungsten stocks
- **Video & handling**: 4K 24.00p, open gate 4:3 24p, higher 4K bitrates, hidden Full HD qualities, 29:59 recording
  limit removal, Synchro Scan, Lumix-S9-style settings menu with My Menu, touch menu, and exposure/handling features
  ported from the Lumix G9
- **NOVA Installer**: native app for Windows, macOS and Linux – guided first-time installation for firmware 1.2 and 1.3,
  one screen at a time; builds the update files on the user's computer from Panasonic's own file; **Remove NOVA** puts
  Panasonic's firmware back (same version), verified on a Lumix GX80 (region EG) for firmware 1.2 and 1.3
- **NOVA Webcam**: standalone native app (`webcam/`, GPL-2.0) and camera-side 1080p 30 fps virtual HDMI MJPEG mode over
  USB (OBS Virtual Camera on Windows/macOS via `pyvirtualcam`, `v4l2loopback` on Linux, plus local HTTP MJPEG stream;
  verified on real GX80 hardware on firmware 1.2 and 1.3 on Linux and Windows)
- **Dual-firmware SD card packaging** (`CARD=1`: `GX80LDR.BIN` dispatcher + `NOVA12.BIN` + `NOVA13.BIN`), warm-restart
  unhook journal (`src/unhook.h`, `tools/mksites.py`), `nova_card.py` install / verify / status / remove helper, and
  five UI languages (`NOVALANG.BIN`: English, Italian, German, French, Spanish)
- **Quick calibration backup** (~2 s instead of a slow word-by-word read), safe card flush/re-mount/verify/eject flow,
  automatic repair of the SD loader test file, bundled Python and libusb inside the installer engine, and published
  project signing key
- Documentation and website (`docs/webcam.md`, `docs/region-unlock.md`, `developer/INSTALLER.md`,
  `tools/release/build_installers.py`, `tools/release/build_webcam.py`, `site/`)
