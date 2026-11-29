# HS PHY → DPDM → SMB5 dependency audit

## Decision

The smallest justified addition is the exact dist module
`phy-msm-snps-hs.ko`. Its `modinfo` dependency is only `qcom-scm`, already
packaged and loaded before HS PHY. The candidate package therefore grows from
28 to 29 modules. The existing clock, reset, and RPMh regulator provider
modules are already in the tested 28-module package; no additional supplier
module is supported by the current dependency evidence.

The earlier SMB5 capture establishes the immediate runtime blocker as
`88e3000.hsphy not ready`. It does not identify which HS-PHY clock, reset, or
regulator supplier is live-bound. Those provider statuses remain unknown.
This candidate adds bounded observation for the HS-PHY driver and its DPDM
regulator object so a later capture can resolve that gap.

## Effective device-tree references

The references below come from the frozen effective base plus stock DTBO DTS
at `source/input/mask-baseline/candidate-effective-base-plus-stock-dtbo.dts`.
The shown phandle numbers are evidence for this frozen tree only. Runtime
diagnostics read the properties from the live tree; they do not embed these
phandle values.

| Consumer resource | Frozen reference | Provider node | Existing package/module | Runtime evidence from prior capture |
|---|---|---|---|---|
| `ref_clk_src` | `clocks = <0x15 0x00>` | `/soc/rsc@18200000/drv@2/clock-controller`, `qcom,sm8250-rpmh-clk` | `clk-rpmh.ko` plus its existing `qcom_rpmh.ko` and `cmd-db.ko` closure | Modules are in the old package/load plan; no exact HS clock lookup/bind result was captured. Unknown. |
| `phy_reset` | `resets = <0x16 0x1b>` | `/soc/qcom,gcc@100000` | `gcc-sm8250.ko` plus existing `clk-qcom.ko` / `gdsc-regulator.ko` closure | Capture logged `gcc BOUND` and `Registered GCC clocks`; reset-controller availability was not separately checked. |
| `vdd` | phandle `0x7b` | `/soc/rsc@18200000/drv@2/rpmh-regulator-ldoa5/regulator-pm8150-l5` | `rpmh-regulator.ko`, `qcom_rpmh.ko`, `cmd-db.ko`, and `qcom_ipc_logging.ko` are already present and loaded | RPMh regulator module load is in the old capture. No LDOA5 provider bind/object was recorded. Unknown. |
| `vdda18` | phandle `0x184` | `/soc/rsc@18200000/drv@2/rpmh-regulator-ldoa12/regulator-pm8150-l12` | Same existing RPMh regulator closure | No LDOA12 provider bind/object was recorded. Unknown. |
| `vdda33` | phandle `0x185` | `/soc/rsc@18200000/drv@2/rpmh-regulator-ldoa2/regulator-pm8150-l2` | Same existing RPMh regulator closure | No LDOA2 provider bind/object was recorded. Unknown. |
| HS module software dependency | `modinfo depends=qcom-scm` | Qualcomm SCM provider | `qcom-scm.ko`, already in baseline and loaded before HS PHY | Available in the baseline package; no new module is required. |

No explicit `status` property appears on `/soc/hsphy@88e3000` in the effective
tree. The target node has compatible `qcom,usb-hsphy-snps-femto`; its `reg`
resources are `hsusb_phy_base` at `0x88e3000` and `eud_enable_reg` at
`0x88e2000`. The same HS driver may also probe the enabled second HS PHY at `88e4000`. Driver registration is not limited to one platform node. Acceptance is specifically for `88e3000.hsphy` and its DPDM object; the second node cannot substitute for that target. Its node has no EUD status resource, so the driver's EUD keep-power branch does not apply there.

The prior capture also contains `rpmh: probe of af20000.rsc failed with
error -22` and missing RPMh addresses for `smpf1`, `smpf2`, and `ldof1` through
`ldof7`. It does not name the three HS-PHY `ldoa` regulators. This is a
specific unresolved provider risk; it is not evidence that those three
supplies failed or succeeded.

## SMB5 consumer association

The effective SMB5 node has `dpdm-supply = <0x182>`, and the HS PHY node has
that same phandle. In the matching source, `smblib_request_dpdm()` checks for
`dpdm-supply` and calls `devm_regulator_get(chg->dev, "dpdm")`. Regulator
core forms `dpdm-supply`, parses its phandle, and looks up a regulator by that
OF node. The HS PHY driver sets `dpdm_rdesc.name` from the HS node basename,
sets `cfg.of_node = dev->of_node`, and registers it with the HS platform
device as parent. Regulator core exposes it as a regulator class device with
that parent and OF node.

The new diagnostic enumerates `/sys/class/regulator` metadata only. It
reports the matching class object ID, `name`, `of_node` link, `device` parent
link, and whether `88e3000.hsphy/driver` is present. It does not read a
regulator state or voltage. Failed opens, empty attributes, read errors,
readlink failures, and a completed no-match scan are logged distinctly.

## Matching HS-PHY module and ABI

The payload is copied byte-for-byte from the build's `kona-thinlto/dist`:

- SHA-256: `401aed3c370f99ec8d59a1ae5a02b2cbf11a21ba4e09a77fdd5cbca3fe7c1031`
- Size: 458,440 bytes
- `modinfo`: name `phy_msm_snps_hs`; alias for `qcom,usb-hsphy-snps-femto`;
  dependency `qcom-scm`; vermagic `5.15.197-g8b939bbf6d30-dirty ... aarch64`
- Build config: `CONFIG_MSM_HSUSB_PHY=m`
- Exact build `.cmd`, `.o.cmd`, `.mod.cmd`, build source, and config snapshot
  are in `source/input/evidence/`.

The strict audit used the actual Image hash
`0ff4cfba48ec933b9aa5683a3ccd0240e0f1640ea1cd1c544fc261e29448de0d`, kernel
Module.symvers SHA
`b728e000817dc26692a2a6f2dd69fbd8104a47e83cbbcd764f29a23dd79ea90f`, and
peer-only Module.symvers SHA
`925ddca2c4bde9d8c9b1e902e74e3119194cc33036a1dfe2164204394b1512ae`.
All 1,314 imports across 29 final CPIO modules match: 1,255 kernel imports,
59 peer-only imports, zero mismatches, zero untracked imports. HS PHY accounts
for 53 imports (52 kernel, 1 peer-only), with no mismatch or unknown import.
No GKI CRC table or vermagic rewrite was used.

## Probe and EUD boundary

The driver's normal probe maps the `eud_enable_reg` resource. After registering
the USB2 PHY and DPDM regulator, it reads the bootloader EUD status. If EUD is
already enabled, it calls `msm_hsphy_enable_power(phy, true)` to keep the EUD
session's LDOs on. The DPDM regulator enable callback also reads that status;
when enabled it marks the DPDM request active and returns without changing
the PHY registers. This is concrete driver behavior and a possible power-side
effect of loading the provider. The init diagnostics do not access raw MMIO,
do not load an EUD module, and do not write a PHY/EUD register.

`usb_add_phy_dev()` and platform-driver bind do not establish that
`usb_phy_init()`, a USB controller, UDC, or a data path succeeded. The
provider-only arm does not load SMB5. The SMB5 arm loads HS PHY first, waits
up to 12 seconds for the platform driver link, then loads SMB5 exactly once.
Neither arm loads SS PHY, generic PHY, PDPHY, redriver, EUD, DWC3, UFS, or a
writer module.
