# 共享核心与归档外置模块的离线 CRC 复核

2026-12-12，协调者独立复核。基线为[首次全量构建](03b-core.md)的内核 `984d79b3c`，输入为 [snapshot.json](snapshot.json) 中 r5 boot + vendor 及 kebab v61 boot + vendor v3。详细差异见 [03b-archive-crcs.json](03b-archive-crcs.json)。

**VERIFIED** 两套归档与新内核的直接符号引用均找到同 CRC 导出。每套归档另外各有相同的 4 条模块间 CRC 不匹配。当前禁止据此宣称可直接替换整个 boot 内的 Image 或两机可启动。这里统计的是模块版本记录，重复引用逐项计数。

| 样本 | 已核对文件数 | 纳入比较的 ko | 版本条目 | 核心匹配 | 同组模块匹配 | 版本不符 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Find X3 r5 | 181 | 175 | 12,335 | 11,051 | 1,280 | 4 |
| 8T v61/v3 | 179 | 179 | 12,752 | 11,435 | 1,313 | 4 |

**VERIFIED** 提取时比对 boot、vendor 和每个 ko 的完整 SHA-256。排除 r5 中另存于 `fx3_override/` 的 6 个覆盖文件，无额外 KSU 覆盖层。对每个模块以 `modprobe --show-modversions` 取版本记录。先比 `vmlinux.symvers`，再查两分区同组其他模块的 `modprobe --show-exports`，最后查树内模块导出。只读 ELF 元数据，未加载任何模块。未验证加载次序、签名、权限、未带版本的引用或实际调用语义。

| 符号 | 消费者 q6_dlkm.ko | 提供者 mhi.ko |
| --- | --- | --- |
| `__mhi_driver_register` | `0xdf676903` | `0x818a869f` |
| `mhi_driver_unregister` | `0x96500622` | `0x818b67a4` |
| `mhi_device_get_sync` | `0x7639d9fe` | `0xb9016cf7` |
| `mhi_device_put` | `0x3374a94a` | `0xdcb032e7` |

**VERIFIED** 归档中的两份 q6_dlkm 同哈希 `4de1428f…`，mhi 同哈希 `83c95b11…`。r5 `readelf -Ws` 显示上述符号在 q6 中为 GLOBAL UND，在 mhi 中有定义。旧[基带报告第 182–205 行](../../fx3_device_analysis/bringup-20261207/modem-fix/MODEM_FIX_REPORT.md#L182)记录相同数值。旧 `.kernel-sources/e5-src/kernel/module.c:1295-1296` 在 check_version 提前返回成功，新内核 `kernel/module.c:1246-1293` 执行 CRC 比较。该差异已存在于归档模块之间。

**HYPOTHESIS** 优先让音频消费者使用与当前 MHI 提供者一致的头文件与符号版本重建，复核实际结构体字段访问及下游音频依赖。保留版本校验，禁止直接改写 CRC。重建后重复两套闭包检查，再分别验证 ADSP、播放、录音、通话与数据回归。此结果不能单独解释通话故障。
