# D1-D：`dr_mode` 修复后 dwc3 probe 成功，GDSC 获得真实 vote（2026-11-29）

镜像：`fd920b196ee18b2d85431baae67ee94ed0b493b477c3d4cd56490d3a508177a0`
内容：DT 删除 `ssusb@a600000` 的 `iommus`、`dr_mode="drd"` → `"otg"`；不加载 arm_smmu；`dwc3-msm(gdsc_only=1)`。
runner rc=0，`capture_ok=1`，`diagnostic_chain_ok=1`，返回 stock #155。

## 1. 根因定位（D1-C2 breadcrumb）

D1-C 的 `-22` 被 breadcrumb 精确定位：

```
DWC3-PROBE-BREADCRUMB step=probe_entry ret=0
DWC3-PROBE-BREADCRUMB step=ahb2phy ret=0 present=0 gdsc_only=1
DWC3-PROBE-BREADCRUMB step=dbm ret=0 dbm_is_1p4=0
DWC3-PROBE-BREADCRUMB step=parse_params ret=0
DWC3-PROBE-BREADCRUMB step=parse_core_params ret=-22
DWC3-PROBE-BREADCRUMB step=probe_error_exit ret=-22
```

`dwc3_msm_parse_core_params()` 源码（`dwc3-msm-core.c:5689-5712`）：

```c
ret = of_property_read_string(dwc3_node, "dr_mode", &prop_string);
if (!ret)
    ret = match_string(usb_dr_modes, ARRAY_SIZE(usb_dr_modes), prop_string);
mdwc->dr_mode = (ret < 0) ? USB_DR_MODE_UNKNOWN : ret;
...
return ret;   /* 保留的是 match_string 的返回值 */
```

`usb_dr_modes[]` 只有 `host` / `peripheral` / `otg`。DT 的 `"drd"` 匹配失败，
`ret = -EINVAL`，函数最后把这个 `-EINVAL` 原样返回，probe 失败 `-22`。

这解释了此前所有现象：没有 `dev_err`、`hs_phy_irq`/`interconnects` 都是噪音。

## 2. 修复

DT 只改一处：

```
/soc/ssusb@a600000/dwc3@a600000  dr_mode: "drd" -> "otg"
```

语义 diff 恰好 1 条属性；其余 59 个 `iommus` 引用、所有节点与 phandle 不变。

## 3. 实机结果

```
FX3DIAG: DWC3-PROBE driver_registered=1 ssusb_driver_symlink=BOUND
        ssusb_device=1 gdsc_only_param=1 udc=absent-expected
FX3DIAG: GDSC-GATE result=FOUND state=enabled num_users=1 consumer_link=1
DWC3-GDSC-ONLY active=1 gdsc=1 phy_init=0 core_populate=0 phy_runtime_ops=0 gadget=0 udc=0
```

| 目标 | 结果 |
|---|---|
| msm-dwc3 probe | **成功**（`ssusb_driver_symlink=BOUND`） |
| `usb30_prim_gdsc` 被持有 | **是**：`state=enabled`、`num_users=1`、`consumer_link=1` |
| PHY init | **未发生**（`phy_init=0`、`phy_runtime_ops=0`） |
| core populate / gadget / UDC | **未发生**（`gadget=0`、`udc=0`、`UDC absent`） |
| 基线 gate | 全部通过（PDC、SPMI 10/10、PMIC GPIO、TLMM、ADC5、SMB5、USBPD、PDPHY） |
| 故障 | 无 oops/BUG/SError；无 SMMU fault（未加载 SMMU） |

## 4. 这证明了什么

1. `usb30_prim_gdsc` 可以由合法消费者持有，且 sysfs 判据（`state` + `num_users` + `consumer_link`）可观测。
2. `gdsc_only=1` 补丁按设计把“持有 GDSC/时钟”与“PHY init/UDC”分开，边界干净。
3. 此前 D0 的 `state=disabled num_users=0` 与现在的 `state=enabled num_users=1` 构成完整对照。

## 5. 未证明 / 仍需注意

- 这是 **DT 删除 `iommus` 的实验性 bypass**：USB DMA 不经过 apps-SMMU。不能用于任何 DMA 隔离结论。
- `arm_smmu` 的 ID0 挂起仍未解决；SMMU 主线的审计在 `smmu-power-clock-audit-20261129/`。
- PHY init、UDC、gadget、USB 枚举都未验证。
- `dr_mode="otg"` 修正了 `-22`，但没有改变“OTG 状态机会在 UNDEFINED 先 resume + core_init”的事实；gdsc_only 仍是必要的门。

## 6. 证据

- `exp-boot1/device-logs/usbfix-msm-dwc3-d1c2-20261129/`（breadcrumb 定位 -22）
- `exp-boot1/device-logs/usbfix-msm-dwc3-d1d-20261129/`（修复后成功）
- 包：`msm-dwc3-consumer-stage-d1-20261129/`（d1c2/、d1d/）
