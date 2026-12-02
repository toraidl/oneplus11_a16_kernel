# E5l reserve5 tail: display SMMU aspace failure, then slub BUG

Captured 2026-12-02T01:08:07Z from the X3 after it returned to stock
4.19.325-perf+ / #155 (`sys.boot_completed=1`, boot_id
`8504671e-6402-44c6-9684-faf4ba580b3e`, verified boot green, ADB
`7f95dee9`).  Capture was read-only and performed before any clear or
new boot.

## Images

| file | size | sha256 |
|---|---|---|
| `oplusreserve5-e5l-post.img` | 67108864 | `9a7d679e1f627fb3cc37580ccad0acfd6ac3d4d952901145274d8ec538617e05` |
| `oplusreserve5-e5l-tail.img` (last 2 MiB) | 2097152 | `a80c7210ab0ce682b35978550d51c677042d41109cf5d4b6542a539641ccf90f` |

Parser `phase2-ufs-e4f-reserve5-20261130/tools/parse_reserve5_log.py`:
`valid=true`, 1494 records, 60 valid current blocks, 0 lost, 0 sequence
gaps.  Parsed output is in
`oplusreserve5-e5l-post.img.parsed/` (`reserve5-log.txt`,
`reserve5-records.jsonl`).

The captured image is the first post-run read of the E5l logger.  The
local E5l pre-image `0db9a02e…` is the zeroed pre-state, so this tail
is the only E5l runtime evidence.

## Failure trace

The last 27 records (seq 1463-1489) show the first real DRM master
bind.  The earlier display components all bind:

- `OF: graph: no port node found in /soc/qcom,dsi-display-primary`
  (seq 1463)
- `bound ... qcom,wb-display@0` (1464)
- panel `qcom,mdss_dsi_oplus20061_samsung_1440_3216_dsc_cmd_dvt_id07`
  bind (1465)
- `bound ... qcom,dsi-display-primary` (1466)
- `bound ... af20000.qcom,sde_rscc` (1467)
- `[drm] mapped mdp address space` (1468)
- `sde hardware revision:0x60000000` (1471)

Then every display SMMU aspace lookup fails with `-22`:

- `alloc_reg_dma_buf_v1: failed to get aspace -22` (1472)
- `Failed to allocate reg dma` (1473)
- WB encoder init fails from `invalid aspace` (1474-1479)
- `dsi_host_alloc_cmd_tx_buffer: failed to get aspace -22` (1480)
- `dsi_display_drm_bridge_init: failed to allocate cmd tx buffer memory`
  (1481)
- `_sde_kms_setup_displays: dsi bridge 0 init failed, -22` (1482)

Then the error path faults:

- `------------[ cut here ]------------` (1483)
- `kernel BUG at mm/slub.c:369!` (1484)
- `Internal error: Oops - BUG: 00000000f2000800 [#1] PREEMPT SMP` (1485)
- modules list, `CPU: 7 PID: 1 Comm: init.stock`, kernel
  `5.15.197-o-g5f6c469e916c-dirty #8` (1486-1489)

The oops body was not flushed before the hang, so the exact freeing
call site is not in the tail.  The BUG is in the display-init failure
path after the aspace error, not in the earlier component binds.

## Root cause

1. `msm/sde/sde_kms.c` `_sde_kms_mmu_init()` calls
   `msm_smmu_new()` per domain; on error it only `SDE_DEBUG`s and
   `continue`s, leaving `sde_kms->aspace[i] == NULL`.
2. `msm/msm_smmu.c` `msm_smmu_new()` resolves a client by compatible
   from the global `sde_smmu_list`, which is filled only by
   `msm_smmu_probe()`.
3. `msm_smmu_probe()` logs `probing device …` and
   `Created domain …`.  Neither string, and no
   `qcom,smmu_sde_unsec`/`_sec` probe, appears in the 1494-record tail.
   The display SMMU child platform devices were not created (or never
   probed) in the 5.15 boot.
4. `msm/msm_drv.c` `add_display_components()` treats
   `qcom,sde-kms` specially: it adds only the `connectors` phandles and
   returns, without the `of_platform_populate()` used by the
   `qcom,mdss` branch.  The `qcom,smmu_sde_unsec_cb`/`_sec_cb` nodes
   are children of `/soc/qcom,mdss_mdp@ae00000` with no `reg`, so the
   default DT population does not create platform devices for them.
5. `msm_gem_smmu_address_space_get()` then returns `-EINVAL` (`-22`),
   and every display allocation fails.
6. The same live stock DTB boots fine on 4.19, where
   `/sys/devices/platform/soc/ae00000.qcom,mdss_mdp/…:qcom,smmu_sde_unsec_cb`
   is bound to `msmdrm_smmu`.  The 4.19 display stack must create those
   children; that is the comparison the fix work is checking.

The live stock FDT was dumped to `stock-fdt.dtb` (sha256
`737aeb34afda5b10f52e3ded906033f57ddc7ef35affdd36292e02805f0e2ac3`)
for the DT comparison; it is not committed because it is a raw device
artifact.

## Device state

- Stock 4.19 #155 is back and healthy; partitions, slot, vbmeta/verity
  and userdata were not modified (temporary `fastboot boot` only).
- E5m (MDP-only, image `70a082bb…`, `msm_drm.ko` `d6b39f4e…`) was
  built and gated but not run.  It was built before this tail was
  available, so it lacks the aspace fix; do not run it as-is.
- Next: Codex GPT-6.2 medium is producing the aspace fix analysis and
  patch.  The next image must add that fix to the MDP-only state and
  pass the single-run gate.
