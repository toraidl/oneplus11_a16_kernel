# E5ax run 1: allocation + HWC commit success, Android boot still in progress

Run `e4f-e5ax-run-20261202T145328Z`, image
`187e664d489c803366a22bb2fab738b400f76aaf5522845a60c67105d1d623ae`,
temporary `fastboot boot` via the 8T OTG host.  Stock 4.19 returned
(`boot_id 0d015fcc…`); no flash/erase/EDL/slot/vbmeta change.

## What worked

- `qcom_dma_heaps.ko` loaded after its providers and created
  `qcom,system`, `qcom,system-uncached`, `qcom,secure-pixel`,
  `qcom,secure-non-pixel`.  The `system` alias failed with `-17`
  (EEXIST) as expected; the primary heap stayed registered.
- `qcom_dma_heap_probe.ko` registered the DT-less `qcom-dma-heap`
  platform device and the vendor probe bound.
- The qseecom ION compat routed gralloc's exact `BIT(25)` allocations
  to the Qualcomm heaps:
  - `mask=0x2000000 flags=0x0 size=10592256 heap=qcom,system-uncached`
    (the 1080×2412 display buffer),
  - `mask=0x2000000 flags=0x1 size=32768 heap=qcom,system`.
  There is no generic `system` fallback and no `-ENODEV`.
- The previous `GraphicBufferAllocator: Failed to allocate ...: 5`
  and the SurfaceFlinger SIGABRT are gone.
- HWC's first real commit enabled the panel at 15.0–15.1 s:
  `link_request 1080x2412@120` → `stream_first roi=0,0 1080x2412` →
  `pps_first rc=0` → `cold_post_on rc=0 dcs=0x29 lp=1` →
  `cold_dsi_enable rc=0`.  ESD `0x0A=0x9f` at 20.2 s.
- No SDE plane/format error (`mode:` / `dma_buf rc`) and no
  `PANEL_DEAD`/`mismatch`/underflow/`-110`/Oops.

## What is still missing

`sys.boot_completed` was still empty at 47 s.  The logcat shows
`BootAnimation: system is not ready, the frame is: 20…24` and
`system_server` still parsing packages (`PackageCacher`) at 47 s.
The observed bottom flicker is consistent with the bootanimation's
early "system is not ready" animation on a black background, not with
a failed graphics backend.  The 50 s observation window is likely too
short for the 5.15 Android boot.

The backlight sysfs reads `brightness=4095`, `actual_brightness=0`,
`bl_power=0`; the E5at success run had the same values and the panel was
bright from its bootloader default, so these values alone do not prove
the backlight is off.  The next run must capture the WLED/`lcd-backlight`
state and try a direct brightness write.

## Next

A longer diagnostic run of the same image (120 s observation) with:

- `sys.boot_completed`, `init.svc.bootanim`, and
  `dumpsys SurfaceFlinger --list` / `dumpsys display` at intervals;
- a full/targeted logcat capture (`SurfaceFlinger`, `HWComposer`,
  `Composer`, `PRIME`, `ADDFB`, `gralloc`, `allocator`, `kgsl`,
  `BootAnimation`);
- `ls -l /sys/class/leds` and the `lcd-backlight`/WLED brightness,
  plus a direct brightness write after the HWC commit;
- the same single temporary boot discipline and stock #155 recovery.
