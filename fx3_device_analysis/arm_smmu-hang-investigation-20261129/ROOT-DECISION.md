# root 决策：arm_smmu 暂停，转向 DT-iommus 移除的受控切片

## 1. 已确认

- 最早可疑挂点：`arm_smmu_device_cfg_probe()` 读 `ID0`（`arm-smmu.c:3948`），在 reset 之前。
- stock 4.19 的 live DT 与我们的 combined DT 在 apps-smmu 节点上**完全一致**：
  都没有 `clocks` / `power-domains` / `qcom,regulator-names`。
- stock 4.19 能成功读 ID0（日志 `stream matching with 87 register groups`），
  所以硬件与 DT 契约本身没问题；差异在 5.15 侧。
- `qcom,skip-init` 未被驱动读取；即使打补丁跳过 reset，也绕不过更早的 ID0。
- TBU 正常 probe 不访问 TBU 寄存器，TBU GDSC 未开不能解释 ID0 挂起。
- gcc-sm8250 中找不到 apps-SMMU/TCU 时钟分支。

## 2. 判断

5.15 在加载 arm_smmu 前已经运行了 gcc/gdsc/icc/rpmh/pinctrl 等模块，
其中某个动作使 apps-SMMU 的寄存器窗口失去响应。静态证据不足以指出具体是哪一项，
继续在没有日志的情况下反复加载 arm_smmu 风险高、信息量低。

## 3. 决策

**暂停 arm_smmu 路线，改用受控切片 C：**

- 从 combined DT 中删除 `ssusb@a600000` 的 `iommus` 属性；
- 不加载 `arm_smmu.ko`；
- 加载 `dwc3-msm.ko`（优先使用 gdsc-only 补丁版），
  让 ssusb 不再因 apps-smmu defer，从而真正 probe 并持有 `usb30_prim_gdsc`；
- 只验证 GDSC vote，不做 PHY init / UDC / DMA（由 gdsc-only 参数控制）。

### 必须记录的语义变化

删除 `iommus` 使 USB DMA 不再经过 apps-SMMU 翻译。这是**实验性 bypass**，
不是最终架构，也不能用于任何 DMA 隔离结论。只删 `ssusb@a600000` 一处，
其他 59 个 `iommus` 引用保持不变。

### 验收

- `DWC3-PROBE ssusb_driver_symlink=BOUND`
- `GDSC-GATE state=enabled num_users>=1 consumer_link=1`
- 无 `usb_phy_init` 日志、无 UDC、无 SMMU fault（此时 SMMU 未加载）
- 基线 gate 不变，返回 stock

### 长期

arm_smmu 的 ID0 挂起需要专门调查：最可行的是在 5.15 里加 breadcrumb 模块，
或用 stock 4.19 的 SMMU 初始化日志对比 5.15 加载前的寄存器/时钟状态。
在这之前不声称 SMMU 或 translated DMA readiness。
