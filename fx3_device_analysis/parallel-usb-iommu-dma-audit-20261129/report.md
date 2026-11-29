# USB0 SMMU/IOMMU DMA contract audit — frozen 5.15 kernel + vendor modules

Offline static audit only. No device actions performed or proposed. Machine-readable evidence:
`evidence/abi-layout.json`, `evidence/dt-mapping.json`, `evidence/closure-sequence.json`, `evidence/observation-design.json`; inputs hashed in `input-sha-manifest.json`.

## Bottom line

**No. With the frozen boot DT (stock base + stock dtbo) exactly as-is, the vendor `arm_smmu` module cannot even finish probing, for two independent hard DT gaps found in this audit — before any question of correct DMA for USB0 arises.** And even after those are fixed, `qcom,skip-init` is a no-op in the 5.15 vendor driver: the probe performs a full SMMU reset, so bootloader translation state is never preserved. Separately, the audit proves by code that a consumer which already fell through to direct-mapped DMA after `-ETIMEDOUT` is **never** re-attached by a late-loaded SMMU — provider-before-consumer staging is mandatory, not advisory.

## 1. Structural/config ABI — partial PASS with exact gaps

pahole/DWARF on exact `common/vmlinux` (sha256 `8d05d746…`) vs `dist/arm_smmu.ko` (`a61f1a04…`):

| struct | size | key offsets | match |
|---|---|---|---|
| `iommu_ops` | — | probe_device 112, probe_finalize 128, of_xlate 184, def_domain_type 312 | identical |
| `iommu_domain` | 72 | type 0, ops 8, iova_cookie 64 | identical |
| `iommu_fwspec` | 24 | ops 0, iommu_fwnode 8, num_ids 20, ids 24 | identical |
| `iommu_device` | 40 | list 0, ops 16, fwnode 24, dev 32 | identical |
| `dma_map_ops` | 216 | alloc 0, map_page 64, map_sg 80, android_kabi_reserved1..4 at 184–208 | identical (KABI padding consistent) |
| `device` (partial) | — | dma_ops 664 | identical for extracted prefix |

Exact gaps (no fabricated PASS): full tail of `struct device` (of_node/fwnode/archdata), `dev_archdata`, `of_phandle_args`, `iommu_group`, `io_pgtable_cfg` were not extracted — the 493 MB vmlinux made repeated pahole passes time out and a custom BTF parser failed on this toolchain's BTF variant. Raw partial extraction is preserved at `evidence/pahole-raw-sample.txt`. Risk is low (those members are accessed through shared inline accessors) but formally unverified. CRC/import closure from `module-import-audit.json` is reused as dependency evidence only, not as structural proof: arm_smmu needs `qcom-scm` + `qcom_iommu_util` + `iommu-logger`; `qcom_iommu_util` needs `hyp_assign_phys` from `secure_buffer` — all satisfiable in the 31-module baseline closure.

Config split is documented in `abi-layout.json`: core has `OF_IOMMU`/`IOMMU_DMA`=y, `ARM_SMMU` unset; vendor modules `ARM_SMMU=m`, `ARM_SMMU_QCOM=m`, `ARM_SMMU_DISABLE_BYPASS_BY_DEFAULT=y`, `IOMMU_IO_PGTABLE_FAST=y` (FAST pgtable is inside qcom_iommu_util itself — no core split issue). `CONFIG_DYNAMIC_DEBUG` is unset in both — all `dev_dbg` is compiled out, `ignore_loglevel` cannot reveal it. `CONFIG_MSM_TZ_SMMU` is off, so `msm_dev_to_device_id` is a stub; dormant because `qcom,enable-static-cb` is absent anyway.

## 2. Effective DT → vendor 5.15 parse/attach mapping

USB0: `ssusb@a600000` has `iommus=<0x47 0 0>` → apps-smmu phandle 0x47, **SID 0**, `qcom,iommu-dma="atomic"` (→ `IOMMU_DOMAIN_DMA` via `qsmmuv500_def_domain_type`), pool `0x90000000/0x60000000`. The only TBU covering SID 0 is `anoc_1_tbu@15185000` (stream-id-range `<0x0 0x400>`).

**GAP-DT-1 (fatal): `qcom,iova-width` appears 0 times in the entire effective DTS.** `qsmmuv500_tbu_probe` (`arm-smmu-qcom.c:1658-1660`) hard-requires it → every TBU child fails to probe → `qsmmuv500_tbu_register` hard-fails on driverless children → `qsmmuv500_create` fails → apps-smmu probe fails. The vendor reference `msm-arm-smmu-kona.dtsi` carries `qcom,iova-width=<32>` on TBU nodes; the frozen boot DT does not contain the vendor smmu-dtsi content.

**GAP-DT-2 (fatal): no `qcom,iommu-dma` compatible node exists.** `qcom_iommu_util` registers the `qcom_dma_iommu` platform driver but nothing matches → `probe_finished` never sets → `arm_smmu_device_probe` returns `-EPROBE_DEFER` forever at `arm-smmu.c:3874-3875`. Reference node (`dma_dev` + `memory-region=<&system_cma>`, `msm-arm-smmu-kona.dtsi:331-334`) is absent; `linux,cma` exists at line 40020 but nothing references it.

**GAP-DT-3 (reset semantics): `qcom,skip-init` is read by no code** — absent from source and from `arm_smmu.ko` strings. It does not skip anything, and it cannot be used to infer identity/bypass state. With `qcom,handoff-smrs` also absent, `arm_smmu_device_reset` rewrites all SMR/S2CR registers and reinitializes every context bank; `qsmmuv500_cfg_probe` additionally writes GR0 `sACR`. Bootloader stream mappings are unconditionally destroyed at probe.

**GAP-DT-4 (power unprovable offline):** apps-smmu has no clocks/regulator-names/interconnects; TBU nodes carry only legacy `qcom,msm-bus,*` properties, which `arm-smmu-qcom-pm.c` does not parse (zero power resources, no failure). Whether the SMMU is clocked/powered at handoff is runtime-only knowledge — no guessing of supply IDs.

**SCM:** the `qcom,qsmmu-v500` compatible selects `qsmmuv500_impl_init` (`arm-smmu-impl.c:218-219`), **not** `qcom_smmu_create`; the `qcom_scm_is_available()` gate at `arm-smmu-qcom.c:2965` does not apply to this path. Secure-pagetable SCM calls activate only for secure-VMID/static-cb domains, which USB0 is not. So SCM firmware readiness is not a code-level prerequisite for the initial USB DMA domain attach, though `qcom-scm` remains a hard module dependency and `register_iommu_sec_ptbl` runs at module init (`arm-smmu.c:4313`).

## 3. Closure and ordering — proven, not asserted

Correct order: `qcom-scm`/`secure_buffer` (already in baseline) → `iommu-logger` → `qcom_iommu_util` → `arm_smmu` (init registers TBU driver first, then SMMU driver — `arm-smmu.c:4303-4313`) → **gate: apps-smmu actually bound** → only then allow ssusb/dwc3 consumers to probe.

**Late-load re-attach: impossible, proven in three layers** (`closure-sequence.json`):
1. `dma_configure` is one-shot per probe (`dd.c:576-580`); nothing re-runs it for a bound device.
2. After initcalls with default zero deferred timeout, missing ops yield `-ETIMEDOUT` (`dd.c:291-294`), which `of_iommu_configure` swallows like any non-`-EPROBE_DEFER` error (`of_iommu.c:171-177`) → `arch_setup_dma_ops(dev,…,NULL)` — direct mapping, and `arm_smmu_of_xlate` never ran so the fwspec carries no stream IDs.
3. When `bus_set_iommu` later replays existing devices (`iommu.c:1829`), `arm_smmu_probe_device` requires `fwspec->ops == &arm_smmu_ops` (`arm-smmu.c:2695-2709`); the timed-out consumer's fwspec ops is NULL → `-ENODEV` → silently skipped. No group, no domain, no `probe_finalize`, `dma_ops` never revisited.

Therefore a dedicated **SMMU-provider stage must complete before any DWC3/USB consumer probe**, and the fallback path is not a safe alternative — it is unproven direct DMA, and once taken it is irreversible within constraints (unbind/unload workarounds prohibited and not proposed).

**DMA-policy gate timing correction (incorporating main-thread review of the GLM gadget report):** the first point buffer addresses are committed to hardware is *dwc3 core child probe* — `dwc3_alloc_event_buffers` does `dma_alloc_coherent` on the sysdev parent and `dwc3_event_buffers_setup` writes GEVNTADR/GEVNTSIZ. That is before UDC registration and long before any bulk transfer. "L1 already DMA" is too strong — accurate statement: L1 configures hardware-writable buffers / potential DMA; actual bus transactions still require evidence. But the IOMMU domain/dma-ops contract must be correct **before dwc3 core probe**, not merely before UDC or USB transfer.

## 4. What stock 4.19 evidence proves vs runtime-only unknowns

Provable from local artifacts: stock initramfs ordering loads `arm_smmu` early among supplier-chain modules (PROGRESS.md:3070); stock runtime had `a600000.dwc3` bound with a UDC (`live-usb-stock/sys-usb.txt`) — i.e. stock 4.19 did manage a working USB controller behind its own SMMU driver generation; static DT facts (SID 0, atomic pool, TBU ranges) are the same DT the 5.15 boot reuses. **Not** provable: the bootloader's SMR/S2CR/context state at 5.15 entry (runtime-only, and `qcom,skip-init` cannot be used to infer it; post-recovery stock state is not the entry state); whether the apps-smmu was clocked/translation-active at handoff; the kfull1 stock-419 kexec failure (PROGRESS.md:3755) is consistent with unproven handoff state but proves nothing by itself.

## 5. Read-only staged observation design (draft, no build/no calls)

Full detail in `evidence/observation-design.json`. Gates:
- **G0 provider:** `/sys/bus/platform/devices/15000000.apps-smmu/driver` symlink exists **and** TBU child devices bound under the `qsmmuv500-tbu` driver **and** no `IOMMU_SECURE_CFG`/timeout errors in dmesg. If absent after deferred-probe settle — stop; diagnose GAP-DT-1/2 rather than proceeding.
- **G1 attach:** `a600000.ssusb/iommu_group` symlink + group membership under `/sys/kernel/iommu_groups/`. Absence after a successful consumer probe means direct-mapped fallback — stop, do not treat as safe.
- **G2 dma-ops:** indirect only — no `Failed to set up IOMMU` warning plus group presence. *Exact gap: no sysfs exposes dma_ops identity; proving actual pool translation (`0x90000000+`) needs either driver-compiled evidence or a future minimal experiment — none exists offline.*
- **G3/G4:** UDC/gadget/transfer evidence belongs to the GLM work division; the IOMMU-side requirement is only that G1/G2 pass before dwc3 core probe, plus watching dmesg for compiled-in context-fault error paths. All `dev_dbg` confirmation sites are compiled out (DYNAMIC_DEBUG unset); TESTBUS/CAPTUREBUS debugfs is disabled; ATOS secure debugging is both configured out and prohibited. No raw register or secure-memory reads are in the design.

## 6. Minimum unknowns / next experiment (not performed, not proposed for execution here)

Even with GAP-DT-1/2 fixed in a future DT candidate, offline artifacts cannot prove: (a) apps-smmu power/clock state at handoff (no DT supplies); (b) whether firmware owns context banks the driver will reset; (c) actual translated DMA on the wire. The smallest conceivable future experiment is the staged read-only sequence above limited to the SMMU provider alone (no USB consumer), but executing it is for the main thread to decide.
