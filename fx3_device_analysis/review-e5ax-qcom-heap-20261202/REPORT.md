# E5ax qcom system-heap image

E5ax keeps the E5aw 5.15 Image (`94c4cc16…`), the E5at display DTB and the
E5av cmdline/ramdisk baseline.  It replaces `qseecom.ko` with a heap-25
route to the vendor Qualcomm system heaps and adds the vendor
`qcom_dma_heaps.ko` plus a one-shot platform-device trigger.  No
vendor/odm, kernel Image or DTB change.

## Artifacts

| Artifact | SHA-256 | Size |
|---|---|---|
| `E5ax-qcom-heap.img` | `187e664d489c803366a22bb2fab738b400f76aaf5522845a60c67105d1d623ae` | 79,659,008 |
| `work/initramfs-e5ax.cpio.gz` | `77946613886a540c94ecd2364e96c0b52d32167a03f161ccc80d9b651c1fa9d8` | 37,198,220 |
| kernel `Image` (E5aw) | `94c4cc162a5891b9a116fdfd3e1af230874e5a6faccf829ff9a9ba0c6143ef53` | 41,875,968 |
| `qseecom.ko` (rebuilt) | `23ac06d1d359bb0ae8606ec59d2d9561de26cf406fab52d0a8da9fdc9fc7efc8` | — |
| `qcom_dma_heaps.ko` (vendor prebuilt) | `907681326e55e0d7065830e2f5736a47c827155e456d18c94f827469323c0d4e` | 1,989,176 |
| `qcom_dma_heap_probe.ko` | `9e4df034c838983b34fa3a2a8147505a4ad26fd33897931526d475ce1d7eabcc` | — |
| `dtb-e5s-display.dtb` | `8a3ff3f664879d1ae295af34782131ef33ad005ff90dc8b1d9e934ea19728d66` | 574,955 |
| `cmdline.txt` | `7c6b20a43286f381bbb3f7cea218df958cb7999fddf484b065887ea69ce57827` | — |

## What changed

1. **Ramdisk modules.** `lib/modules/5.15/modules.load` now loads
   `qcom_dma_heaps.ko` and `qcom_dma_heap_probe.ko` at positions 59/60,
   after `secure_buffer.ko` (19), `mem_buf_dev.ko` (57) and
   `msm_dma_iommu_mapping.ko` (58).  `modules.dep` has the matching
   entries.  The rest of the ramdisk is byte-identical to E5av.
2. **qseecom ION compat.** Exact `BIT(25)` allocations go to
   `dma_heap_find("qcom,system")` for `ION_FLAG_CACHED` and
   `"qcom,system-uncached"` for flags 0, with no generic `system`
   fallback.  CMA priority stays `27 → 26 → 19`.  `ION_IOC_HEAP_QUERY`
   advertises `system` id 25 type `SYSTEM=0` when the Qualcomm heaps are
   present.  The fd-returning ABI and the reserve-O_CLOEXEC → copy-out →
   `fd_install` order are preserved.  First allocations log mask, flags,
   size, chosen heap and errno; unknown ioctls log their command.
3. **Trigger.** `qcom_dma_heap_probe.ko` registers a DT-less platform
   device named `qcom-dma-heap`, matching the vendor driver
   (`qcom_dma_heap.c:135`).  The vendor probe creates `qcom,system` and
   `qcom,system-uncached` before `parse_heap_dt()`; with no DT node the
   parser sees zero children and succeeds.  The expected `system` alias
   attempt fails with `-EEXIST` because the E5aw generic system heap owns
   that name; the primary `qcom,system` heap remains registered.

## Verification

- Boot payload readback PASS: kernel/ramdisk/DTB/cmdline byte-for-byte;
  the boot header is identical to E5av except the kernel/ramdisk/DTB size
  fields.
- `offline-gate.py`: **GATE1–6 PASS** with 71 ramdisk modules and 4,921
  `__versions` entries, 0 CRC mismatches, 0 unresolved symbols, 0
  dependency-closure errors, 0 load-order errors.
- Sol 6.2 verified all 138 `qcom_dma_heaps.ko` version CRCs against the
  E5aw kernel/ramdisk and decided VMID 0 is acceptable for the first
  non-secure HWC commit: the Qualcomm exporter uses wrapper flags 0, so
  `mem_buf_dma_buf_exclusive_owner()` is true and
  `msm_fb_obj_get_attrs()` sets `fb_ns=1` without reading the ACL VMIDs.
  The missing `qcom,mem-buf` node is deferred to the secure/lend phase.
- `qsee_ion_ioctl` keeps `ALLOC 0xc0184900`, `HEAP_QUERY 0xc0184908` and
  `FREE 0xc0044901 → -ENOTTY`; the staged gralloc imports only
  `ion_open`, `ion_alloc_fd` and `ion_close`.

## Known limitation

The E5aw DTB has no `qcom,mem-buf`/`qcom,vmid` node, so `mem_buf_dev`
does not probe and `current_vmid` stays 0.  This is accepted for the
first non-secure commit; the secure/lend path needs the node:

```dts
qcom,mem-buf {
    compatible = "qcom,mem-buf";
    qcom,vmid = <3>;
    qcom,mem-buf-capabilities = "supplier";
};
```

`VMID_HLOS` is 3; decimal 15 is `VMID_MSS_MSA`.  Do not add this to the
proven E5at DTB until the secure/lend phase.
