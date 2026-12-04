# Stage-1 heavy-integration report (camera.ko + camcc-sm8250.ko)

Authoritative spec: `fx3_device_analysis/review-camera-20261204/CAMERA-STAGE1-EXEC-PLAN.md`
(cited as PLAN §x). Work dir: `fx3_device_analysis/review-camera-20261204/stage1/`
(hereafter `$WORK`). `C = oneplus11_a16/vendor/qcom/opensource/camera-kernel`,
`K = oneplus11_a16/kernel_platform/msm-kernel`.
Pinned build tree: `/tmp/e5d9-v8-kernel-out`
(release `5.15.197-o-g5f6c469e916c-dirty`,
vmlinux SHA-256 `e301aa127094b0c4226fb79b5f3b4f2b0b53b0bcda638233e6c4f88a5c48bb92`,
matching the audio line's pinned vmlinux prefix `e301aa127094b0c4*`).

All builds offline, `set -euo pipefail`. No DT edits, no pack script, no
global kernel configs, no UAPI/graphics/audio/stock-vendor/Image changes.
No audio-line artifacts touched. No commits. No device runs.

## 0. Plan-fidelity notes (factual gaps found in PLAN, adapted with notice)

1. PLAN §2.4 lists the TOF/flash guards plus the Kbuild ICC stanza and the
   `cam_soc_bus.h` condition as the complete source delta. Necessary but
   NOT sufficient — two further gaps were found and fixed in the STAGED
   tree only (stock `C`/`K` byte-identical, verified by diff):
   - `cam_sensor_core.c:737-744` uses `slave_info.sec_sensor_id` in a
     `CAM_DBG` with NO `OPLUS_FEATURE_CAMERA_COMMON` guard, while the
     struct field (`cam_sensor_cmn_header.h:275-280`) and every other use
     (`cam_sensor_core.c:728,1047-1058`) are guarded. With OPLUS off the
     build fails (`no member named 'sec_sensor_id'`). Fixed by
     ifdef/else-duplicating that one `CAM_DBG` in the staged copy.
   - The pinned GKI tree lacks downstream vendor headers
     (`linux/mem-buf.h`, `linux/clk/qcom.h`,
     `linux/msm_dma_iommu_mapping.h`, `linux/qcom-iommu-util.h`,
     `soc/qcom/{socinfo,secure_buffer,minidump,of_common}.h`, gunyah and
     uapi transitives), and `<linux/msm_ion.h>` exists in NEITHER tree
     (only the UAPI variant remains). Fixed Kbuild-only in staged
     `C/Kbuild`: `-I$(KERNEL_ROOT)/include` vendor fallback (sorts
     AFTER the GKI srctree/objtree `-I` paths — verified in
     `.cam_soc_icc.o.cmd` — so GKI wins ties and vendor fills gaps),
     plus a staged empty `stub-include/linux/msm_ion.h` (zero 5.15
     consumers, verified by grep). The pinned `<linux/qcom_scm.h>`
     shadows the vendor one but lacks the camera extensions, so the two
     missing prototypes are declared in staged
     `stub-include/cam_stage1_scm.h` (forced via `-include`; primitive
     types only; signatures match vendor `qcom_scm.h:260,275-276`).
     A module-local-definition approach for `of_fdt_get_ddrtype` was
     tried and REVERTED: the declaration IS reachable on the 5.15 path
     via `cam_compat.h:17` (`soc/qcom/of_common.h`, unconditional).
   - Staged CAMCC needed the vendor `drivers/clk/qcom` private headers:
     GKI `struct qcom_cc_desc` (`common.h`) lacks `clk_regulators` /
     `num_clk_regulators` / `icc_path`, GKI lacks `vdd-level.h`,
     `qcom_cc_sync_state` and `qcom_cc_runtime_init`. Staged as
     byte-identical vendor copies in `$WORK/camcc/*.h` (quoted includes
     resolve to the TU directory first; staged `Kbuild` keeps PLAN's two
     lines plus a vendor dt-bindings fallback for
     `qcom,rpmh-regulator-levels.h`). GKI `dt-bindings/clock/
     qcom,camcc-sm8250.h` is byte-identical to vendor (diff empty).
2. `qseecom.Module.symvers` is an empty file (0 lines); harmless — no
   qseecom symbols are imported. Kept in `KBUILD_EXTRA_SYMBOLS` to match
   the PLAN §2.4 peer set.
3. No other PLAN deviations.

## 1. camera.ko — GREEN

- Invocation: `$WORK/build-modules.sh` (mirrors the E5D9 GPU producer:
  `make -C "$OUT" -j12 M="$CAM" CAMERA_KERNEL_ROOT="$CAM"
  KERNEL_ROOT="$KS" MODNAME=camera CONFIG_ARCH_KONA=y BOARD_PLATFORM=kona
  CAMERA_KONA_E5=1 KBUILD_EXTRA_SYMBOLS="$PEER_SYMVERS" modules`),
  full log `$WORK/logs/camera-build.log`, stdout
  `$WORK/logs/build-modules-stdout.log`.
- `modules.order`: exactly 1 line (`.../camera.ko`); `modinfo -F name`
  = `camera`.
- vermagic: `5.15.197-o-g5f6c469e916c-dirty SMP preempt mod_unload
  modversions aarch64` — exact E5 match (NOT the `g8b939bbf6d30`
  probe-tree release).
- Strict MODPOST: zero `error`/`undefined`/`WARNING` in the build log.
- `depends`: `qcom-scm,qcom_iommu_util,clk-qcom,mem_buf_dev`.
- OF aliases: 170 entries (excerpt: `qcom,cam-req-mgr`, `qcom,cam-sync`,
  `qcom,csid170*`/`csid-lite*`, `qcom,vfe*`, `qcom,cam_jpeg_enc*`,
  `qcom,cam_jpeg_dma*`, `qcom,fd600`, `qcom,actuator`,
  `qcom,cam-i2c-actuator`, `qcom,cci`, `qcom,csiphy`, `qcom,eeprom`,
  `qcom,ois`, `qcom,cam-sensor`, `qcom,cam-res-mgr`; full list in
  `ABI-MANIFEST.md`/modinfo).
- ELF imports: 351 `__versions` entries. Owner histogram vs pinned
  vmlinux + the 71 E5D9 ramdisk ELFs: vmlinux 341 + module_layout 1 +
  `qcom-scm.ko` 6 + `qcom_iommu_util.ko` 1 + `clk-qcom.ko` 1 +
  `mem_buf_dev.ko` 1. **CRC mismatches: 0. Unresolved: 0.**
  Non-vmlinux imports (all CRC-verified against the actual ramdisk ELFs):
  `qcom_scm_camera_protect_phy_lanes`, `qcom_scm_smmu_notify_secure_lut`,
  `qcom_scm_io_readl`, `qcom_scm_io_writel`, `qcom_scm_pas_shutdown`,
  `qcom_scm_set_remote_state` (qcom-scm.ko);
  `qcom_iommu_get_fault_ids` (qcom_iommu_util.ko);
  `qcom_clk_dump` (clk-qcom.ko); `mem_buf_lend` (mem_buf_dev.ko).
- Real ICC linked: `drivers/cam_utils/cam_soc_icc.o` in the link
  (`-DCAM_KONA_E5_ICC=1`); legacy `cam_soc_bus.o` absent. Undefined
  imports include `icc_get/icc_put/icc_set_bw/icc_set_tag` (all
  `EXPORT_SYMBOL_GPL` in pinned `Module.symvers`, provided at runtime by
  the GKI core + ramdisk `qnoc-kona.ko`).
- Absence confirmed (llvm-nm): zero `tof*`, `*synx*`, `*flash*`,
  `*qpnp*`/`*qti_flash*` imports; zero TOF/flash init-exit references
  (guards verified in staged `camera_main.{c,h}`).
- Exports: 89 symbols (`cam_cdm_*`, `cam_cci_*`, …), zero name collisions
  with the 619 ramdisk provider exports. `camcc-sm8250.ko` imports none
  of them.
- Unresolved/shim list: **no unresolved symbols remain**. Shims used —
  (a) empty `stub-include/linux/msm_ion.h` (zero consumers);
  (b) `stub-include/cam_stage1_scm.h` declaring the two GKI-missing SCM
  camera prototypes; (c) Kbuild-only vendor include fallback + GDSC-less
  CAMCC descriptor (below). Nothing else was stubbed, shimmed, or
  force-resolved.

## 2. camcc-sm8250.ko — GREEN

- Staged source: `$WORK/camcc/camcc-sm8250.c` =
  `K/drivers/clk/qcom/camcc-sm8250.c` + Kona-v2 patch; staged headers are
  byte-identical vendor copies (see §0); staged `Kbuild` = PLAN's two
  lines + vendor dt-bindings fallback. Invocation in `build-modules.sh`.
- New OF match `qcom,camcc-kona-v2` alongside `qcom,sm8250-camcc`
  (both in `modinfo -F alias`; `MODULE_DEVICE_TABLE` updated).
- New `cam_cc_sm8250_kona_v2_desc`: same `.config/.clks/.num_clks/
  .resets/.num_resets/.clk_regulators/.num_clk_regulators`, **omits
  `.gdscs/.num_gdscs`**. Selected by `of_device_is_compatible(...,
  "qcom,camcc-kona-v2")` in `qcom_cc_map`, `qcom_cc_runtime_init`,
  `qcom_cc_really_probe`, `qcom_cc_sync_state`; legacy behavior kept for
  `qcom,sm8250-camcc`.
- GDSC single-owner review: the only `.gdscs` references in the staged TU
  are the legacy descriptor's (grep-verified). Under the Kona-v2 match,
  CAM GDSCs (titan_top, ife_0, ife_1) are NOT registered by CAMCC; the
  E5D9 ramdisk `gdsc-regulator.ko` remains their sole registrant (as
  regulators per the Stage-1 DT plan). No duplicate-owner path exists
  for the Kona-v2 compatible.
- ABI: vermagic identical to `camera.ko`; strict MODPOST clean;
  `depends: clk-qcom`; 29 imports, 17 non-vmlinux, all from `clk-qcom.ko`
  (`qcom_cc_map/really_probe/runtime_init/runtime_resume/runtime_suspend/
  sync_state`, PLL/branch/RCG ops) with **0 CRC mismatches vs the ramdisk
  `clk-qcom.ko` and 0 unresolved**; exports: none (pure consumer).
- PLL2/frequency tables and clock indices are untouched vendor
  selections (same `.clks` array for both descriptors).

## 3. DSP / CPAS interconnect note

PLAN §5.1 flags CPAS interconnect voting as a confirmed gap; §2
prescribes the minimal correct handling (`C/drivers/cam_utils/
cam_soc_bus.h` + conditional `cam_soc_icc.o`). Implemented exactly that:

- REAL (compiled in, `CAM_KONA_E5_ICC=1`): `cam_soc_bus_client_register /
  unregister / update_request / update_bw` and
  `cam_soc_bus_path_data_to_str` from `drivers/cam_utils/cam_soc_icc.c`
  execute the genuine 5.15 ICC calls (`icc_get/put/set_bw/set_tag`,
  all present in pinned `Module.symvers`). The no-interconnect stub
  branch of `cam_soc_bus.h` is compiled OUT.
- STUBBED / absent (by design): the legacy `cam_soc_bus.o` (msm-bus)
  path is NOT compiled (`CONFIG_QCOM_BUS_SCALING` unset) — correct,
  because the Stage-1 DTB carries `interconnects` (the 5.15 CPAS parser
  selects the ICC path when present; the old `qcom,msm-bus,*` props may
  remain inert).
- Runtime (mechanical/packer side, not mine): the votes only succeed if
  (a) the Stage-1 DTB provides the `cam_ahf/cam_sf_*` endpoint paths with
  the pinned raw phandles and `MASTER_CAMNOC_* → SLAVE_EBI1` routes, and
  (b) `qnoc-kona.ko` (+ `icc-rpmh/qnoc-qos` closure) loads BEFORE
  `camera.ko`. No `modules.dep` symbol edge enforces this — the packer
  must enforce `qnoc-kona.ko` earlier in `modules.load` independently
  (see §4).
- DSP: Stage 1 has NO DSP dependency in `camera.ko`'s probe path. The
  only DSP-adjacent elements are the `VMID_CP_CDSP` constant in the
  protected-mode `mem_buf_lend` args (data, no code dep) and the
  disabled ICP/A5/PE/BPS DT nodes. ICP firmware boot, OIS firmware, and
  CamX packet/UAPI behavior are later gates (PLAN §5.5), explicitly out
  of scope. Nothing is stubbed to fake DSP readiness.

## 4. Handoff for the mechanical engineer

- ELFs (staged, identical to built — SHA-verified):
  - `$WORK/elf/camera.ko` SHA-256: `c7fe85a0fdaf22d04e6ff7cd69673e1be8ede5355a038ab6ee59ddd869988c25`
  - `$WORK/elf/camcc-sm8250.ko` SHA-256: `11151a1849c561a0ed4fa1469b950999e0f617dcb004af4faff1da34d410b93f`
  (`$WORK/elf/SHA256SUMS` was written by `build-modules.sh`; re-verify
  with `sha256sum -c $WORK/elf/SHA256SUMS`).
- `modules.load` append order (after ALL verified external providers,
  PLAN §2 `Ramdisk delta`): existing 71 entries unchanged, then
  `camcc-sm8250.ko`, then `camera.ko`. Rationale: CAMCC has no symbol
  edge to camera, but CPAS consumes CAMCC clocks at bind; camera's OF
  suppliers (CAMCC, qnoc-kona, apps SMMU, GCC/regulators) must all be
  resident first.
- `modules.dep` rows to add (from `modinfo -F depends`):
  - `camcc-sm8250.ko: clk-qcom.ko`
  - `camera.ko: qcom-scm.ko qcom_iommu_util.ko clk-qcom.ko mem_buf_dev.ko`
  (transitive closures already in the baseline `modules.dep`; add the
  two rows verbatim, keep everything else byte-identical).
- Alias merge: `modinfo -F alias` on both ELFs (camera: 170 OF aliases
  incl. `qcom,cam-sync`; camcc: `qcom,camcc-kona-v2` +
  `qcom,sm8250-camcc`); merge into the ramdisk alias set per the E5
  repacker pattern (`V/slice-combined-v2/pack-combined.py:167-208,
  262-288`). Keep bootconfig footer, header metadata, original Image.
- Provider map (symbol → ramdisk owner, CRC-verified, full tables in
  `$WORK/ABI-MANIFEST.md`): 341× vmlinux + `qcom-scm.ko` (6 SCM calls)
  + `qcom_iommu_util.ko` (`qcom_iommu_get_fault_ids`) + `clk-qcom.ko`
  (`qcom_clk_dump` + 17 CAMCC imports) + `mem_buf_dev.ko`
  (`mem_buf_lend`). No new provider is required (GATE5-style
  `provider_not_in_dep_closure=0` by construction).
- Verification commands I ran (re-run after pack):
  `test "$(cat $OUT/include/config/kernel.release)" =
  5.15.197-o-g5f6c469e916c-dirty`; `modinfo -F
  {name,vermagic,depends,alias}` on both ELFs; `modprobe
  --show-modversions` on both; the owner/CRC closure script
  (`ABI-MANIFEST.md` header documents it); `rg -n
  '(^|/)camera\.ko$' modules.order`; `modinfo -F alias camcc | grep -F
  qcom,camcc-kona-v2`; `test vermagic(camcc) = vermagic(camera)`;
  and the mechanical-side offline gate
  (`review-r47-qseecom-module-20261201/tools/offline-gate.py` + the
  three `rg` lines in PLAN §6, expecting 73 members with no extra
  provider).
- Escalations: NONE. No genuinely missing provider export was
  encountered — every external symbol resolved to the pinned vmlinux or
  to a ramdisk provider ELF with matching CRC.
