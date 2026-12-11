# NOVA 维护手册：本次改动记录与修改指南

> 适用：本仓库 `main`（提交 `7fde076`），固件 v1.2 / v1.3 双版本
> 面向：后续接手这个仓库的人——包括三个月后已经忘掉细节的自己
> 行号会随改动漂移，**以函数名为准**；文中行号只是当前快照

---

## 一、这一轮到底做了什么

四件事，按重要性排：

1. **胶片与 LUT 收藏** —— 胶片架加 `FAV` 栏、LUT 面板加 `FAVOURITES` 组，Fn1 或点按钮切换。
2. **一键直达** —— Interface 里新增 `Open Film with` / `Open LUT with`，长按指定键直接进胶片架或 Live LUT。
3. **两个 bug 修复** —— 主页胶片卡底部提示穿框；Live LUT 长列表翻到底会上下抽搐并卡死。
4. **文档** —— 中英文 README / features / using-nova，配 5 张模拟器截图。

技术上真正难的是两件事，其余都是顺着它们长出来的：

- **空间只剩 1 KB**（`_end 0x90a400`，热重启日志在 `0x90a800`），每加一个字符串都要算账；
- **列表是自己写的定点弹簧引擎**（`spring_step`），不是系统控件，溢出、陈旧视口这类问题都得自己扛。

---

## 二、改动清单

| 文件 | 位置 | 改了什么 | 作用 |
|---|---|---|---|
| `src/feat.h` | `cfg` 结构 | 新增 `int open_nova, open_film, open_lut;` | 记录三个键分别打开什么；`open_nova` 是 0..2（MENU/DISP/Fn1），另两个 0=Off、1..3=键 |
| `src/feat.h` | `lfv_*` 声明区 | 新增 `LFV_MAX 16` 与卡上 LUT 名字表 | 卡上 LUT 按名称收藏的存储定义 |
| `src/feat.c` | `CFG_ITEMS` | 加入 `X(open_nova,0,2) X(open_film,0,3) X(open_lut,0,3)` | 让三项自动进 NOVA.CFG 的序列化/解析 |
| `src/feat.c` | 约 1224 行 | `cfg.open_nova = 0;` | 默认按住 MENU；NOVA 必须留一条进门路，所以**没有 Off** |
| `src/feat.c` | 约 1366 行 | 兼容旧键名 `open_combo` | 老配置升级后不丢设置 |
| `src/feat.c` | 约 1385 行 | 解析后归一：与 `open_nova` 撞键的 `open_film`/`open_lut` 清零 | 配置文件被手改过也不会出现一键两用 |
| `src/feat.c` | `lfv_pack` / `lfv_find` / `lfv_live` / `lfv_gone` | 名字表的去空、去重、补档、判存活 | 卡上 LUT 收藏的全部逻辑；文件变小可读 |
| `src/feat.c` | `feat_lut_fav` / `_count` / `_set` | 对外 API | 内置 LUT 走位图，卡上 LUT 走名字表，调用方不必区分 |
| `src/feat.c` | `feat_film_fav_*` | 胶片收藏（下标位图） | 胶片库顺序稳定，下标就够 |
| `src/menu.c` | `shelf_enter` | 无胶片加载时，收藏夹有片就落 `SH_FAV`，否则 `SH_COLOUR` | 打开胶片架的第一步就在"最可能想选的那一类" |
| `src/menu.c` | `fav_button` | 统一收藏按钮的绘制 | 详情页（`Fav`）与 LUT 面板（`Favourite`）共用一套高亮语义 |
| `src/menu.c` | `build_lut` | 原卡片组之前插入 `LR_HEADER(-3)` 收藏组 | 收藏项排最上面，与原有分组并存 |
| `src/menu.c` | `lut_in_fav` / `lut_fav_toggle` | 收藏切换 + 行/滚动重定位 | **不再跳到收藏组**，光标停在原行 |
| `src/menu.c` | `lrow` | `g == -3` 时画标题 + 竖条 | 收藏组的视觉标识 |
| `src/menu.c` | `preview_lut` | 提示压成一行；色盘下方加 `Favourite` 按钮（132×44，热区 144×56） | 触摸用户不必记 Fn1 |
| `src/menu.c` | `open_key` / `open_deny` / `open_yield` | 三行键分配的互斥与抢占 | 一键一职；NOVA 优先级最高 |
| `src/menu.c` | `change` | IT_CHOICE 逐项试 `open_deny` | 修掉"≤3 项的行绕过 picker 直接改值"导致互斥失效 |
| `src/menu.c` | `pick_apply` | 同样调 `open_yield` | picker 的提交路径也不能漏 |
| `src/menu.c` | `key_detail` | 上=左、下=右 | 详情页按钮行方向修正 |
| `src/menu.c` | `film_card` + `FT_H` | 96→90，说明行改用 `g_textb_cfit`，按钮 y 改 `ch+14` | 提示不再穿过卡片边框 |
| `src/menu.c` | `list_show` | 视口用 `LIST_H` 而非 `L.vis` | 修掉最后一行被切 36 px |
| `src/ui.c` | `spring_step` | 位移钳 ±2^27、速度钳 ±2^30 | 修掉长列表跳转"抽搐并卡死" |
| `src/fw.c` | `COMBO_KEY` / `combo_key` / 队列码 | `0x80000000/1/2/3` → menu_open / classic / open_at(1) / open_at(2) | 长按识别后把"要开哪一屏"带进 UI 任务 |
| `src/pages.c` | `COMBO[]` / `COMBO_N[]` / 三行 item | 新增两行，NOVA 行无 Off | Interface 页的实际界面 |
| `host/sim.c` | 脚本指令 | 加 `f1`/`f2` 直达、列表状态打印 | 模拟器能直接跳到要测的页面 |
| `test/natm/test_s9handover.py` | 断言字段 | `open_combo` → `open_nova` | 跟随字段改名 |

---

## 三、七处关键实现

### 1. 收藏为什么有两套存储

| 对象 | 存什么 | 存在哪 | 为什么 |
|---|---|---|---|
| 内置 LUT | 下标位图 | `lutfav_bits[32]`（u16 数组，一 bit 一个） | 内置表编译进固件，顺序永远不变 |
| 卡上 LUT | **文件名字符串** | `lfv_name[16][20]` | 卡上的列表会随增删 `.cube`、换卡整体漂移，下标第二天就指错人 |
| 胶片 | 下标位图 | 胶片收藏位图 | 胶片库顺序由固件与卡上数据决定，稳定 |

名字匹配用 19 字符、大小写不敏感（`name19`）。存的是**显示名**，不是路径。

三个边界处理值得记住：

- **名字不在卡上了**：`feat_lut_fav()` 返回 0，`feat_lut_fav_count()` 也不计。收藏位留着，卡插回来就自动恢复——这是"拔卡不丢设置"的关键。
- **16 槽满了**：`lfv_gone()` 找第一个已失效的槽复用；一个都找不到才返回 0，由调用方 toast `Favourites are full`。**绝不静默丢弃**。
- **NOVA.CFG 里出现空行或重名**：`lfv_pack()` 在解析后跑一遍，压紧数组。

### 2. 收藏组和 FAV 栏是"并存"，不是"搬家"

这是用户明确要的：LUT 收藏项既出现在顶部 `FAVOURITES` 组，也留在原分组里。理由很实际——从原分组浏览时，能立刻看出"这个我收过"，不用跳上去确认。

代价是同一个 LUT 在列表里有两行，`lr_val[]` 会出现重复值。**任何"按 `lr_val` 找行"的代码都必须意识到这点**，否则会选中错的那一份（`lut_fav_toggle` 踩过，见下）。

### 3. 收藏不跳分组：三步

旧实现的问题：`build_lut()` 重建后按 `lr_val == i` 找**第一个**匹配行。收藏组的副本排在最前，所以一收藏就跳到顶部；取消时又被 `list_show()` 拉回去。

现在的顺序是：

1. **重建前**记下 `old`（旧选中行）、`oldy = L.y[old]`、`was_fav`（向上找最近的分组头是不是 -3）、`sc = L.scroll_to`。
2. **重建后**按场景选行：
   - 收藏：取 `r >= old` 的第一个匹配 → 原组那份（插入点在它上面）；
   - 从原组取消：取 `r <= old` 的最后一个匹配 → 原组那份；
   - 在收藏组那行上取消（该行被删）：停在原槽位，再向下跳过标题行。
3. **滚动补偿**：`t = (on || !was_fav) ? sc + (L.y[tgt] - oldy) : sc`，clamp 后**直接 snap**（`scroll.x = t << 16; v = 0`），不走弹簧动画。行被删、没有同行可跟时滚动**完全不动**。

实测：原组收藏 `scroll 161 → 290`（+128 = 收藏组头 44 + 行高 84），选中行屏幕位置不变；收藏组内取消 `258 → 258`。

`hl` / `hlh` 两个高亮弹簧也要一起 snap，否则高亮框会从旧位置飞过来。

### 4. 收藏按钮只有一个实现

`fav_button(x, y, w, h, on, focused, pressed, label)`：

- `on`：`C_ACCENT` 描边 + `C_ACCENT2` 实心 + 白字；
- 未收藏：透明底 + `C_TEXT3` 字；
- 两处调用只差 label 与尺寸（详情页传 `Fav`，LUT 面板传 `Favourite`）。

**一致的是语义而不是像素**：收藏了就是实心琥珀，没收藏就是灰字，两页看起来是同一个按钮。

LUT 面板的按钮放在色盘正下方居中，132×44，热区 144×56（比视觉大一圈，手指好按）。注意它**不受 `touch_mode` 限制**：按键模式下按 Fn1 是切换收藏，按钮仍要显示当前状态。

### 5. 一键直达：一个字段三个值

- `open_nova`：0/1/2 = MENU/DISP/Fn1，**永远有值，没有 Off**（否则进不去 NOVA）。
- `open_film` / `open_lut`：0 = Off，1..3 = MENU/DISP/Fn1。

`fw.c` 里 `COMBO_KEY[4] = {0, K_MENU, K_DISP, K_FN1}`，`combo_key()` 把行值翻成键码。守护任务里：

```c
u32 ck = combo_key(cfg.open_nova + 1), ckf = combo_key(cfg.open_film), ckl = combo_key(cfg.open_lut);
```

`hold_key` / `hold_cmd` 记这一轮按住的是哪个键、该开哪一屏，长按阈值到了就 `q_push(OP_FILM/OP_LUT/OP_NOVA)`；UI 任务里 `0x80000002 → menu_open_at(1)`、`0x80000003 → menu_open_at(2)` 强制以 classic 布局打开对应页。

`menu_open_at()` 是给这个功能新开的口子：**普通打开走 home，直达走目标页**，两者不能互相污染。

### 6. 互斥必须改两个入口（这是本轮最隐蔽的 bug）

设置页有两种改值方式：

- 长按/点按 → 弹 **picker sheet** → 提交走 `pick_apply()`；
- 直接按键左右循环 → 走 `change()`。

第一版只在 `pick_apply()` 里做互斥检查，结果 **≤3 项的行**（正是这三行）在 `activate()` 里直接调 `change()`、根本不弹 picker，互斥从未生效——改 `Open NOVA with` 后，Film/LUT 仍指着同一个键，长按行为随机。

修法：`change()` 的 `IT_CHOICE` 分支逐项试 `open_deny()`，跳过被占的项；`pick_apply()` 同样调 `open_yield()`。

优先级规则写死在 `open_deny()` 里：**NOVA 可以抢别人的键**（对手行置 0 并 toast `Open Film with is now Off`），**Film/LUT 不能抢 NOVA 的**（返回 `In use by Open NOVA with`）。

> 教训：在这个项目里，"改一个设置项"从来不是改一处。任何校验都要问一句"另一条提交路径也管吗"。

### 7. 弹簧为什么会"抽搐"

`spring_step()` 用 16.16 定点，速度存在 `int` 里。原来的积分：

```c
long long a  = ((w2 * (target - s->x)) >> 20) - ((dmp * s->v) >> 10);
long long dv = (a * hk) >> 16;      /* 跨几千像素时这一项溢出 int32 */
s->v += (int)dv;
```

列表总高约 29,346 px（真实 LUT 包、16.16 定点即约 `1.92e9`），跳到末尾时 `target - s->x` 是几千万，加速度项直接越过 int32 → 速度绕成负数或 0 → 弹簧停在半路，看起来就是"抽搐几下然后不动"。可复现阈值约 5,000 px。

现在在函数开头先钳位移：

```c
if ((long long)target - s->x >  (1 << 27)) { s->x = target -  (1 << 27); s->v = 0; }
else if ((long long)target - s->x < -(1 << 27)) { s->x = target + (1 << 27); s->v = 0; }
```

`2^27 / 65536 = 2048 px`。超过 2048 px 的跳转直接从"目标前 2048 px"起步——那么这个截断在视觉上不可见，同时任何真实弹簧都不会离目标 2048 px 以上（手感阈值远小于此）。另外 `dv` 仍保留 ±2^30 的速度钳位作第二道保险。

### 8. `list_show` 的视口不能用陈旧值

`L.vis` 是上一帧算出来的可视高度：触摸时 388 px，按键时 352 px（底部提示行占了 36 px）。`list_show()` 拿它算滚动上限，于是"按键进入列表"时最后一行被切掉 36 px，看起来像少了一行。

现在直接取 `LIST_H` 并同步写回 `L.vis`：

```c
int vis = LIST_H; L.vis = vis;
```

---

## 四、维护指南

### 4.1 加一个设置项（标准五步）

1. `src/feat.h`：往 `cfg` 结构加字段，写清合法范围注释。
2. `src/feat.c` 的 `CFG_ITEMS`：加 `X(名字, 最小, 最大)`。**只加这一行，序列化/解析/默认值就都有了**（X 宏展开）。
3. `src/feat.c` 的默认值区（约 1220 行）：显式赋初值，别依赖零初始化——零值往往有语义。
4. `src/pages.c`：在对应页的 `item` 数组加一行，填好 `&cfg.xxx`、选项表、`N(...)` 和说明文字（说明文字会显示在右侧详情栏，也会被搜索命中）。
5. 如果值之间有约束（互斥、依赖），在**解析之后**写归一化代码（参考 1385 行），而不是只在 UI 里限制——用户可能手改 NOVA.CFG。

改完记得：`test/natm/*.py` 里可能有断言引用字段名。

### 4.2 往列表里加行/加分组

- 列表不是通用控件，是 `build_lut()` / `build_home()` 之类每次重建的**数组**：`lr_kind[]`、`lr_val[]`、`L.h[]`、`L.y[]`，最后必须调 `list_layout(nlr, ...)`。
- `L.h[i]` 要给对：`HDR_H`（标题）/ `LROW_H`（LUT 行）/ `ROW_H`（滑块行）。给错会让滚动上限和命中区一起错。
- 分组头用负数表示：`-3` 收藏组、`-2` 内置分隔、`>= 0` 真实分组。**新加分组别复用这些值**。
- `MAXR - 1` 是硬上限，插入循环里一定要有 `nlr < MAXR - 1` 判断，否则满卡 + 收藏组会写穿数组。
- 建完列表后如果光标要指向某一行，必须重新定位（行号会因为插入整体平移），并同步 `L.scroll.x` 与 `L.hl.x`。

### 4.3 空间预算

| 项 | 值 |
|---|---|
| payload 起点 | `0x800000` |
| 热重启日志 | `0x90a800` —— **超出即覆盖日志，相机热重启会挂** |
| 当前 v1.2 release | 641,468 B，`_end 0x90a400` |
| 剩余 | **1,024 B** |

这条线是整个项目最硬的约束，比任何功能都优先。省空间的顺序建议：

1. 先看 `NOVA_TEST_HOOKS` 包住的调试函数有没有漏进 release；
2. 合并重复字符串字面量（toast 文案、标签）；
3. 能用位图就别用数组（本轮卡上 LUT 名字表 16×20 B 是刻意压过的）；
4. 实在不行才砍功能，并**先跟用户确认**——不要自己决定删哪个。

构建脚本会在链接后检查 `_end`，超了会直接报错退出，不会悄悄出一个坏固件。

### 4.4 构建命令

```sh
# v1.2 release（默认打的就是这个）
FLAVOUR=release sh build.sh

# v1.3 release（需要先有 1.3 的固件工作区做地址重定位）
FW=13 FLAVOUR=release sh build.sh

# 双固件卡包（GX80LDR.BIN + NOVA12.BIN + NOVA13.BIN）
FLAVOUR=release CARD=1 sh build.sh
```

产物：

- `out/v13/GX80LDR_nova.BIN` → 拷成 `out/card/NOVA13.BIN`（`CARD=1` 不总是自动同步，要手动确认 `md5sum`）
- `out/card/` 三个文件就是要拷到卡上的东西

v1.3 的重定位由 `tools/port13/mkv13.py` 做，正常一次改写 704 条，**REFUSE 必须为 0**；出现 REFUSE 说明有指令没法安全搬家，别忽略。

### 4.5 host 模拟器（改完必跑）

固件刷一次有风险，模拟器能在 PC 上看到同一份菜单代码的真实像素。

```sh
cd developer

# 1) 去掉一条 ARM 屏障指令，生成 host 版本
sed 's/__asm volatile("dmb ish" ::: "memory");/\/* dmb: host *\//' src/feat.c > out/host/feat_host.c

# 2) 编译（必须带 NOVA_TEST_HOOKS，否则没有 f1/f2 直达和 A 打印）
clang -O2 -w -DCUBE_HOST -DNOVA_TEST -DNOVA_TEST_HOOKS -Isrc -Ihost \
  -o out/host/sim.exe host/sim.c host/nm_mock.c src/gfx.c src/menu.c src/pages.c \
  out/host/feat_host.c src/looks.c src/assets.c src/lut3d.c src/cube.c src/opengate.c \
  src/ui.c src/can.c src/filmdb.c src/lutc.c src/g9menu.c src/s9menu.c src/i18n.c \
  out/host/hoststub.c -Wl,/force:unresolved
```

**三个坑**：

1. `out/host/hoststub.c` 必须提供 `g9cs_current_crc()`、`g9cs_file_crc()`、`int c24_fix_extra;`，缺一个就 segfault，且崩溃点离真正原因很远。
2. `feat_host.c` 是**每次改 `feat.c` 后都要重新生成**的中间产物（git 忽略），忘了重生成会测到旧代码。
3. 加了新符号却忘了补 stub 时，链接错误只会列 `undefined symbol`，用 `grep -o "undefined symbol: [a-z0-9_]*"` 一次性看全。

脚本指令（`sim.exe <工作目录> "<指令串>"`）：

| 指令 | 作用 |
|---|---|
| `b<n>` | 等 n 帧，给动画和弹簧收敛 |
| `f1` / `f2` | 直接打开胶片架 / Live LUT（`menu_open_at`） |
| `T<x>` | 切到第 x 个 tab（`T5` = Interface） |
| `K80000` / `K100` | 按键：Fn1 / PLAY |
| `U` `D` `L` `R` | 方向键 |
| `S` | SET / MENU，进入或确认 |
| `t<x>,<y>` | 触摸点 |
| `M0` / `M1` | 切按键 / 触摸模式 |
| `A` | 打印列表状态（选中行、行数、滚动）——**断言滚动行为的唯一手段** |
| `@name` | 存截图，**输出是 `.ppm`** |
| `W` | 存配置到 NOVA.CFG |

截图转 PNG：

```python
from PIL import Image
Image.open('out/host/x.ppm').save('docs/images/screens/x.png', optimize=True)
```

720×480 存成 PNG 约 30–47 KB，可以直接进仓库。

### 4.6 上机验证清单

模拟器验不了的，只有这几条：

- [ ] 三键长按 0.6 s 分别进 NOVA / 胶片架 / Live LUT；
- [ ] 同一键短按仍是相机原功能（不吞按键）；
- [ ] S9 风格菜单下短按 MENU 的行为；
- [ ] 拔卡再插回，卡上 LUT 收藏是否还在；
- [ ] 换一张没有同名 LUT 的卡，收藏是否消失且不误标别的；
- [ ] 收藏满 16 个卡上 LUT 后再收藏，是否提示而不是静默失败。

### 4.7 文档与发布

- 面向用户的三份文档：`README.md`（英文）、`README.zh-CN.md`（中文）、`docs/features.md` + `docs/zh/features.md`。
- 文案统一**英式拼写**：`Favourite` / `Favourites`、`colour`。别混进 `Favorite`。
- 截图统一来自模拟器，路径 `docs/images/screens/`，PNG 压缩过。
- 发布前在 README 顶部保留安装警告：**会改写相机固件两次、期间断电可能变砖；本版本未在 v1.2 实测**。

---

## 五、踩过的坑（速查）

| 症状 | 原因 | 记住 |
|---|---|---|
| 收藏后列表跳到顶部 | 重建后按值找**第一**个匹配行，收藏组副本在最前 | 一个值可能对应多行，要按位置挑 |
| 设置项互斥不生效 | 只有 picker 路径做了校验，≤3 项的行走 `change()` 直改 | 两种提交路径都要管 |
| 长列表翻到底抽几下就不动 | `(a * hk) >> 16` 在 32 位里溢出，落在假平衡点 | 定点积分前先钳位移 |
| 最后一行被切掉一截 | `list_show` 用了上一帧的 `L.vis` | 视口取常量，别取缓存 |
| 主页胶片卡文字压线 | 卡片高度与字号不匹配 | 文字用 `g_textb_cfit` 自适应，别写死 |
| 模拟器一启动就崩 | `hoststub.c` 缺 CRC 桩 | 补桩后再查别的 |
| 图片/链接 404 | 用了相对路径但文档在子目录 | 文档里的相对路径按文件所在目录算 |

---

## 六、遗留风险

1. **16.16 上限 32,767 px**：列表总高已到 29,346 px，满卡约 30.9k，余量约 6%。再加大量分组会撞顶。彻底解决要么改 32 位像素坐标，要么给 LUT 列表做虚拟滚动（只渲染可见行）。
2. **空间只剩 1 KB**：下一个功能开始前，先腾 3–4 KB。
3. **`test` 变体链接超限**（既有问题，非本轮引入）：`-DNOVA_TEST` 的构建过不了 `0x90a800`，所以 `emu.py` 用不了，验证只能靠 host 模拟器。
4. **收藏位指向的胶片不在库里**时，FAV 栏的显示语义还没定（当前会少一项，但没有空态提示）。
5. **v1.2 固件未实机验证**：这一版只在模拟器与 v1.3 上走过，README 里的警告必须保留。

---

## 七、时间线

| 时间 | 内容 |
|---|---|
| 12-09 | 卡上 LUT 收藏设计定稿（按名称），`lfv_*` 实现 + 22 项单测 |
| 12-09 | FAV 栏与 FAVOURITES 组并存；按钮缩小为 132×44 |
| 12-09 | 修 spring 溢出与 `list_show` 视口；胶片卡布局 |
| 12-10 | Interface 三行 Open…with、互斥两路径修复 |
| 12-10 | 收藏不跳分组（重定位 + 滚动补偿） |
| 12-10 | 中英文文档、5 张截图、release 出包、提交 `7fde076` |
