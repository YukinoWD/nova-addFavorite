# 分支维护：`main` / `zh-cn` / `installer`

> 给执行者（人，或下一次对话）的操作手册。改固件功能先读这一份，按 §4 做。
> 中文技术细节见 [`ZH-CN.zh-CN.md`](ZH-CN.zh-CN.md)，构建与排障见 [`MAINTENANCE.zh-CN.md`](MAINTENANCE.zh-CN.md)，
> 版本规则见 [`VERSIONING.zh-CN.md`](VERSIONING.zh-CN.md)。

## 0. 一句话

`main` 是固件唯一功能源；`zh-cn` 是中文下游，只做「合并 + 本地化」；`installer` 是安装器独立线。
**禁止**在 `zh-cn` 独立实现固件功能，也**禁止**两个目录手工各改一遍；安装器改动不在 `main` / `zh-cn` 上做。

## 1. 拓扑与不变式

| 目录 | 分支 | 角色 | 默认构建 |
|---|---|---|---|
| `D:/Project/Open/nova` | `main` | 固件功能源、英文、S9 菜单开 | `S9=1` |
| `D:/Project/Open/nova-cn` | `zh-cn` | 中文下游、S9 菜单关 | `S9=0` |
| `D:/Project/Open/nova-installer` | `installer` | 安装器 worktree：`app/` + `installer/` + `tools/release/` | Python / .NET |

同步只走 git（`fetch` + `merge`），不要 `cp -r` 或手工搬文件；`out/`、`bin/`、`obj/`、`tmp.*`、`decrypted_*`、
`firmware/` 不进提交。

不变式：

1. `main` 在 `S9=1` 下构建通过。
2. `zh-cn` 在 `S9=0` 下构建通过，`!audit` 简体中文行 `cut 0`。
3. `zh-cn` 相对 `main` 的差异只允许三类：**中文资源**（`lang/zh.txt`、`zh_rom.h`、`tools/zh/*`、字体）、
   **中文排版适配**（字符断行、字号、帮助布局）、**构建默认值**（`S9=0`、`NOVA_VERSION`、`NOVA_FW_TXT`）。
4. `main` / `zh-cn` 上安装器路径**冻结**（§2）。

## 2. `installer` 分支冻结

`main` / `zh-cn` 上以下路径一律不再修改：`app/`、`installer/`、`tools/release/`、`docs/images/installer/`，
安装器文档页（`docs/installation-first-time.md`、`docs/zh/install.md`、README 安装段落）只在 `installer` 分支改。

1. 任何安装器改动 → 去 `D:/Project/Open/nova-installer` 的 `installer` 分支。
2. `installer` 不 merge `main`/`zh-cn` 的固件改动；固件版本变化改 `installer/data/targets.json`。
3. `main`/`zh-cn` 也不要从 `installer` 拉安装器改动。
4. 唯一例外：发现固件侧真 bug（如固件文件名约定变了），作为固件改动提到 `main`，走 §4 正常流程。

后果：`main` 安装器停在英文 1.0，`zh-cn` 停在中文 1.1，两者不再更新；安装器发版说明在 `installer` 分支。

## 3. 护城河（merge 冲突时保留 `zh-cn` 侧）

| 文件 | 必须保留 |
|---|---|
| `developer/build.sh` | `S9=${S9:-0}`；`-DNOVA_NO_S9` 的 case 列表（含 `assets` 以省掉 S9 30 px 字体）；`LIST` 中新增 `.c` |
| `developer/src/assets.c` | `#ifndef NOVA_NO_S9` 包住 `F_S9L` |
| `developer/src/pages.c` | `NOVA_VERSION`（当前 `nova-WD-zh v1.0.6`）、`NOVA_FW_TXT` |
| `developer/src/menu.c` | `help_top` / `help_lines` / `choice_rows`、`T_HELP` 与 `help_pop`、`pv_face()`、`home_tile` |
| `developer/src/ui.c` | `ui_wrap()` 字符级断行与禁则、`ui_wrap_count()` |
| `developer/src/gfx.c` | `g_zh_rec()`、`zh_em`（`ascent*7/8`） |
| `developer/src/i18n.c/.h` | 卡上 `LBLM` 块加载、`i18n_zh_cell()`、`tr()` 回退链 |
| `lang/zh.txt`、`src/zh_rom.h`、`tools/zh/*`、`tools/zh/fonts/*` | 纯新增，**永不删除** |

`lang/en.txt` 是生成物，不手解：删冲突标记后跑 `python gen/mkstrings.py`。

## 4. 标准流程（固件改动）

**先分诊**：碰 `app/` `installer/` `tools/release/` `docs/images/installer/` → 停止，去 `nova-installer`。

### 步骤 1：在 `main` 实现并构建

```sh
cd D:/Project/Open/nova/developer
# 改代码……
python gen/mkstrings.py                      # 新增/修改 UI 字面量必须跑（重写 lang/en.txt）
FLAVOUR=release sh build.sh 2>&1 | grep "^release"
git add -A && git commit -m "<功能>"
```

### 步骤 2：同步到 `zh-cn`

```sh
cd D:/Project/Open/nova-cn
git fetch D:/Project/Open/nova main
git rev-list --count zh-cn..FETCH_HEAD       # 要合几个提交
git merge FETCH_HEAD
git rev-list --count zh-cn..FETCH_HEAD       # 合并后应为 0
```

优先 `merge`（推进 base，减少下次冲突）；只有混入不该进中文分支的提交时才 `cherry-pick`。

### 步骤 3：解冲突

按 §3 守住中文侧：`lang/en.txt` 重新生成；`menu.c`/`ui.c` 接受 `main` 新逻辑再套回中文行数与字号；`pages.c`
条目表照收，只留 `NOVA_VERSION` / `NOVA_FW_TXT`；`build.sh` 逐行核对 `S9=` 默认、`-DNOVA_NO_S9` 列表、`LIST`。

### 步骤 4：中文本地化

| 改动性质 | 要做的事 |
|---|---|
| 不碰 UI 文案 | 无，只构建 |
| 改了英文文案 | `lang/zh.txt` 补条目 → `mkzh.py` → `review.py` → `!audit` |
| 新增汉字 / 改字号 / 改布局 | 上面全部 + `mkrom.py` + 模拟器截图看断行 |
| 只改译文 | 只在 `zh-cn` 改 `lang/zh.txt` |

```sh
cd D:/Project/Open/nova-cn/developer
python tools/zh/mkzh.py --thr 130 | tail -3    # STALE 0、NO GLYPH 0、spare 为正；THIN 基线 3（– › −）
python tools/zh/mkrom.py                       # 只有新汉字进「简体中文」行才需要
python tools/zh/review.py                      # out/zh/nova_menu_zh.html 逐条看
```

译文约定见 `ZH-CN.zh-CN.md` §9：品牌/文件名不译；术语跟相机中文菜单；拼接型句子必须带前导标点。

### 步骤 5：两侧构建与验收

```sh
cd D:/Project/Open/nova/developer && FLAVOUR=release sh build.sh 2>&1 | grep "^release"

cd D:/Project/Open/nova-cn/developer
rm -rf out/v13/tree                            # 改过 src/ 必须先删
FLAVOUR=release sh build.sh 2>&1 | grep "^release"
FW=13 FLAVOUR=release sh build.sh 2>&1 | grep "^release"
FLAVOUR=release CARD=1 sh build.sh 2>&1 | grep -E "^release|^card"
./host/sim0.exe out/x "!audit"                 # 简体中文行 cut 0
```

模拟器编译命令见 `ZH-CN.zh-CN.md` §2。

## 5. 验收清单（交付时逐项回答）

- [ ] `main`：改了哪些文件、`_end`、构建是否通过
- [ ] `zh-cn`：merge/cherry-pick、冲突文件与解法
- [ ] `zh-cn`：`_end` 与余量
- [ ] `lang/zh.txt`：新增条目数；`STALE` / `NO GLYPH` / `THIN` 条数
- [ ] `!audit`：简体中文 `cut 0`
- [ ] 功能在 `S9=0` 下是否可见（入口只在 S9 菜单里要说明「中文构建无入口」）
- [ ] 是否触碰 `app/` / `installer/` / `tools/release/`（应为否）

## 6. 空间预算

`arena = 0x90a800 − _end`（硬上限）。中文包 **134,480 B**；当前数据见 `ZH-CN.zh-CN.md` §5：
zh-cn `NOVA.BIN` 余 **15,536 B**，payload 余 **63,152–63,664 B**；`main` release `NOVA.BIN` 余量 **0 B**
（`_end 0x90a800`，新代码需 `minsize` 或腾空间）。别按代码字节数估余量，段对齐会让 `_end` 跳 512。
`S9=1` 与中文包争同一段 RAM，实测不可兼得。

## 7. 红线

1. 不在 `zh-cn` 实现只有中文分支才有的固件功能。
2. 不在 `main` / `zh-cn` 改安装器（§2）。
3. 不为过构建删字库字形、砍功能、放宽预算——先报缺口。
4. 不提交 `out/`、`bin/`、`obj/`、`tmp.*`、`decrypted_*`、`firmware/`。
5. 不手改 `lang/en.txt`。
6. 不让 `zh-cn` 落后 `main` 超过 10 个提交。

## 8. 故障速查

| 症状 | 原因 | 处理 |
|---|---|---|
| `mkzh.py` 报 `STALE n` | 英文原文变了，zh 键失效 | 按英文重新配对 `= 译文` |
| `NO GLYPH n` | 译文字不在字库 | 确认字体覆盖，重跑 `mkzh.py` |
| `THIN n` > 3 | 新字符太细 | 换字或调整，保持基线 3 |
| `spare` 为负 / `NOVA.BIN` 超 `0x90a800` | 超预算 | 见 §6，先报缺口再决定 |
| 中文界面整行英文 | 文案没走 `tr()` 或没进 `zh.txt` | 查 `review.py` 中文为空的行 |
| 帮助行被省略号截断 | `ui_wrap()` 被 `main` 覆盖或文案超长 | 跑 `!audit`，恢复字符断行 |
| `FW=13` 仍是上一轮源码 | 没删 `out/v13/tree` | 删除后重构建 |
| test 版 `NOVA.BIN` 装不下 | 已知限制 | 真机用 release，别修 |

## 9. 一句话提示词

- **日常改功能**：`按 developer/BRANCHES.zh-CN.md 在 main 和 zh-cn 上完成：<功能>。先 main 改完构建，再 merge 到 zh-cn，守住护城河，补 lang/zh.txt 与字库，两侧构建 + !audit cut 0，按 §5 报 _end 与 spare。`
- **只改译文**：`只改 zh-cn 中文文案：<条目>。改 lang/zh.txt → mkzh.py --thr 130（STALE/NO GLYPH 0）→ review.py → 模拟器 !audit cut 0 → release 构建报 _end/spare。不动 src/ 排版代码。`
- **出卡上文件**：`在 zh-cn 出卡上文件：NOVA12.BIN / NOVA13.BIN / GX80LDR.BIN / NOVALANG.BIN。确认 _end < 0x90a800、spare > 0 后拷到 out/zh/card/ 并重算 SHA256SUMS.txt，报每个文件大小与 SHA256 前 8 位。`
