# D1 失败分析与二分结果（2026-11-29）

## 1. 三次运行

| 运行 | 镜像 | 结果 |
|---|---|---|
| D1（完整 39 模块，arm_smmu 2.2 MB） | `32833a49…` | **失败**：fastboot rc=0，84 s 无任何 USB，进 recovery，`capture_ok=0` |
| D1s（arm_smmu strip 到 315 KB） | `d0361fb5…` | **失败**：同样无 USB，60 s 回 stock |
| D1-noarm（39 模块齐全，init 不加载 arm_smmu） | `78d221be…` | **成功**：`capture_ok=1`，`diagnostic_chain_ok=1`，回 stock |

## 2. 结论

1. **镜像尺寸不是原因**：strip 后 ramdisk 34.53 MB，只比成功的 D0（34.45 MB）大 85 KB，仍失败。
2. **init 代码不是原因**：D1-noarm 使用同一份 init 结构、同一 39 模块 cpio，成功。
3. **触发点是加载 `arm_smmu.ko`**。加载后内核在到达 kexec 前停止，且没有任何 5.15 日志进入 reserve5，符合 probe 内挂起而非 panic。

## 3. D1-noarm 的对照数据

```
FX3DIAG: SMMU-PROBE driver_registered=0 apps_smmu_bound=0 disable_bypass_param=0
FX3DIAG: DWC3-PROBE driver_registered=1 ssusb_driver_symlink=NOT-BOUND
        ssusb_device=1 iommu_group=0 udc=absent-expected
FX3DIAG: GDSC-GATE result=FOUND state=disabled num_users=0 consumer_link=0
```

- 没有 arm_smmu 时，ssusb 与 D0 一样 defer。
- GDSC 明确 `state=disabled`、`num_users=0`、无 consumer link —— 证明没有 msm-dwc3 vote。

## 4. 静态线索

`combined-v3e.dts` 的 `apps-smmu@15000000`：

- 只有 `reg`/`reg-names`（base + tcu-base）、`interrupts`、`qcom,actlr`、`qcom,skip-init`
- **没有 `clocks`、没有 `power-domains`、没有 `vdd-supply`**
- 10 个 TBU 子节点，其中多个带 `vdd-supply`，指向不同 GDSC（例如 `hlos1_vote_mmnoc_mmu_tbu_sf1_gdsc`、`hlos1_vote_mmnoc_mmu_tbu_hf0_gdsc`）
- `qcom,skip-init` 在 `arm-smmu.c` / `arm-smmu-qcom.c` 中没有读取路径，probe 仍会 `arm_smmu_device_reset()`

最可能的挂起链路：

1. `gcc-sm8250` 在早期 probe 后 gate 了 SMMU/TCU 相关时钟；
2. `arm_smmu_device_reset()` 或 TBU 初始化访问 `0x15000000` / `0x15182000` / TBU 状态寄存器；
3. 无时钟或无 TBU 电源时，总线访问无响应，内核挂起；
4. 挂起前没有 panic，因此 pstore 没有记录。

## 5. 未证明

- 挂起的确切函数（reset / tbu init / register read）。
- 是时钟问题还是 TBU GDSC 问题。
- 是否可以通过在 init 里先 enable 对应 GDSC/clock 来解决。

## 6. 下一步

1. 静态审查 `arm_smmu_device_reset` 与 qsmmuv500 TBU 初始化的寄存器访问顺序，确定最小必需电源/时钟。
2. 评估两条路：
   - A：在加载 arm_smmu 前显式 enable TBU GDSC/相关时钟（若可从 sysfs 或 regulator 接口做到）；
   - B：改 DT 删除 `ssusb` 的 `iommus`，让 dwc3 不依赖 SMMU（改变隔离语义，需单独审查）。
3. 在拿到明确的最小修复前，不再重复加载 arm_smmu。

## 7. 证据

- `exp-boot1/device-logs/usbfix-msm-dwc3-d1-20261129/`（失败）
- `exp-boot1/device-logs/usbfix-msm-dwc3-d1s-20261129/`（strip 失败）
- `exp-boot1/device-logs/usbfix-msm-dwc3-d1-noarm-20261129/`（对照成功）
- 包：`msm-dwc3-consumer-stage-d1-20261129/`
