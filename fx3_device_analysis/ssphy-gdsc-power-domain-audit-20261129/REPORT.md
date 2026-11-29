# SS PHY GDSC / power-domain audit — Kona/SM8250 (PEDM00)

Date: 2026-11-29. Offline-only audit. No device, ADB, fastboot, build, or binary mutation was used.

## Executive answer

**Operational answer: treat `ssphy@88e8000` as dependent on `usb30_prim_gdsc`. A direct PHY MMIO access while `usb30_prim_gdsc` is off is not safe and may fault or hang.** In the current package the domain is not voted by the SS PHY, is not voted by DWC3 because the controller driver is absent/unbound, and the regulator core explicitly disables the initially-on `usb30_prim_gdsc` about 30–32 seconds into the 5.15 boot.

**Precision label:** the exact silicon power-island membership of the flat vendor register window `0x88e8000..0x88eafff` is **INFERRED**, not proven by a hardware manual. What is **PROVEN** is narrower but decisive for engineering: Kona has no separate USB3/DP PHY GDSC in the effective DT or SM8250 GCC driver; upstream assigns `USB30_PRIM_GDSC` only to the USB controller wrapper; the vendor PHY driver has a hook for a PHY GDSC but Kona leaves it as a dummy regulator; and runtime collapses `usb30_prim_gdsc` with no consumer. No local evidence proves the PHY is always-on/CX-powered. Therefore a read/write diagnostic must not treat the region as freely accessible.

## 1. Device-tree GDSCs and consumers

### PROVEN — USB-related GDSC nodes in the effective DT

Effective DT: `/home/bruce/kernel_build/fx3_device_analysis/scm-readiness-candidate-r1-20261129/evidence/final-effective-pass1.dts` (cited below as `DTS`).

| node | reg | regulator-name | flags/parents | phandle | consumers |
|---|---:|---|---|---:|---|
| `qcom,gdsc@10f004` | `<0x10f004 0x04>` | `usb30_prim_gdsc` | `qcom,retain-regs`; **no `parent-supply`/`vdd_parent-supply`** | `0x181` | only `ssusb@a600000` `USB3_GDSC-supply` |
| `qcom,gdsc@110004` | `<0x110004 0x04>` | `usb30_sec_gdsc` | `qcom,retain-regs`; **no parent** | `0x187` | only `ssusb@a800000` `USB3_GDSC-supply` |

Evidence: prim node `DTS:3859-3864`, sec node `DTS:3867-3872`, aliases `DTS:40315-40316`; the complete phandle references are only the node declarations at `DTS:3864/3872` and consumers at `DTS:17848/17975`. There is no `usb3_dp_phy_gdsc` or USB-PHY-named GDSC in the effective DT, no `power-domains` property anywhere in the USB node range, and no parent supply inside either USB GDSC node; negative-search evidence is preserved in `evidence/dt-effective-extract.txt`.

### PROVEN — who references the GDSCs

* `ssusb@a600000` starts at `DTS:17835`; it has `USB3_GDSC-supply = <0x181>` at `DTS:17848`, resolving to `usb30_prim_gdsc`.
* Child `dwc3@a600000` starts at `DTS:17867`; it has **no** GDSC supply or `power-domains` property.
* `hsphy@88e3000` starts at `DTS:17913`; it has `vdd`, `vdda18`, `vdda33`, ref clock and reset, but **no** GDSC supply or `power-domains` property (`DTS:17913-17928`).
* `ssphy@88e8000` starts at `DTS:17930`; it has only `vdd-supply = <0x186>` and `core-supply = <0x7c>` at `DTS:17934/17937`, plus clocks/resets at `DTS:17941-17944`. It has **no** `usb3_dp_phy_gdsc-supply`, no `USB3_GDSC-supply`, and no `power-domains` property.
* `ssusb@a800000` has `USB3_GDSC-supply = <0x187>` at `DTS:17975`, resolving to `usb30_sec_gdsc`; the secondary node is disabled.

The vendor source DT is identical structurally: `usb30_prim_gdsc` at `kona.dtsi:1278-1283`, `usb30_sec_gdsc` at `1285-1290`, primary consumer `USB3_GDSC-supply = <&usb30_prim_gdsc>` at `kona-usb.dtsi:23`, primary SS PHY supplies only `vdd`/`core` at `kona-usb.dtsi:143-146`, and SS PHY clocks/resets at `kona-usb.dtsi:309-321`.

### PROVEN — driver supply names versus DT supplies

`phy-msm-ssusb-qmp.c` requests:

* `devm_regulator_get(dev, "vdd")` at line 1123 — DT provides `vdd-supply` (`pm8150_l18` in source DT).
* `devm_regulator_get(dev, "core")` at line 1130 — DT provides `core-supply` (`pm8150_l9` in source DT).
* `devm_regulator_get(dev, "usb3_dp_phy_gdsc")` at line 1137 — Kona DT provides **nothing**. Runtime consequently prints `supply usb3_dp_phy_gdsc not found, using dummy regulator`.

## 2. GCC/GDSC hardware and upstream topology

### PROVEN — SM8250 GCC USB GDSC identities

Both vendor `msm-kernel` and common/upstream-style `gcc-sm8250.c` define:

* `usb30_prim_gdsc`: `.gdscr = 0xf004`, `.pwrsts = PWRSTS_RET_ON` (`msm-kernel/drivers/clk/qcom/gcc-sm8250.c:4045-4051`; common `3266-3272`).
* `usb30_sec_gdsc`: `.gdscr = 0x10004`, `.pwrsts = PWRSTS_RET_ON` (`msm:4053-4059`; common `3274-3280`).
* Both are registered in the GCC GDSC array (`msm:4302-4309`; common `3519-3526`) and exposed through the GCC descriptor (`msm:4399-4408`; common `3616-3624`).

The GCC base is `0x100000`; therefore `0x100000 + 0xf004 = 0x10f004` and `0x100000 + 0x10004 = 0x110004`, exactly matching the downstream standalone GDSC regulator nodes. There is **no** `gcc_usb3_phy_gdsc`/`usb3_dp_phy_gdsc` object in SM8250 GCC.

### PROVEN — upstream power-domain placement

The local upstream-style `sm8250.dtsi` in `oneplus11_a16/kernel_platform/common` shows:

* GCC is a power-domain provider with `#power-domain-cells = <1>` at `sm8250.dtsi:475-480`.
* `usb_1_qmpphy: phy@88e9000` and its child USB SS PHY have clocks and resets but **no `power-domains`** (`sm8250.dtsi:2278-2320`).
* `usb_1: usb@a6f8800`, the controller wrapper, has `power-domains = <&gcc USB30_PRIM_GDSC>` at `sm8250.dtsi:2447`; the DWC3 child at `0xa600000` is inside that wrapper node (`2451-2460`).
* `usb_2` similarly uses `USB30_SEC_GDSC` at `2498`.

Thus the requested upstream fact is verified: the upstream QMP PHY node has no power-domain reference, while the USB controller wrapper does. This proves the Linux DT modeling; it does **not** by itself prove the PHY is outside the silicon power island, because normal upstream operation can power the controller wrapper before invoking PHY init.

### INFERRED versus UNKNOWN — physical dependency of `0x88e8000`

No local source, DT, binding, or documentation explicitly says either “the Kona USB QMP PHY at `0x88e8000` is inside `usb30_prim_gdsc`” or “it is always-on/CX-powered”. That hardware fact remains **UNKNOWN** at strict evidence level.

The operational inference is nevertheless strong:

1. SM8250 has only `usb30_prim_gdsc`/`usb30_sec_gdsc` for USB in GCC; no separate PHY GDSC exists.
2. Newer Qualcomm DTs in the same vendor tree do model a separate `gcc_usb3_phy_gdsc` and connect it as `usb3_dp_phy_gdsc-supply` (Kalama: `kalama-usb.dtsi:149`, GDSC node `kalama-gdsc.dtsi:223-233`; Crow: `crow-usb.dtsi` around 131 and parent setup `crow.dtsi:3283-3286`). Kona does not.
3. The PHY driver’s own power sequence expects to enable such a GDSC before touching PHY registers.
4. In this package no controller consumer exists, so the only related power domain is collapsed.

Accordingly the correct engineering classification is **INFERRED/operational dependency**, not a proven silicon-map fact.

## 3. Driver behavior before first register access

### PROVEN — vendor 5.15 sequence

Probe only acquires clocks/resets/regulators and remaps memory; it does not enable power/clocks or dereference PHY MMIO. The actual `usb_phy_init()` path is:

1. `msm_ssphy_qmp_init()` starts at `phy-msm-ssusb-qmp.c:503`.
2. It first calls `msm_ssusb_qmp_ldo_enable(phy, 1)` at `517`.
3. That function enables `usb3_dp_phy_gdsc` first at `277` via `msm_ssusb_qmp_gdsc()` (`240-257`), then configures/enables `vdd` (`281-301`) and `core` (`303-322`).
4. Only afterward it enables clocks at `525` through `msm_ssphy_qmp_enable_clks()`: optional `ref_clk_src` and `ref_clk`, optional `com_aux_clk`, mandatory `aux_clk`, optional `cfg_ahb_clk`, then selects the pipe-clock parent and enables `pipe_clk` (`883-906`).
5. Only after regulators and clocks does it assert/deassert resets and perform the first PHY writes (`527-548`).

For the Kona primary node the DT clock names are `aux_clk`, `pipe_clk`, `pipe_clk_mux`, `pipe_clk_ext_src`, `ref_clk_src`, `com_aux_clk` (`DTS:17941-17942`; source `kona-usb.dtsi:309-317`). There is no `cfg_ahb_clk` and no separate `ref_clk` on the primary node.

### UNKNOWN/limited — 4.19 stock driver and DT

The local `lineage_sm8250_sparse` tree is indeed Linux 4.19.325 (`Makefile:2-5`), but it is sparse: it lacks the included base `arch/arm64/boot/dts/vendor/qcom/kona.dtsi` and lacks `drivers/usb/phy/phy-msm-ssusb-qmp.c`. Its local overlay only edits `&usb0`/disables `&usb1` (`oplus/kona.dtsi:935-945`). A broad search finds no `usb3_dp_phy_gdsc`, `ssphy@88e8000`, or `usb30_prim_gdsc` in that sparse checkout. Therefore 4.19 driver behavior cannot be proven from that tree.

The frozen decompiled DT evidence available locally shows the same structural pattern — `USB3_GDSC-supply` on the controller and no `usb3_dp_phy_gdsc` on `ssphy@88e8000` — but I do not use it as proof of stock 4.19 source behavior because its provenance is a frozen/package DT rather than the missing 4.19 base source. Stock 4.19 `proc-boot_dmesg` sidecars contain no GDSC lines at all (see `evidence/runtime-stock419-proc-boot-scan.txt`).

### PROVEN — where `usb3_dp_phy_gdsc` is real

The supply exists in this vendor tree on newer SoCs, notably **Kalama** and **Crow**, not on Kona. Kalama connects `usb3_dp_phy_gdsc-supply = <&gcc_usb3_phy_gdsc>` at `kalama-usb.dtsi:149`; the provider is `gcc_usb3_phy_gdsc` at `kalama-gdsc.dtsi:223-233` with parent setup in `kalama.dtsi:3823-3827`. A workspace-wide DTS search found no Kona use; only Kalama/Crow matches. No local Waipio/Lahaina match was needed or found in the final workspace scan.

## 4. Runtime evidence

### PROVEN — 5.15 captures

Offsets below are byte offsets in each run's `ffs-capture.bin`, as recorded in its `raw-diagnostic-extract.txt`:

| run | PHY supply evidence | GDSC disable evidence |
|---|---|---|
| Arm A unpatched | offset `0x19d738`, 15.790764 s: `supply usb3_dp_phy_gdsc not found, using dummy regulator` | offset `0x19e560`, 31.722735 s: `usb30_prim_gdsc: disabling` |
| Arm B patched | offset `0x19d765`, 15.587328 s: same dummy-regulator line | offset `0x1a13c8`, 31.725788 s: `usb30_prim_gdsc: disabling` |
| SCM readiness s0r1 | no SS PHY probe/supply line found in extract | offset `0x1a10ce`, 31.727121 s: `usb30_prim_gdsc: disabling` |
| SS PHY reg-contract run | offset `0x19d738`, 15.623868 s: same dummy-regulator line | offset `0x19e560`, 31.728128 s: `usb30_prim_gdsc: disabling` |

No `usb30_sec_gdsc` runtime line was found in any of these extracts. The scanned stock 4.19 pre/post `proc-boot_dmesg` sidecars contain no `usb30_prim_gdsc`, `usb30_sec_gdsc`, or `usb3_dp_phy_gdsc` line. No useful `/sys` regulator-state dump of `usb30_prim_gdsc` was present in the captures; the only state transition available is the kernel `disabling` line.

Arm B additionally proves the package did **not** initialize the PHY: runtime report records `usb_phy_init=0`, `SSPHY-WAIT result=BOUND`, no clock-enable/regulator-enable/PHY-init completion lines, and `ssusb unbound`. Thus there is no “GDSC state at actual PHY init” because init never ran. The meaningful state for a hypothetical later direct access is: initially the GDSC was on enough for regulator core to decide to disable it; after ~31.7 s it is off unless another consumer appears.

### PROVEN — late-unused regulator disable is relevant

`gdsc-regulator.c` registers every `qcom,gdsc` node as a regulator (`1039-1145`) and reads the initial enable state (`179-229`) but does not mark USB GDSCs always-on. The regulator core’s delayed late cleanup skips regulators with users or `always_on`, logs `disabling`, and calls disable for unused enabled regulators (`drivers/regulator/core.c:6139-6180`). The work is scheduled 30 seconds after late init (`6207-6234`). This exactly explains the runtime `usb30_prim_gdsc: disabling` lines. This is a regulator-framework pass over GDSC regulators, independent of whether core genpd registration replays anything.

## 5. Safety conclusion and minimal preconditions

**Not safe as-is.** A future direct read-only PHY dump or `usb_phy_init` diagnostic without DWC3 must not touch `0x88e8000` in the current package. At/after the late-unused cleanup the primary USB GDSC is off; before that point it is merely a boot-time accident/race, not a contract. Even though strict silicon membership is not proven, the risk case is exactly the one the driver’s missing `usb3_dp_phy_gdsc` hook was designed to cover.

Minimum preconditions before any PHY MMIO:

1. **Power-domain vote:** `usb30_prim_gdsc` must be enabled by a real consumer vote, not the dummy regulator. Structurally the cleanest downstream match is a Kona DT/probe contract that makes the SS PHY’s existing `usb3_dp_phy_gdsc` request resolve to a real GDSC regulator (candidate: `usb3_dp_phy_gdsc-supply = <&usb30_prim_gdsc>`), but that exact hardware mapping must be validated before relying on it. Loading/binding the real `ssusb` consumer is the alternative because it already requests `USB3_GDSC`.
2. **Analog/core rails:** enable the PHY `vdd` (`pm8150_l18`, 912 mV in DT) and `core` (`pm8150_l9`, 1.2 V/default load) regulators in the driver’s order.
3. **Clocks:** enable at minimum the driver-required primary PHY clock set: `gcc_usb3_prim_phy_aux_clk` (`aux_clk`), `gcc_usb3_prim_phy_com_aux_clk` (`com_aux_clk`), CXO/`ref_clk_src`, and the pipe clock path (`pipe_clk_mux` parented to `pipe_clk_ext_src`/`usb3_phy_wrapper_gcc_usb30_pipe_clk`, then `gcc_usb3_prim_phy_pipe_clk`). `cfg_ahb_clk` is not present for Kona primary; `ref_clk` is also absent on primary. Whether a pure CSR read truly needs the pipe clock is **UNKNOWN**; because the vendor driver enables it before MMIO, treat it as required.
4. **Reset state:** `global_phy_reset`/`phy_reset` must be deasserted before expecting meaningful PHY status. A read-only diagnostic cannot establish this from the PHY without MMIO; it needs a legitimate driver/reset-controller sequence or separate verified state.
5. **Do not rely on time-before-31.7 s:** the late cleanup is scheduled at 30 s and observed at ~31.7 s.

Read-only runtime verification before MMIO should check all of the following, without touching PHY registers:

* `/sys/kernel/debug/regulator/regulator_summary` (or the `/sys/class/regulator/regulator.N/name` + `state`/`status` entries whose name is `usb30_prim_gdsc`) shows `usb30_prim_gdsc` enabled and with a real consumer/use count, not merely initially-on.
* The same regulator view shows the `vdd`/`core` PMIC rails enabled at expected voltages.
* Boot/log output no longer contains `supply usb3_dp_phy_gdsc not found, using dummy regulator` if the DT supply contract is fixed.
* `/sys/kernel/debug/clk/clk_summary` shows nonzero prepare/enable counts for `gcc_usb3_prim_phy_aux_clk`, `gcc_usb3_prim_phy_com_aux_clk`, `gcc_usb3_prim_phy_pipe_clk`, the pipe mux/source path, and the CXO/ref source. Exact field widths vary; use the clock names, not column positions.
* No new `usb30_prim_gdsc: disabling` line appears after the consumer vote is established.

Only after those checks pass should a limited read of known-safe status registers be considered. Reads can have side effects on clear-on-read registers, so “read-only dump” should still be restricted to documented status/ID locations.

## Explicit unknowns

1. Exact silicon power-island membership of every subrange in vendor flat `0x88e8000..0x88eafff` — **UNKNOWN**; dependency is an engineering inference, not a proven manual fact.
2. Whether upstream’s lack of `power-domains` on `usb_1_qmpphy` means “outside the GDSC” or merely “powered indirectly after controller power-up” — **UNKNOWN** from DT alone.
3. 4.19 stock QMP PHY driver behavior — **UNKNOWN locally**, because the sparse checkout lacks the driver and base Qualcomm DTS.
4. Whether 4.19 stock Kona DT formally omitted `usb3_dp_phy_gdsc-supply` — strongly suggested by the frozen/effective DT shape but **not proven from 4.19 source** locally.
5. Whether pipe clock is strictly necessary for a small CSR read, as opposed to full PHY initialization — **UNKNOWN**; treat as required because the driver does.
6. No captured `/sys` regulator snapshot of `usb30_prim_gdsc` exists, so its exact post-cleanup sysfs state is inferred from the kernel `disabling` operation rather than independently read back.

## Evidence files

All evidence files are relative to this report directory:

* `evidence/dt-effective-extract.txt`
* `evidence/dt-vendor-kona515-extract.txt`
* `evidence/dt-upstream-sm8250-extract.txt`
* `evidence/dt-newer-soc-usb3dp-gdsc-extract.txt`
* `evidence/driver-ssphy-qmp-extract.txt`
* `evidence/driver-gcc-gdsc-regulator-extract.txt`
* `evidence/runtime-gdsc-extract.txt`
* `evidence/runtime-stock419-proc-boot-scan.txt`
* `evidence/lineage419-and-frozen-dt-extract.txt`
