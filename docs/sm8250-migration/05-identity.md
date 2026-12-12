# 05 · 设备身份与打包前置校验

2026-12-12 · `topic/sm8250-build@3b5c212721bdd71b83c45d7cd6ae94f267620e9f`，原生 `/root/sm8250_build`，`gpt-6-luna`，`max`，无 T3 链接。关联 [stock 身份](05a-stock.md) 和[独立解析的四份容器](05-donors.json)。

**VERIFIED** 不指定目标时 `./build.sh info` 列出两机，指定时显示特性矩阵。提取、迁移与打包要求显式目标。独立核对型号、项目号、槽位方案、分区、面板、索引、完整容器、选中项、DT 根属性及 overlay 结果。源码不再依赖本机的 dtc 和 fdtoverlay 路径。可把核心输出的 `scripts/dtc` 加入 PATH。

**REPRODUCED** 早期实现把两个 `boot_ksu.img` 也当成可用 donor，空模块集合可以通过。直接读取两份 kernel 段的 Linux 版本得到 `4.19.325-perf+`，各含 0 个 5.15 模块。该结果已撤回，提交版仅允许两个 5.15 历史归档作为相应目标的 donor，并锁定原始镜像大小与 SHA、kernel 段、模块数量与文件集合。旧容器的 Boot v2 ID 均不同于按五段数据和长度重算的值，完整镜像哈希仍和[快照](snapshot.json)一致。ID 只用于结构核对。

**VERIFIED** 协调者以各自 `boot_ksu.img` 配对相应的 DTBO，使用 03b 核心构建的 dtc/fdtoverlay 跑过提取及迁移。两机 `fdtoverlay_check=PASS`，合并后根节点保留各自 `oplus,dtsi_no`。未合入主工作区原有的 `oplus,project-id` 回填改动。

| 目标 | 迁移后 DTB SHA-256 | 合并 DTBO 后 SHA-256 |
| --- | --- | --- |
| findx3 | `9e7dc09226ae1f0105fc2d75db0e383948de3454608be8aaccec12caf3d46bd9` | `7f332adfd64ccfd26ba31eb6392bdb76b45b2c1c99aeb8f925b3d02aa5693ef6` |
| kebab | `25c03f40d518a982d8b6930aa20896060dcf734d2b124e6afcbb85bb70c848cb` | `b1b188f9e2792b6557f5cdb72e26d889ed1b3d5f4e83c813a2ef809d98cad20e` |

**VERIFIED** 在集成 06、07 后的 `d747dcfed` 上复测 `pack-boot --stock-boot "$stock" --donor-boot "$donor" --validate-only`。分别使用对应的 `STOCK_DIR`、`MIGRATION_DIR` 和 `OPLUS_TARGET`。r5、v61 均返回 `image_written=false`，kernel SHA 为 `6f1c834c…`。两机分别换成 4.19 donor 均被拒绝。保留正确文件名及 DTB，只把报告换成另一机的，均在写入前以目标冲突失败。实现者另测了身份环境冲突、缺目标、错误索引、错分区、跨机输入、缺 overlay PASS。两机均未上机。

**VERIFIED** 此处记录的是 05 的中间接口。Find X3 的旧代码仍跳过 6 个 override 文件，143 项归档只处理 137 项。08、09 将分别替换内核来源和模块装入方式。这里不认定打包结果等同历史归档，也未通过 G0。
