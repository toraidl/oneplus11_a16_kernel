# E5ax one-boot test

One temporary `fastboot boot` via the 8T OTG host; 50 s observation /
90 s stock recovery; video of the whole panel + bezel + stopwatch.
No flash/erase/EDL/slot/vbmeta change; stock 4.19 #155 is the recovery
path.

## Expected

1. **Modules.** `qcom_dma_heaps.ko` loads after
   `mem_buf_dev`/`secure_buffer`/`msm_dma_iommu_mapping`; dmesg shows
   `DMA-BUF Heap: Created 'qcom,system'` and
   `Created 'qcom,system-uncached'`.  The `system` alias attempt logs a
   duplicate-name error and is non-fatal.  `qcom_dma_heap_probe.ko`
   registers `qcom-dma-heap` and the vendor probe binds (or logs a
   DT-parser failure after creating the system heaps).
2. **Heap nodes.** `/dev/dma_heap` shows `qcom,system`,
   `qcom,system-uncached` (and the generic `system`, plus the vendor
   secure heap names).  Capture their modes/owners.
3. **ION allocation.** qseecom logs `qsee_ion_allocate` for the
   `384×384` usage `0x300` and `1080×2412` usage `0x10000900` requests
   with `mask=0x2000000`, the chosen heap (`qcom,system` or
   `qcom,system-uncached`), and no errno.  No `-ENODEV`, no generic
   `system` fallback.
4. **Framework.** `GraphicBufferAllocator: Failed to allocate ...: 5`
   disappears; SurfaceFlinger does not SIGABRT; mapper/allocator and
   HIDL Composer 2.4 client register; physical display hotplug/active
   config appears.
5. **SDE.** No `mode:%d fb:%d dma_buf rc` plane-validation error.  The
   `fb_translation_mode` property is `non_sec` (0).
6. **Present.** `PRIME_FD_TO_HANDLE`, `ADDFB2` (fourcc/modifier/pitches/
   offsets), atomic `TEST_ONLY` if issued, and the first real atomic
   commit; present fence signals.
7. **Panel.** `cold_post_on rc=0 dcs=0x29 lp=1`, ESD `0x0A=0x9f`,
   full-panel Android UI.
8. **VMID.** `mem_buf_dev` has no `qcom,mem-buf` node; `current_vmid=0`
   is expected and accepted for this non-secure commit.  Capture the
   absence of mem_buf probe logs and any VMID/ACL error.

## Stop conditions

`cold_takeover_abort`, `PANEL_DEAD`, `mismatch: 0x`, DSI FIFO underflow,
`vblank ... ret:-110`, `kickoff_blocked`/`kickoff timed out`,
Oops/panic, or a forced reset.  On any of these, stop and preserve
reserve5/pstore; do not retransmit.

## Most likely remaining failure

The first external framebuffer import and scanout setup:
`PRIME_FD_TO_HANDLE`/SMMU map or `ADDFB2` layout/modifier.  E5at
exercised an internal framebuffer only.  If the Qualcomm allocation
succeeds but there is no DRM import, shift to mapper/KGSL.
