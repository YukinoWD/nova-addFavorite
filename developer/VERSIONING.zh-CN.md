# 版本号与发布构建规则

每次要打带版本号的构建前先读这一份。`main` 与 `zh-cn` 规则相同，只是字符串格式不同。

## 版本号写在哪里

| 分支 | 宏 | 格式 | 当前值 |
|---|---|---|---|
| `main` | `developer/src/pages.c` 的 `NOVA_VERSION` | `vMAJOR.MINOR.PATCH` | `v1.0.3` |
| `zh-cn` | `developer/src/pages.c` 的 `NOVA_VERSION` | `nova-WD-zh vMAJOR.MINOR.PATCH` | `nova-WD-zh v1.0.4` |

只改宏里的数字，**不要把字符串改长**：`main` 的镜像余量是 0 字节（`_end == 0x90a800`，`nova.ld` 的 ASSERT 上限），
多一个字节 release 就会链接失败。

## 什么时候升级

只有用户明确说可以升级版本（例如"可以升级版本""升级版本"）时才改 `NOVA_VERSION`；用户没提就保持不动。

- **小版本**：第三位加 1，`x.x.x` -> `x.x.(x+1)`。
  例：`v1.0.1` -> `v1.0.2`；`nova-WD-zh v1.0.2` -> `nova-WD-zh v1.0.3`。
- **大版本**：第二位加 1、第三位归 0，`x.x.x` -> `x.(x+1).0`。
  例：`v1.0.1` -> `v1.1.0`；`nova-WD-zh v1.0.2` -> `nova-WD-zh v1.1.0`。

如果用户直接给出了具体版本号（例如"main 1.0.1，中文分支 1.0.2"），按用户给的数字来。

## 升级后

重新构建并报告 `_end` / 余量：

```sh
# main
cd developer && FLAVOUR=release sh build.sh 2>&1 | grep "^release"

# zh-cn（改过 src/ 先删 out/v13/tree）
cd developer && rm -rf out/v13/tree
FLAVOUR=release sh build.sh 2>&1 | grep "^release"
FW=13 FLAVOUR=release sh build.sh 2>&1 | grep "^release"
FLAVOUR=release CARD=1 sh build.sh 2>&1 | grep -E "^release|^card"
```
