# D1-C 运行时分析（2026-11-29）

镜像：`35a84aa54b7d42374f48fed9796cb92b285381d1f7ee43c85fbde01f6ba6f6a1`
内容：r2 链 + DT 删除 `ssusb@a600000` 的 `iommus` + `dwc3-msm(gdsc_only=1)`，**不加载 arm_smmu**。
runner rc=0，`capture_ok=1`，`diagnostic_chain_ok=1`，返回 stock #155。

## 1. 结果

目标（让 dwc3 probe 并持有 GDSC）**没有达成**，但阻塞点已经从 SMMU 前移到驱动/DT 契约：

```
[16.374628] msm-dwc3 a600000.ssusb: IRQ hs_phy_irq not found
[16.375345] msm-dwc3 a600000.ssusb: No interconnects found.
[16.375352] msm-dwc3 a600000.ssusb: Using default bus votes
[16.375647] msm-dwc3: probe of a600000.ssusb failed with error -22

FX3DIAG: DWC3-PROBE driver_registered=1 ssusb_driver_symlink=NOT-BOUND
        ssusb_device=1 gdsc_only_param=1 udc=absent-expected
FX3DIAG: GDSC-GATE result=FOUND state=enabled num_users=0 consumer_link=0
```

## 2. 已排除

- **不是 SMMU defer**：DT 删除 `iommus` 后，deferred list 里不再出现 apps-smmu，只剩 `soc:regulator-dbb1`（与 USB 无关）。
- **不是 gdsc_only 补丁**：失败发生在 probe，补丁只影响 core_init/状态机。
- **不是 GDSC provider**：`state=enabled` 说明 gdsc-regulator 已注册；`num_users=0` 说明还没有消费者。

## 3. 还不能解释 -22 的两条日志

`IRQ hs_phy_irq not found` 与 `No interconnects found` 都不会让 probe 失败：

- `usb_irq_info[HS_PHY_IRQ].required == false`（`dwc3-msm-core.c:419-423`），`platform_get_irq_byname` 的 dev_err 只是噪音；
- `dwc3_msm_interconnect_vote_populate()` 返回 -EINVAL 后，调用者只打印 `Using default bus votes`，不返回错误（`dwc3-msm-core.c:5845-5847`）。

因此 -22 来自一个**没有 dev_err 的返回点**。候选集中在 `dwc3_msm_parse_core_params()`（`6074`）里的
`devm_usb_get_phy_by_node()` 或更早的 `platform_get_*` 检查，但当前日志不足以确认。

## 4. GDSC 状态

`state=enabled` 是采样窗口内的瞬时状态（约 30 s，早于 late-unused pass），
`num_users=0` + `consumer_link=0` 证明 **dwc3 没有获取 GDSC**，因此没有任何 vote。
这再次确认：只有 `consumer_link=1` 且 `num_users>=1` 才算持有。

## 5. 下一步

1. 给 gdsc-only 模块加 probe breadcrumb（每个 `goto err` 前打印），或
2. 用 `dyndbg` 打开 `dwc3-msm-core.c` 的 dev_dbg，定位 -22 的具体返回点；
3. 修复后再验证 GDSC vote。

在 -22 解决前，不再重复加载 dwc3-msm。
