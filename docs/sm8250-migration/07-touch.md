# 07 · 共享 Synaptics 模块声明

2026-12-12 · 原生任务 `/root/sm8250_manifests`，`gpt-6-luna`，`max`，无 T3 链接。主题提交 `cde33eeec418edc46c9dedf6fb842373eacd3010`。集成提交见[索引](README.md)。

**VERIFIED** 从两机的 `modules.vendor.extra` 提取两行到 `boards/features/touch_syna/modules.vendor`。既有二进制名、顺序与加载依赖保持不变，包括原有的 `comnon` 拼写。两个驱动的启用由各自 board.mk 中的 `OPLUS_FEATURE_TOUCH_SYNA` 决定。

| 原始模块名 | 两机归档 load 位置（从 1 开始） | 两机 SHA-256 |
| --- | ---: | --- |
| `oplus_bsp_tp_syna_comnon.ko` | 10 | `b6e25af5b043c23842211fe5db7dd43a637fdd0403525a37e31fde655fce360a` |
| `oplus_bsp_tp_tcm_oncell.ko` | 11 | `907ab99f35b1fa67b9baa90f3c5a47ac37185b1f6b0268391f00b07d0eaf3ef7` |

**VERIFIED** 协调者用 `git show cde33eeec^:boards/...` 读取旧 common 和各自 extra，去掉注释和空行，逐项对比新工具 `resolve_board_modules` 的返回值。两机原序列与新序列均 28 项，按每行一个模块和 LF 结尾计算 SHA-256 为 `cf27b6887d59f070f2b6ad9758046741bedb10202f9492e6d9ff51cfd1a7b4bb`。显式传入 `feature_overrides={"OPLUS_FEATURE_TOUCH_SYNA": "no"}` 时，两机均精确等于原先的前 26 项。两份归档的 tcm 均依赖 syna。

**VERIFIED** 本次仅共享板级声明，磁盘清单由 [06](06-manifests.md) 单独核对。关闭特性不会改写既有归档或自动删改 rc。后续若要构建不含触控的变体，还要同步生成模块锁及启动服务请求。本次未编译触控驱动或验证触屏交互。
