# Exact HS-PHY module and package audit

## Binary identity

The only PHY module added is copied byte-for-byte from
`oneplus11_a16/kernel_platform/out/kona-thinlto/dist/phy-msm-snps-hs.ko`.
The frozen payload in this directory and each final CPIO has SHA-256
`401aed3c370f99ec8d59a1ae5a02b2cbf11a21ba4e09a77fdd5cbca3fe7c1031`
(458,440 bytes). The exact source from the build checkout is
`source/input/evidence/phy-msm-snps-hs.build-source.c`, SHA-256
`b0b6f7711e7d9324fed0cc7cbe60955b004e9306930563e3c452b61e6424e16a`.

Build metadata snapshots:

| Artifact | SHA-256 |
|---|---|
| `.phy-msm-snps-hs.ko.cmd` | `7baf9d45811f4bb76b3bd52f59cf397d34f88737f619c6b812814536c22dcc07` |
| `.phy-msm-snps-hs.o.cmd` | `a368b1518c15c96d601e1054b3ed58ea5f03d0161dc065b98e14fe64e4d8e7d4` |
| `.phy-msm-snps-hs.mod.cmd` | `d4f4457d66bbfffea277b70437e22f4da9c31edbda44547cc84bab12ccd5eb26` |

`modinfo` reports module name `phy_msm_snps_hs`, the exact FEMTO OF alias,
`depends=qcom-scm`, and the unmodified 5.15.197 `g8b939bbf6d30-dirty`
vermagic. The kernel config snapshot has `CONFIG_MSM_HSUSB_PHY=m`. The
baseline CPIO already contains the exact matching `qcom-scm.ko`, and the
final `modules.dep` resolves HS PHY to `modules/qcom-scm.ko`.

## Exact-image import audit

Both candidate package audits use the strict Image-first Module.symvers
`b728e000817dc26692a2a6f2dd69fbd8104a47e83cbbcd764f29a23dd79ea90f` and
peer-only Module.symvers
`925ddca2c4bde9d8c9b1e902e74e3119194cc33036a1dfe2164204394b1512ae`.
The final 29-module package has 1,314 imports: 1,255 resolved to the kernel
table, 59 to the peer-only table, zero CRC mismatches, zero unknown imports,
and module_layout is present in every module. HS PHY has 53 imports (52
kernel and 1 peer-only), zero mismatches, and zero untracked symbols. The
full per-symbol results are in each arm's `module-abi-audit.json`.

The package intentionally contains the SMB5 module in both arms so the CPIO
pair stays identical except for `init`. Arm A does not load it; Arm B loads it
once after the HS-PHY wait. The PHY-family allowlist is exact: the only module
whose basename contains `phy` is `phy-msm-snps-hs.ko`.
