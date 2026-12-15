# 简体中文版（`zh-cn` 分支）交接说明

> 给"新任务"读的：这一份就够，不必先翻 26 个提交的差异。
> 基线 `7fde076`，分支 `zh-cn`，26 个代码提交到 `bae3d3d`（本文档自身另算一个提交）。最后更新 2026-12-15。

---

## 1. 一句话现状

除 **S9 菜单** 之外的全部 NOVA 文案已译为简体中文；首页卡片（仅中文）标题 21 px、说明 17 px 在图标右侧自动换行（在「、」处优先断行）；界面页右侧帮助区按剩余高度自动选 17/14 px，面板顶上的标签（实验）与底下的条目名也放大到 17 px，点帮助弹出的全屏层用 21 px；汉字以卡上字库 `NOVALANG.BIN` 提供（4 bpp，**两档：21 px 334 字 + 17 px 224 字**，每字只存自己那一档，zh 块
134,480 B，字形来自**思源黑体** Noto Sans SC Regular，OFL，档位清单 `tools/zh/em.txt`）；界面页右侧帮助区已能按汉字断行，**223 条帮助 0 条被截**；`界面 > 语言` 的第 21 项「简体中文」在任何
情况下都用汉字显示。构建默认 `S9=0` —— S9 菜单与中文包争同一段 RAM，实测**不可兼得**（§6）。
构建标识是 `nova-WD-zh v1.0.4`（`src/pages.c` 的 `NOVA_VERSION`，只改默认值、不走 `build.sh` 覆盖，便于以后 rebase 上游）；
`v1.0.1` = `v1.0` 之后的四笔：装载「相机风格」不再段错误（`4cb8ab5`）、字库分两档（`39254a5`）、**没被任何遍历
量到过的字也按 21 px 编入**（`bae3d3d`，猜小了会把字放大糊掉，猜大了只是缩小）、版本号本身（`f034d7e`）。
`v1.0.2` 修复设置文件 v3 头部未从偏移 0 写起导致"文件损坏"的问题（`76d3ea9`），并更新版本号。
`v1.0.3`：设置读写适配固件 `fs_read` 不越界（分块读 / 流式校验 / 复位覆盖兜底）、损坏提示延后到「NOVA ready」之后、相机设置「自动保存 + 重载」默认关闭、中文版默认语言改为简体中文（旧 `NOVA.CFG` 的 Auto 自动迁移）。
`v1.0.4`（合并 main `a044392`/`e337178`）：设置改为单容器 `NOVA.SAV`（固定 12288 B，偏移 0/6144 两条 6144 B 记录，49 B 头 `# NOVA v4 gen= len= crc=`，正文 CRC-32；保存只原地覆盖非当前记录并回读校验，不删除/新建/改大小；一条坏用另一条并提示已用备份，两条都坏才回默认；重置写 generation+1 的默认记录不删文件；旧 `NOVA.CFG`/`NOVA.NEW` 只在没有 `NOVA.SAV` 时只读迁移，中文版旧文件 Auto 迁移简体中文的逻辑保留；`NOVA.RUN` 也改为固定 16 B 记录原地覆盖）。
设置改为卡上双副本轮换（`44101ae`）：`NOVA.BIN` 余量 17,660 → **15,536 B**（v1.3 为 15,024 B，test 版 8,880 B）。关于页「固件」一栏跟随 `-DNOVA_FW` 显示 `1.2` / `1.3`，
`+ loader v6` 是字面量（loader 不遗留可读版本号）。

---

## 2. 五分钟上手

工具链是 **LLVM**，不是 `arm-none-eabi-gcc`：`clang --target=armv7a-none-eabi` + `ld.lld` + `llvm-objcopy` +
`llvm-nm`，外加 Python 3 与 Pillow。完整手册见 [`MAINTENANCE.zh-CN.md`](MAINTENANCE.zh-CN.md)。

```sh
cd developer
FLAVOUR=release sh build.sh                # out/NOVA.BIN + out/GX80LDR_nova.BIN（v1.2，S9=0）
rm -rf out/v13/tree                         # ← 改过 src/ 就必须删：mkv13 只在这棵副本里构建，不删的话
                                            #   v1.3 用的还是上一轮的源码（脚本内的 rmtree 可能被安全策略
                                            #   拦下，那时就直接敲这一条）
FW=13 FLAVOUR=release sh build.sh           # out/v13/（v1.3，704 条重定位，REFUSE 应为 0）
FLAVOUR=release CARD=1 sh build.sh          # out/card/：GX80LDR.BIN + NOVA12.BIN + NOVA13.BIN
                                            #   （它会 `[ -f out/v13/GX80LDR_nova.BIN ] ||` 自己补跑 FW=13，
                                            #    所以更要先删 tree，别指望它发现源码变了）

python tools/zh/mkzh.py --thr 130           # out/NOVALANG.BIN + 预算报告（默认 tools/zh/fonts 里的思源黑体；
                                            #   档位读 tools/zh/em.txt，清单里没有的字按 21 px 编入并列在 NEW 下）
python tools/zh/mkzh.py --em-check out/zh/em/em_dump.txt
                                            # 把 host/sim0.exe 的 `!em` 输出与 em.txt 对照：有字被画到比
                                            # 自己档位更大就列出来（17 档被 21 px 画），该把它改成 21
python tools/zh/review.py                   # out/zh/nova_menu_zh.{tsv,html} 对照表
python tools/zh/mkrom.py                    # src/zh_rom.h（内置 4 字形，同一副字）
```

模拟器（`host/sim.c` 编译成 Windows 可执行文件，不需要相机）：

```sh
clang -O2 -w -DCUBE_HOST -DNOVA_TEST_HOOKS -DNOVA_NO_S9 -o host/sim0.exe \
  host/sim.c host/nm_mock.c src/gfx.c src/menu.c src/pages.c src/feat.c src/looks.c \
  src/assets.c src/lut3d.c src/cube.c src/opengate.c src/ui.c src/can.c src/filmdb.c \
  src/lutc.c src/g9menu.c src/i18n.c
./host/sim0.exe out/x "Zl20 T5 D !a"        # Zl20=简体中文 T5=界面页 D=下移 !a=存 out/x/a.ppm
```

脚本语法：`U/D/L/R` 方向、`S`=MENU、`B`=FN2、`T<n>` 跳标签页、`t<x>,<y>` 点击、`b<n>` 推进 n 帧、`!name` 存图、
`!audit`（当前语言，触屏+按键两种布局）/ `!auditall`（字库里每个语言）输出帮助行审计。

---

## 3. 改动清单（24 个代码提交，从旧到新）

| 提交 | 做了什么 |
|---|---|
| `4aba327` | 首发：16 px / 1 bpp 单一字库，所有字号共用（已被后续取代，仅历史） |
| `67a056c` | 四档原生位图；**默认关掉 S9 菜单**，arena 47.6 → 195.6 KB |
| `eae8ec0` | cell 偏移由 w/h 推导，每 cell 每档省 2 B |
| `6e2ce83` | 4 bpp 反锯齿（16 灰阶）+ 双线性重采样 |
| `b543a5c` | 全量翻译（566 串）+ 对照表工具 `review.py` |
| `8a8b03b` | 胶片架：工艺/配方；审核页脚动态化 |
| `46b1752` | 35 条长帮助压到 ≤18 汉字（原意保持注释在上方） |
| `881ebd4` | `!audit`：列出 188 px 面板会被截的帮助行 |
| `1c287e5` | 点帮助面板 → 底部浮层显示全文（`T_HELP` / `help_pop`） |
| `1db3b13` | 汉字按 `ascent*7/8` 绘制，与旁边拉丁字母等高 |
| `3086832` | 三条 Open-with 行翻译；`en.txt` 与源码重新对齐 |
| `ab318cc` | 三条命名统一（打开胶片页 / 打开 LUT 页 / 打开 NOVA）；帮助区点击区补最小高度；`" is now Off"` → `：已关闭` |
| `43f7553` | `sim_arena` 与 `mkzh.py ARENA` 同步为 194,560（代码变长 256 B） |
| `0c857ce` | 「简体中文」4 个字形固化进固件（卡上没有字库也显示汉字） |
| `c03292d` | **字符级断行** + 帮助区用满可用行数（132 条截断 → 0） |
| `bf8bc1a` | 首页卡片：标题移到图标右侧，下方说明改 F_SM、按「、」逐条换行（仅中文） |
| `68e9dfe` | 首页卡片留白与 3 行说明；`ui_wrap` 在「、」后优先断行（帮助面板同样受益） |
| `bde0a8e` | 一/两行说明下沉到卡片留白的中线（三行说明不动），标题与说明之间拉开距离 |
| `8910c15` | 帮助区按空间选 17/14 px；面板顶部标签与底部条目名放大到 17 px（长标签回落 14 px）；帮助弹层 21/17/14 三档；首页标题 21 px、说明 17 px 两行取优。为此把 S9 的 30 px 字体从构建里剔除（−6.9 KiB） |
| `3ada816` | 字库改用**思源黑体**（`tools/zh/fonts/NotoSansSC-Regular.otf`，OFL 随仓库，非 OFL 面须 `--allow-nonfree`）；cell 头加 `[top]`，汉字回到字面画它的位置，同一行不再有两条基线 |
| `8b4d8e1` | 实时 LUT 页右侧栏三行小字 11 → 14 px（`pv_face()`，放不下回落 11 px；英文界面逐像素不变）；`NOVA_VERSION` 改为 `slim-WD-zh v1.0`；关于页「固件」值跟随 `-DNOVA_FW`（原来写死 `1.2`，v1.3 镜像也显示 1.2） |
| `6184efc` | 构建名 `slim-WD-zh v1.0` → **`nova-WD-zh v1.0`**（`slim` 是上游阶段名，本分支是 YukinoWD 的中文构建，用产品名不与上游将来撞名）；README 中英双语加本构建说明：简体中文、为字库删掉 S9 风格菜单、字形来自思源黑体 |
| `4cb8ab5` | 修装载「相机风格」崩溃：`draw_loading()` 无条件 `look_get(f)->name`，f=0 时是 `looks[-1]`，`s_cat` 读野指针 → 段错误（真机看门狗复位、相机与软件重启）。f>0 才拼 look 名；中英文四种组合回归 exit 0 |
| `39254a5` | 字库改**两档**：每字只在自己那档存位图（21 px 238 字 / 17 px 316 字，清单 `tools/zh/em.txt`），其余档偏移 0；`i18n_zh_cell()` 该档没有就走到最近有它的档。中文包 148,544 → **126,488 B**，安装器余量 2,496 → **24,552 B**（test 版重新装得下）。`host/sim.c` 加 `!em`：记录每个汉字实际被排版/绘制的最大 em；`mkzh.py --em-check` 用它核对清单 |
| `f034d7e` | 构建名 `v1.0` → **`v1.0.1`**，连同前两笔一起作为这一版的上机包。多两个字符，被链接脚本的 512 B 对齐吃掉：六个 `_end` 全不动，安装器余量仍 24,552 B，只有 `NOVA12.BIN` / `NOVA13.BIN` 的哈希变（payload 文件尾 +8 B）。模拟器截图核对：关于页两行分别是 `nova-WD-zh v1.0.1` 与 `1.2 + loader v6` / `1.3 + loader v6` |
| `bae3d3d` | **没被任何遍历量到的 94 个字改按 21 px 编入**（其中 91 个原本在 17 档，3 个早就是 21）：骨架屏/装载动画这类屏幕没有一趟采样开过，字被画到多大无从得知；猜大了只是缩小（干净），猜小了是放大（糊）。中文包 126,488 → **133,380 B**（21 档 330 字 74,322 B / 17 档 224 字 33,894 B），安装器余量 24,552 → **17,660 B**。`em.txt` 头部把这条政策写死：未观测 = 21 |

---

## 4. 中文是怎么画出来的

1. **译文**：`lang/zh.txt`，头两行 `@code zh` / `@name 简体中文`，正文是"英文行 `\n` `= 译文`"。英文源头是
   `lang/en.txt`（带 `# 文件:行号` 位置注释）。**键 = 英文字符串的 FNV-1a 32 位哈希**，所以改了英文必须同步改 zh 的键，
   否则该串静默回落英文（`mkzh.py` 会打 `STALE`）。行尾空格在少数键里有意义。
2. **打包**：`tools/zh/mkzh.py` → `out/NOVALANG.BIN`。容器 `NLNG`（ver 1）+ 10 个语言块，每块目录项 44 B
   （code / name / off / size）。中文块 `LBLM`：items 586、text 14,885 B、chars 554、tiers 2；布局 =
   `(id,off)` 表 + UTF-8 文本 + 码点数组 + 档位描述 + 每档偏移数组 + 位图。一个 cell = 3 B 头 `(w,h,top)` + `h` 行
   `ceil(w*4/8)` 字节；`top` 是墨迹顶边距 em 顶边的像素数，绘制时按 em 缩放回去。
   **每个字只在它自己那一档有位图**（21 px 330 字 / 17 px 224 字，见 `tools/zh/em.txt`），另一档写偏移 0；
   每档位图开头留 3 B 空 cell，所以 0 不是"第一个字"而是"这一档没有它"。
3. **载入**：`src/i18n.c` 打开 `a:\NOVALANG.BIN`，只读当前语言的块，放进 NOVA 镜像之后的空闲 RAM（无固定缓冲区，
   所以 payload 构建比 `NOVA.BIN` 多约 48 KB 可用）。
4. **查找**：`tr(en)` 哈希二分；`i18n_zh_cell(cp, em)` 先按 em 选最近档，**该档偏移为 0 就走到最近的、真有这个字的档**
   （17 px 的字被 21 px 行请求时放大 1.24×，比空 cell 强）；然后**先查卡上块、再查内置 `zh_rom.h`**
   （4 个字，仅 17 px 档：那是选择器行真正用的 em，1:1 命中；F_ROW 的 21 px 由它放大 1.2×）——所以有译文时
   译文优先，没卡也能显示「简体中文」。
5. **绘制**：`src/gfx.c` `text16` → `g_zh_rec`；`em = ascent*7/8`（汉字约 0.86 em，拉丁大写约 0.75），同档 1:1 位块拷贝，
   其它 em 走双线性重采样，1/2/4 bpp 都支持。纵向不钉基线：`dy = ytop + top*em/src_em`，所以「一」和「国」
   在一行里各自的底边就是字面给的位置（钉基线时前者偏低、后者被抬高 2-4 px）。

---

## 5. 三个"看不见"的坑（已修，别再踩回去）

- **浮层点不开**：帮助区点击区高度原为 `PV_Y+PV_H-26-hy`，预览很高时变负 → 那类条目根本点不开。现补 34 px 最小高度
  并锚定面板底。
- **`ui_wrap()` 只按空格分词**：中文没有空格 → 整句一个 token → 单行 + 省略号，`maxlines` 完全失效（132 条被截）。
  现按字符断行、行首禁则标点（`。，、；：！？）】」』…—`）粘在前一字后、并新增 `ui_wrap_count()` 只算行数不绘制；
  英文断行位置与改动前一致。
- **逐个字符硬断会切词**：卡片说明是「、」分隔的清单，字符级换行会出现"隐藏码/率""相机设/置"。`wrap_run()` 现在
  记住本行最后一个「、」，需要断行且它已占到行宽一半以上时，就从「、」后断、把余下的搬到下一行 —— 行仍然是满的，
  条目也完整。这是通用逻辑，帮助面板同样受益；英文等没有「、」的语言断行不变。**不要**再退回"一条一行"。

`menu.c` 同时改成：预览上方的块**按实际画出的行数占位**（`head_rows`），帮助用满剩余行数；长帮助仍放不下时选项从
5 行降到 3 行（当前项居中）。首页卡片（`home_tile`，仅中文）先 `ui_wrap_count()` 量出说明的真实行数，行数少于卡片
能放的行数时，说明块下沉「富余空间的一半」，最后一行始终离卡片下沿 15 px（`top` 变量）——三行说明的卡片因此一行都不动。

---

## 6. 空间账（改代码前必看）

每个产物的 arena = `0x90a800 − _end`（`0x90a800` 是暖重启日志，硬上限）；中文包 **134,480 B**（两档：21 px 334 字
+ 17 px 224 字；思源黑体）。单档 21 px 时代是 148,544 B，分档 + 未观测字回 21 px 之后是 133,380 B；本轮设置双副本
加了 5 个新字（份副另备现，均 21 px）到 134,480 B。SimHei 单档是 144,504 B：

| 产物 | `_end` | arena | 装包后余量 |
|---|---|---|---|
| payload v1.2（`NOVA12.BIN`） | `0x8da400` | 197,632 | **63,152** |
| payload v1.3（`NOVA13.BIN`） | `0x8da400` | 197,632 | **63,152** |
| `NOVA.BIN` v1.2（安装器路径） | `0x8e5e00` | 150,016 | **15,536** |
| `NOVA.BIN` v1.3 | `0x8e6000` | 149,504 | **15,024** |
| test payload | `0x8dbc00` | 191,488 | 57,008 |
| test `NOVA.BIN` | `0x8e7800` | 143,360 | **8,880** |

**这一轮的空间进出**：分两档（`39254a5`）把中文包从 148,544 压到 126,488 B（−22,060）；随后“没量到的字按 21 px”
（`bae3d3d`）又花掉 **+6,892 B**，回到 **133,380 B** —— 相对单档仍省 15,164 B，安装器余量 2,496 → **17,660 B**，
test 版也还装得下（11,516 B）。分档的代价是 `i18n.c` 每取一个字多一次“该档没有 → 找最近有它的档”的判断
（只在偏移为 0 时走，正常路径不变）；未观测字回 21 的代价只是字节，没有代码。**推断的道德**：宁可让字被缩小，
不要让字被放大 —— 缩小的代价是几 KB，放大的代价是一屏糊字。

**`8b4d8e1` 这一轮的代价**（LUT 面板说明行 11→14 px、`NOVA_VERSION`、关于页固件版本跟随 `-DNOVA_FW`）：payload
+232 B，两侧 `_end` 都从 `0x8d9e00` 走到 `0x8da000`（+512，段对齐把 232 B 放大成 512 B）；安装器路径 v1.2 的
`_end` 没动（仍 2,496 B），**v1.3 从 `0x8e5a00` 走到 `0x8e5c00`**。记这一笔的用意：
以后每次看着代码只涨了两百字节，`_end` 却可能跳 512，别按"代码字节数"估余量。

`6184efc`（构建名 `slim-WD-zh` → `nova-WD-zh`）只换字符串内容、长度相同，所以 **`_end` 与 payload 大小都不动**，
但两枚卡上哈希会变 —— 别拿"大小没变"判断"内容没变"。

**`f034d7e`**（`v1.0` → `v1.0.1`）字符串长两个字节，可连“文件尾 +8 B”这一点点都没能顶动那一跳：六个 `_end` 一个没动，
安装器余量当时仍 24,552 B（`bae3d3d` 之后是 17,660 B，那是字库变大，不是代码）。反过来说也成立 ——
**别拿“只改了个字符串、在 `.rodata` 里”当“不会影响大小”的理由**，512 B 一跳跳不跳，看的是这一跳里还剩多少空。

**自己核对余量，别看错数**：

```sh
sh build.sh 2>&1 | grep "^release"                    # 只有这一行给 NOVA.BIN / payload 的 _end
grep " _end$" out/nova.sym out/nova_payload.sym       # 逐个产物，单位是十六进制
python tools/zh/mkzh.py --thr 130 | tail -3           # 这里的 arena 是模拟器的 194,560（spare 68,072）
                                                      # ≠ 安装器余量；安装器按 0x90a800 − _end 自己算：
python tools/zh/mkzh.py --thr 130 --arena 151040 | grep arena   # 直接按 v1.2 安装器路径报 spare（17,660）
```

（test 这一栏曾经装不下：`FLAVOUR=test` 的安装器路径 arena 比 release 少 6,144 B，单档 21 px 字库差 4,160 B；
两档字库把它降回 +18,408 B，再给没量到的字补 21 px 母版又降到 +11,516 B —— 仍然通。
`emu.py` 不碰字库，PC 模拟器 `host/sim0.exe` 用的是写死的 194,560 B arena，中文预览一直不受影响。）

（`8910c15` 之前 `NOVA.BIN` 只剩 392 B：新加的 632 B 代码把它顶穿了，于是把 S9 菜单那份 30 px 字体 `F_S9L` 在
`S9=0` 时一并编译掉 —— `assets.c` 里 `#ifndef NOVA_NO_S9`，`build.sh` 的 `-DNOVA_NO_S9` 文件列表加上 `assets`。
那份字有 258 个 30 px 字形、kerning 与 spacing，共约 6.9 KiB，S9 关掉后没有任何代码能画它。i18n 的 8 个字形包里它
仍占第 8 槽，但那张表里的键变成 NULL，任何查找都匹配不上。）

**S9 菜单：装不下（实测，不是估算）。** `S9=1` 时（`_end` 量于 `8910c15` 前后；当前中文包 **133,380 B**，
缺口 **88,836 B**，结论不变）：

- payload `_end = 0x8ffa00`（+147,968 B ≈ 144.5 KiB；`.text` +132 KB、`.bss` +15.9 KB），arena 只剩 **44,544 B**
  → 中文包差 **88,836 B**；
- `NOVA.BIN` `_end = 0x90b600`，超 `0x90a800` **3,584 B**，正式 `build.sh` 直接链接失败（纯英文的 S9 也过不去）；
- 压包救不回（数字是单档时代量的，两档后各档更小，但仍差数万字节）：21 px/2 bpp 89,748 B（差 45,204）、
  21 px/1 bpp 56,896 B（差 12,352），17 px/1 bpp 的俄语块仍有 53,712 B。

结论：S9 与中文包争同一段 RAM，二选一。当前选择是中文，即 `build.sh` 里 `S9=${S9:-0}`（`main` 上是 1）。

---

## 7. 改一条译文的完整流程

1. 改 `lang/zh.txt`；
2. `python tools/zh/mkzh.py --thr 130` —— 盯最后几行：`arena … fits (… spare)`、`STALE`（英文变了）、
   `NO GLYPH`（缺字形，会画成 `?`）、`THIN`（笔画太细）；
3. `python tools/zh/review.py`，浏览器看 `out/zh/nova_menu_zh.html`；
4. 重编译模拟器，`./host/sim0.exe /tmp "!audit"` —— 简体中文那行必须是 `cut 0`；
5. `FLAVOUR=release sh build.sh`（必要时再 `FW=13` / `CARD=1`），把四个卡上文件复制到
   `developer/out/zh/card/` 并重算 `SHA256SUMS.txt`。

---

## 8. 已知限制 / 待办

- **字体已换成 OFL 面**：`tools/zh/fonts/NotoSansSC-Regular.otf`（Noto Sans SC = 思源黑体，SIL OFL 1.1，
  许可证见 `fonts/OFL.txt`，**随仓库一起分发**）。`mkzh.py` / `mkrom.py` 默认就用它；非 OFL 面（任何 Windows 字体）
  必须显式加 `--allow-nonfree` 才肯出图，出来的东西只能本地看。21 px 下它的墨量与 SimHei 相当（150 vs 148 像素/字），
  所以没换 Medium，标题与说明的视觉重量和上一版一致；代价是 zh 块 +3,488 B。
- **安装器路径余 17,660 B**（两档字库 + 未观测字回 21 px 之后；单档时只剩 1,984 B）：每次动代码先看打包报告的
  `spare`，别让它悄悄变成负数。17.6 KB 大约够一百行代码，超出再回到「字库减字 / 代码瘦身」的选择。
- **比 21 px 还大的行会把字放大**：`i18n_zh_cell()` 找不到本档就取最近的档，画面不会缺字，但会糊。已知只有一处：
  胶片装载动画的 `已装载` 走 `F_XL`（ascent 50 → em 43），而 21 px 母版放大 2.05× —— 上机时看得出来的软边就是它。
  要它锐，只有两条路：给这几个字加一档 43 px 母版（`mkzh.py --tiers 43:2,21:4,17:4`，多花约 8 KB），或者把这行的
  字号降到 `F_LG`（em 23，21 px 母版 1.1×，几乎无损，但标题会明显变小）。别的屏只要落在 17/21/23 px 就都是缩小或 1:1。
  任何时候跑一遍 `!em` 再 `--em-check`，都会把“被画得比母版大”的字点名列出来。
- **关于页的 `+ loader v6` 是字面量**：`pages.c` 里 `NOVA_FW_TXT " + loader v6"`，前半段跟随 `-DNOVA_FW`，
  后半段读不到 —— loader 只把 `GX80LDR.BIN` 复制到 `0x800000` 然后跳转，不留下 NOVA 可读的版本号。卡上的 loader
  升级后（v7 之类）要手改这一处，否则「固件」一栏会同时错两半。
- **`zh.txt` 头注释已过期**：还写着"216 px 面板"（实际 `PV_W−28 = 188 px`）和"≤18 汉字"的约定。能按字断行之后
  这条约定可以放宽，但会多耗字库空间，属可选项。
- **S9 菜单未翻译**（`s9menu.c` 排除在 `lang/zh.txt` 之外），且构建默认关掉。要恢复只能放弃中文。
- **真机未验证**：帮助浮层点击、21 px 档汉字在 LCD 上的观感（模拟器已过）。逻辑与打包均已验证。
- **语言要手动选**：`Auto (camera)` 读相机语言字节的代码在 `S9=0` 构建里被编译掉，选「自动」会回落英文。

---

## 9. 文件索引

| 路径 | 作用 |
|---|---|
| `developer/lang/zh.txt` | 唯一译文源（586 条） |
| `developer/lang/en.txt` | 英文源 + 位置注释（键的哈希来源） |
| `developer/tools/zh/fonts/` | 思源黑体 `NotoSansSC-Regular.otf` + `OFL.txt`：构建默认字体，随仓库分发 |
| `developer/tools/zh/mkzh.py` | 打包 `out/NOVALANG.BIN`，兼预算报告；读 `em.txt` 决定每字的档位，`--em-check` 核对 |
| `developer/tools/zh/em.txt` | **每个汉字用哪一档母版**（21 = 会出现在 21 px 及以上；17 = 只在小字里）。加字改字先看这里；**没被任何遍历量到的字一律 21**（猜小了会被放大糊掉），实测到更大的字就再加一档 |
| `developer/tools/zh/review.py` | 生成 `out/zh/nova_menu_zh.{tsv,html}` 对照表 |
| `developer/tools/zh/mkrom.py` | 生成 `src/zh_rom.h`（内置「简体中文」） |
| `developer/src/i18n.c` | 语言表、`tr()`、块解析、`i18n_zh_cell()` |
| `developer/src/gfx.c` | `g_zh_rec()`：7/8 ascent、1:1 与双线性 |
| `developer/src/ui.c` | `ui_wrap()` 字符级断行、行首禁则、`ui_wrap_count()` |
| `developer/src/menu.c` | 预览面板布局（`help_top` / `help_lines` / `choice_rows`）、`T_HELP` 浮层、`preview_lut()` 的 `pv_face()`（LUT 面板字号） |
| `developer/src/pages.c` | 菜单条目表；`NOVA_VERSION`（构建名 `nova-WD-zh v1.0.4`）、`inf_fw()` 的 `NOVA_FW_TXT`（关于页固件版本） |
| `developer/src/fwid.h` | `fwid_detect()`：四个程序字区分 v1.2 / v1.3；`NOVA_FW` 不符即拒绝安装（inert） |
| `developer/host/sim.c` | 模拟器；`!audit` / `!auditall` 审计；`!em` 导出每字实际绘制的最大 em（喂给 `mkzh.py --em-check`） |
| `developer/build.sh` | `S9` / `FW` / `CARD` / `FLAVOUR` 四个开关 |

---

## 10. 翻译约定

- **不译**：品牌与文件名、格式/码率 token（`V-Log L`、`Rec.709`、`Open Gate`）、拼接型句子（如 `" is now Off"`
  必须带前导标点，因为它接在条目名后面）。
- **术语**跟相机自带的简体中文菜单（照片风格、对比度、阴影、高光、白平衡、同步扫描……）。
- 帮助行尽量短（面板 188 px，`F_SM` 下约 18 个汉字一行），但**不必再为省字牺牲原意**——断行已经能做。
- 一条译文 = `英文行` `\n` `= 译文`；`#` 开头是注释，可写"压缩直译"之类的备查说明。
- **加了新字先想档位**：`tools/zh/em.txt` 决定每个字用 21 px 还是 17 px 母版。新字默认 21 px（`mkzh.py` 会列在
  `NEW` 下）——**除明确量到只在 17 px 里出现，否则别往下调**；拿不准就留在 21（+76 B 换“不会被放大”）。
  实测到比 21 还大的行（如装载动画的 `F_XL`，43 px），`mkzh.py --em-check <sim 的 !em 输出>` 会把它点出来，
  那时要么给它加一档母版，要么把那行的字号降下来——两者都比让字被放大 2 倍好。

---

## 11. 上机文件（`developer/out/zh/card/`）

| 文件 | 大小 | SHA256（前 8） |
|---|---|---|
| `GX80LDR.BIN` | 2,008 B | `d43b3d8d`（未变：分派器不含 NOVA 代码） |
| `NOVA12.BIN` | 509,868 B | `da51004e`（v1.0.4，`_end 0x8e5e00`） |
| `NOVA13.BIN` | 510,100 B | `0f26b758`（v1.0.4，`_end 0x8e5e00`） |
| `NOVALANG.BIN` | 318,600 B | `a820d0f6`（未变：本次没有增改英文/中文文案） |

四个一起覆盖到 SD 卡根目录。`NOVALUTS.BIN` / `THEME2UI.BIN` / `THEMEDCW.BIN` / `LUTS\` / `NOVALANG.BIN` 本次未改动。
**行为变更**：刷入后短按 MENU 不再进 S9 风格菜单（S9=0），`界面` 页也少了「菜单风格 / S9 参考线 / S9 选中色」三项。

**装上先看「关于」页**，一屏验证三件事：第一行 `nova-WD-zh v1.0.4`（构建名）、「固件」`1.3 + loader v6`（v1.2
机器上是 `1.2`，由 `-DNOVA_FW` 决定）。若 1.3 机器上「固件」仍显示 `1.2`，说明卡上的 `NOVA13.BIN` 还是修复前
那份（没覆盖成功）—— 装 `NOVA12.BIN` 不可能是这个症状，`fwid_detect()` 在 1.3 上会直接拒绝它，连界面都不给。
第一行是判断“卡上文件到底换没换”的唯一可靠依据：`v1.0.1` 与 `v1.0` 的 `_end` 完全相同，看大小看不出来。
