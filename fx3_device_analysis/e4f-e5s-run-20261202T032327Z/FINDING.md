# E5s: MDP-only DRM card milestone - PASS

Image `E5s-sol-splash.img`
`b8ff75f0d6db31934195842761e5dacbfb09628d6c66c6d341383bff32a02b12`.
`msm_drm.ko` `2b340cbf…`, `arm_smmu.ko` `e4d0216d…`, boot DTB
`8a3ff3f6…` (E5d + `qcom,mdp-only-splash-memory = <0x638>`).
One temporary `fastboot boot`; the phone returned to stock cleanly
(boot ID `0c6b3743-16e8-4804-8f48-44b9bf2ae0a0`).

## Result

- 5.15 ADB up at 03:24:01; live dmesg and sysfs captured.
- Apps-smmu handoff: `FX3SEL handoff-skip-init` count=5, including the
  display stream `id=0x820 mask=0x402 cb=5`.
- Unsecure display client: `probing device qcom,smmu_sde_unsec`,
  `Created domain mdp_ns, secure=0`.
- Splash: `FX3SEL MDP-only splash identity mapping verified
  [mem 0x9c000000-0x9e2fffff]`, then `FX3SEL MDP-only S1 enabled`.
- MDP: `mapped mdp address space`, `sde hardware revision:0x60000000`,
  `Initialized msm_drm 1.4.0 ... on minor 0`.
- `/dev/dri/card0` and `renderD128` exist; `/sys/class/drm` lists
  `card0`, `renderD128`, `sde-crtc-0..5` and **no connector** entries -
  the intended MDP-only zero-connector card.
- No `msm_smmu_fault`, no `msm_gem_free_object` WARN, no
  `component_del` block, no `deinit_v1` Oops, no kernel BUG/WARNING in
  the live dmesg or parsed reserve5 tail.
- The collector tail parsed 9,381 records, 0 loss/gaps.

## What made it work

- `0001` arm-smmu skip-init handoff (firmware SMR/S2CR/CB import).
- `0002` module-init unsecure client + secure-child gate.
- `0003` ERR_PTR reg-DMA cleanup.
- `0004` legacy DGM/SSPP format list.
- `0006` reg-dma GEM ownership balance.
- `0007` borrowed SMMU client release without component re-entry.
- `0008` address-space cleanup dispatch.
- `0009a` reserve the splash range as `IOMMU_RESV_DIRECT` in the DMA
  domain.
- `0009b` verify the 1:1 splash mapping before enabling S1.
- `0009c` the DT opt-in property on `qcom,smmu_sde_unsec_cb`.

## Meaning

The 5.15 vendor display stack now reaches a registered MDP-only DRM
device with a quiet unsecure SMMU context, no teardown crash and no
watchdog.  This is the first verified normal 5.15 boot in this sequence
(ADB + DRM + clean stock return).  The next phase is the primary DSI
bring-up on this base, then the secure child / DRM-protected path and
the GPU.

E5s is accepted for this MDP-only milestone.  Keep the exact image and
hashes; further work uses a new image, not a rerun of E5s.
