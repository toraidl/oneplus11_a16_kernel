# arm_smmu 加载风险 — root 初步发现（待 luna 独立复核）

## 1. 默认是 FAULT，不是 BYPASS

`arm-smmu.c:77-79`：

```c
static bool disable_bypass =
    IS_ENABLED(CONFIG_ARM_SMMU_DISABLE_BYPASS_BY_DEFAULT);
```

dist 配置：`CONFIG_ARM_SMMU_DISABLE_BYPASS_BY_DEFAULT=y` → `disable_bypass=true`。

`arm-smmu.c:86-88`：`s2cr_init_val.type = disable_bypass ? S2CR_TYPE_FAULT : S2CR_TYPE_BYPASS`。

初始化时（`arm-smmu.c:3204-3208`）`disable_bypass` 为真则置位 `USFCFG`，未匹配的 stream 会产生全局 fault；`1094` 行的提示正是
"Blocked unknown Stream ID … boot with arm-smmu.disable_bypass=0"。

## 2. 最小 5.15 init 里谁会撞上

D0 只加载 USB 链路模块，但 combined DT 中带 `iommus` 的设备远不止 ssusb：
display/GPU/UFS 等在 DT 里有 stream ID，而它们的驱动未加载、domain 未建立。
若这些硬件仍在做 DMA（bootloader continuation、UFS 后台、display 扫描），
加载 arm_smmu 并把未匹配 stream 设为 FAULT 会导致 global fault，最坏情况是 hang 或 reader 起不来。

## 3. kexec 侧

`arm-smmu.c:4054-4088`：`shutdown -> remove`，先 `arm_smmu_bus_init(NULL)`、
`iommu_device_unregister`，再写 `ARM_SMMU_GR0_sCR0 = CLIENTPD`，最后
`pm_runtime_force_suspend` 或 `arm_smmu_power_off`。

`qsmmuv500_device_remove`（`arm-smmu-qcom.c:2462-2467`）只 `cancel_work_sync`，
不清 stream mapping。

CLIENTPD 之后 client port 被关，任何仍在途的 DMA 会被终止。
D1 阶段 dwc3 不做 DMA（不启 UDC），所以 USB 侧风险低；
风险来自其它未受控设备。

## 4. 初步建议（待复核）

1. D1 加载 `arm_smmu.ko` 时显式传 `disable_bypass=0`，让未匹配 stream bypass，
   避免在驱动未加载的设备上制造 global fault。
2. 若必须保留 FAULT，则 D1 前必须先证明所有带 `iommus` 的设备都已 quiesce，
   当前证据不足以支持这一点。
3. gate 必须包含：无 `Blocked unknown Stream ID`、无 `Unexpected global fault`、
   apps-smmu bound、ssusb bound domain、无 SError。
4. kexec 前是否临时恢复 bypass / 跳过 arm_smmu shutdown，需要独立审查，
   不能默认修改。

## 5. 待确认

- 最小 5.15 init 下，display/UFS 是否真的仍在 DMA（需要从 bootloader 行为和日志推断）。
- `arm_smmu_bus_init(NULL)` 的确切清理范围。
- bypass 是否会让 ssusb 的 domain 绑定失效（不会：已绑定设备走 translation，
  只有未匹配 stream 走 bypass）。
