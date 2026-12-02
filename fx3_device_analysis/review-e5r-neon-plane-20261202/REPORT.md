# E5r: handoff + unsecure client + ERR_PTR + DGM/plane fix

Image `E5r-neon-plane.img`
`4c661c1030c0d9ed6ffe623711db6c3e2a8fce8c7cf01319bb0f3d46356c2d3d`
(78,979,072 B).  `msm_drm.ko`
`97d776a43e2fedfb9d8c061054951ba1577e47b8954ed64955a04c661e19e76c`,
`arm_smmu.ko` `4ffa49636431cd9c804b8e18f6c0da55cec63ff23627065f16fe7afaa28b39a5`.

**Status: built and gated, NOT run.**  Held for Codex Sol's analysis of
the E5q failed-init teardown (msm_gem_free_object WARN, component_del
block, cont-splash SMMU faults).

## Patch set

- `0001` arm-smmu handoff (`qcom,skip-init` without
  `qcom,handoff-smrs`): import/pin the firmware SMR/S2CR table.
- `0002` display: create the unsecure SMMU children at
  `msm_drm_register()` before the master driver; skip the secure child
  when `qcom,secure-buffer` is absent; component match and unwind.
- `0003` display: clear `ERR_PTR` reg-DMA slots and guard
  `deinit_v1()` with `!IS_ERR_OR_NULL()`.
- `0004` display: legacy DGM sequential index fallback, restoring the
  SSPP format list for `sde_plane_init`.

No diagnostic markers (`0005a/b`) are included; this is the Boot 2
functional image.

## Why held

E5q proved `0001`+`0002` fix the original child-create hang, but its
failed `_sde_kms_hw_init` teardown hit a `msm_gem_free_object` WARN and
a `component_del`/`msm_smmu_remove` block while the unsecure context
faulted on the cont-splash IOVA.  E5r adds the plane fix, which may
avoid the teardown, but Sol is checking whether the splash/context
handoff or the GEM unwind needs a fix in the same image.
