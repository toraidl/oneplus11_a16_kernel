# v37-diag — `mode=peripheral` 生效，但 VBUS 没有任何一端上报

状态 2026-12-10 16:35。镜像 `33529f52…`（v36 + wrapper `6494de38…`），
DTB `a416c8da…`（R11），`fastboot boot`，零分区写入。

## 探针原文（第一次快照，写 `mode` 之前）

```text
---M---
none
not attached
UNKNOWN
---PS---
0                      # /sys/class/power_supply/usb/online
4886154                # /sys/class/power_supply/usb/voltage_now  (4.886 V，线是插着的)
---X---
c440000…:qcom,qpnp-smb5       USB=0  USB-HOST=0
c440000…:qcom,usb-pdphy@1700  USB=0  USB-HOST=0  DP=0
88e0000.qcom,msm-eud          USB=0  SDP=0  JIG=0
---M2---               # 写入 echo peripheral > …/a600000.ssusb/mode 之后
peripheral
not attached           # UDC 状态没变
```

## 结论

1. **`mode` 写入本身是成功的**，内核也真的走了角色切换：

   ```text
   msm-dwc3 a600000.ssusb: dwc3_msm_set_role: cur_role:none new_role:device
   msm-dwc3 a600000.ssusb: DWC3 exited from low power mode
   ```

2. **但 VBUS 在整条软件链上都是 0**：`power_supply/usb.online = 0`，而
   `voltage_now = 4.886 V` 说明分压采样能看到 5 V。smb5 / pdphy / eud 三个 extcon
   的 `USB` 全部为 0。

   这与 usbpd 的现状一致：v34 的 `usbpd.ko` 补丁把 14 个 smb5 IIO 通道置空后，
   `policy_engine` 读不到 `TYPEC_MODE`/`PRESENT`，`start_usb_peripheral()` 不会
   调 `extcon_set_state_sync(EXTCON_USB, 1)`，所以 `EXTCON_USB` 永远不亮。

3. **UDC 状态仍是 `not attached`**，主机侧没有枚举。即上拉/VBUS 仍卡在
   “没有 EXTCON_USB”这条路上，而不是 `mode` 权限或 UDC 注册问题（后者 v36 已解决）。

## 下一步（两条路线，需要选一条）

- **路线 A（推荐，DT 补齐）**：给 `qcom,usb-pdphy@1700` 补 5.15
  `policy_engine` 需要的 `io-channels` / `io-channel-names`（至少 `typec_mode`,
  `usb_real_type`, `present` 等），指向 smb5 的 IIO provider。难点：provider 由
  stock DTBO 创建，phandle 只能在合并后确定——需要在 `dt_migrate.py` 里做
  “基座预置 + 合并后校验”的两段式，风险中等但方向最正。
- **路线 B（过渡，模块 fallback）**：`usbpd.ko` 里当 IIO 通道为空时改读
  `power_supply_get_property("usb", ONLINE/PRESENT)` 作为 fallback，一旦 online
  就 `start_usb_peripheral()` 拉高 `EXTCON_USB`。改一处、可增量重编、可用
  `cohort-reconcile.py` 门禁验证。

在选路线之前，还值得先做一个 30 秒的旁证：**插着线时 smb5 是否真的把
`usb.online` 置 0**——如果 smb5 自己就没检测到插线（因为它也依赖 ADC/IRQ 通道），
那么路线 B 也需要先修 smb5 的插线检测。探针可加
`cat /sys/class/power_supply/usb/{present,online,real_type,typec_mode}` 与
`dmesg | grep -i smb5 | tail -20`。
