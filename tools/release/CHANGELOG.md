# Changelog

All notable changes to NOVA are documented here.
The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and NOVA uses
[Semantic Versioning](https://semver.org/). Each release lists the archive's SHA-256 and the
loader API level it requires.

## [nova-WD-zh 1.0.1] - 2026-12-14

中文版 NOVA 固件（`zh-cn` 分支构建），关于页显示 `nova-WD-zh v1.0.1`。这一版不单独出 `NOVA-*.zip`，上机文件就是
`developer/out/zh/card/` 下的四个文件（`GX80LDR.BIN` 2,008 B、`NOVA12.BIN` 508,776 B、`NOVA13.BIN` 509,008 B、
`NOVALANG.BIN` 318,600 B），哈希见同目录 `SHA256SUMS.txt`；loader API level `1`，固件 1.2 / 1.3（卡内分派）。

### Added
- **字库分两档**：每个汉字只在自己那一档存位图（标题 21 px 330 字、帮助与说明 17 px 224 字），另一档留空指针，
  绘制时取最近的一档。中文包 148,544 → 126,488 B，安装器路径余量 2,496 → 24,552 B，test 版也重新装得下。
- **没有一趟采样量到的 94 个字也按 21 px 编入**：装载动画、骨架屏这类屏幕以前没人开过，字画多大无从得知，
  猜小就会被放大糊掉（装载动画要 43 px）。母版猜大了只是缩小，干净。中文包回到 **133,380 B**，安装器余量
  **17,660 B**（test 11,516 B）。
- `mkzh.py --em-check` 与模拟器 `!em`：核对每个汉字实际被画到多大，清单 `tools/zh/em.txt` 据此修正。

### Fixed
- **装载「相机风格」导致软件崩溃、相机与软件一起重启**：`draw_loading()` 无条件读 `look_get(f)->name`，`f = 0`
  时那是 `looks[-1]`，野指针。现在只在 `f > 0` 时拼 look 名。

### Changed
- 版本号 `v1.0` → `v1.0.1`（`src/pages.c` 的 `NOVA_VERSION`）。多两个字符，被链接脚本的 512 B 对齐吃掉：各产物
  `_end` 全部不变，只有 `NOVA12.BIN` / `NOVA13.BIN` 的哈希变。**判断卡上文件换没换，看关于页第一行，别看文件大小。**

## [NOVA-WD-Installer 1.1] - 2026-12-11

1.0.1 / 1.0.2 是同日的中途构建，没有单独发布，内容已并入这一版。

### Changed
- **放 NOVA 发行包那一步不再校验清单，只看包里有没有必要的文件**：以前这一步把发行包交给 `nova_card.py install`，
  它会逐文件比对 `NOVA-MANIFEST.json` 里的大小与 SHA-256，清单过期就直接拒绝（旧的 `NOVA-WD-zh_V1.0.zip`
  就是这样：NOVA12/13、NOVALANG、README 的大小全是错的），而且失败发生在卡已经被改过之后，报错还只有
  「退出码 1」（`nova_card.py` 把原因写在 stderr，安装器只接了 stdout）。
  现在安装器自己把包里的文件写到卡上：只按**文件名**判断（必须有 `GX80LDR.BIN`；它是分派器时还要有
  `NOVA12.BIN` / `NOVA13.BIN`），清单不读也不复制到卡上——相机只读文件、从不读清单，这样后期自行重打包、
  甚至改了文件名的构建也能照常写进去。写卡后仍逐文件回读比对（这是查卡，不是查包）。
  包里所有条目套在一个子目录里（如 `NOVA-1.0.0c/…`）会自动摊平到卡根目录；卡上已有的 `LUTS/*.CUB` 不覆盖。

### Fixed
- **卡上的固件文件名跟着机身走**：Panasonic 给同一份固件按机身起不同名字（`GX80_V13.bin`、`GX85_V13.bin`、
  `GX7M2V13.bin`），相机只认自己机身的名字——名字不对时按 PLAYBACK **完全没有反应**（不报错、不提示）。之前
  `card_name` 固定写 `GX80_V13.bin`，在 GX85 上卸载/安装都卡在「打开更新询问」这一步。现在按 USB 读到的型号选名字
  （`data/targets.json` 的 `card_names`，`targets.card_file_name()`），命令行 `prepare-card --model DMC-GX85` 同理；
  相机还没连上时（备份卡已备好）也会在连上后按机型写卡。
- **按 PLAYBACK 没反应**：卸载的第 3 步直接给出排查顺序——先拔掉 USB 线再按一次（插线时相机在 PC 模式，会吞掉
  PLAYBACK 键），再核对卡上文件名是不是本机型的。
- **窗口标题只显示到 `v1.0`**（`Version.ToString(2)`），和旧的 `NOVA-WD-ZH 1.0.1` 无法区分，容易误以为是新版。
  现在显示完整版本号（`NOVA-WD-Installer v1.1`），一眼能看出打开的是不是新包。
- `prepare-card` / `check-card` 之前写死按固件 1.2 取包（在 1.3 相机上会写错文件），新增 `--firmware v1.2|v1.3`。

### Note
- 安装器内部那个签名包仍然叫 `gx80_v13_identical_v131_signed.bin`：它是**一份**项目签名包，三个机身共用；
  只有**写到卡上的文件名**按机身走（GX85 → `GX85_V13.bin`）。日志里出现 gx80 的内部包名是正常的。
- 文档：首次安装、疑难解答、中文图文教程都写明「按机型命名」与「按 PLAYBACK 无反应」的排查顺序；
  `docs/zh/install.md` 的更新步骤改为准确姿势（先关机取电池 → 服务模式开机 → **按一下** PLAYBACK → 电脑上开始更新）。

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
