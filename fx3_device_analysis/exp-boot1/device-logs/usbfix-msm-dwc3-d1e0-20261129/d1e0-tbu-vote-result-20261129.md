# D1-E0：TBU GDSC vote 不能解决 arm_smmu 挂起（2026-11-29）

镜像 `9bf767f1`，40 模块，DT `33e261e6`（保留 ssusb iommus，dr_mode=otg），
init 顺序：基础链 → SSPHY → `tbu-gdsc-vote.ko` → `arm_smmu.ko(disable_bypass=0)`，
**不加载 dwc3**。

runner rc=98，`capture_ok=0`，60 秒回 stock，无 FFS reader。

## 1. 结论

- 与 D1（不持 TBU GDSC）表现一致：仍然在到达 init 日志/kexec 之前停止。
- 因此 **4 个 MMNOC TBU GDSC 的 vote 不是 arm_smmu 挂起的解**。
- 这排除的是“TBU GDSC disabled 导致 ID0 无响应”这一假设，
  不排除“父 SMMU/TCU 的时钟或另一路电源”问题。

## 2. 局限

- capture_ok=0，没有 5.15 日志，无法确认 `tbu-gdsc-vote.ko` 是否真的 enable 成功
  （模块 9 imports、ABI 已审计，但运行时未验证）。
- 也没有证据表明挂起仍在 ID0；可能更早或更晚。

## 3. 判断

arm_smmu 的挂起需要更强的诊断手段（breadcrumb 版 arm_smmu 模块，或 UART），
不适合继续用“换一个 GDSC/时钟”的方式盲试。当前把它列为开放项。

## 4. 转向

D1-D 已证明在删除 ssusb `iommus` 的 bypass 下，dwc3 可以 probe 并持有
`usb30_prim_gdsc`（`num_users=1`、`consumer_link=1`）。
下一步推进 D2：让 dwc3 走正常 PHY init 路径，验证 SSPHY/HS PHY 与 UDC 边界。
这不会回答 SMMU 问题，但能推进 USB 功能主线；SMMU 仍按开放项跟踪。
