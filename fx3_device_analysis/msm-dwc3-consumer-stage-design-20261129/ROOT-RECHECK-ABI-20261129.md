# root 复核：候选模块 ABI（2026-11-29）

对 dist 模块（`5.15.197-g8b939bbf6d30-dirty`）逐个与 controlled 内核 symvers
（`b728e000…`，8648 符号）和 peer symvers（`925ddca2…`，9817 符号）比对：

| 模块 | imports | CRC 不匹配 | 未跟踪 | 结论 |
|---|---:|---:|---:|---|
| `dwc3-msm.ko` | 181 | 0 | 0 | **可用** |
| `redriver.ko` | 9 | 0 | 0 | **可用** |
| `eud.ko` | 52 | 0 | 0 | **可用** |
| `phy-generic.ko` | 31 | 0 | 0 | **可用** |
| `arm_smmu.ko` | 162 | **1** | 0 | **不可用，需重建** |

唯一不匹配：

```
iommu_dma_get_resv_regions  module=0xdb7faf5b  kernel=0xec17a67f
```

`arm_smmu.ko` 的其它 161 个 import 全部匹配，说明这是单符号 CRC 漂移，但
`modversions` 会拒绝加载，不能靠 vermagic bypass 绕过。

## 模块元数据

```
dwc3_msm   depends: qcom_ipc_logging, clk-qcom, redriver
           softdep: pre: phy-generic phy-msm-snps-hs phy-msm-ssusb-qmp eud
arm_smmu   depends: qcom-scm, qcom_iommu_util, iommu-logger
           softdep: pre: virt-arm-smmu-v3
redriver   depends: (none)
eud        depends: qcom-scm
```

## 对 D0 切片的影响

1. `dwc3-msm`、`redriver`、`eud`、`phy-generic` 可直接叠加进 r2 包，无需重建。
2. 若保留 DT 父节点的 `iommus`（设计 §4 的结论），`arm_smmu.ko` 是 probe 前置，
   必须先对 controlled 树重建并消除该 CRC 漂移。
3. 若重建失败，唯一替代是改 DT 去 `iommus`，这会改变 DMA 隔离语义，需单独审查，
   不能默认采用。
4. `dwc3` core 是内建（`CONFIG_USB_DWC3=y`），dist 目录没有 `dwc3.ko`，符合预期。
