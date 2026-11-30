# S1/S2：arm_smmu 的 qcom,skip-init 修复与 USB gadget 枚举

日期：2026-11-30  
结论级别：S1/S2 均为实机 CONFIRMED；根因机制中 reset 具体写操作仍是 HYPOTHESIS。

## 1. 根因

5.15 arm_smmu 没有解析 apps-smmu DT 的 `qcom,skip-init`。4.19 在
`arm_smmu_device_reset()` 里用 `ARM_SMMU_OPT_SKIP_INIT` 只跳过
S2CR/SME/context-bank reset，保留 sGFSR/TLBI/sCR0。5.15 驱动把这段
S2CR/context-bank 写也执行了；该平台的这些写会触发 PS_HOLD。

裸读 0x15000000 的 ID0/ID1/ID2 成功（`0x00240406`），证明不是
ID0 读或 SMMU 硬件不可达；是 reset 的写路径。

## 2. 修复

`s1-skipinit-20261130/skip-init.patch`：

- `arm-smmu.h` 增加 `ARM_SMMU_OPT_SKIP_INIT (1 << 1)`；
- `arm-smmu.c` 的 options 表加 `qcom,skip-init`；
- `arm_smmu_device_reset()` 的 S2CR/context-bank 循环包在
  `if (!(smmu->options & ARM_SMMU_OPT_SKIP_INIT))` 里。

重建模块 SHA256：
`926183900bf8cb83bd56f807644aa60a27546a7086eda1be4b1735241cf04b86`。

## 3. S1：arm_smmu probe 成功

D3-NP 安全基线，early arm_smmu（gcc 之前）+ skip-init：

```
tbu_register_after ret=-22 → probe_exit_impl_init ret=-517  (EPROBE_DEFER)
... GCC 就绪后重试 ...
cfg_id0_after ret=0
stream matching with 87 register groups
74 context banks
sacr_* / reset_* / smr_mask_test_after / interrupt_selftest_after
probe_success_exit ret=0
```

早加载的第一次 probe 在 TBU 注册处 defer，GCC/GDSC 就绪后重试成功；
early 位置是必要的。

## 4. S2：ssusb iommus + 真实 pullup

S2 镜像 `s2-iommus.img`，SHA256
`3aacacb2c6323a596da96300d505ba1e3ad4520a82ed44ca138782eade901a6d`。
DT 相对 S1 只增加：

```dts
/soc/ssusb@a600000: iommus = <0x47 0x00 0x00>;
```

实机 capture 成功（`capture_ok=1`，`diagnostic_chain_ok=1`）：

```
msm-dwc3 a600000.ssusb: Adding to iommu group 0
dwc3 a600000.dwc3: Configuration mismatch. dr_mode forced to gadget
dwc3 a600000.ssusb: dwc3 msm iommu domain not available
FX3DIAG: GADGET step=write_UDC rc=13
FX3DIAG: GADGET step=verify_UDC rc=0
FX3DIAG: GADGET result=BOUND
```

没有 PS_HOLD。主机 `usb-watch.log` 在 gadget 窗口看到：

```
1d6b:0104 Linux Foundation Multifunction Composite Gadget
```

因此 **M4（host 检测到 USB gadget）已达成**，且 pullup 不再复位。
`arm-smmu ... disabling translation` 出现在 41.7s，晚于 UDC bind
（19.5s）和 BOUND（25.5s），属于 kexec/shutdown 阶段，不是 pullup 前。

## 5. 仍存在的边界

- `dwc3-msm` glue 仍打印 `iommu domain not available`，但 DWC3 core
  已经加入 group 0 并完成枚举；这不是当前阻塞点。
- `dwc3-msm` 仍打印 `No interconnects found` / `Using default bus votes`，
  DWC3 的 ICC path 仍为 NULL；M5 数据量增大后需要补，但当前 ACM 枚举
  已经过去。
- SS/HS 速率、ACM 数据面、ADB 尚未验证。

## 6. 下一步

M5：在 S2 基础上做 ACM 双向（host 打开 ttyACM，设备端 ttyGS0 echo），
然后最小 FunctionFS ADB。M6 再补 DWC3/SMMU 的 ICC 投票和 SS。
