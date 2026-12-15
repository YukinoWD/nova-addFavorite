# 分支维护：`main` / `zh-cn` / `installer`

> 这份文档是**给执行者读的操作手册**（人，或者下一次对话）。任何"改 NOVA 功能"的任务，先读这一份，按 §4 的顺序做。
> 中文侧的技术背景见 [`ZH-CN.zh-CN.md`](ZH-CN.zh-CN.md)，构建与代码约定见 [`MAINTENANCE.zh-CN.md`](MAINTENANCE.zh-CN.md)。
> 版本升级规则见 [`VERSIONING.zh-CN.md`](VERSIONING.zh-CN.md)（`VERSIONING.md` 为英文原文）。
> 基线：`main@845b3cc` / `zh-cn@d949e84` / `installer@d949e84`，2026-12-13。

---

## 0. 一句话

`main` 是固件唯一的功能源；`zh-cn` 是它的中文下游，只做"合并 + 本地化"；`installer` 是安装器（`app/` + `installer/` + `tools/release/`）的独立开发线。

**禁止**在 `zh-cn` 上独立实现固件功能，也**禁止**两个目录手工各改一遍。

**`installer` 相关的一切改动都不在 `main` / `zh-cn` 上做**——见 §2。

---

## 1. 拓扑

| 目录 | 分支 | 角色 | 默认构建 |
|---|---|---|---|
| `D:/Project/Open/nova` | `main` | 固件开发、英文、S9 菜单**开** | `S9=1` |
| `D:/Project/Open/nova-cn` | `zh-cn` | 固件移植、简体中文、S9 菜单**关** | `S9=0` |
| `D:/Project/Open/nova-installer` | `installer` | **安装器独立线**：`app/` + `installer/` + `tools/release/` | Python / .NET，不构建固件 |

`nova` 与 `nova-cn` 是同一仓库的两个 clone（`origin` = `YukinoWD/nova-addFavorite`，`upstream` = `frxncyyy/nova`）；
`nova-installer` 是 `nova-cn` 的 **git worktree**，共享同一个对象库，不是第三个 clone。

同步只走 git，不要 `cp -r`，不要手工搬文件——那些 `out/`、`bin/`、`obj/`、`tmp.*`、`decrypted_*`、`firmware/` 都不该进提交。

分叉点 `7fde076`。`zh-cn` 在此之上 38 个提交，`main` 1 个；`installer` 从 `zh-cn@d949e84` 切出。

### 不变式

1. 任何提交，`main` 在 `S9=1` 下构建通过。
2. 任何提交，`zh-cn` 在 `S9=0` 下构建通过，且 `!audit` 的简体中文行是 `cut 0`。
3. `zh-cn` 相对 `main` 的差异只允许三类：
   - **中文资源**：`lang/zh.txt`、`src/zh_rom.h`、`tools/zh/*`、字体文件
   - **中文排版适配**：字符级断行、字号选择、帮助区布局
   - **构建默认值**：`S9=0`、`NOVA_VERSION`、`NOVA_FW_TXT`

   出现第四类差异就是漂移。**先修漂移，再谈功能。**
4. `main` 和 `zh-cn` 上**冻结**安装器路径（§2），这两条分支的安装器文件只跟随各自分支的历史，不再演进。

---

## 2. `installer` 分支：安装器已经拆出去

### 为什么拆

`zh-cn` 曾领先 `main` 三批**安装器功能**提交（不是本地化）：

| 提交 | 做了什么 |
|---|---|
| `6bd9990` | installer 1.1：卡上文件名跟随机身 |
| `4e03e1a` | installer 1.1.1：陈旧的 NOVA release 在选择器处被拒，并给出原因 |
| `d949e84` | installer 1.1：按名字取 release，不按 manifest |

它们和固件、中文显示都无关，却只长在 `zh-cn` 上，导致 `main` 的 `installer/`、`app/`、`tools/release/` 落后，
以后 `main` 一动安装器就和 `zh-cn` 正面冲突。现在把它们和历史一起切到 `installer` 分支。

### 冻结范围

`main` 和 `zh-cn` 从 `installer` 切出之后，**以下路径一律不再修改**：

```
app/                    # Avalonia 安装器 GUI（含 SourceHanSansSC 中文字体）
installer/              # Python 引擎、targets.json、tests、project/
tools/release/          # 安装器打包
docs/images/installer/  # 安装器截图
```

安装器的文档页（`docs/installation-first-time.md`、`docs/zh/install.md`、`README*.md` 的安装段落）也只在
`installer` 分支改正文；`main` / `zh-cn` 上的同名文件保留冻结前的样子。

### 规矩

1. 任何安装器改动（功能、文案、targets、截图、打包）→ 去 `D:/Project/Open/nova-installer`，在那里的 `installer` 分支提交。
2. `installer` **不 merge `main`/`zh-cn` 的固件改动**：安装器不编译固件，只依赖 release 包。固件版本变了就改 `installer/data/targets.json`。
3. `installer` 需要新的固件状态/文件名规则时，`installer/data/targets.json` 与 `card.py` 自己维护，不回头改固件源码。
4. 反方向：`main`/`zh-cn` 也**不要**从 `installer` 拉安装器改动。要发安装器就从 `installer` 分支打包。
5. 唯一例外：`installer` 分支发现固件侧真有 bug（例如 `card.py` 依赖的 `NOVA*.BIN` 命名变了），把它作为**固件改动**单独提到 `main`，走 §4 的正常流程，而不是在 `installer` 分支改 `developer/`。

### 后果（接受它）

- `main` 上的安装器停在 `a9cc1b0` 的英文 1.0 版，`zh-cn` 停在 `d949e84` 的中文 1.1 版，两者都不再更新。
- 站点（`site/`）与 README 里的下载链接由各自分支维护；安装器发版说明在 `installer` 分支的 `tools/release/CHANGELOG.md`。

---

## 3. 护城河（merge 时不许被 `main` 覆盖）

`main` 的改动会整片盖过来，下面这些是中文分支的命根子。冲突时**一律保留 `zh-cn` 侧**，再把 `main` 的新逻辑嫁接上去。

| 文件 | 必须保留 |
|---|---|
| `developer/build.sh` | `S9=${S9:-0}`；`-DNOVA_NO_S9` 列表里的 `assets`（省掉 S9 那份 30 px 字体约 7 KiB）；`main` 若新增 `.c` 文件，两边 `LIST` 都要加 |
| `developer/src/assets.c` | `#ifndef NOVA_NO_S9` 包住 `F_S9L` |
| `developer/src/pages.c` | `NOVA_VERSION = "nova-WD-zh v1.0.1"`；`NOVA_FW_TXT`（关于页固件版本跟随 `-DNOVA_FW`） |
| `developer/src/menu.c` | `help_top` / `help_lines` / `choice_rows`、`T_HELP` 与 `help_pop` 浮层、`pv_face()`（LUT 面板字号）、`home_tile`（首页卡片） |
| `developer/src/ui.c` | `ui_wrap()` 的字符级断行与行首禁则、`ui_wrap_count()` |
| `developer/src/gfx.c` | `g_zh_rec()`、`zh_em`（`ascent*7/8`） |
| `developer/src/i18n.c/.h` | 卡上 `LBLM` 块加载、`i18n_zh_cell()`、`tr()` 回退链（先卡上块、再 `zh_rom.h`、最后英文） |
| `developer/lang/zh.txt`、`src/zh_rom.h`、`tools/zh/*`、`tools/zh/fonts/*` | `main` 上没有，纯新增，**永不删除** |

`lang/en.txt` 不在此列——它是生成物，见 §4。

---

## 4. 标准流程（固件）

> **先分诊**：这次改动碰不碰下面任一目录？
> `app/` `installer/` `tools/release/` `docs/images/installer/`
>
> 碰 → **停止**，去 `D:/Project/Open/nova-installer`（`installer` 分支），按 §2 的规矩做，不要走本节。
> 不碰 → 按下面走。

### 步骤 1：在 `main` 上做功能

```sh
cd D:/Project/Open/nova/developer
# 改代码……
python gen/mkstrings.py                 # 新增/修改了 UI 字面量就必须跑：重写 lang/en.txt
FLAVOUR=release sh build.sh 2>&1 | grep "^release"
git add -A && git commit -m "<功能>"
```

`mkstrings.py` 收集 `pages.c g9menu.c menu.c ui.c s9menu.c feat.c fw.c natmenu.c grain.c` 等文件里的字符串字面量。
**新增的 UI 文案必须走 `tr()`**，否则运行时查不到译文，中文界面里那一行永远是英文。

### 步骤 2：同步到 `zh-cn`

```sh
cd D:/Project/Open/nova-cn
git fetch D:/Project/Open/nova main
git rev-list --count zh-cn..FETCH_HEAD   # 这次要合进来几个提交
git merge FETCH_HEAD                     # 常规做法
# 只在"这批提交里有不该进中文分支的东西"时才改用：
# git cherry-pick <sha>
git rev-list --count zh-cn..FETCH_HEAD   # 合并后应为 0
```

优先 `merge`：base 会前进，下次冲突只落在真正重叠的行上。反复 `cherry-pick` 不会推进 base，同一处冲突每次都要重解。

### 步骤 3：解冲突

按 §3 的表守住中文侧。具体到文件：

| 文件 | 怎么解 |
|---|---|
| `developer/lang/en.txt` | **不手解**。删掉冲突标记，跑 `python gen/mkstrings.py` 重新生成（它按当前源码统计，行号注释也会一并更新） |
| `developer/src/menu.c` | 接受 `main` 的布局逻辑，再把中文侧的行数计算与字号选择套回去。`help_pop` 是中文分支新增的浮层状态，`ui_sig()` 里那一项不能丢 |
| `developer/src/ui.c` | 保留字符级断行。`main` 的英文断行位置必须与改动前一致，改完用 `!audit` 对一遍 |
| `developer/src/pages.c` | 条目表按 `main` 走（新增条目照单全收），只保留 `NOVA_VERSION` / `NOVA_FW_TXT` 两处 |
| `developer/src/i18n.c/.h` | `main` 的 8 字形包版本整体不要，保留块加载版本 |
| `developer/build.sh` | 逐行看 `S9=` 默认值、`-DNOVA_NO_S9` 的 case 列表、`LIST`。这三处最容易被整体覆盖 |
| `README*.md`、`docs/*.md` | 结构取 `main`，中文段落取 `zh-cn`；`docs/zh/*` 是中文专属，`main` 的删除不要跟着删 |

### 步骤 4：中文本地化（最容易漏的一步）

先判断这次改动属于哪一种：

| 改动性质 | 要做的事 |
|---|---|
| 不碰 UI 文案（纯逻辑、性能、算法） | 无。只跑构建 |
| 新增/修改了英文文案 | ①`lang/zh.txt` 补条目 ②`mkzh.py` ③`review.py` 对照 ④`!audit` |
| 新增汉字 / 改了字号 / 改了布局 | 上面全部 + ⑤`mkrom.py` ⑥模拟器截图逐页看断行 |
| 只改译文，英文原文不变 | **只在 `zh-cn` 改 `lang/zh.txt`**，`main` 不动 |

译文格式是"英文行 `\n` `= 译文`"，键是英文字符串的 FNV-1a 32 位哈希，所以：

- 改了英文原文 → 旧键失效 → 该行**静默回落英文**。`mkzh.py` 会把这种报成 `STALE`。
- 新增英文→ 在 `review.py` 的对照表里显示为"kept English"，中文列为空。这是漏译的唯一可见信号。

```sh
cd D:/Project/Open/nova-cn/developer
python tools/zh/mkzh.py --thr 130 | tail -3
# 必须：STALE 0、NO GLYPH 0、spare 为正
# THIN 当前基线是 3（– › − 三个符号），新增字符不许再加进这个名单
python tools/zh/mkrom.py                # 只有新汉字进了「简体中文」这行才需要
python tools/zh/review.py               # -> <repo>/out/zh/nova_menu_zh.html，浏览器逐条看
```

译文约定见 `ZH-CN.zh-CN.md` §10：品牌与文件名不译；术语跟相机自带简体中文菜单；拼接型句子（如 `" is now Off"`）必须带前导标点。

### 步骤 5：两侧构建 + 验收

```sh
# main
cd D:/Project/Open/nova/developer && FLAVOUR=release sh build.sh 2>&1 | grep "^release"

# zh-cn
cd D:/Project/Open/nova-cn/developer
rm -rf out/v13/tree                      # 改过 src/ 就必须删；mkv13 只在这棵副本里构建
FLAVOUR=release sh build.sh 2>&1 | grep "^release"
FW=13 FLAVOUR=release sh build.sh
FLAVOUR=release CARD=1 sh build.sh
```

模拟器（真机之外的唯一中文视觉验证手段）：

```sh
cd D:/Project/Open/nova-cn/developer
clang -O2 -w -DCUBE_HOST -DNOVA_TEST_HOOKS -DNOVA_NO_S9 -o host/sim0.exe \
  host/sim.c host/nm_mock.c src/gfx.c src/menu.c src/pages.c src/feat.c src/looks.c \
  src/assets.c src/lut3d.c src/cube.c src/opengate.c src/ui.c src/can.c src/filmdb.c \
  src/lutc.c src/g9menu.c src/i18n.c
./host/sim0.exe out/x "Zl20 T5 D !a"     # Zl20=简体中文 T5=界面页 !a=存图
./host/sim0.exe out/x "!audit"           # 简体中文那行必须是 cut 0
```

---

## 5. 验收清单

交付时逐项回答，缺一项算没做完：

- [ ] `main`：改了哪些文件、`_end`、构建是否通过
- [ ] `zh-cn`：merge 还是 cherry-pick、冲突文件、每处怎么解的
- [ ] `zh-cn`：`_end` 与余量（见 §6）
- [ ] `lang/zh.txt`：新增条目数；`STALE` / `NO GLYPH` / `THIN` 各几条
- [ ] `!audit`：简体中文 `cut 0`
- [ ] 这个功能在 `S9=0`（中文构建）里是否可见；如果入口在 S9 菜单里，明确说明"中文构建无入口"
- [ ] 是否触碰 `app/` / `installer/` / `tools/release/`（应为**否**；若是，说明为什么没去 `nova-installer`）

---

## 6. 空间预算（改代码前必看）

`arena = 0x90a800 − _end`，`0x90a800` 是暖重启日志的硬上限。中文包 **148,544 B**（思源黑体，21 px / 4 bpp 单档）。

| 产物 | `_end` | arena | 装包后余量 |
|---|---|---|---|
| payload v1.2 / v1.3 | `0x8da000` | 198,656 | **50,112** |
| `NOVA.BIN` v1.2（安装器路径） | `0x8e5a00` | 151,040 | **2,496** |
| `NOVA.BIN` v1.3 | `0x8e5c00` | 150,528 | **1,984** |
| test `NOVA.BIN` | `0x8e7400` | 144,384 | **−4,160（装不下）** |

- 只剩 2 KiB 上下，**十几行代码就能顶穿**。
- 别按代码字节数估余量：`+232 B` 的代码曾让 `_end` 跳了 512（段对齐）。
- 顶穿时**不要**擅自删字形或砍功能，先报缺口再决定。

```sh
sh build.sh 2>&1 | grep "^release"                  # 只有这一行同时给 NOVA.BIN 与 payload 的 _end
grep " _end$" out/nova.sym out/nova_payload.sym     # 逐个产物，十六进制
python tools/zh/mkzh.py --thr 130 | tail -3         # 这里的 arena 是模拟器 payload 的 194,560，≠ 安装器余量
```

`S9=1` 与中文包争同一段 RAM，实测不可兼得：S9=1 时 payload `_end = 0x8ffa00`，arena 只剩 44,544，中文包差 99,960 B；`NOVA.BIN` 直接超上限 3,584 B 链接失败。

---

## 7. 红线

1. 不在 `zh-cn` 上实现"只有中文分支才有"的固件功能改动。
2. 不在 `main` / `zh-cn` 上改安装器（§2 的冻结范围），安装器改动只去 `nova-installer`。
3. 不为过构建而删字库字形、砍功能、放宽预算。
4. 不把 `out/`、`bin/`、`obj/`、`tmp.*`、`decrypted_*`、`firmware/` 带进提交。
5. 不手改 `lang/en.txt`。
6. 不让 `zh-cn` 落后 `main` 超过 10 个提交——攒着不合并，最后一定是一次大冲突。

---

## 8. 故障速查

| 症状 | 原因 | 处理 |
|---|---|---|
| `mkzh.py` 报 `STALE n` | 英文原文改了，`zh.txt` 的键还是旧的 | 按报出的英文重新配对，补 `= 译文`；这是漏译，不是警告 |
| `NO GLYPH n` | 译文字符不在字库里 | 该字会在屏上画成 `?`；确认字体覆盖，重跑 `mkzh.py` |
| `THIN n` | 笔画在最细档位墨量 ≤12 像素 | 小字号下可能糊。基线是 3（`– › −`），n 变大说明新字符太细 |
| `spare` 为负 | 中文包超过 arena | 见 §6，先报缺口 |
| `NOVA.BIN` 链接超 `0x90a800` | 同上，但已经装不下 | 同上 |
| 中文界面里整行是英文 | 新文案没走 `tr()`，或没进 `zh.txt` | 查 `review.py` 对照表里中文为空的行 |
| 帮助行被省略号截断 | `ui_wrap()` 被 `main` 版覆盖，或新文案超长 | 跑 `!audit`，恢复字符级断行 |
| `FW=13` 用的还是上一轮源码 | 没删 `out/v13/tree` | `rm -rf out/v13/tree` 再构建 |
| test 版 `NOVA.BIN` 装不下 | 已知限制，换字体后一直如此 | 真机测试用 release 版，别修 |

---

## 9. 命令速查

```sh
# 落后多少
cd D:/Project/Open/nova-cn && git fetch D:/Project/Open/nova main && git rev-list --count zh-cn..FETCH_HEAD

# 只看源码层差异（判断有没有漂移）
git diff --stat zh-cn main -- developer/src developer/lang developer/build.sh

# 分支与工作目录
git branch -vv                                  # installer 应与 zh-cn 同点或其后
git worktree list                               # nova-cn / nova-installer 都应在列表里

# 生成物
python gen/mkstrings.py                  # main 与 zh-cn 都要（en.txt 是生成物）
python tools/zh/mkzh.py --thr 130        # out/NOVALANG.BIN + 预算报告
python tools/zh/mkrom.py                 # src/zh_rom.h
python tools/zh/review.py                # <repo>/out/zh/nova_menu_zh.html
```

---

## 10. 一句话调用（给对话用的提示词）

**日常改功能：**

```
按 developer/BRANCHES.zh-CN.md 在 main 和 zh-cn 上完成：<功能描述>。
先 main 改完并构建，再 merge 到 zh-cn，守住护城河，补 lang/zh.txt 与字库，
两侧构建 + !audit cut 0，最后按 §5 清单报告，含 _end 与 spare。
```

**只改译文：**

```
只改 zh-cn 的中文文案：<改哪几条>。改 lang/zh.txt → mkzh.py --thr 130（STALE/NO GLYPH 必须 0）
→ review.py 看对照表 → 重编模拟器跑 !audit 必须 cut 0 → FLAVOUR=release 构建报 _end 和 spare。
不动 src/ 里的任何排版代码。
```

**首次追平 / 大版本对齐：**

```
按 developer/BRANCHES.zh-CN.md 把 zh-cn 追平到 main，落后提交数降到 0。
分三批，一批一提交：(1) lang/tools 之外的非 UI 代码 (2) menu.c + ui.c + gfx.c 的排版层
(3) pages.c 条目表 + build.sh。每批双方构建通过。不做新功能，只对齐。
```

**出卡上文件：**

```
在 zh-cn 出卡上文件：NOVA12.BIN / NOVA13.BIN / GX80LDR.BIN / NOVALANG.BIN。
先确认 _end 未超 0x90a800、spare 为正，再拷到 developer/out/zh/card/ 重算 SHA256SUMS.txt，
逐项报大小与 SHA256 前 8 位，并说明哪个产物余量最紧。
```

**安装器改动（只在 `installer` 分支）：**

```
cd D:/Project/Open/nova-installer（分支 installer），只改 app/ installer/ tools/release/。
不要碰 developer/、lang/；不要 merge main/zh-cn 的固件改动。
改完跑 python -m pytest installer/tests -q 与 python -m gx80inst wizard --dry-run，
报改了哪些文件、测试结果、CHANGELOG 条目。要发版就从这里打包。
```
