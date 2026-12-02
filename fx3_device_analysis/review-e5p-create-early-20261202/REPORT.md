# E5p: create display SMMU clients before the SDE master probe

Image `E5p-create-early.img`
`d253833694fb82a2ff776b15f9cc98493a9eff1d8b3021dc2a1bacdf90dc08c3`
(78,983,168 B), `msm_drm.ko`
`01dab37dabee84ff1ad850369b928654ba486b1d6ed6b84e052e15ed78dab49d`.

**Status: built and gated, NOT run.**  Held for Antigravity Neon's
review after Luna's E5m finding (plane formats empty + `ERR_PTR` Oops
in `deinit_v1`).

## What changed

E5n's patch 1 created the two display SMMU platform children inside
`msm_pdev_probe()`, while the `qcom,sde-kms` parent was probing, and
hung after `sde rsc probed` at 2.6 s.  E5p applies Codex patch 0001:

- creates the matching children at `msm_drm_register()` module init,
  after RSC and `msm_smmu_driver_init()` but before
  `platform_driver_register(&msm_platform_driver)`;
- keeps the real sde-kms parent, tracks created children in a list,
  and adds them to the component match in `msm_pdev_probe()`;
- unwinds owned children and the SMMU/RSC/RPMh registrations on module
  init failure and unload;
- changes `sde_rsc_register()`/`sde_rsc_rpmh_register()` to return an
  error and adds `sde_rsc_rpmh_unregister()`.

The E5m MDP-only isolation is unchanged: both DSI displays and WB are
skipped, DSI ctrl/PHY drivers are not registered, writeback is not
registered.

## Known open issues before a run

- Luna's E5m analysis shows the MDP-only path also fails at
  `sde_plane_init` with an empty format list and then Oopses in
  `deinit_v1+0x24` on `ERR_PTR(-22)`.  E5p does not fix either; the
  next image needs the `ERR_PTR` unwind fix and a decision on the
  plane-format failure.
- The SMMU child creation may still hang (if the block is the first
  S2CR/SMR write or an IOMMU/device_add interaction).  The E5p image
  has no breadcrumbs; a diagnostic variant or a durable marker is
  needed if it fails.
- The phone is stock 4.19 #155; no run is authorized by this file.
