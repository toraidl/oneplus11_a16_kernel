# 05a · 两机设备树选项与输入身份

2026-12-12 · 协调者离线核对。完整哈希、根属性、索引对应的项目号及各段差异见 [05a-stock.json](05a-stock.json)。保留原输入，只读取本机归档。这里的索引从零开始。

| 目标 | 项目 | DTB 选择 / 总数 | DTBO 选择 / 总数 | DTB / overlay 字节数 |
| --- | ---: | --- | --- | --- |
| findx3 · PEDM00 | 20061 | 0 / 3 | 0 / 1 | 533738 / 657822 |
| kebab · KB2000 | 19805 | 9 / 18 | 3 / 6 | 525173 / 342272 |

**VERIFIED** 使用内核 `7231617de` 下 `tools/sm8250/pack_boot.py` 的 `parse_boot_v2` 分段，再以 `extract_stock.py` 的 `split_concatenated_dtbs` 和 `extract_dtbo_entries` 逐项拆分。用 `dtc -I dtb -O dts` 检查每项根属性。每机只找到一个同时匹配 `oplus,dtsi_no` 与 `qcom,msm-id = <0x164 0x20001>` 的 DTB，以及一个匹配项目号的 overlay。两机各有三个 DTB 匹配各自项目号，单看项目号会误选其他 SoC 版本。8T 还可与 [stock-inputs.lock.json](../../kebab_device_analysis/stock-inputs.lock.json) 交叉核对。

**VERIFIED** Find X3 的 `fx3_device_analysis/stock-boot-sde11.img` 和 ROM 输入 `devices/OP4E5D/boot_ksu.img` 具有相同 DTB 段，内核、ramdisk 和整个容器的哈希均不同。两份文件须分别标识来源。8T 使用 `devices/OnePlus8T/{boot,dtbo}_ksu.img`。这些文件名和哈希仅标识本机样本，不能证明厂商签名或未经修改。

**VERIFIED** Find X3 的 `devices/OP4E5D/dtbo_ksu.img` 共 657886 字节。对其原始字节在内存里执行 `sha256(data.ljust(24 * 1024**2, b'\0'))`，与[历史分区记录](../../fx3_device_analysis/hsphy-dpdm-smb5-20261129/source/input/mask-baseline/dtbo-merge-evidence.json) 的完整哈希一致，所选项也完全匹配。这个等价关系仅适用于清单里的两份特定输入，不能推广为任意裁剪尾部或忽略容器差异。

**HYPOTHESIS** 下一步以这些身份验证构建入口对错机、错版本、错误索引及内容漂移的拒绝行为。本次没有打包、刷机或设备验收。
