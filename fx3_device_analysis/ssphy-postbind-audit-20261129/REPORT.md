# SS-PHY post-bind audit (88e8000, msm-usb-ssphy-qmp) - 2026-11-29

Offline static audit. No device, no adb/fastboot/ARTEMIS, no `reviewed_run.py`, no build,
no `objcopy`, no git worktree, no subagents. Only new files under this directory were written.
Sibling audit directories (`iommu-stagea-crc-mismatch-audit-20261129/`,
`spmi-apid31-spurious-audit-20261129/`) were not touched.

Roots used below (relative to `/home/bruce/kernel_build`):

* `SRC` = `oneplus11_a16/kernel_platform` (5.15 vendor kernel source)
* `PATCHED` = `fx3_device_analysis/usb-phy-core-controlled-pair-20261129/builds/src-controlled`
  (the exact patched `phy.c` that was compiled for Arm B)
* `DT` = `fx3_device_analysis/scm-readiness-candidate-r1-20261129/evidence/final-effective-pass1.dts`
* `PKG` = `fx3_device_analysis/scm-readiness-candidate-r1-20261129/candidate`
* `RT` = `fx3_device_analysis/exp-boot1/device-logs/usbfix-phy-core-arm-b-patched-reviewed-20261129`

## 0. DT consistency check (requested precondition)

The `ssphy@88e8000` node in the effective DT matches the Arm B `SSPHY-DT-LIVE` line
cell for cell (`RT/usb-phy-core-arm-b-runtime-20261129.md:47`):

| `SSPHY-DT-LIVE` field | runtime value | DT source |
|---|---|---|
| `compatible` | `qcom,usb-ssphy-qmp-dp-combo` | `DT:17931` |
| `reg_hex` | `088e800000003000` | `DT:17932` |
| `extcon_hex` | `0000070b` | `DT:17946` (`extcon = <0x70b>`) |
| `clock_names` | `aux_clk\|pipe_clk\|pipe_clk_mux\|pipe_clk_ext_src\|ref_clk_src\|com_aux_clk` | `DT:17942` |
| `clocks_hex` | `16 b9, 16 bc, 16 bd, 0703, 15 00, 16 bb` | `DT:17941` |
| `reset_names` | `global_phy_reset\|phy_reset` | `DT:17944` |
| `resets_hex` | `16 24, 16 26` | `DT:17943` |

Two things in that line are easy to misread and are *not* contradictions:

* `status=<unavailable>` means the diagnostic could not read a `status` property; the node has
  none (`DT:17930-17947`), and an absent `status` means enabled. Arm B binding proves it was enabled.
* `ssphy1_disabled=1` refers to the *second* PHY `ssphy@88eb000` (`DT:18029-18031`, `status = "disabled"`),
  which is a different node from the audited `ssphy@88e8000`.

`init_firstdiff=-1` and `init_fnv32=251507904` (`RT/usb-phy-core-arm-b-runtime-20261129.md:63`)
confirm the DT init table equals the expected table with no drift.

## 1. What probe does, and why binding is inert

### 1.1 Full probe inventory (all of it happens before `usb_add_phy_dev`)

`SRC/msm-kernel/drivers/usb/phy/phy-msm-ssusb-qmp.c:931-1159`

| Step | Lines | What it does | Hardware effect |
|---|---|---|---|
| `devm_kzalloc` | 938-940 | allocate state | none |
| pick `phy_type` | 942-949 | combo -> `USB3_AND_DP` | none |
| `msm_ssphy_qmp_get_clks` | 951-953, body 816-881 | `devm_clk_get` aux_clk, cfg_ahb (named-only, absent here), pipe_clk, pipe_clk_mux, pipe_clk_ext_src, ref_clk_src, ref_clk, com_aux (named-only, present) | **one CCF rate request** for aux_clk at 828 (see 1.3) |
| resets | 955-978 | `phy_reset`; combo also `global_phy_reset` (branch takes 962-969) | none (get only) |
| reg-offset table | 980-1000 | read `qcom,qmp-phy-reg-offset` (13 entries) | none |
| map base | 1002-1017 | `platform_get_resource_byname("qmp_phy_base")` + `devm_ioremap(0x88e8000, 0x3000)` | page tables only, no device access |
| optional maps | 1019-1047 | `vls_clamp_reg`, `pcs_clamp_enable_reg`, `tcsr_usb3_dp_phymode` - all absent in DT, all NULL | none |
| init seq | 1049-1080 | copy `qcom,qmp-phy-init-seq` (144 pairs) + optional override into RAM | none |
| voltage props | 1082-1121 | defaults 1.2 V / 30000 uA, overridden by DT `qcom,vdd-voltage-level`, `qcom,vdd-max-load-uA` | none |
| `vdd` | 1123-1128 | `devm_regulator_get(dev, "vdd")` -> `pm8150_l18` (`DT:6681-6696`) | get only |
| `core` | 1130-1135 | `devm_regulator_get(dev, "core")` -> `pm8150_l9` (`DT:6497-6515`) | get only |
| `usb3_dp_phy_gdsc` | 1137-1145 | `devm_regulator_get`; no supply in DT -> **dummy regulator** | get only |
| op wiring | 1147-1153 | `init`, `set_suspend`, `notify_connect`, `notify_disconnect`; **no `shutdown`, `vbus_nb`, `id_nb`, `flags`, `type`** | none |
| `usb_add_phy_dev` | 1155 | last statement; `ret` returned at 1157-1158 | see 1.2 |

**No IRQ, no MMIO, no enable.** A regex sweep of the whole probe body
(`readl|writel|regulator_enable|clk_prepare|reset_control_(assert|deassert)|request_irq|extcon_register|pm_runtime`,
lines 931-1159) returns **zero matches**. The driver has no `devm_request_irq`,
no `platform_get_irq`, and the DT node has no `interrupts` property at all (`DT:17930-17947`).

### 1.2 The post-failure segment (Arm A's failure point to success)

Arm A died inside `usb_add_extcon()` at the very first notifier registration
(`RT/usb-phy-core-arm-b-runtime-20261129.md:33-35`, failure at `PATCHED/drivers/usb/phy/phy.c:412-419`).
In Arm B the same call now runs to completion:

1. `usb_add_phy_dev` -> `usb_charger_init` (`PATCHED/.../phy.c:727`, body 356-362):
   sets `chg_type=UNKNOWN`, `chg_state=DEFAULT`, default current table, `INIT_WORK(chg_work)`.
   Memory only, no queueing.
2. `usb_add_extcon` (`PATCHED/.../phy.c:728`, body 364-453):
   * 379-381 `extcon_get_edev_by_phandle(dev, 0)` -> the `usb-pdphy@1700` extcon (`DT:4968-4980`).
     This is a list scan (`SRC/msm-kernel/drivers/extcon/extcon.c:1362-1408`); no register access.
   * 383-387 second phandle absent -> `id_edev = NULL` + the `No separate ID extcon device`
     message (`RT/...md:34`).
   * 389 `vbus_nb.notifier_call` is NULL (driver never sets it, `SRC/.../phy-msm-ssusb-qmp.c:1147-1153`),
     so the else branch 398-428 runs.
   * 399-422 four `extcon_get_state()` probes; all four return `-EINVAL` because the pdphy extcon
     advertises only `EXTCON_USB`, `EXTCON_USB_HOST`, `EXTCON_DISP_DP`
     (`SRC/msm-kernel/drivers/usb/pd/policy_engine.c:513-518`), and `-EINVAL` comes from
     `find_cable_index_by_id` (`SRC/msm-kernel/drivers/extcon/extcon.c:264-275`).
     Each `continue` skips registration, so `nregistered` stays 0 and 410 never runs.
   * 424-427 emits the capability message (`RT/...md:35`).
   * 430 `id_nb.notifier_call` is NULL -> no ID notifier.
   * 449 `type_nb.notifier_call` is still NULL -> `__usb_phy_get_charger_type()` is **not** called,
     so no charger work is queued and no uevent is emitted.
3. 730-737: `dev->type = &usb_phy_dev_type`, `ATOMIC_INIT_NOTIFIER_HEAD`, `list_add_tail`.
4. `return 0`, so the platform device binds (`RT/...md:65`, `SSPHY-WAIT result=BOUND`).

Net effect of "successfully bound": one list insertion, one empty notifier head, one `dev->type`
pointer, and one unqueued `INIT_WORK`. Consequence: the PHY is *registered but never
initialised, never clocked, never powered, and never reset* - `usb_phy_init=0` in Arm B
(`RT/...md:50`).

### 1.3 The one real side effect in probe, stated precisely

`SRC/.../phy-msm-ssusb-qmp.c:828`:

```c
clk_set_rate(phy->aux_clk, clk_round_rate(phy->aux_clk, ULONG_MAX));
```

This is a CCF rate request, not an enable. `aux_clk` is `GCC_USB3_PRIM_PHY_AUX_CLK`
(`SRC/msm-kernel/include/dt-bindings/clock/qcom,gcc-sm8250.h:199`), a branch with
`CLK_SET_RATE_PARENT` and no `set_rate`/`determine_rate` op of its own
(`SRC/msm-kernel/drivers/clk/qcom/gcc-sm8250.c:3858-3874`), so the request climbs to
`gcc_usb3_prim_phy_aux_clk_src`, whose freq table has exactly one entry, 19.2 MHz
(`SRC/msm-kernel/drivers/clk/qcom/gcc-sm8250.c:1595-1615`). The request can only resolve to
that single supported rate: no enable, no branch vote, no regulator vote. It also happens
*before* the extcon stage, i.e. identically in Arm A, so it cannot explain the A/B difference.

### 1.4 Why Arm A failed, mechanically

`devm_extcon_register_notifier(..., EXTCON_CHG_USB_SDP, ...)` reaches
`extcon_register_notifier` (`SRC/msm-kernel/drivers/extcon/extcon.c:919-938`), which calls
`find_cable_index_by_id` and returns `-EINVAL` because the pdphy extcon's supported list is
`{EXTCON_USB, EXTCON_USB_HOST, EXTCON_DISP_DP}` (`policy_engine.c:513-518`). Patch 0002 replaces
"register and fail" with "probe support, register what exists, log and continue"
(`fx3_device_analysis/usb-phy-core-controlled-pair-20261129/patches/0002-usb-phy-capability-aware-charger-cables.patch:1-90`).

## 2. Shutdown / kexec behaviour and the SPMI WARN

### 2.1 What runs at `device_shutdown()`

`device_shutdown()` only invokes `dev->bus->shutdown` or `dev->driver->shutdown`
(`SRC/msm-kernel/drivers/base/core.c:4570-4578`). It never calls `.remove`.

* Driver: `.probe` and `.remove` only, **no `.shutdown`**
  (`SRC/.../phy-msm-ssusb-qmp.c:1174-1181`).
* usb_phy core: no platform driver, no bus, no pm ops, no shutdown registration; it only defines
  the `usb_phy_shutdown()` helper, which is a no-op unless the PHY driver filled `->shutdown`
  (`SRC/msm-kernel/include/linux/usb/phy.h:196-201`), and this driver never does
  (`phy-msm-ssusb-qmp.c:1149-1153`).

Therefore at kexec the bound SS PHY contributes **nothing** to shutdown: no clock, regulator,
reset, MMIO or PMIC touch. The only per-device work is the generic `pm_runtime_get_noresume()` +
`pm_runtime_barrier()` (`drivers/base/core.c:4561-4563`), and this driver never enables runtime PM.

### 2.2 What `.remove` would touch (it does not run at kexec)

`SRC/.../phy-msm-ssusb-qmp.c:1161-1172`: `usb_remove_phy()` (list_del,
`PATCHED/.../phy.c:750-758`), then `msm_ssphy_qmp_enable_clks(phy, false)` and
`msm_ssusb_qmp_ldo_enable(phy, 0)`. Both are no-ops in this state by their own guards:
`clk_enabled == false` (`phy-msm-ssusb-qmp.c:908`) and `power_enabled == 0 == on`
(`phy-msm-ssusb-qmp.c:85-89`). So even on unbind, nothing is disabled because nothing was enabled.

### 2.3 Extcon notifiers on the pm8150b usb-pdphy: none from this PHY

After the patch, the SS PHY registers **zero** notifiers on that extcon (1.2 above). It also
never populates `vbus_nb` or `id_nb`, so even the supported `EXTCON_USB` cable is not subscribed
by this driver. Consequently no PD/charger event can reach `msm_ssphy_qmp_set_suspend()`,
`msm_ssusb_qmp_enable_autonomous()`, `usb_qmp_powerup_phy()` or `msm_ssphy_qmp_init()`.

For completeness, the handler that *would* have been installed if charger cables existed is
purely reporting: `usb_phy_get_charger_type` -> `__usb_phy_get_charger_type`
(`PATCHED/.../phy.c:177-197`) reads cached extcon state, sets `chg_type/chg_state`, and
`schedule_work(&chg_work)`; the worker (`PATCHED/.../phy.c:123-146`) only calls
`atomic_notifier_call_chain(&phy->notifier, ...)` and `kobject_uevent()`. It never calls
`init`, `set_suspend` or any PHY register path. With no controller bound, that notifier chain is
empty anyway.

The PD events themselves are owned elsewhere: the PD engine publishes
`EXTCON_USB/USB_HOST/DISP_DP` (`policy_engine.c:513-518, 594-674`), the pdphy driver owns the
eight PMIC IRQs on peripheral 0x17 (`SRC/msm-kernel/drivers/usb/pd/qpnp-pdphy.c:785`) and only
enables them when the PD PHY is opened (`qpnp-pdphy.c:411`, mask/unmask at 242-276).

### 2.4 Can this binding leave a PMIC interrupt enabled/pending?

No. The driver never touches SPMI: it holds no regmap, spmi device, i2c client or PMIC MMIO; its
only mapped region is `0x88e8000` (`phy-msm-ssusb-qmp.c:1002-1017`) and that mapping is never
dereferenced in probe. Regulators are resolved but not enabled (1.1). So the SS PHY cannot set,
clear, mask, unmask or leave pending any PMIC interrupt.

The observed WARN is an SPMI arbiter handoff condition, not a PHY condition:

* `pmic_arb_chained_irq()` walks `owner_acc_status`; for each asserted bit it derives `apid`, and
  if that APID is outside `[min_apid, max_apid]` it emits
  `WARN_ONCE("spurious spmi irq received for apid=%d")` and continues
  (`SRC/msm-kernel/drivers/spmi/spmi-pmic-arb.c:585-594`).
* `min_apid/max_apid` are only widened as DT interrupts are translated
  (`spmi-pmic-arb.c:807-820`), so an interrupt that is already asserted and ACC-enabled for an
  APID whose DT entry has not been translated yet trips this check - which is consistent with the
  recorded stack going through `qpnpint_irq_domain_dt_translate`
  (`fx3_device_analysis/usb-phy-core-controlled-pair-20261129-main-review.md:66-73`).
* APID->peripheral assignment is read from the arbiter hardware mapping table, not from a
  formula (`spmi-pmic-arb.c:874-916, 943-971`), so the peripheral behind APID 31 cannot be named
  offline from this DT.
* Nothing in the kexec path clears ACC enables: the arbiter driver has `.probe`/`.remove` only
  (`spmi-pmic-arb.c:1915-1923`), and the PMIC IRQ owners (pdphy, smb5, adc5, rtc, gpio) likewise
  have no `.shutdown`. Leftover enables/pending status therefore survive into the next kernel.

Conclusion: the WARN is consistent with an SPMI arbiter state handoff gap that belongs to the PMIC
IRQ owners, and is independent of the SS PHY binding. It is *not* evidence against the PHY, and
the PHY cannot clear it either. Single sample, not uniquely same-boot bound: see 5.

## 3. Prerequisites for a future init stage (still without DWC3)

The stage would be `usb_phy_init()` (`SRC/msm-kernel/include/linux/usb/phy.h:187-194` ->
`msm_ssphy_qmp_init`, `phy-msm-ssusb-qmp.c:503-580`) and later
`usb_phy_set_suspend(phy, 0/1)` (`phy.h:306-313` -> `phy-msm-ssusb-qmp.c:723-781`).

### 3.1 Clocks

| item | DT/binding | provider | status in 7216 package |
|---|---|---|---|
| `aux_clk` | GCC 185 `GCC_USB3_PRIM_PHY_AUX_CLK` (`gcc-sm8250.h:199`) | `gcc-sm8250.ko` (branch @0xf054, `gcc-sm8250.c:3858-3874`) | **present** (`PKG/modules.dep:4`; loaded per `PKG/module-dependency-closure.json`) |
| `com_aux_clk` | GCC 187 (`gcc-sm8250.h:201`) | `gcc-sm8250.ko` (branch @0xf058, `gcc-sm8250.c:3876-3892`) | **present** |
| `pipe_clk` | GCC 188 (`gcc-sm8250.h:202`) | `gcc-sm8250.ko` (branch @0xf05c, `gcc-sm8250.c:3894-3910`, parent = pipe mux) | **present** |
| `pipe_clk_mux` | GCC 189 `..._PIPE_CLK_SRC` (`gcc-sm8250.h:203`) | `gcc-sm8250.ko` mux @0xf060 (`gcc-sm8250.c:329-342`) | **present** |
| `pipe_clk_ext_src` | phandle 0x703 = `usb3-phy-wrapper-gcc-usb30-pipe-clk` (`DT:3702-3708`) | fixed-clock stub, **1000 Hz** (`clock-frequency = <0x3e8>`) | **present but a placeholder**: it is the PHY->GCC pipe feedback input; the real frequency comes from the PHY PLL, so CCF rate accounting for it is meaningless |
| `ref_clk_src` | phandle 0x15 idx 0 = `RPMH_CXO_CLK` (`DT:6246-6250`, `include/dt-bindings/clock/qcom,rpmh.h:9`) | `clk-rpmh.ko` + `qcom_rpmh.ko` + `cmd-db.ko` | **present** (`PKG/modules.dep:2, 3, 21`) |
| `ref_clk` | not in DT | - | **absent by design**; `devm_clk_get` fails and driver nulls it (`phy-msm-ssusb-qmp.c:863-865`) |
| `cfg_ahb_clk` | not in DT | - | **absent by design** (`phy-msm-ssusb-qmp.c:830-840`) |

Enable order at 883-906: ref_clk_src, ref_clk(if any), com_aux, aux, cfg_ahb, then
`clk_set_parent(pipe_clk_mux, pipe_clk_ext_src)` and `clk_prepare_enable(pipe_clk)`.
The mux does have the stub as a parent (`gcc_parent_data_6` fw_name
`usb3_phy_wrapper_gcc_usb30_pipe_clk`, `gcc-sm8250.c:234-243`), fed by GCC's own
`clocks` list (`DT:3720-3721`), so `clk_set_parent` resolves to the same clock object.

### 3.2 Regulators and power domain

| item | DT | provider | status |
|---|---|---|---|
| `vdd` | `pm8150_l18` (`DT:6681-6696`), levels `0, 0xdea80, 0xdea80` = 912 mV, max load 0xb798 = 47000 uA (`DT:17934-17936`) | `rpmh-regulator.ko` (`PKG/modules.dep:26`) | **present** |
| `core` | `pm8150_l9` (`DT:6497-6515`), 1.2 V, 30000 uA default (`phy-msm-ssusb-qmp.c:31-33, 1082-1101`) | `rpmh-regulator.ko` (`PKG/modules.dep:26`) | **present** |
| `usb3_dp_phy_gdsc` | **no supply on the node** (`DT:17930-17947`) | `devm_regulator_get` -> `dummy_regulator_rdev` (`SRC/msm-kernel/drivers/regulator/core.c:2176-2188`) | **missing (structural)**; no such GDSC node exists in the DT and no such GDSC in `gcc-sm8250.c` |
| real USB3 power domain | `usb30_prim_gdsc` @`0x10f004` (`DT:3859-3864`), referenced only by `ssusb@a600000` as `USB3_GDSC-supply` (`DT:17848`) | `gdsc-regulator.ko` | **present as a node, but nothing votes it for 88e8000** |

So `msm_ssusb_qmp_gdsc()` (`phy-msm-ssusb-qmp.c:240-257`) will "succeed" by enabling the dummy,
i.e. it votes nothing. Whether `0x88e8000` is inside the `usb30_prim_gdsc` domain is **unknown**
(it is the usual SM8250 topology, but this DT gives no genpd link for the PHY).

### 3.3 Resets

| item | binding | status |
|---|---|---|
| `global_phy_reset` | GCC reset 36 = `GCC_USB3_DP_PHY_PRIM_BCR` (`gcc-sm8250.h:262`) | **present** via `gcc-sm8250.ko` |
| `phy_reset` | GCC reset 38 = `GCC_USB3_PHY_PRIM_BCR` (`gcc-sm8250.h:264`) | **present** |
| `phy_phy_reset` | only used for non-combo (`phy-msm-ssusb-qmp.c:970-978`) | not applicable |

Order used by `msm_ssphy_qmp_dp_combo_reset()` (`phy-msm-ssusb-qmp.c:582-634`): assert global,
assert phy_reset, deassert phy_reset, deassert global. Note `ret` from this call is overwritten at
line 539 without being checked.

### 3.4 Init sequence table and register map

* `qcom,qmp-phy-init-seq` = **144 (offset,value) pairs** (`DT:17939`), measured
  `init_pairs=144 init_len=1152 init_fnv32=251507904` (`RT/...md:63`). **present**.
* `qcom,qmp-phy-override-seq` absent -> `init_firstdiff=-1`; nothing appended. Fine.
* `qcom,qmp-phy-reg-offset` = **13 entries** (`DT:17940`), 52 bytes measured. **present**.
  Indices: `PCS_STATUS=0x1c14, AUTONOMOUS=0x1f08, LFPS_CLR=0x1f14, PWR_DOWN=0x1c40,
  SW_RESET=0x1c00, START=0x1c44, PCS_MISC_TYPEC=0xffff, COM_PWR_DOWN=0x08, COM_SW_RESET=0x04,
  COM_RESET_OVRD=0x1c, COM_MODE=0x00, COM_TYPEC_CTRL=0x10, PCS_CLAMP=0x1c8c`.
  The 14th slot (`USB3_DP_COM_TYPEC_STATUS`) is **absent** (`reg_offset_cnt=13`, kzalloc-zeroed),
  so the status read at 414-419 is skipped because the offset is 0. Note index 6 is `0xffff`:
  writing it would land outside the `0x3000` mapping - harmless only because this node is
  `dp-combo` and that index is unused (`phy_type == USB3_OR_DP` would use it, 454-461).
* `configure_phy_regs()` (`phy-msm-ssusb-qmp.c:365-380`) is a plain loop of 144
  `writel_relaxed(val, base+offset)` with no readback, no mask, no ordering fence.

### 3.5 PLL / lock polling and timeouts

There is **no PLL-lock register poll**. The only wait is on `USB3_PHY_PCS_STATUS` bit 6
(`PHYSTATUS`) after `SW_RESET=0` and `START=0x3` (`phy-msm-ssusb-qmp.c:545-551`):

```
do { if (readl(PCS_STATUS) & PHYSTATUS) usleep_range(1,2); else break; }
while (--init_timeout_usec);          // init_timeout_usec = INIT_MAX_TIME_USEC = 1000
```

(`phy-msm-ssusb-qmp.c:28, 36, 553-569`). Worst case is ~1000 x 2 us = **~2 ms**, after which it
logs "QMP PHY initialization timeout", dumps PCS_STATUS, returns `-EBUSY` and runs the fail path
(`0x00` to POWER_DOWN, clocks off, LDOs off; 572-579). PLL programming itself is just part of the
144-pair table (e.g. `0x1f18<-0xf8`, `0x1f38<-0x07`), never read back.

Whether this PHY reaches PCS-ready within ~2 ms is **unknown** offline; the budget is small
compared to typical QMP PLL lock times.

### 3.6 What the HS PHY / DWC3 side would still need

* **HS PHY: present.** `hsphy@88e3000` (`DT:17913-17928`) with its own regulators/reset, and
  `phy-msm-snps-hs.ko` is packaged (`PKG/modules.dep:9`). DWC3's `usb-phy` phandle 0 (`DT:17871`)
  points at it.
* **Controller consumer: present as DT, missing as driver.** `ssusb@a600000` + `dwc3@a600000` are
  enabled (`DT:17835-17882`) and reference `usb-phy = <0x182 0x183>` = hsphy@88e3000 + **ssphy@88e8000**
  (`DT:17871`). But `CONFIG_USB_DWC3_MSM=m`
  (`oneplus11_a16/kernel_platform/out/kona-thinlto/msm-kernel/.config:4957`)
  and `dwc3-msm.ko` is **not** in the package (32 modules, `PKG/modules.dep`, no dwc3 entry).
  The `snps,dwc3` core is built in (`.../.config:4946`) but its child device is only created by
  `dwc3_msm_core_init()`'s `of_platform_populate()` after it has already called
  `usb_phy_init(hs)` and `usb_phy_init(ss)` (`SRC/msm-kernel/drivers/usb/dwc3/dwc3-msm-core.c:5561-5583`,
  PHY lookup at 5696-5710). That is exactly why `usb_phy_init=0` and no UDC exist today.
* **SMMU: missing.** `ssusb@a600000` carries `iommus = <0x47 0x00 0x00>`
  (`DT:17839`) with `qcom,iommu-dma = "atomic"`; `CONFIG_ARM_SMMU=m`
  (`.../msm-kernel/.config:5845`) and no `arm-smmu.ko` in `PKG/modules.dep`. Bringing up DWC3
  therefore also needs the SMMU provider, or the child will defer/fail DMA attach (exact outcome
  unknown offline).
* **Cable/charger side: present** (pdphy + smb5 + usbpd), but not wired to the SS PHY because the
  PHY has no `vbus_nb`/`id_nb` and this extcon exposes no charger cables. Cable state would only
  reach the PHY via `notify_connect()`/`notify_disconnect()` from the controller
  (`phy-msm-ssusb-qmp.c:783-814`), and `cable_connected` is otherwise permanently false - which
  changes `msm_ssphy_power_enable()`'s device-mode behaviour (`phy-msm-ssusb-qmp.c:688-714`).

## 4. Risk list for an init stage

1. **Unpowered register access -> external abort / NoC error.** The PHY node has no GDSC supply, so
   `msm_ssusb_qmp_gdsc()` votes only the dummy regulator (`phy-msm-ssusb-qmp.c:240-257` via
   `regulator/core.c:2176-2188`). If `0x88e8000` sits in `usb30_prim_gdsc` and that domain is
   collapsed, the first `writel_relaxed` in `configure_phy_regs()` (365-380) is an unclocked/
   unpowered access. The boot log shows this domain does get turned off in the current flow:
   `usb30_prim_gdsc: disabling` at 31.725788 s (`RT/raw-diagnostic-extract.txt:895`).
2. **Silently ignored clock-enable failures.** `msm_ssphy_qmp_enable_clks()` discards every
   `clk_prepare_enable()` return (883-906). `aux_clk`/`com_aux_clk` are `BRANCH_HALT` branches, so a
   stuck branch returns `-EBUSY` after ~200 us with a `WARN_CLK`
   (`SRC/msm-kernel/drivers/clk/qcom/clk-branch.c:106-121`), and init would then write the PHY
   anyway. (`pipe_clk` itself is `BRANCH_HALT_DELAY`, i.e. `udelay(10)` and no halt polling on
   enable - `gcc-sm8250.c:3896`, `clk-branch.c:106-107` - so it cannot hang on a dead PLL.)
3. **PCS-ready timeout is ~2 ms.** With no PLL-lock poll, a slow lock yields `-EBUSY` and an
   immediate power-down (`phy-msm-ssusb-qmp.c:553-579`). A retry must redo the full
   regulator/clock/reset/table sequence; there is no partial-resume state.
4. **Reset errors are ignored.** `ret` from `msm_ssphy_qmp_reset()`/`_dp_combo_reset()` is
   overwritten at 539, so a failed assert/deassert still leads to register writes against a PHY
   possibly held in reset (582-686, 527-539).
5. **No port-select / mode flags.** Probe never sets `phy.flags`, so `PHY_LANE_A/B`,
   `PHY_HOST_MODE`, `DEVICE_IN_SS_MODE` are all 0 (1147-1153). Consequences: no `TYPEC_CTRL`
   write and an `NO SW PORTSELECT` error when `CONFIG_PINCTRL` is set (393-444); autonomous mode
   picks the host-style event select (210-238); and `msm_ssphy_power_enable()` treats the PHY as
   device mode, cutting LDOs whenever `cable_connected` is false (688-714).
6. **`cable_connected` is permanently false without a controller.** `set_suspend(0)` then writes
   power-up but skips autonomous mode (766-771), and `set_suspend(1)` powers the PHY down and kills
   clocks/LDOs (738-757). Calling resume without a prior successful init powers up an
   unconfigured PHY.
7. **`0xffff` offset trap.** `qcom,qmp-phy-reg-offset[6]` is `0xffff`; only the `dp-combo`
   compatible avoids it. Re-using this node as `qcom,usb-ssphy-qmp-usb3-or-dp` would write
   `base+0xffff`, far outside the `0x3000` mapping (`DT:17940`, `phy-msm-ssusb-qmp.c:454-461`).
8. **Sleep context required.** `msm_ssphy_qmp_init()` uses `usleep_range()` (557) and calls clock/
   regulator APIs; it must run from process context (dwc3-msm calls it from its work path,
   `dwc3-msm-core.c:5552-5573`), never from IRQ context.
9. **kexec handoff is not cleaned.** Enabling PMIC IRQs (pdphy/smb5) and leaving ACC enables set
   through kexec is a pre-existing gap (no `.shutdown` in the arbiter or PMIC drivers,
   `spmi-pmic-arb.c:1915-1923`). A PHY stage neither fixes nor worsens it, but must not assume a
   clean SPMI interrupt state on the next boot.
10. **Behavioural drift if charger cables ever appear.** If the pdphy extcon later advertises
    `EXTCON_CHG_USB_*`, the core will register type notifiers and schedule `chg_work` at probe time
    (`PATCHED/.../phy.c:399-422, 449-450`), producing a uevent and power-supply current updates
    during probe.

## 5. Unknowns (explicit)

1. **APID 31 peripheral identity.** APID assignment comes from the arbiter's hardware
   PPID->APID table (`spmi-pmic-arb.c:874-916, 943-971`); this DT cannot name it. Under the
   `(sid<<4)|(per>>8)` convention it would be SID 1 / peripheral 0x1F, a device the effective DT
   does not describe - hypothesis only.
2. **Causality of the `spurious spmi irq received for apid=31` WARN.** One sample, reserve5 slot 7
   (bootcount 1519), not uniquely same-boot bound, single occurrence; the 5.15 Arm B kernel is the
   *likely but unproven* source of leftover ACC state. What is established: the SS PHY driver
   cannot produce it (no SPMI access, section 2.4).
3. **Whether `0x88e8000` is gated by `usb30_prim_gdsc`.** No genpd/GDSC link in the DT; needs
   hardware docs or runtime GDSC-state readback.
4. **Actual GDSC domain state at the moment a future init would run** (bootloader-retained vs
   collapsed). `qcom,retain-regs` (`DT:3863`) suggests retention but does not prove it.
5. **Whether PCS_STATUS clears within ~2 ms on this PHY/silicon** (and the real PLL lock time).
   Requires hardware.
6. **Exact GCC register writes caused by the probe-time `clk_set_rate(aux_clk)`** (whether the RCG
   is reprogrammed or short-circuits to the identical 19.2 MHz value). Needs runtime tracing.
7. **DWC3 bring-up outcome with `CONFIG_ARM_SMMU=m` and no SMMU module** - defer vs DMA-attach
   failure. Requires the module or a runtime test.
8. **Whether the 1 kHz `usb3_phy_wrapper_gcc_usb30_pipe_clk` stub matters for any consumer**
   (rate-based calculations in DWC3 or CCF debugfs). The mux/enable path works; rate semantics are
   a placeholder.
9. **`status=<unavailable>` provenance in the diagnostic** - inferred here as "property absent"
   (node has none, and the node bound). The diagnostic's own source was not audited.

## 6. Read-only reproduction

```sh
# probe inventory / absence of enables in probe
sed -n '931,1159p' SRC/msm-kernel/drivers/usb/phy/phy-msm-ssusb-qmp.c
awk 'NR>=931 && NR<=1159' SRC/msm-kernel/drivers/usb/phy/phy-msm-ssusb-qmp.c \
  | grep -nE 'readl|writel|regulator_enable|clk_prepare|reset_control_(assert|deassert)|request_irq|extcon_register'

# patched extcon path actually compiled for Arm B
sed -n '364,453p' PATCHED/drivers/usb/phy/phy.c
sed -n '717,741p' PATCHED/drivers/usb/phy/phy.c

# DT node and phandle resolution
sed -n '17930,17947p' DT; sed -n '3719,3731p' DT; sed -n '3702,3708p' DT

# SPMI WARN mechanism
sed -n '537,625p' SRC/msm-kernel/drivers/spmi/spmi-pmic-arb.c
sed -n '1915,1923p' SRC/msm-kernel/drivers/spmi/spmi-pmic-arb.c

# package contents
cat PKG/modules.dep
```

## 7. Verdict

* Binding is real but inert: no clocks, regulators, resets, IRQs, notifiers or PHY registers are
  touched by probe after the extcon stage; the PHY is registered in `phy_list` and nothing else.
* No shutdown/remove path runs at kexec for this device, and none would touch hardware if it did.
* The SS PHY registers no extcon notifiers on the pdphy, and no PD/charger event can reach its
  init/suspend/power code. It also cannot leave any PMIC interrupt enabled; the APID 31 WARN is an
  SPMI arbiter handoff artifact owned by the PMIC IRQ drivers.
* A future init stage has its clocks, resets, LDOs, init table and register map present in the
  7216 package, but two structural gaps remain: the missing `usb3_dp_phy_gdsc` (no power vote for
  `0x88e8000`) and the missing `dwc3-msm`/`arm-smmu` modules that would drive the PHY normally.
