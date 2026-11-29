# Stage-A qcom_dma_iommu/CMA provider offline candidate — strict ABI rejects readiness

2026-11-29. Exclusive output directory: `fx3_device_analysis/iommu-cma-provider-stage-a-20261129/`. Host-only. No shared source/Kbuild/PROGRESS/old candidates/reports were modified; no checkout/worktree/subagent was created; no device/ADB/fastboot/ARTEMIS/SMC/MMIO/manual module load occurred; no kernel or module compilation was done; no wrapper `prepare` or `--boot` was run. Only the private init was compiled and boot-v2 packaging was performed, as permitted.

## Bottom line

**Do not boot this artifact. It is explicitly not a Stage-A ready package.** The strict actual-packaged-module audit is not clean: 34 modules, 1616 imports, zero untracked, but **two kernel-first CRC mismatches** in the actual dist `qcom_iommu_util.ko`:

| module import | module CRC | pinned kernel b728 symvers CRC |
|---|---:|---:|
| `iommu_get_msi_cookie` | `0x4b0f89f7` | `0x9267536b` |
| `iommu_put_dma_cookie` | `0xd8813281` | `0x94a28868` |

The matching values in `peer-Module.symvers` are rows owned by `vmlinux`, not peer modules; treating them as peer-provider evidence would violate the required kernel-first rule. No CRC, module header, or Module.symvers file was altered. Because zero mismatch is mandatory, the package is retained only as a diagnostic implementation and no execution is authorized.

## Frozen inputs and outputs

- Baseline 7216 image: `7216c140777dc936578ae273212bfad5446f17611a01990081eeaf2134084db9`; baseline CPIO `3276fd813f7f994b142b7d4142555b5cab6153483c4ef4afcc0bf0f5399b2c4e`.
- Frozen kernel Image unchanged: `0ff4cfba48ec933b9aa5683a3ccd0240e0f1640ea1cd1c544fc261e29448de0d`.
- Cmdline unchanged: `91fce6a370f0f8d4cba3a7685c3db05a90fae7554498a9d4e19c3024914b1e27`.
- Accepted private base DTB: `712f5f1e832b36b7c69c485deec35020d06d704e89106230b2f7935ac12420e0`; stock-DTBO merge reproduces effective tree `6fa540c7c0e2109ae1de99e70b4bd472b6c73a1188efe2f8ca178595a4942f23`.
- Actual dist modules: `iommu-logger.ko` `f42d653dbb713f5952b47269ea1928a6d41d34f6c13c7ee9de5b468ef426dd98`; `qcom_iommu_util.ko` `8238c1a78cfd24cc6c74748b44e730cfc89d22c36722275f5c51cea9193dc37c`.
- Diagnostic candidate image: `c65009283c01b4986087ef16193aecd1ac2c31c8e592a64f91b726ef7d2df5d1`; CPIO `bcb8dce937b3976efc7605f446c4b9de71b5fefb32cf86da928e9e2b1e03a890`; gzip ramdisk `6d48e37a94e44ed237513f96af562d960617c0a1fb6b362cd696f8ee066a8832`.

## What was implemented

1. The 7216 runtime baseline structure is preserved: TLMM real-read parameters, PDC isolated load, SPMI/core PMIC GPIO, RTC/alarmtimer, SID2 ADC, HS/DPDM ordering, SMB5 wait, PDPHY 14-IIO gate and seven IRQ observation remain in the private init.
2. The complete SSPHY load decision block is removed. The original packaged `phy-msm-ssusb-qmp.ko` remains in the archive but has no active `loadrep`; no PHY init or role change is present.
3. Exactly two modules were added to the initramfs: actual-dist `iommu-logger.ko` then `qcom_iommu_util.ko`. `arm_smmu.ko` is neither packaged nor loaded. `qcom-scm.ko` and `secure_buffer.ko` precede the Stage-A sequence; dependency closure confirms `qcom_iommu_util` depends on `secure_buffer`.
4. CPIO exact logical diff is only: changed `init`, `modules.dep`, `modules/modules.dep`; added the two `.ko` payloads; no removals. All other module payloads are unchanged.
5. Boot-v2 readback confirms kernel, cmdline and DTB hashes exactly as pinned.

## Compiled init-table audit (PASS for scope, not for ABI)

`evidence/init-table-audit.json` verifies from the actual compiled ELF relocations that `qcom_iommu_util` init order is exactly:

1. `dma_mapping_fast_init` — registers only the `android_rvh_iommu_setup_dma_ops` tracehook; no device iteration or DMA itself;
2. `qcom_dma_iommu_generic_driver_init` — registers only the `qcom_dma_iommu` platform driver;
3. `qcom_arm_lpae_do_selftests` — actual compiled code is a return-zero stub because `CONFIG_IOMMU_IO_PGTABLE_LPAE_SELFTEST` is off;
4. `qcom_io_pgtable_alloc_init` — registers a shrinker only.

Source/compiled inspection found no implicit registration or loading of `arm_smmu`. Secure VMID `hyp_assign_phys` paths are later allocator-use paths, not init-time actions; `register_iommu_sec_ptbl` remains the compiled inline zero-return stub because `CONFIG_MSM_TZ_SMMU` is absent and was not treated as an extra Stage-A SCM gate. `iommu-logger` has no probe-like module init side effect and exports helper registration functions only.

The CMA probe itself is not hardware-independent: if bound, it connects the declared reserved CMA, allocates/prepares the atomic pool, and performs DMA-mask/cache-maintenance framework operations on the provider device. It still does not register arm_smmu or trigger peripheral DMA. This distinction is why runtime binding evidence was designed narrowly.

## Runtime gate implemented (not executed)

The private init adds a read-only pre-load gate requiring:

- live DT `/soc/dma_dev` exact `qcom,iommu-dma`, scalar `memory-region` equal to the existing `/reserved-memory/linux,cma` phandle, no `dma-coherent`, no new `reg` address;
- linux,cma exact `shared-dma-pool`, 32 MiB size, 4 MiB alignment, reusable, `linux,cma-default`, no `no-map`, no new address, unchanged `alloc-ranges`;
- all ten TBU `qcom,iova-width` and stream-ID ranges, PCIe TBU clock as live-GCC phandle + index 4, and exact MNOC supply phandle linkage;
- secondary SSPHY disabled plus exact 13-entry register table and sentinel-free 144 init pairs through the existing 7216 validators;
- actual GCC driver bind and all four `qcom,gdsc` supplier DT/driver/OF/regulator-name objects with strict successful reads; no raw GDSCR access and no regulator enable.

Post-load evidence separates module load rc from dma_dev binding. `qcom_dma_iommu_is_ready` is not read through a fake sysfs interface or new helper; inference is limited to reviewed probe logic plus driver symlink and ordinary driver/kernel logs. `/sys/module/arm_smmu` absent, TBU/apps-SMMU unbound, msm-dwc3 absent, and UDC absent are logged as expected boundaries, not hardware failures.

## DT/CPIO/host validation

`evidence/dt-stagea-validation.json`: PASS. The pinned stock DTBO merge exactly reproduces the accepted effective tree. Semantic diff preserves the accepted contract: ten TBU widths, PCIe clock index 4, dma_dev/CMA, 14 IIO entries resolving to effective SMB5 phandle `0x7ad`, 398 mechanical `+1` overlay rebase entries, and no unexpected effective entries. Five meaningful negative fixtures reject old clock 3, wrong memory-region target, dma-coherent injection, missing cma-default, and old pre-rebase IIO phandle.

`evidence/module-load-order-closure.json`: PASS for topology/order. `candidate/module-abi-audit.json`: **FAIL for strict CRC**, as detailed above. This ABI failure overrides all PASS gates for readiness.

## Reproduction

See `COMMANDS.md`. Source copies are under `source/`; generated source/patch and compile command are in `candidate/`. The rebuild command is:

```sh
python3 /home/bruce/kernel_build/fx3_device_analysis/iommu-cma-provider-stage-a-20261129/builder/build_candidate.py
```

## Future Stage-B review checklist (review only; not implemented here)

- `arm_smmu_device_shutdown()` calls `arm_smmu_device_remove()`, unregisters the IOMMU and writes `sCR0.CLIENTPD`; whether the 4.19 reader reinitializes correctly after that state is a separate review item.
- The 5.15 vendor `qcom,skip-init` semantics remain a no-op for preserving bootloader mappings and must not be interpreted as a handoff mechanism without new evidence.
- Before any arm_smmu experiment, review bootloader/SMMU context ownership, reader compatibility after CLIENTPD, TBU power/clock ownership, fault handling, and kexec quiesce ordering. Do not infer translated DMA, firmware/master ownership, UDC readiness or peripheral DMA completion from Stage-A dma_dev/CMA binding alone.
