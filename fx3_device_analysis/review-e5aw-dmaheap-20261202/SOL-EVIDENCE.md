# E5aw Android graphics blocker — evidence package (2026-12-02)

Review-only. Device: OnePlus Find X3 (PEDM00 / OP4E5D, SM8250 kona).
Stock 4.19.325 + ColorOS 14 vendor (vendor build 12, UKQ1.230924.001) +
Android 17 system is the working reference and the recovery path (#155).
No flash/erase/EDL/slot/vbmeta change, no vendor/odm change.

## Stock 4.19 reference (vendor/odm works)

### Device nodes (root shell)

```
crw-rw-r-- 1 system system  10,  62 /dev/ion
cr--r--r-- 1 system system 248,   0 /dev/dma_heap/system
crw-rw-rw- 1 system system 499,   0 /dev/kgsl-3d0
crw-rw-rw- 1 root   graphics 226,  0 /dev/dri/card0
crw-rw-rw- 1 root   graphics 226,128 /dev/dri/renderD128
```

### Processes and open fds

```
system 1258 1 android.hidl.allocator@1.0-service
system 1381 1 /vendor/bin/hw/vendor.qti.hardware.display.allocator-service
system 1382 1 /vendor/bin/hw/vendor.qti.hardware.display.composer-service
system 1617 1 /system/bin/surfaceflinger

allocator 1381: fd 3 -> /dev/ion  (lr-x------, O_RDONLY)
composer  1382: fd 17 -> /dev/ion, fds -> /dev/dri/card0, /dev/dri/renderD128
SF        1617: fd 20/22 -> /dev/ion, fd 21 -> /dev/kgsl-3d0
```

Allocator maps: `/apex/com.android.vndk.v30/lib64/libion.so`,
`/vendor/lib64/libgralloc.qti.so`, `libgralloccore.so`,
`libgrallocutils.so`, `vendor.qti.hardware.display.mapper@3.0/4.0.so`.
libion exports `ion_alloc_fd`, `ion_alloc`, `ion_import`, `ion_map`,
`ion_share`, `ion_free`, `ion_sync_fd`, `ion_query_get_heaps`,
`ion_is_legacy`, `ion_is_using_modular_heaps`, `open /dev/ion failed`.

The allocator does **not** open `/dev/dma_heap/system` on stock.

### allocator-service rc

```
service vendor.qti.hardware.display.allocator /vendor/bin/hw/vendor.qti.hardware.display.allocator-service
    class hal animation
    user system
    group graphics drmrpc
    capabilities SYS_NICE
    onrestart restart surfaceflinger
```

### Stock ION debugfs

`/sys/kernel/debug/ion` only has `system_stats`, `system_shrink`,
`secure_heap_shrink`; no heap list.

## Stock Find X3 DTB ION heap IDs (`review-e5t-dsi-build-20261202/dtb-e5s-display.dtb`)

```
/soc/qcom,ion  compatible = "qcom,msm-ion"
  qcom,ion-heap@25  SYSTEM
  qcom,ion-heap@22  DMA
  qcom,ion-heap@9   SYSTEM_SECURE
  qcom,ion-heap@26  DMA   (user_contig)
  qcom,ion-heap@27  DMA   (qsecom)
  qcom,ion-heap@19  DMA   (qsecom_ta)
  qcom,ion-heap@13  HYP_CMA
  qcom,ion-heap@10  HYP_CMA
  qcom,ion-heap@14  SECURE_CARVEOUT
```

The three qseecom regions use reusable shared-dma-pool reserved memory and
are the only ones `qseecom_mem.c` matches (`qcom,ion-heap-type = "DMA"`,
ids 19/27/26).

## 5.15 E5aw boot

- Image `94c4cc16…`, built from the r47 baseline with only
  `CONFIG_DMABUF_HEAPS_SYSTEM=y` added (unrelated config preserved).
- Boot image `92e081d4…`, E5av helper-free ramdisk/modules/DTB/cmdline.
- `/dev/dma_heap`: system, system-uncached, qseecom_region,
  qseecom_ta_region, user_contig_region (major 248).
  `system` is `cr--r--r-- system:system`, exactly the stock mode.
- `/dev/ion` is misc `10,124` (stock is `10,62`).
- The 5.15 tree has **no ION driver**: `drivers/staging/android/` has only
  ashmem/debug_kinfo, and vmlinux has no `ion_device/ion_heap/ion_ioctl`
  symbols. The only `/dev/ion` provider is the out-of-tree `qseecom.ko`
  module (`qsee_ion_dev`, `MISC_DYNAMIC_MINOR`, name `"ion"`), loaded from
  the initramfs at 2.6 s.
- `qseecom_mem_init()` finds `qcom,msm-ion` and the 19/27/26 CMA regions,
  so the compat device is registered.

### The only ION implementation in the 5.15 boot

`review-r47-qseecom-module-20261201/work/qseecom/qseecom_mem.c` (deployed
module hash `d8f9b6ee…`):

```c
static struct qseecom_mem_region qseecom_regions[QSEECOM_MEM_NR] = {
	[QSEECOM_MEM_TA] = { .ion_id = 19, .ion_name = "qsecom_ta" },
	[QSEECOM_MEM_QSEECOM] = { .ion_id = 27, .ion_name = "qsecom" },
	[QSEECOM_MEM_USER_CONTIG] = { .ion_id = 26, .ion_name = "user_contig" },
};

/* Fixed-width fd-returning ION ABI from the kona 4.19 UAPI. */
struct ion_allocation_data {
	__u64 len;
	__u32 heap_id_mask;
	__u32 flags;
	__u32 fd;
	__u32 unused;
};

static long qsee_ion_allocate(void __user *argp)
{
	...
	if (data.flags & ~ION_FLAG_CACHED)
		return -EOPNOTSUPP;

	size = PAGE_ALIGN(data.len);
	for (i = QSEECOM_MEM_NR - 1; i >= 0; i--) {
		struct qseecom_mem_region *region = &qseecom_regions[i];

		if (!(BIT(region->ion_id) & data.heap_id_mask))
			continue;
		if (size > region->size) {
			buf = ERR_PTR(-ENOMEM);
			continue;
		}
		buf = cma_heap_allocate(region->heap, size, O_RDWR,
					data.flags & ION_FLAG_CACHED);
		if (!IS_ERR(buf) || PTR_ERR(buf) == -EINTR)
			break;
	}
	if (IS_ERR(buf))
		return PTR_ERR(buf);
	/* get_unused_fd_flags(O_CLOEXEC); data.fd = fd; fd_install(fd, buf->file) */
}

static long qsee_ion_ioctl(...)
{
	switch (cmd) {
	case ION_IOC_ALLOC:      return qsee_ion_allocate(argp);
	case ION_IOC_HEAP_QUERY: return qsee_ion_query(argp);
	default:                 return -ENOTTY;  /* includes legacy FREE probe */
	}
}
```

`ION_IOC_HEAP_QUERY` returns only `user_contig`, `qsecom`, `qsecom_ta`
(type `ION_HEAP_TYPE_DMA`, ids 26/27/19).

## E5aw failure (helper-free boot, no vendor/odm change)

SurfaceFlinger's RenderEngine fails before any HWC commit:

```
E GraphicBufferAllocator: Failed to allocate (384 x 384) layerCount 1 format 1 usage 300: 5
F SurfaceFlinger: output buffer not gpu writeable
F libc: Fatal signal 6 (SIGABRT) ... pid 2876 (surfaceflinger)
...
E GraphicBufferAllocator: Failed to allocate (1080 x 2412) layerCount 1 format 2 usage 10000900: 5
```

`usage 300` is hex (0x300 = HW_TEXTURE|HW_RENDER) — a plain GPU texture,
not a display-only buffer. Error `5` matches the HIDL allocator
`Error::UNSUPPORTED` mapping of an `ion_alloc_fd` failure. SurfaceFlinger
then loops (restarts), the composer never gets a real commit, and the
panel stays black (no `cold_post_on`, no ESD `0x9f`).

The poll filter used for E5aw only matched
`composer|allocator|SurfaceFlinger|HWComposer|drm|display|present`, so the
allocator-service's own tag (`gralloc`) was not captured.

## Why heap 25/system is the prime suspect

- The vendor allocator uses legacy ION, not dma-heap: it holds `/dev/ion`
  on stock and maps VNDK `libion.so`.
- On 5.15 the only `/dev/ion` is the qseecom compat, which accepts only
  heap bits 19/27/26.
- A normal gralloc system-heap allocation uses the kona system heap id 25
  (`BIT(25)`). The compat loop matches nothing, leaves `buf =
  ERR_PTR(-ENODEV)`, and returns `-ENODEV`; the vendor reports
  `UNSUPPORTED (5)`.
- The first failure is a generic GPU texture, so this is an allocation
  backend failure, not a display/HWC failure.

## Proposed minimal fix (to review)

In `qseecom_mem.c`:

1. If `data.heap_id_mask & BIT(25)`, allocate from the dma-buf `system`
   heap:
   `dma_heap_find("system")` + `dma_heap_buffer_alloc(heap, size, O_RDWR, 0)`
   + `dma_heap_put(heap)`, return the fd in the same fd-returning ABI.
2. Add a `system` entry (type `ION_HEAP_TYPE_SYSTEM`, id 25) to
   `ION_IOC_HEAP_QUERY`.
3. Keep the qseecom CMA paths for 19/27/26; leave secure/unknown masks
   unchanged (or fall back only when safe).
4. Rebuild only `qseecom.ko`, replace it in the initramfs, keep the E5aw
   Image and all vendor/odm byte-identical; one reviewed boot.

The kernel dma-heap core already exports `dma_heap_find`,
`dma_heap_buffer_alloc`, `dma_heap_bufferfd_alloc`, `dma_heap_put`
(`kernel/drivers/dma-buf/dma-heap.c`), and `system_heap.c` registers
`system` and `system-uncached`.

## Key paths

- E5aw build: `/home/bruce/kernel_build/fx3_device_analysis/review-e5aw-dmaheap-20261202/`
- E5aw run: `/home/bruce/kernel_build/fx3_device_analysis/e4f-e5aw-run-20261202T132854Z/`
- E5aw diagnostic run: `/home/bruce/kernel_build/fx3_device_analysis/e4f-e5aw-diag-20261202T133437Z/`
- qseecom source/build: `/home/bruce/kernel_build/fx3_device_analysis/review-r47-qseecom-module-20261201/work/qseecom/`
- kernel dma-heap: `review-e5aw-dmaheap-20261202/kernel/drivers/dma-buf/dma-heap.c`
- DTB: `review-e5t-dsi-build-20261202/dtb-e5s-display.dtb`
