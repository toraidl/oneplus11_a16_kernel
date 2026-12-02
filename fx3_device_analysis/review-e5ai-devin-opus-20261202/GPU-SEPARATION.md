# GPU/allocator vs. display test

**Decision: keep E5ai display-only. Do the GPU/allocator work as a separate image after the display path is stable.**

## Why the GPU fix is not a prerequisite

- The helper drives KMS directly with dumb buffers. They are CPU-mapped GEM, with no KGSL, no gralloc and no allocator AIDL. Neither the A/B commits nor the hang path (frame-done timeout → SDE dump/panic) touches the GPU.
- SurfaceFlinger's abort (`output buffer not gpu writeable`, first at 13.7 s) comes after the KMS window (3–6 s). `composer3` is absent, so SF never drives KMS. While the helper holds DRM master until 45 s, SF cannot take master anyway.
- KGSL is currently unbound: the `3da0000.kgsl-smmu` TBU probe fails with `-22`/`-517`, and suppliers are not ready (`qfprom`, `qmp-aop`). Fixing that brings its own risks: the GPU SMMU, GMU firmware, gpucc rails and IOMMU faults. A new GPU-side hang would be indistinguishable from a display hang in the same boot.

## Why mixing would hurt

- A working HWC/allocator would start Android composition. HWC registers `DRM_EVENT_SDE_HW_RECOVERY`, commits continuously, and changes idle power collapse and ESD timing. Every variable the display test isolates would move at once.
- More commits mean more timeout opportunities while RDPTR/WRPTR is still broken.

## Order

1. Run E5ai (display-only, guard), then E5aj (K1 clock fix, if confirmed).
2. Fix the TE→MDP / WR_PTR path until a normal commit completes without timeouts.
3. Build a separate GPU image (the Luna overlay: KGSL bind, allocator AIDL, composer3 VINTF) with display unchanged. Its success criterion is SF RenderEngine not aborting. The display guard stays in place until step 2 is proven.
