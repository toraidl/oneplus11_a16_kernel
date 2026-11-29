# root 复核：dr_mode="drd" 是无效值（2026-11-29）

## 事实

- combined DT（`b03de387…`）子节点 `dwc3@a600000` 有 `dr_mode = "drd"`。
- glue 驱动的字符串表只有三项：

```c
// dwc3-msm-core.c:348-353
static const char *const usb_dr_modes[] = {
    [USB_DR_MODE_UNKNOWN]    = "",
    [USB_DR_MODE_HOST]       = "host",
    [USB_DR_MODE_PERIPHERAL] = "peripheral",
    [USB_DR_MODE_OTG]        = "otg",
};
```

- `dwc3-msm-core.c:5689-5692`：

```c
ret = of_property_read_string(dwc3_node, "dr_mode", &prop_string);
if (!ret)
    ret = match_string(usb_dr_modes, ARRAY_SIZE(usb_dr_modes), prop_string);
mdwc->dr_mode = (ret < 0) ? USB_DR_MODE_UNKNOWN : ret;
```

`"drd"` 不在表里 → `match_string` 返回负数 → `USB_DR_MODE_UNKNOWN`。

## 后果（静态，D2 已详细推导）

- 无 extcon/role-switch 时，UNKNOWN 落入 default 分支并合成 `vbus_active=true`
  （`dwc3-msm-core.c:6145-6170`），随后置 `B_SESS_VLD`。
- 结果是：即使物理无 cable，D1 一旦让 msm-dwc3 probe，也可能进入 peripheral 启动路径，
  而不是"只 init 然后 suspend"。
- OTG 状态机在 `DRD_STATE_UNDEFINED` 先 `pm_runtime_resume_and_get()` 再 `core_init()`，
  无 VBUS 的检查在 core-init 之后（`6933-6963`），所以 PHY init 无法靠"没有线缆"避免。

## 必须修的 DT

`dr_mode = "drd"` → `dr_mode = "otg"`。

但仅改这一项**不能**阻止第一次 PHY init：OTG 的 UNDEFINED 路径仍会 resume + core_init。
如果要做到"只拿 GDSC、不做 PHY MMIO"，必须改驱动加显式 gate，而不是靠 DT。

## 结论

1. `dr_mode` 修复是必须的，但它是"消除 UNKNOWN 合成 VBUS"，不是"阻止 PHY init"。
2. D1/D2 的边界必须重新表述：**加载 msm-dwc3 就等于接受一次 PHY init**，除非驱动被修改。
3. 这条与 arm_smmu hang 是独立的两件事，必须分别解决。
