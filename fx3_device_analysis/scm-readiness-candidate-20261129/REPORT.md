# SCM readiness S0 candidate — incremental offline REPORT

Date: 2026-11-29  
Directory: `/home/bruce/kernel_build/fx3_device_analysis/scm-readiness-candidate-20261129/`

Scope: private offline implementation, packaging and static audit only. **No ADB, fastboot, ARTEMIS, device prepare/boot, SMC, MMIO, manual module load, SysRq/watchdog change, or runtime result exists for this task.** Shared source, shared Kbuild output, `PROGRESS.md`, original modules, old candidates and other directories were not modified. No checkout/worktree/subagent was created.

## 1. Selected baseline — explicit choice

Selected baseline is the tested 7216 package, not the older/smaller 29-module design sketch:

- tested image: `7216c140777dc936578ae273212bfad5446f17611a01990081eeaf2134084db9`
- frozen kernel Image: `0ff4cfba48ec933b9aa5683a3ccd0240e0f1640ea1cd1c544fc261e29448de0d`
- 7216 DTB: `2800295f7065db99cca0e1f5daa044bdaab60b0fc126105b3987c6040111381f`
- cmdline: `91fce6a370f0f8d4cba3a7685c3db05a90fae7554498a9d4e19c3024914b1e27`
- 7216 CPIO: `3276fd813f7f994b142b7d4142555b5cab6153483c4ef4afcc0bf0f5399b2c4e`

Reason: 7216 is the current tested package with the latest SS PHY register repair, PDPHY/USBPD evidence, 14-IIO rebasing, RTC/ADC5, HS-DPDM/SMB5, original helper PDC, and TLMM standard reserved-mask/173-real-read diagnostics. The older 29-module SCM sketch predates that proven PDPHY chain and was not stacked or mixed. No parallel USB-PHY core-build artifact was used.

The S0 delta is intentionally narrow:

1. DT adds only `/firmware/qcom_scm { compatible = "qcom,scm"; }`.
2. init removes the SSPHY load block while retaining the packaged SSPHY payload.
3. init replaces the one `qcom-scm.ko` load with one explicit diagnostic-parameter load plus gates/evidence.
4. CPIO payload `modules/qcom-scm.ko` is replaced by the reviewed v2 module.

## 2. Final artifacts

| artifact | SHA-256 / result |
|---|---|
| boot-v2 image `candidate/usb-cascade-repair.img` | `9367663933073c221b59e282222c32f3d3b793c30b8b5665e378e7223648f249` |
| candidate base DTB `candidate/dtb-v3e.dtb` | `2544c3edd70d34b3e461eea624eddddf3cf5fcb37e5055b4d588a10099cc9611` |
| merged effective DTB, pass1/pass2 | both `1d9aea54dbcfeeedcc5429aa01c4202ded652d06fa5ad60d321f24e2627499ec` |
| candidate CPIO | `8917167e5aaed0c324673309719f3c05af8873bbfb05dc06562bef2c42efd346` |
| gzip ramdisk | `d32f62cf22335b154fd08b983724d8e2714f01974c795bf102301f2182cc83b2` |
| init binary | `a9c01f0f60d7d7325aca3e3891ae1a95ff42a7e372d5653c9fea7f12b797de95` |
| kernel Image | unchanged frozen `0ff4cfba48ec933b9aa5683a3ccd0240e0f1640ea1cd1c544fc261e29448de0d` |
| cmdline | unchanged `91fce6a370f0f8d4cba3a7685c3db05a90fae7554498a9d4e19c3024914b1e27` |
| reader kernel `rkernel` | unchanged `f069eb0bdc19c5a74f0d87fbe01fa8d35746e7b08fc12101c2e1abf1b7d969dd` |
| reader initrd `rinitrd` | unchanged `a05465ade2737fd7ab4850400b80821f41a86f7eb126580d6cda23e22b7bf9bc` |
| replacement SCM payload | `8eefb6e0332de34f04f2bd20c831e03646d9460e9e9bdec137a061675cbae445` |

Two consecutive offline rebuilds produced identical hashes for image/CPIO/gzip/init/DTB (`logs/rebuild-reproduction.txt`).

Rebuild command:

```sh
python3 /home/bruce/kernel_build/fx3_device_analysis/scm-readiness-candidate-20261129/builder/build_candidate.py
```

## 3. DT delta and overlay validation

`evidence/dt-validation.json` is the authoritative machine-readable result.

- packed-base semantic diff: exactly one added node `/firmware/qcom_scm`, exactly one property `compatible`
- effective stock-DTBO semantic diff: same single node/property
- compatible is exactly one string `qcom,scm`; no status was needed, so it is absent/available by default
- no `reg`, clocks, interrupts, `qcom,scm-v1.1`, fallback compatible, dload address, or TEE bridge node
- stock DTBO unchanged: `568bfdda1182c544dff3c6b3d5f1aeed0c75210b4c59b5435527c967792c1cf6`
- two independent stock-DTBO merges are byte-identical
- SCM node has no phandle; base/candidate phandle count remains 1694 and the phandle map is unchanged
- all 14 PDPHY IIO forward references remain byte-identical to 7216 and resolve after overlay to SMB5 phandle `0x7ac` in the original order
- because the input DTB is pinned to 7216, the latest 13-entry register repair, no sentinel, and corrected clock contract are retained; no old 15-entry table/sentinel/wrong clock was reintroduced

## 4. SCM payload/export compatibility

The packaged CPIO path remains `modules/qcom-scm.ko`; its bytes are exactly the reviewed v2 `qcom-scm-diag.ko`. `evidence/modinfo-scm.txt` shows internal module name `qcom_scm`, empty depends, expected OF aliases and the three diagnostic parameters.

`evidence/scm-provider-export-audit.json` compares the exact original provider rows with the v2 private `Module.symvers`:

- original provider exports: 121
- replacement provider exports: 121
- missing: 0; added: 0; CRC mismatches: 0

Thus there was no provider CRC drift and no CRC/header rewriting.

## 5. Init behavior implemented

`candidate/init_kexecfull.c` and `.patch` are the complete source/diff.

Before module load, read-only runtime flattened-DT gates require:

- `/firmware/qcom_scm` compatible exactly `qcom,scm` (single string)
- status absent or okay/ok
- no interrupt/clock/reg/dload properties
- exactly one matching SCM node under `/firmware`, no v1.1 and no TEE bridge node

Only then does init issue exactly one:

```text
finit_module("/modules/qcom-scm.ko",
 "download_mode=0 diag_skip_dload_query=1 diag_skip_kexec_poweroff_actions=1")
```

The result log explicitly says rc=0 is not probe proof. Postload validation waits up to 12 s for unique platform OF association/binding and reads:

- `/sys/module/qcom_scm/parameters/download_mode` must encode false (`N/0/false` accepted; not assumed to be `1`)
- both diagnostic booleans must encode true (`Y/1/true` accepted)

If any pre/post gate fails, init preserves capture and ends the SCM experimental phase before loading SCM-dependent peers; later dependency failures are therefore not misattributed to the provider. If the gate passes, the original proven 31-module load order continues. `phy-msm-ssusb-qmp.ko` remains packaged but is not loaded.

Read-only `SCM-LIVE` lines record OF path/compatible/status/no-IRQ state, unique platform device/driver/binding, module parameter state, and pre-kexec binding. Convention is explicitly `unknown` because there is no visible sysfs value; the init does not use private struct offsets and does not issue extra SMC queries.

## 6. Module ABI and dependency closure

`candidate/module-abi-audit.json` uses kernel-first frozen-vmlinux CRCs plus `candidate/actual-peer.Module.symvers` generated from the original peer rows with qcom-scm rows replaced by the v2 module's actual exports:

- 32 packaged modules
- 1502 modversion imports
- 63 peer imports
- 0 CRC mismatches
- 0 untracked imports

`candidate/module-dependency-closure.json` independently recomputes the dependency graph from packaged module imports:

- dependency edges: 26
- exact S0 load order count: 31
- `phy-msm-ssusb-qmp.ko` packaged but not in load order
- closure/order validation: PASS

`modules.dep` is byte-identical because provider symbols/dependencies did not change.

## 7. Conditional callers recheck

`evidence/conditional-callers-recheck.md` reverifies the actual effective DT/module set:

- PDC has no `qcom,scm-spi-cfg`, so it remains MMIO rather than SCM
- Kona TLMM is not IPQ8064, so `intr_target_use_scm` remains false
- HS PHY imports `qcom_scm_io_writel` but S0 establishes no init/host/suspend trigger; no DWC3/UDC or PHY init is performed
- `secure_buffer` has no packaged consumer edge
- retained `usbpd.ko` and `qpnp-pdphy.ko` have zero SCM/qtee modversion imports and no source token hits
- no WAITQ/EL3 hang is claimed solved

## 8. kexec/shutdown interpretation

`evidence/kexec-shutdown-path.txt` plus `evidence/kexec-shutdown-s0-note.md` statically tie the actual kexec command to `kernel_restart_prepare("kexec reboot")` and then `device_shutdown()`. The v2 diagnostic skip is string-scoped and one-shot for exact `"kexec reboot"`; ordinary restart/halt/poweroff policy is otherwise unchanged. The shutdown skip log occurs after capture/dump ordering if emitted, so this candidate does not promise capture of that message. Reader return would be only a handoff result, not proof of all SMC/PMIC health.

## 9. What is excluded / not established

- EUD, DWC3/controller, redriver, IOMMU, UFS and SSPHY activation are not loaded/performed.
- No PHY init, link training, role switching, UDC or USB data transfer is performed.
- No SysRq, watchdog, recovery flow, source lock/feature, or module source change was added.
- No device result exists. Binding, reader compatibility, stock restoration, SPMI post-state and any EL3/WAITQ behavior remain runtime unknowns for separate root review/authorization.
