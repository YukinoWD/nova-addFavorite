# 简体中文版（`zh-cn` 分支）交接说明

> 给新任务读的简明现状；分支流程见 [`BRANCHES.zh-CN.md`](BRANCHES.zh-CN.md)，构建/排障见
> [`MAINTENANCE.zh-CN.md`](MAINTENANCE.zh-CN.md)，版本号规则见 [`VERSIONING.zh-CN.md`](VERSIONING.zh-CN.md)。

## 1. 一句话现状

- 除 **S9 菜单** 外的全部 NOVA 文案已译为简体中文；汉字由卡上 `NOVALANG.BIN`（思源黑体 Noto Sans SC，SIL OFL，
  **两档：21 px 333 字 + 17 px 224 字**，中文包 **134,192 B**）提供。界面页右侧帮助区按字符断行，223 条帮助 0 条被截。
- 构建默认 `S9=0`：S9 菜单与中文包争同一段 RAM，实测不可兼得。构建名 `nova-WD-zh v1.0.6`（`src/pages.c` 的
  `NOVA_VERSION`，只改默认值，不走 `build.sh` 覆盖）。界面语言需在 `界面 > 语言` 手动选「简体中文」；`S9=0`
  时相机语言自动跟随代码被编译掉，选 Auto 会回落英文。
- 设置文件为单容器 `a:\NOVA.SAV`（v4，固定 12288 B，两条 6144 B 记录原地覆盖，CRC-32；旧 `NOVA.CFG` /
  `NOVA.NEW` 只在没有 `NOVA.SAV` 时只读迁移，旧文件 Auto 自动迁到简体中文的逻辑保留；`NOVA.RUN` 固定 16 B）。
- 版本史：`v1.0.2` 修 v3 头未从偏移 0 写起导致的「文件损坏」；`v1.0.3` 适配 `fs_read` 不越界（分块读 / 流式校验 /
  复位兜底）、损坏提示延后到「NOVA ready」之后、相机设置自动保存默认关闭、默认语言改简体中文；`v1.0.4` 合并 main
  的单容器 `NOVA.SAV`（v4 CRC-32）；`v1.0.5` 修复卡 LUT 收藏行 `lfavn.<n>=<name>` 生成时漏写字符串终止符导致正文 `s_cat` 越读旧缓冲区、正文膨胀写穿 `nova_scratch` 引发崩溃/重启的问题；`v1.0.6` 开机按保存档位恢复胶片颗粒、设置页改显示保存日期时间（记录尾 4 B RTC，不再显示 gen）、把 `Apply at start-up` 从 NOVA Fn 子页移到 `界面` 页 NOVA Fn 下方并说明覆盖曝光 / 夜间模式 / NOVA Fn 整组 G9P 功能。

## 2. 五分钟上手

工具链是 **LLVM**：`clang --target=armv7a-none-eabi` + `ld.lld` + `llvm-objcopy` + `llvm-nm`，外加 Python 3 + Pillow。

```sh
cd developer
FLAVOUR=release sh build.sh                  # out/NOVA.BIN + out/GX80LDR_nova.BIN（v1.2，S9=0）
rm -rf out/v13/tree                          # 改过 src/ 就必须删（mkv13 只在这棵副本里构建）
FW=13 FLAVOUR=release sh build.sh            # out/v13/（v1.3，REFUSE 必须 0）
FLAVOUR=release CARD=1 sh build.sh           # out/card/：GX80LDR.BIN + NOVA12.BIN + NOVA13.BIN

python tools/zh/mkzh.py --thr 130            # out/NOVALANG.BIN + 预算报告（档位读 tools/zh/em.txt）
python tools/zh/mkzh.py --em-check out/zh/em/em_dump.txt   # 核对没有字被放大绘制
python tools/zh/review.py                    # out/zh/nova_menu_zh.{tsv,html} 对照表
python tools/zh/mkrom.py                     # src/zh_rom.h（内置「简体中文」4 字）
```

宿主机模拟器（无需相机）：

```sh
clang -O2 -w -DCUBE_HOST -DNOVA_TEST_HOOKS -DNOVA_NO_S9 -o host/sim0.exe \
  host/sim.c host/nm_mock.c src/gfx.c src/menu.c src/pages.c src/feat.c src/looks.c \
  src/assets.c src/lut3d.c src/cube.c src/opengate.c src/ui.c src/can.c src/filmdb.c \
  src/lutc.c src/g9menu.c src/i18n.c
./host/sim0.exe out/x "Zl20 T5 D !a"        # Zl20=简体中文 T5=界面页 D=下移 !a=存 out/x/a.ppm
./host/sim0.exe out/x "!audit"              # 简体中文那行必须是 cut 0
```

脚本语法：`U/D/L/R`、`S`=MENU、`B`=FN2、`T<n>` 跳标签页、`t<x>,<y>` 点击、`b<n>` 推进 n 帧、`!name` 存图、
`!audit` / `!auditall` 帮助行审计。`host/simtest.c` 是设置容器宿主机测试（`!sav` / `!cfg` 等）。

## 3. 中文是怎么画出来的

1. **译文**：`lang/zh.txt`（`@code zh` / `@name 简体中文`；每条=英文行 `\n` `= 译文`）。键 = 英文字符串的 FNV-1a
   32 位哈希，所以改英文必须同步改 zh 的键，否则静默回落英文（`mkzh.py` 报 `STALE`）。英文源头是
   `lang/en.txt`（`gen/mkstrings.py` 生成，不手改）。
2. **打包**：`tools/zh/mkzh.py` → `out/NOVALANG.BIN`（`NLNG` 容器 + 各语言块）。中文块 `LBLM` 含布局表、
   UTF-8 文本、码点数组与两档位图；每个字只在它自己那一档有位图（21 px / 17 px，清单 `tools/zh/em.txt`），另一档偏移 0。
3. **载入与查找**：`src/i18n.c` 只读当前语言块到镜像后的空闲 RAM。`i18n_zh_cell(cp, em)` 先按 em 选最近档，
   该档为 0 就走最近有该字的档，再查卡上块、最后查内置 `zh_rom.h`。单元格头 `(w,h,top)`，`top` 是墨迹顶边距。
4. **绘制**：`src/gfx.c` 的 `g_zh_rec`，同档 1:1 拷贝，其它 em 双线性重采样（支持 1/2/4 bpp）；`em = ascent*7/8`，
   纵向不钉基线。

## 4. 三个已修的坑（别再踩回去）

- **断行**：`ui_wrap()` 按字符断行 + 行首禁则标点（`。，、；：！？）】」』…—` 粘在前一字后），新增
  `ui_wrap_count()` 只算行数；卡片说明在「、」处优先断行（`wrap_run()`），避免切词。
- **浮层**：帮助区点击热区有 34 px 最小高度并锚定面板底，预览很高时也能点开。
- **布局**：`menu.c` 预览块按实际行数占位（`head_rows`），帮助用满剩余行数；首页卡片按说明行数把多余空间
  一半下沉，最后一行离卡片下沿 15 px。

## 5. 空间账（改代码前必看）

每个产物 arena = `0x90a800 − _end`（`0x90a800` 是暖重启日志硬上限）；中文包 **134,480 B**。

| 产物 | `_end` | arena | 装包后余量 |
|---|---|---|---|
| payload v1.2（`NOVA12.BIN`） | `0x8da200` | 198,144 | **63,664** |
| payload v1.3（`NOVA13.BIN`） | `0x8da400` | 197,632 | **63,152** |
| `NOVA.BIN` v1.2（安装器路径） | `0x8e5e00` | 150,016 | **15,536** |
| `NOVA.BIN` v1.3 | `0x8e5e00` | 150,016 | **15,536** |
| test `NOVA.BIN` | 以构建输出为准 | — | 剩余约 8.8 KB |

- **推断原则**：未观测到字号的汉字按 21 px 母版编入（宁可缩小，不可放大糊字）。
- 核对余量：`sh build.sh 2>&1 | grep "^release"`、`grep " _end$" out/nova.sym out/nova_payload.sym`、
  `python tools/zh/mkzh.py --thr 130 --arena 151040 | grep arena`（按安装器余量报 spare）。
- `S9=1` 与中文包争同一段 RAM，实测不可兼得（`NOVA.BIN` 链接直接超限）；当前 `S9=${S9:-0}`。

## 6. 改一条译文的完整流程

1. 改 `lang/zh.txt`；
2. `python tools/zh/mkzh.py --thr 130`——`STALE 0`、`NO GLYPH 0`、`THIN` 保持基线 3（`– › −`）、spare 为正；
3. `python tools/zh/review.py` 看对照表；
4. 重编译模拟器跑 `!audit`——简体中文 `cut 0`；
5. `FLAVOUR=release sh build.sh`（必要时 `FW=13` / `CARD=1`），把四个卡上文件复制到
   `developer/out/zh/card/` 并重算 `SHA256SUMS.txt`。

## 7. 已知限制

- 字体是 OFL 的 `tools/zh/fonts/NotoSansSC-Regular.otf`（随仓库分发）；非 OFL 字体须加 `--allow-nonfree`，仅限本地看。
- 比 21 px 还大的行会放大字：已知胶片装载动画的 `已装载` 走 `F_XL`（em 43）会被放大 ~2×，要锐需加 43 px 档或降到 `F_LG`。
- `NOVA_FW_TXT` 的 `+ loader v6` 是字面量（loader 不留下可读版本号），loader 升级后要手改这一处。
- `lang/zh.txt` 头部注释仍有旧的面板尺寸/字数约定，可忽略（以字符断行后的实测为准）。
- S9 菜单未翻译且默认关闭；真机尚未验证帮助浮层点击与 21 px 档观感（模拟器已过）。

## 8. 文件索引

| 路径 | 作用 |
|---|---|
| `developer/lang/zh.txt` / `en.txt` | 唯一译文源 / 英文源（`en.txt` 为生成物） |
| `developer/tools/zh/mkzh.py` | 打包 `out/NOVALANG.BIN` + 预算报告；`--em-check` 核对字号档位 |
| `developer/tools/zh/em.txt` | 每个汉字用哪一档母版（21 / 17；未观测字按 21） |
| `developer/tools/zh/review.py` | 中英对照表 `out/zh/nova_menu_zh.html` |
| `developer/tools/zh/mkrom.py` | 生成内置 4 字 `src/zh_rom.h` |
| `developer/src/i18n.c` / `gfx.c` / `ui.c` / `menu.c` | 语言块加载与查找 / 汉字绘制 / 字符断行 / 布局与帮助浮层 |
| `developer/src/pages.c` | 菜单条目表、`NOVA_VERSION`（`nova-WD-zh v1.0.6`）、`NOVA_FW_TXT` |
| `developer/host/sim.c` | 模拟器、`!audit` / `!em` |
| `developer/build.sh` | `S9` / `FW` / `CARD` / `FLAVOUR` 开关 |

## 9. 翻译约定

- **不译**：品牌与文件名、格式/码率 token（`V-Log L`、`Rec.709`、`Open Gate`）；拼接型句子必须带前导标点
  （如 `" is now Off"` 译成 `：已关闭`）。
- **术语**跟相机自带的简体中文菜单；帮助行尽量短，但不必为省字牺牲原意。
- 新增汉字默认 21 px 档（`mkzh.py` 列在 `NEW` 下）；除非明确量到只在 17 px 出现，别下调。实测更大的行用
  `!em` + `--em-check` 找出，再决定加母版档或降字号。
- 改译文只改 `zh-cn` 的 `lang/zh.txt`；英文原文由 `main` 改。

## 10. 上机文件（`developer/out/zh/card/`）

| 文件 | 大小 | SHA256（前 8） |
|---|---|---|
| `GX80LDR.BIN` | 2,008 B | `d43b3d8d`（分派器，未变） |
| `NOVA12.BIN` | 510,236 B | `bd7128dc`（v1.0.6，`_end 0x8e6000`） |
| `NOVA13.BIN` | 510,476 B | `b90e605a`（v1.0.6，`_end 0x8e6000`） |
| `NOVALANG.BIN` | 319,412 B | `63fc414a`（新增中文提示译文） |

四个文件一起覆盖到 SD 卡根目录。装上先看「关于」页：第一行应为 `nova-WD-zh v1.0.6`，「固件」应显示
`1.3 + loader v6`（v1.2 机器显示 `1.2`）——这是确认卡上文件已替换的可靠依据。短按 MENU 不再进 S9 菜单
（`S9=0`），`界面` 页也没有「菜单风格 / S9 参考线 / S9 选中色」。
