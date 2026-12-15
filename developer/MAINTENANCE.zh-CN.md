# NOVA 维护手册：构建、改代码与排障

> 适用：`main` 与 `zh-cn` 的固件代码维护。分支流程先读 [`BRANCHES.zh-CN.md`](BRANCHES.zh-CN.md)，中文细节见
> [`ZH-CN.zh-CN.md`](ZH-CN.zh-CN.md)，版本规则见 [`VERSIONING.zh-CN.md`](VERSIONING.zh-CN.md)。行号会漂移，**以函数名为准**。
> 硬约束：NOVA 只在 RAM 运行，**绝不写 flash / EEPROM**；每个补丁先校验原始字节，不确定就拒绝。

## 一、构建与模拟器

```sh
cd developer
FLAVOUR=release sh build.sh                  # out/NOVA.BIN + out/GX80LDR_nova.BIN（默认 v1.2）
rm -rf out/v13/tree                          # 改过 src/ 必须先删，mkv13 只在这棵副本里构建
FW=13 FLAVOUR=release sh build.sh            # out/v13/；REFUSE 必须为 0
FLAVOUR=release CARD=1 sh build.sh           # out/card/{GX80LDR.BIN,NOVA12.BIN,NOVA13.BIN}
```

- 构建脚本链接后会检查 `_end`，超 `0x90a800` 直接失败。
- `S9=1` 与 `zh-cn` 中文包争同一段 RAM，中文分支默认 `S9=0`。
- `filmdb.c` / `assets.c` / `looks.c` 等是生成物且已提交；改了 `looks.c` 需重跑 `gen/mkfilms.py`。
- 宿主机模拟器命令与截图脚本见 `ZH-CN.zh-CN.md` §2；设置容器宿主机测试 `host/simtest.c`（`!sav` / `!cfg` / `!migr`）。

## 二、改代码标准步

### 2.1 加一个设置项

1. `src/feat.h` 的 `cfg` 加字段（写清合法范围）；
2. `src/feat.c` 的 `CFG_ITEMS` 加 `X(name,min,max)`（序列化/解析/默认值自动覆盖）；
3. `src/feat.c` 默认值区显式赋初值；
4. `src/pages.c` 加 item 行、选项表、说明文字；
5. 有互斥/依赖约束时在**解析之后**做归一化（不能只靠 UI 限制，用户可能手改 `NOVA.SAV`）。

改完检查 `test/natm/*.py` 是否有引用字段名。新增 UI 文案必须走 `tr()` 并跑 `gen/mkstrings.py`。

### 2.2 往列表里加行/分组

- 列表由 `build_lut()` / `build_home()` 等每次重建数组（`lr_kind[]`、`lr_val[]`、`L.h[]`、`L.y[]`），最后必须调
  `list_layout()`。
- `L.h[i]` 要给对（`HDR_H` / `LROW_H` / `ROW_H`），否则滚动上限和命中区一起错。
- 分组头：`-3` 收藏组、`-2` 内置分隔、`>=0` 真实分组；`MAXR - 1` 是硬上限，插入循环必须判 `nlr < MAXR - 1`。
- 重建后若光标要指向某行，必须重新定位，并同步 `L.scroll.x` / `L.hl.x`。

### 2.3 已踩过的坑

| 症状 | 原因 | 做法 |
|---|---|---|
| 长列表翻到底抽搐卡死 | 16.16 弹簧积分在 32 位溢出 | `spring_step()` 开头先钳位移（±2^27）与速度（±2^30） |
| 最后一行被切一截 | `list_show()` 用了上一帧的 `L.vis` | 视口取 `LIST_H` 并写回 `L.vis` |
| 设置项互斥不生效 | 只有 picker 路径校验，≤3 项的行直接 `change()` | 两条提交路径（`change()` 与 `pick_apply()`）都校验 |
| 中文帮助行被截 / 切词 | `ui_wrap()` 只按空格分词 | 字符级断行 + 行首禁则 + “、”优先断行，跑 `!audit` |
| 收藏后列表跳顶部 | 重建后按 `lr_val` 找第一个匹配，收藏组副本在最前 | 一个值可能对应多行，按位置挑 |
| 主页卡片文字压线 | 卡片高度与字号不固定 | 用 `g_textb_cfit` 自适应 |
| 模拟器启动即崩 | `hoststub.c` 缺 CRC 等桩 | 补桩后再查别的 |
| 中文行静默变英文 | 改了英文原文，zh 的哈希键失效 | `mkzh.py` 看的 `STALE` 必须修 |

## 三、空间预算

| 项 | 值 |
|---|---|
| 硬上限 / 暖重启日志 | `0x90a800`（链接超限即失败） |
| main release `NOVA.BIN` | 642,392 B，`_end 0x90a800`，余量 **0 B** |
| main release payload | 643,720 B，`_end 0x8fec00` |
| zh-cn 中文包 | 134,480 B（21/17 两档，Noto Sans SC） |
| zh-cn `NOVA.BIN` v1.2 / v1.3 | 150,016 B arena，装包后余 **15,536 B** |
| zh-cn payload v1.2 / v1.3 | 装包后余 **63,664 / 63,152 B** |

注意：代码只涨两百字节也可能因段对齐让 `_end` 跳 512。省空间顺序：先查 `NOVA_TEST_HOOKS` 是否漏进 release →
合并字符串字面量 → 位图替代数组 → 实在不行再跟用户确认砍功能。实在紧时可用 `__attribute__((minsize))`
（clang 逐函数 `-Os`，main 单容器实现即靠它守住 0x90a800）。

核对命令：

```sh
sh build.sh 2>&1 | grep "^release"
grep " _end$" out/nova.sym out/nova_payload.sym
python tools/zh/mkzh.py --thr 130 | tail -3                # 模拟器 arena（194,560），≠ 安装器余量
python tools/zh/mkzh.py --thr 130 --arena 151040 | grep arena
```

## 四、上机验证清单（模拟器验不了的）

- [ ] 冷启动 5 次：chip "NOVA ready"，关于页版本/固件正确；
- [ ] 设置保存、旧 `NOVA.CFG` 迁移、重置、长时间关机后设置仍在（`NOVA.SAV` 12288 B）；
- [ ] 安全启动（按住 DISP.）与崩溃环断路器（`NOVA.RUN`）；
- [ ] 运行中重新插卡、卡上 `LUTS\*.CUB` 列表；
- [ ] 三键长按分别进 NOVA / 胶片架 / Live LUT；短按不吞原功能；
- [ ] 语言切换、汉字显示、断行与面板不截断；
- [ ] 视频选项（Open gate / 4K 24p / 画质码率）、USB webcam；
- [ ] S9 菜单（`main` 构建）：短按 MENU 打开、长按 MENU 开 NOVA 菜单、改原生设置可保持。

## 五、文档与发布

- 面向用户文档：`README.md`（英）、`README.zh-CN.md`（中）、`docs/features.md` + `docs/zh/features.md`。
- 文案统一英式拼写：`Favourite` / `Favourites`、`colour`。
- 截图来自模拟器，路径 `docs/images/screens/`，PNG 压缩后入库。
- 发布流程见 `tools/release/RELEASING.md`；卡上文件放 `developer/out/zh/card/` 并更新 `SHA256SUMS.txt`。
- 安装器相关（`app/` `installer/` `tools/release/`）在本分支冻结，去 `D:/Project/Open/nova-installer`。
