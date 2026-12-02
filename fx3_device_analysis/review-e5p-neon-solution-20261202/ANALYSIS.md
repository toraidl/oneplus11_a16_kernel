# Technical Root-Cause Analysis: 5.15 Display SMMU Blocker on OPPO Find X3 (SM8250 / Kona)

## 1. Evidence Inventory and Verified Baseline Facts

All conclusions below were verified directly against primary source trees, compiled module binaries, DTB/DTS dumps, and reserve5 captures (read-only):

- **Run captures & parser reports:**
  - E5n (`E5n-mdp-aspace.img`, MDP-only + E5l patch 1): [FINDING.md](/home/bruce/kernel_build/fx3_device_analysis/e4f-e5n-run-20261202T013719Z/FINDING.md) — 56 valid blocks, last committed seq 1405 (`2.580285 s`), `header.total_seq = 1461` (+56 uncommitted in RAM), page 511 `FX3MKR01` stops at `hb n=5 c=1` (`2.538430 s`).
  - E5o (E5n + `E5N-SDE`/`E5N-SMMU` `dev_info` diagnostics): [LOG-ANALYSIS.md](/home/bruce/kernel_build/fx3_device_analysis/review-e5p-luna-log-analysis-20261202/LOG-ANALYSIS.md) — 56 valid blocks, last committed seq 1405 (`2.600401 s`), `header.total_seq = 1408` (+3 uncommitted), zero `E5N-` strings in raw 64 MiB image despite confirmed presence in `msm_drm.ko` and `arm_smmu.ko`.
  - E5m control (MDP-only without patch 1): 58 valid blocks, last committed seq 1464 (`2.782116 s`), `header.total_seq = 1485` (+21 uncommitted). Passes ~2.6 s, maps MDP MMIO (`0x60000000`), logs `Failed to allocate reg dma` (`-22`), continues into `sde_plane_init` (`[0]no valid formats for plane`) -> `modeset init failed: -22`, then Oopses at `deinit_v1+0x24` dereferencing `0xffffffffffffffea` (`ERR_PTR(-22)`).
  - Stock 4.19.325 #155 display dmesg: [dmesg-display.txt](/home/bruce/kernel_build/fx3_device_analysis/e4f-r47msg-run-20261201T161919Z/live/dmesg-display.txt) — confirms `cont_splash enabled in 1 of 1 display(s)` (line 2593).
- **Effective DTB (`effective-e5d.dts`):** [effective-e5d.dts](/home/bruce/kernel_build/fx3_device_analysis/review-r47msg-display-stagec1-20261202/dt/effective-e5d.dts)
  - `apps-smmu@15000000` (lines 12157–12177): has `qcom,skip-init;`, **no** `qcom,handoff-smrs`, **no** `qcom,regulator-names`.
  - `qcom,smmu_sde_unsec_cb` (lines 21661–21668): `compatible = "qcom,smmu_sde_unsec"`, `iommus = <0x47 0x820 0x402>`, `qcom,iommu-faults = "non-fatal"`, `qcom,iommu-earlymap;`.
  - `qcom,smmu_sde_sec_cb` (lines 21670–21677): `compatible = "qcom,smmu_sde_sec"`, `iommus = <0x47 0x821 0x400>`, `qcom,iommu-faults = "non-fatal"`, `qcom,iommu-vmid = <0x0a>`.
  - `qcom,sde-sspp-dma-blocks/{dgm@0, dgm@1}` (lines 21617–21632): **no `cell-index` property**.
  - `cont_splash_region@9c000000` (lines 40048–40052): `reg = <0x00 0x9c000000 0x00 0x2300000>` (35 MiB).
  - `ufshc@1d84000`: **no `iommus` property** (direct physical DMA).
  - `"qcom,secure-buffer"`: **absent** from both `effective-e5d.dts` and `stock-fdt.dts`.
- **Vendor `arm_smmu.ko` config & binary:** [arm-smmu.c](/home/bruce/kernel_build/fx3_device_analysis/arm_smmu-breadcrumb-20261129/kernel/drivers/iommu/arm/arm-smmu/arm-smmu.c) (`4d2862af…`), `.config` (`CONFIG_ARM_SMMU=m`, `CONFIG_ARM_SMMU_DISABLE_BYPASS_BY_DEFAULT=y`, `CONFIG_MSM_TZ_SMMU` **not set**, `CONFIG_PANIC_TIMEOUT=-1`). Binary strings in E5c ramdisk `arm_smmu.ko` confirm `qcom,handoff-smrs` present and `Handoff smr` absent (`#else` path compiled).

---

## 2. Reconciling Luna's Log Analysis: Why E5o Markers Were Missing and What the ~2.60 s Stop Proves

Luna's independent reserve5 analysis ([LOG-ANALYSIS.md](/home/bruce/kernel_build/fx3_device_analysis/review-e5p-luna-log-analysis-20261202/LOG-ANALYSIS.md)) correctly identified two critical facts:
1. All committed ring blocks (56 in E5n/E5o, 58 in E5m) have valid CRCs, zero sequence gaps, zero full-ring/EIO errors, and an all-zero next block.
2. The reserve5 header producer watermark (`header.total_seq = mem_next_seq - 1` when the last block flushed) is ahead of the last committed sequence: **E5n 1461 vs 1405 (+56)**, **E5o 1408 vs 1405 (+3)**, **E5m 1485 vs 1464 (+21)**.

Inspecting the collector source ([init_e4f.c](/home/bruce/kernel_build/fx3_device_analysis/e4f-r29-r14fix-hb-20261201/source/init_e4f.c):542, 588, 865–874, 951–952) and verifying the compiled E5c `/init` binary (`d3943319…`) explains both the missing E5o markers and the true nature of the ~2.60 s halt:

- **Why E5o's `E5N-*` markers did not persist:** Normal `/dev/kmsg` records accumulate in RAM `blockbuf` (`DISK_PAYLOAD_CAP = 4032`) and flush to UFS only when a new record overflows 4032 bytes OR after `age >= 50 ms` (idle) / `250 ms` (busy). In all three runs, block 55 filled to ~3907–3940 B right after `sde_rsc_probe` and flushed on overflow at seq 1405; everything after seq 1405 landed in RAM block 56. E5c `/init` *already* has a synchronous single-page flush (`persist_marker()` -> `pwrite64` + `fsync` to page 511 `0x3FFF000`, magic `FX3MKR01`), but `contains_fx3sel()` triggers it **only when the kmsg line contains `"FX3SEL"`**. E5o's `E5N-SDE`/`E5N-SMMU` lines lacked `"FX3SEL"`, so they were never synchronously committed.
- **Why a T1-only software mutex deadlock is ruled out:** Even without `"FX3SEL"`, RAM block 56 would flush after **50 ms** (`~2.65 s`), and the independent `FX3SEL` heartbeat thread (`n=5 c=5`, due ~227 ms later at `~2.83 s`) writes synchronously to page 511. Neither `init_e4f`, `FX3SEL`, nor UFS (`ufshc@1d84000`, no `iommus`) acquires `device_lock`, `iommu_probe_device_lock`, `component_mutex`, or `stream_map_mutex`. Because **neither** the 50 ms block flush **nor** the 227 ms `FX3SEL` heartbeat ever reached UFS, the system suffered an **immediate (< 50 ms) global halt** — either a hardware SMMU/MNOC fault storm / fabric hang, or an immediate kernel panic (`CONFIG_PANIC_TIMEOUT=-1` -> `smp_send_stop()` -> spin until hardware watchdog). Moreover, E5n's `+56` uncommitted records in `memring` at `2.580 s` strongly suggest a burst of ~50+ kmsg lines (Oops/WARN/fault storm) occurred immediately after `sde_rsc_probe` before the freeze.

---

## 3. Root Cause #1 (Primary Hardware Blocker): 5.15 `arm_smmu.ko` Bootloader Continuous-Splash Handoff Desync

Stock 4.19 dmesg confirms ABL continuous splash is live at boot (`cont_splash enabled in 1 of 1 display(s)`), scanning out over MDP (`SID 0x820/0x822/0xc20/0xc22`) through `15000000.apps-smmu`.

Compare 4.19 vs. 5.15 SMMU probe behavior on Kona's `apps-smmu@15000000` (which has `qcom,skip-init;` and **no** `qcom,handoff-smrs`):

| Mechanism | 4.19 Stock (`arm-smmu.c:5035-5073`) | 5.15 Vendor S2 (`arm-smmu.c:3180-3414`, `!CONFIG_MSM_TZ_SMMU`) |
|---|---|---|
| Hardware SMR/CB reset | Skipped (`qcom,skip-init`) — ABL's live splash SMR[k] & CB[cb] stay active | Skipped (`ARM_SMMU_OPT_SKIP_INIT`, line 3180) — ABL's live splash SMR[k] & CB[cb] stay active |
| Software import of live SMRs/CBs | `arm_smmu_handoff_cbs()` **unconditionally** scans all 87 hardware SMRs/S2CRs, populates `smmu->smrs[k]`, `smmu->s2crs[k]`, and reserves `cb` in `smmu->context_map` | `#else` `arm_smmu_handoff_cbs()` (line 3324) checks `of_get_property(..., "qcom,handoff-smrs")`; absent -> **returns `0` immediately** |
| Software state after probe | Knows ABL's exact `SMR[k]` and `CB[cb]` | Believes **all 87 SMRs and 74 CBs are free** |
| What happens at 2.60 s when `qcom,smmu_sde_unsec_cb` (`0x820/0x402`) probes | `arm_smmu_find_sme()` reuses `SMR[k]`; `__arm_smmu_alloc_cb()` reuses `CB[cb]`; `qcom,iommu-earlymap` keeps `SCTLR.M = 0` | `arm_smmu_master_alloc_smes()` allocates **`SMR[1]`** (`SMR[0]` taken by `msm-dwc3` at 2.477 s) and writes **`VALID \| 0x820/0x402`** to hardware! |

**Failure consequence:**
1. If ABL's live display SMR is at any index `k != 1` and covers any SID in `{0x820, 0x822, 0xc20, 0xc22}`, writing a second matching valid `SMR[1]` violates ARM SMMUv2 stream-matching uniqueness and immediately triggers a **Stream Match Conflict (`sGFSR.SMCF`)** on live MDP splash DMA, stalling MNOC/TBU or flooding global fault IRQs.
2. Even if `k == 1` or non-overlapping, `arm_smmu_attach_dev()` allocates an unpinned CB from `context_map` (since `context_map` has no bit set for ABL's CB) and overwrites live CB registers (`CBA2R`, `CBAR`, `TCR`, `TTBR0`, `SCTLR`) via `arm_smmu_write_context_bank()`.

Note also that `apps-smmu@15000000` has **no `qcom,regulator-names`** (`num_gdscs == 0`), so `pm_runtime_enabled(smmu->dev)` is `false` in vendor S2 `arm-smmu.c:4130`; runtime PM on `apps_smmu` is a no-op and is **not** the cause of the freeze.

**Why `E5p-create-early.img` (Codex `0001` alone) cannot fix the hang:** Moving `of_platform_device_create()` from `msm_pdev_probe()` to `msm_drm_register()` avoids parent-probe nesting, but leaves `arm_smmu_handoff_cbs()` broken — so it triggers the exact same SMR/CB collision ~1 ms earlier, and then hits Root Cause #2 below.

**Fix (`0001-iommu-arm-smmu-handoff-skip-init-smrs.patch`):** In `#else` `arm_smmu_handoff_cbs()`, when `"qcom,handoff-smrs"` is absent and `smmu->options & ARM_SMMU_OPT_SKIP_INIT` is set, scan all hardware SMRs/S2CRs (handling both `EXIDS` and standard SMR format), import every valid hardware entry into `smmu->smrs[i]` / `smmu->s2crs[i]` (`count = 0`, `pinned = true`), set `smmu->context_map` for `S2CR_TYPE_TRANS` entries, and log each handed-off entry with an `FX3SEL` prefix so reserve5 durably records ABL's exact SMR/S2CR/CB layout.

---

## 4. Root Cause #2 (Hidden Blocker in E5n and Codex `0001`): `qcom,smmu_sde_sec_cb` Permanently Fails Without `qcom,secure-buffer` in DT

`qcom,smmu_sde_sec_cb` (`effective-e5d.dts:21670–21677`) specifies `qcom,iommu-vmid = <0x0a>` (`VMID_CP_PIXEL`). During its IOMMU attach:
1. `arm_smmu_init_domain_context()` (`arm-smmu.c:1548–1615`) sets `pgtbl_info->vmid = 0x0a` and calls `qcom_alloc_io_pgtable_ops()` -> `qcom_io_pgtable_alloc_page(0x0a, GFP_KERNEL)` -> `io_pgtable_hyp_assign_page()` -> `hyp_assign_phys()` ([secure_buffer.c](/home/bruce/kernel_build/oneplus11_a16/kernel_platform/msm-kernel/drivers/soc/qcom/secure_buffer.c):502).
2. `hyp_assign_phys()` checks `if (!qcom_secure_buffer_dev) return -EPROBE_DEFER;`.
3. `qcom_secure_buffer_dev` is only populated when `secure_buffer.ko` probes a `"qcom,secure-buffer"` DT node — which **does not exist** in `effective-e5d.dts` or `stock-fdt.dts`.
4. Consequently, `qcom_io_pgtable_alloc_page()` logs `WARN("failed to assign memory to VMID: 10 rc:-517")` and returns `-EADDRNOTAVAIL` -> `arm_smmu_init_domain_context()` fails `-ENOMEM` -> `msm_smmu_probe()` fails `-EINVAL` (`iommu get domain for dev failed`) and **never calls `component_add()`**.

Because both E5n and Codex `0001` unconditionally add `qcom,smmu_sde_sec_cb` to `component_match`, the DRM component master (`msm_drm_bind()`) would wait forever and never bind even after `qcom,smmu_sde_unsec_cb` succeeds.

**Fix (included in `0002-drm-msm-create-unsec-sde-smmu-clients-at-module-init.patch`):** Gate any SDE SMMU child carrying `qcom,iommu-vmid` on the presence of an available `"qcom,secure-buffer"` DT node. MDP-only and unsecure primary DSI require only `qcom,smmu_sde_unsec` (`aspace[0]`, `MSM_SMMU_DOMAIN_UNSECURE`).

---

## 5. Resolving Module-Init (`0002`) vs. Luna's KMS-Bind (`_sde_kms_mmu_init`) Timing

Luna's report recommended moving display SMMU child creation into `_sde_kms_mmu_init()` to match 4.19. **Exact lock/ordering analysis proves KMS-bind timing is UNSAFE in 5.15 and causes a 100% deterministic self-deadlock:**

```text
msm_pdev_probe()                                   [holds parent device_lock(&mdp->dev)]
 └─ component_master_add_with_match()              [drivers/base/component.c:481 -> mutex_lock(&component_mutex)]
     └─ try_to_bring_up_master()                   [component_mutex HELD]
         └─ msm_drm_bind() -> msm_drm_component_init() -> sde_kms_hw_init() -> _sde_kms_mmu_init()
             └─ of_platform_device_create(unsec)   [if created here]
                 └─ driver_attach -> msm_smmu_probe()   [msm/msm_smmu.c:577]
                     └─ component_add()            [drivers/base/component.c:674 -> mutex_lock(&component_mutex)]
                         ==> RECURSIVE SELF-DEADLOCK ON component_mutex!
```

- **Why 4.19 worked:** Verified in Find X3 4.19 [msm_smmu.c:433-481](/home/bruce/oplus_kernel_sm8250/android_kernel_modules_and_devicetree_oppo_sm8250-oppo-sm8250_u_14.0.0_oppo_find_x3/kernel/msm-4.19/techpack/display/msm/msm_smmu.c:433-481) — 4.19's `msm_smmu_probe()` does **not** call `component_add()` at all; it calls `platform_set_drvdata()` and returns `0`.
- **Why even stripping `component_add()` from 5.15 is inferior:** Creating the child inside `_sde_kms_mmu_init()` still executes while the parent `ae00000.qcom,mdss_mdp` holds its `device_lock` inside `msm_pdev_probe()`, after `msm_drm_device_init()` has enabled runtime PM on the parent, and loses deferred-probe synchronization if `apps-smmu` ever probes later.
- **Why module-init creation (`0002`) is the right architecture:** Creating supported SDE SMMU children in `msm_drm_register()` **after** `msm_smmu_driver_init()` and **before** `platform_driver_register(&msm_platform_driver)` runs with neither `component_mutex` nor parent `device_lock` held, allows `msm_smmu_probe()` to bind and call `component_add()` cleanly, and uses `drm_of_component_match_add()` in `msm_pdev_probe()` as a clean, defer-safe readiness barrier before `msm_drm_bind()`.

---

## 6. Reconciling E5m's Two Independent Display Driver Bugs

### 6.1 Mandatory Safety Unwind Fix: `deinit_v1+0x24` `ERR_PTR(-22)` Dereference (`0003`)

Verified in [sde_hw_reg_dma_v1.c:781-816](/home/bruce/kernel_build/fx3_device_analysis/review-e5m-mdp-only-20261202/src/display-drivers/msm/sde/sde_hw_reg_dma_v1.c:781-816) and [lines 1332-1344](/home/bruce/kernel_build/fx3_device_analysis/review-e5m-mdp-only-20261202/src/display-drivers/msm/sde/sde_hw_reg_dma_v1.c:1332-1344):
- When `alloc_reg_dma_buf_v1()` returns `ERR_PTR(-22)`, `init_v1()` stores `ERR_PTR(-22)` into `last_cmd_buf_db[i]` (or `last_cmd_buf_sb[i]`) and immediately executes `return 0;` (AHB fallback) **without clearing the slot to `NULL`** or unwinding previously allocated slots.
- When KMS init later fails (at `sde_plane_init`), `_sde_kms_hw_destroy() -> sde_reg_dma_deinit() -> deinit_v1()` tests `if (last_cmd_buf_db[i])` (true for `0xffffffffffffffea`) and calls `dealloc_reg_dma_v1(ERR_PTR(-22))`, causing an immediate PID-1 Data Abort + kernel panic.
- **Decision:** Include `0003` in Boot 1 (`E5q`) as a **mandatory crash-prevention safety fix**. It has zero effect on the success path and ensures that if Boot 1 still fails at `sde_plane_init` (because `0004` is held for Boot 2), PID 1 unwinds cleanly with zero Oops and reserve5 captures the entire boot cleanly.

### 6.2 Separate Functional Blocker: `sde_plane_init: [0]no valid formats for plane` (`0004`)

Verified in [sde_hw_catalog.c:1674-1790](/home/bruce/kernel_build/fx3_device_analysis/review-e5m-mdp-only-20261202/src/display-drivers/msm/sde/sde_hw_catalog.c:1674-1790) and [effective-e5d.dts:21617-21632](/home/bruce/kernel_build/fx3_device_analysis/review-r47msg-display-stagec1-20261202/dt/effective-e5d.dts:21617-21632):
- **This is NOT caused by no-connector MDP-only mode.** It is a 4.19-DT vs. 5.15-catalog parsing incompatibility.
- Kona's 4.19 DT defines `qcom,sde-sspp-dma-blocks/{dgm@0, dgm@1}` **without `cell-index`**.
- 5.15's `_sde_sspp_setup_dmas()` checks `if (!props_tmp->exists[DMA_SUBBLOCK_INDEX])` (line 1703), logs `dgm sub-block index must be defined`, and jumps to `goto end;` returning **`rc = 0`** — completely skipping the loop at lines 1723–1790 that populates `sspp->id`, `sspp->name`, `sspp->type`, `sblk->format_list = sde_cfg->dma_formats`, and `sblk->virt_format_list` for all 4 DMA SSPPs (`0x25000..0x2b000`).
- (`qcom,sde-sspp-vig-blocks` at `effective-e5d.dts:21608–21615` has no child nodes, so `_sde_sspp_setup_vigs()` takes the `else` branch at line 1525 and succeeds.)
- Skipping DMA SSPP setup directly caused **both** E5m's `sde_dbg_reg_register_dump_range: bad range name ... 0x25000..0x251F8` **and** `sde_plane_init: [0]no valid formats for plane` -> `_sde_kms_drm_obj_init` fails `-22`.
- **Fix (`0004-drm-msm-sde-allow-legacy-dgm-without-cell-index.patch`):** Fall back to sequential index `dgm_idx++` when `DMA_SUBBLOCK_INDEX` is absent (matching 4.19 behavior).
- **Staging:** Hold `0004` for **Boot 2 (`E5r`)** under strict one-functional-change-per-image discipline: Boot 1 (`E5q`) isolates and proves the SMMU handoff + unsec client + `aspace[0]` + `reg_dma` fix, and Boot 2 (`E5r`) adds `0004` to clear `sde_plane_init` and obtain a live MDP-only `/dev/dri/card0`.

---

## 7. Watchpoint for MDP-Only Continuous Splash in `_sde_kms_mmu_init()`

Verified in [sde_kms.c:4500-4538](/home/bruce/kernel_build/fx3_device_analysis/review-e5m-mdp-only-20261202/src/display-drivers/msm/sde/sde_kms.c:4500-4538) and [lines 4852-4893](/home/bruce/kernel_build/fx3_device_analysis/review-e5m-mdp-only-20261202/src/display-drivers/msm/sde/sde_kms.c:4852-4893):
- `qcom,smmu_sde_unsec_cb` has `qcom,iommu-earlymap;`, which sets `delayed_s1_trans_enable = true` (`SCTLR.M = 0` at probe).
- In `_sde_kms_parse_splash_memory()`, `num_displays = dsi_display_get_num_of_displays()` returns **`0`** in MDP-only mode, leaving `sde_kms->splash_data.num_splash_regions == 0`.
- Therefore `_sde_kms_mmu_init()` skips `_sde_kms_map_all_splash_regions()` (which would 1:1 map `cont_splash_region@9c000000`, 35 MiB) and unconditionally calls `mmu->funcs->enable_smmu_translations(mmu)` (`SCTLR.M = 1`).
- On Find X3's command-mode panel (`sw43404`), MDP is normally idle between frames after ABL pushes the splash frame to panel GRAM, so `SCTLR.M = 1` is expected to succeed without faulting. However, if ABL left an active fetch or TE-driven kickoff running, flipping `SCTLR.M = 1` without a 1:1 mapping of `0x9c000000` will trigger a stall-on-fault at `FAR = 0x9cxxxxxx` (since `qcom,iommu-faults = "non-fatal"` omits `"stall-disable"`). See [RISKS.md](/home/bruce/kernel_build/fx3_device_analysis/review-e5p-neon-solution-20261202/RISKS.md) for the exact falsifier and 1:1 mapping remedy if observed.
