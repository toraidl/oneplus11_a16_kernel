# E5aw graphics blocker — second-opinion evidence (2026-12-02)

Read-only review. Device: OnePlus Find X3 (PEDM00 / OP4E5D, SM8250 kona).
Stock 4.19.325 + ColorOS 14 vendor (Android 12 vendor, build
UKQ1.230924.001) + Android 17 system is the working reference and the
recovery path (#155). Constraints: no flash/erase/EDL/slot/vbmeta
change; do not modify vendor/odm; one reviewed temporary boot per image.

The 5.15 kernel display path is proven (E5at: cold takeover, LP DCS
0x29, ESD 0x0A=0x9f, full-panel colour bars). The blocker is Android's
graphics backend: HWC never commits, the panel stays black.

## Established evidence

- Stock 4.19 allocator-service (`/vendor/bin/hw/vendor.qti.hardware.display.allocator-service`, pid 1381)
  holds `/dev/ion` open (fd 3, O_RDONLY) and maps VNDK `libion.so`; it
  never opens `/dev/dma_heap/system`. Composer and SurfaceFlinger also
  hold `/dev/ion`.
- Stock Find X3 DTB `qcom,msm-ion` heaps: @25 SYSTEM, @22 DMA,
  @9 SYSTEM_SECURE, @26 DMA (user_contig), @27 DMA (qsecom),
  @19 DMA (qsecom_ta), @13/@10 HYP_CMA, @14 SECURE_CARVEOUT.
- E5aw (5.15, r47 baseline + `CONFIG_DMABUF_HEAPS_SYSTEM=y`):
  `/dev/dma_heap/system` exists with the stock 0444 mode. The 5.15 tree
  has no ION driver; the only `/dev/ion` is the out-of-tree
  `qseecom.ko` compat misc device (name `"ion"`, dynamic minor 124).
  It implements only the fd-returning kona ABI: `ION_IOC_ALLOC` for CMA
  heaps 19/27/26, `ION_IOC_HEAP_QUERY` for those three, flags limited to
  `ION_FLAG_CACHED`, everything else `-ENOTTY`.
- E5aw SurfaceFlinger RenderEngine fails:
  `GraphicBufferAllocator: Failed to allocate (384 x 384) layerCount 1 format 1 usage 300: 5`,
  then `output buffer not gpu writeable`, SIGABRT, restart loop; later
  `(1080 x 2412) ... format 2 usage 10000900: 5`. No HWC commit, no
  `cold_post_on`/ESD.
- Sol 6.2 review (already delivered): HIDL status 5 is `NO_RESOURCES`
  (not `UNSUPPORTED`, which is 7), so the status alone cannot identify
  the failing ioctl. Heap 25 is still the leading explanation. The
  staged gralloc selects `0x02000000` (BIT(25)) for both logged usages.
- Sol's second blocker (verified in source): `_sde_plane_validate_fb()`
  calls `msm_fb_obj_get_attrs()` for imported framebuffers;
  `msm_fb_obj_get_attrs()` requires `mem_buf_dma_buf_copy_vmperm()` for
  `MSM_BO_EXTBUF`, and a dma-buf that is not a `mem_buf` returns
  `-EINVAL`. The generic dma-buf `system` heap has no `mem_buf`
  metadata. E5at's internal DRM test buffer was not `MSM_BO_EXTBUF`, so
  it bypassed this check; HWC's gralloc buffers cannot.

Source paths:
- `review-e5av-hwc-first-commit-20261202/src/display-drivers/msm/sde/sde_plane.c:2181`
- `review-e5av-hwc-first-commit-20261202/src/display-drivers/msm/msm_fb.c:331`
- `oneplus11_a16/kernel_platform/msm-kernel/drivers/soc/qcom/mem_buf/mem_buf_dma_buf.c:257`
- `oneplus11_a16/kernel_platform/msm-kernel/drivers/dma-buf/heaps/qcom_system_heap.c:546,558`

## New findings for this review

1. The Qualcomm system exporter is `mem_buf`-aware:
   `qcom_system_heap.c` calls `mem_buf_vmperm_alloc(table)` and exports
   the dma-buf with `mem_buf_dma_buf_export()`. Its dma-buf ops make
   `to_mem_buf_vmperm()` succeed, so the SDE check receives real
   vmperm data.

2. A prebuilt vendor module exists:
   `oneplus11_a16/kernel_platform/out/kona-thinlto/msm-kernel/drivers/dma-buf/heaps/qcom_dma_heaps.ko`
   sha256 `907681326e55e0d7065830e2f5736a47c827155e456d18c94f827469323c0d4e`.
   - `depends=mem_buf_dev,secure_buffer,msm_dma_iommu_mapping`
   - `vermagic=5.15.197-g8b939bbf6d30-dirty` (the same as the vendor
     `mem_buf_dev.ko`/`msm_drm.ko`/`msm_kgsl.ko` that already load in
     E5aw, despite the E5aw banner `5.15.197-o-g5f6c469e916c-dirty`).
   - Registers `qcom,system` (cached), `qcom,system-uncached`, secure
     system heaps, then parses the `qcom,dma-heaps` DT node.
   - `qcom_system_heap_create("qcom,system", "system", false)` creates
     the primary `qcom,system` heap first, then tries the alias
     `"system"`. E5aw's generic system heap already owns `"system"`, so
     the alias `dma_heap_add()` will fail (EEXIST) and log an error, but
     `qcom,system` is already registered.
   - Driver `.name = "qcom-dma-heap"`, OF compatible `"qcom,dma-heaps"`.
     The probe creates the system heaps before `parse_heap_dt()`; a
     missing/invalid DT node fails the probe afterward but leaves the
     system heaps registered.

3. The E5aw boot DTB (`review-e5t-dsi-build-20261202/dtb-e5s-display.dtb`)
   has `qcom,msm-ion` but **no** `qcom,dma-heaps` node, so the vendor
   driver will not probe by DT. The E5aw ramdisk already contains
   `secure_buffer.ko`, `mem_buf_dev.ko`, `msm_dma_iommu_mapping.ko`;
   `modules.load` order is secure_buffer 19, qseecom 51, mem_buf_dev 57,
   msm_dma_iommu_mapping 58. Adding `qcom_dma_heaps.ko` after 58 gives
   its dependencies.

4. Proposed next image (no kernel Image change, vendor/odm unchanged):
   - Add `qcom_dma_heaps.ko` to the E5av/E5aw ramdisk at load position
     after `msm_dma_iommu_mapping.ko`.
   - Trigger its platform probe either with a minimal
     `qcom,dma-heaps` DT node or with a tiny platform-device module
     using `.name = "qcom-dma-heap"`. The probe creates `qcom,system`
     before `parse_heap_dt()`; the DT node is not otherwise needed for
     the system heap.
   - Patch `qseecom_mem.c` ION compat: for exact `BIT(25)`, allocate
     from `dma_heap_find("qcom,system")` (cached) or
     `"qcom,system-uncached"` when flags are 0, falling back to the
     generic `"system"`; keep CMA 27 -> 26 -> 19 for their masks; add a
     `system` entry (type `ION_HEAP_TYPE_SYSTEM`, id 25) to
     `ION_IOC_HEAP_QUERY`; keep the fd-returning ABI and the
     reserve-O_CLOEXEC -> copy-out -> fd_install sequence; log the first
     masks/flags/heap choice.
   - Rebuild only `qseecom.ko`; keep the E5aw Image/DTB/cmdline and all
     vendor/odm byte-identical. One reviewed boot.

5. Open concerns to check:
   - Will the vendor `qcom_dma_heaps.ko` actually load and resolve its
     imports against the E5aw kernel + the ramdisk's
     `mem_buf_dev`/`secure_buffer`/`msm_dma_iommu_mapping` (modversions
     CRCs, `.name` vs OF matching, probe failure after system heap
     creation, module refcount)?
   - Is a tiny platform-device trigger safer than adding a
     `qcom,dma-heaps` DT node (DTB round-trip risk to the proven display
     DT)?
   - Does `mem_buf_vmperm_alloc()` in the qcom system heap produce the
     vmperm that `msm_fb_obj_get_attrs()` needs for non-secure HWC
     buffers (`fb_ns=0`, `fb_sec=0`, `fb_sec_dir=0`)? Any
     exclusive-owner/VMID_CP_PIXEL surprise?
   - Do the qcom heap's cached/uncached exporters, 64-bit DMA mask,
     page pools and sg-table ops satisfy the vendor mapper, kgsl import
     and DRM mmap/import?
   - After allocation and SDE validation pass, what else could block the
     first HWC commit (composer 2.4 client, hotplug/active mode,
     PRIME_FD_TO_HANDLE, ADDFB2, TEST_ONLY atomic, present fence)?
   - Security/regression risk of exposing `qcom,system` through
     `/dev/ion` to all callers, and of the alias `system` collision.

## Key paths

- This file: `fx3_device_analysis/review-e5aw-dmaheap-20261202/KIRO-EVIDENCE.md`
- Sol evidence: `fx3_device_analysis/review-e5aw-dmaheap-20261202/SOL-EVIDENCE.md`
- E5aw run: `fx3_device_analysis/e4f-e5aw-run-20261202T132854Z/`
- E5aw diagnostic: `fx3_device_analysis/e4f-e5aw-diag-20261202T133437Z/`
- qseecom source/build: `fx3_device_analysis/review-r47-qseecom-module-20261201/work/qseecom/`
- E5aw kernel dma-heap: `review-e5aw-dmaheap-20261202/kernel/drivers/dma-buf/dma-heap.c`
- Vendor qcom heaps: `oneplus11_a16/kernel_platform/msm-kernel/drivers/dma-buf/heaps/`
- Vendor mem_buf: `oneplus11_a16/kernel_platform/msm-kernel/drivers/soc/qcom/mem_buf/`
- E5av ramdisk modules: `review-e5av-hwc-first-commit-20261202/work/initramfs-e5av.cpio.gz`
