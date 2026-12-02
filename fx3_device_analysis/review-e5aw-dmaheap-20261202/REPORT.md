# E5aw dma-buf system heap Image

E5aw rebuilds the 5.15 Image from the r47 baseline with only
CONFIG_DMABUF_HEAPS_SYSTEM=y (original unrelated config preserved; no
olddefconfig). The vendor/ODM and the E5av helper-free ramdisk/modules
are unchanged.

- Image 94c4cc16..., 41,875,968 B
- vmlinux e301aa12...; Module.symvers b728e000... unchanged
- E5aw-dmaheap.img 92e081d4..., 79,011,840 B
- kernel/ramdisk/DTB/cmdline readback PASS; offline-gate GATE1-6 PASS
- expected /dev/dma_heap/system, vendor mapper/allocator allocations,
  HWC commit, cold 0x29/ESD 0x9f and Android UI.

The first build attempt failed because olddefconfig changed unrelated
core options; the final build restores the original r47 config and adds
only DMABUF_HEAPS_SYSTEM.
