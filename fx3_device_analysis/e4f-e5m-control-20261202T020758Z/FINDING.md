# E5m control: the MDP-only path passes 2.6 s without patch 1

Image `E5m-mdp-only.img`
`70a082bb9c93c169e858131421e5c4b884e5eaa856e24e47f1e62dd129f23823`
(78,974,976 B), `msm_drm.ko` `d6b39f4e…`, no display SMMU child
patch.  One temporary `fastboot boot` as a control for E5n/E5o.

## Result

- 02:08:21 fastboot boot finished; no 5.15 ADB; stock returned
  02:10:10, boot ID `1614291a-04cc-4756-8911-c72226988b2a`.
- Pre-image `d59d4887…`, post image `8fcac01f…`; parser valid, 1464
  records, 0 lost/gaps.
- The tail reaches:

```text
2.768  sde rsc index:0 probed successfully
2.772  msm_drm ... skip connector /soc/qcom,dp_display@ae90000
2.772  msm_drm ... skip connector /soc/qcom,wb-display@0
2.772  msm_drm ... skip connector /soc/qcom,dsi-display-primary
2.772  msm_drm ... skip connector /soc/qcom,dsi-display-secondary
2.773  [drm] mapped mdp address space
2.775  sde hardware revision:0x60000000
2.775  alloc_reg_dma_buf_v1: failed to get aspace -22
2.775  Failed to allocate reg dma, ret:...
```

It does **not** stop at the reg-dma error.  It continues into DRM
object setup, then:

```text
2.776  sde_plane_init: [0] no valid formats for plane
2.776  _sde_kms_drm_obj_init: sde_plane_init failed
2.776  _sde_kms_hw_init_blocks: modeset init failed: -22
2.776  Internal error: Oops: 0000000096000005
2.776  pc : deinit_v1+0x24/0x4b0 [msm_drm]
2.776  lr : sde_reg_dma_deinit+0x48/0xac [msm_drm]
2.776  _sde_kms_hw_destroy -> sde_kms_hw_init -> msm_drm_bind
```

`init_v1()` stores the `ERR_PTR(-22)` from `alloc_reg_dma_buf_v1()` in
the static `last_cmd_buf_db/sb[]` slot and returns 0 ("fall back to
AHB").  `deinit_v1()` checks only non-NULL and passes it to
`dealloc_reg_dma_v1()`, which dereferences `dma_buf->buf` at address
`0xffffffffffffffea` and Oopses.  The x19/x24 registers and the PC
match -22.  This is a real error-unwind defect, separate from the
missing aspace and the plane-format failure.

The plane failure is independent of the SMMU aspace:
`sde_populate_formats()` returns 0 for the SSPP format list, so
`_sde_kms_drm_obj_init()` fails with -22.  The MDP-only configuration
must also resolve this before a card can exist.

## Meaning

E5m (no patch 1) gets past the exact point where E5n/E5o stop
(2.60 s).  Therefore the E5n/E5o 2.6 s hang is introduced by patch 1's
display SMMU child creation, not by the E5m MDP-only isolation.

E5m has a separate later failure: plane formats are empty and the
reg-dma `ERR_PTR` cleanup Oopses.  It never creates a card.  The next
functional step must avoid the patch-1 hang, make the display SMMU
aspaces available, fix the `ERR_PTR` unwind, and resolve the empty
plane format list.

## State

Control only; E5m is not a runtime candidate.  The phone is stock
4.19 #155.  E5p (0001 module-init creation) is built and gated but not
run.
