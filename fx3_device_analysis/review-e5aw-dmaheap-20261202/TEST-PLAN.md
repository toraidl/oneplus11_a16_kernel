# E5aw one-boot test

One temporary fastboot boot via 8T OTG; 50 s observation / 90 s
recovery; video.

Expected:
- /dev/dma_heap/system present; /dev/ion may remain absent
- vendor.qti.hardware.display.allocator/composer start and allocate
  through the mapper/gralloc dma-buf backend
- SurfaceFlinger HWC connection, first accepted modeset/present
- cold_post_on rc=0 dcs=0x29 lp=1; cold_esd_read 0x0A=0x9f;
  delayed_status rc=1; no PANEL_DEAD/mismatch/underflow/Oops
- Android bootanimation/UI on the full panel
Stop on cold_takeover_abort, mismatch/PANEL_DEAD, underflow, -110,
Oops/panic, forced reset. If still black, capture the first mapper/
gralloc/ION allocation error.
