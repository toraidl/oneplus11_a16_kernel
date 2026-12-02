# E5q: SMMU handoff and unsecure client fixed; teardown still faults

Image `E5q-neon-smmu.img`
`368d97b9418d100d873aaf57bc00ed7eb15384d05776a6c075949951393b7996`,
`msm_drm.ko` `881e058d…`, `arm_smmu.ko` `9a88252d…`.  One temporary
`fastboot boot`; the watchdog returned stock (`0b4da8be…`).

## What worked

The original 2.6 s hang is gone.  The apps-smmu handoff imported and
pinned five firmware streams:

```text
FX3SEL handoff-skip-init idx=6 smr=0x84020820 id=0x820 mask=0x402 s2cr=0x00000005 type=0 cb=5
FX3SEL handoff-skip-init done count=5
```

The module-init unsecure client then completed:

```text
2.758  FX3SEL E5P-SDE create_before .../qcom,smmu_sde_unsec_cb
2.844  FX3SEL E5P-SMMU probe_enter
2.844  FX3SEL E5P-SMMU smes_before rpm_en=0
2.844  FX3SEL E5P-SMMU sme_write_before idx=6 pinned=1 cb=5
2.932  FX3SEL E5P-SMMU sme_write_after idx=6
2.932  FX3SEL E5P-SMMU smes_after ret=0
2.932  FX3SEL E5P-SMMU probe_exit
2.932  Adding to iommu group 1
2.932  FX3SEL E5P-SMMU cb_write_before cb=5 delayed=1
3.020  FX3SEL E5P-SMMU cb_write_after cb=5
```

So the SMMU handoff patch plus the module-init unsecure-client
creation (and the 80 ms durable markers) fixed the exact E5n/E5o
blocker.

## What failed next

After the context-bank write the captured kmsg sequence jumps from
1417 to 5656: the 2 MiB ring was overwritten by a fault-spam burst
before the plane-failure records were persisted.  At 3.604 s the log
shows:

```text
msm_smmu_fault_handler: trigger dump, iova=0x9c4c6e00, flags=0x24
WARNING/BUG at msm_gem_free_object+0x234/0x240 [msm_drm]
... _sde_kms_hw_destroy+0x10c/0x1e4
... sde_kms_hw_init+0x35c/0x20e8
... msm_drm_bind+0x14/0x24
... later drm_mm_takedown+0x3c/0x48
```

Then T1 blocks in `component_del` -> `msm_smmu_remove` while the
fault handler keeps spamming `iova=0x9c5fxxxx` (the cont-splash
region) on the unsecure context; the watchdog resets.  The plane
failure itself (the known `no valid formats for plane` /
`modeset init failed: -22`) is not in the persisted window because of
the ring wrap, but the E5m control already showed it and E5q does not
include the 0004 DGM/plane fix.

## Meaning

- The SMMU handoff (`0001`) and module-init unsecure client (`0002`)
  are validated; keep them.
- The failed `_sde_kms_hw_init` teardown is still unsafe: the reg-dma
  GEM buffers are freed through `msm_gem_free_object` while the SMMU
  context still faults on the splash IOVA, and `component_del` blocks.
- E5r (same handoff/client plus `0004` DGM/plane fix) is the next
  image: if plane init succeeds, the teardown should not run.  If the
  splash faults persist, the next analysis is the splash/S1 mapping
  handoff, not the client creation.

E5q is rejected for runtime (watchdog).  Boot 2 (E5r) is next; do not
rerun E5q.
