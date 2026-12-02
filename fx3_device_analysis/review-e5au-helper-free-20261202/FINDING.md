# E5au run: helper-free boot blocked by the cold kickoff guard and Android HAL cohort

Run `e4f-e5au-run-20261202T125837Z`, image
`965beb59eb03b460c4db54cc9ccf784408b778a0a7c51c9a1144a479af8427e8`,
temporary `fastboot boot` through the OnePlus 8T OTG host.

## Kernel side is healthy

```
2.621 s  evtlog_status: enable:0, panic:0, dump:2   (helper defaults are now driver defaults)
2.811 s  intf_te_fallback 1=0x6e800 2=0x6e900
2.914 s  boot_ctl id=1 top=0x20000 route=0x2 start=0 wb=0 cwb=0
2.914 s  boot_ctl_stopped id=1
2.914 s  boot_pll_on=1 phy_ver=3 -> boot_link_dropped rc=0 pll_on=0
2.914 s  cold_takeover_ready
```

No Oops, panic, underflow or PLL/RCG warning.  The init no longer starts
the DRM helper; the ramdisk has no `fx3-drm-test`.

## First HWC atomic commit is blocked

```
11.843 s  sde_kms_commit: FX3SEL E5AO kickoff_blocked cold DSI prepare/enable failed
11.861 s  same
```

`sde_kms_commit()` runs before the bridge `pre_enable`.  Its guard requires
`fx3_cold_ready`, but that flag is only set by
`dsi_display_enable()` inside the bridge `pre_enable`, which the guarded
commit never reaches.  The E5at helper used the legacy `SETCRTC` path and
bypassed this guard, so the cold DSI enable/0x29 ran.  The HWC atomic
path hits the guard first, so `cold_post_on`, the first ESD read and the
frame never happen.  The panel stays dark; the operator saw only the
brief panel reset/PPS flash.

## Android graphics cohort is incomplete

The vendor services do start:

```
11.468 s  init: starting service 'vendor.qti.hardware.display.allocator'
11.479 s  init: starting service 'vendor.qti.hardware.display.composer'
```

but SurfaceFlinger looks for AIDL instances that the runtime VINTF does
not declare:

```
13.012 s  Could not find android.hardware.graphics.composer3.IComposer/default
13.043 s  Could not find android.hardware.graphics.allocator.IAllocator/default
13.050 s  Could not find android.hardware.graphics.allocator.IAllocator/default
13.068 s  Could not find android.hardware.graphics.composer3.IComposer/default
13.350 s  bootanim also cannot find android.hardware.graphics.allocator.IAllocator/default
37.3  s  GraphicBufferAllocator: Failed to allocate (1080 x 2412) ...: 5
43.8  s  SurfaceFlinger: Using HWComposer service: default (legacy fallback)
```

This is a system/vendor graphics-HAL cohort mismatch (vendor composer/
allocator services vs the Android 17 AIDL VINTF), not a display-driver
fault.  It must be resolved before Android UI can be used as a pass.

## Next

E5av: remove the premature `kickoff_blocked` guard from
`sde_kms_commit()` so the first HWC atomic commit reaches the cold DSI
`pre_enable`; keep the bridge `dsi_bridge_enable` readiness guard and the
cold 0x29.  This tests the HWC kernel path and should produce
`cold_post_on rc=0`, `cold_esd_read 0x0A=0x9f` and `delayed_status rc=1`.
The Android composer3/allocator cohort remains a separate userspace
qualification; a black/anim-less screen after the kernel fix is still a
graphics-HAL issue until that cohort is fixed.
