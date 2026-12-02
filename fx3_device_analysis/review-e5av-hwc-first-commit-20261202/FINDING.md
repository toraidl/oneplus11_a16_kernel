# E5av run: guard removal did not produce an HWC commit; the blocker is the Android graphics HAL cohort

Run `e4f-e5av-run-20261202T130702Z`, image
`3fab8400b41d12db54fec217624f660a815042bc8478e1c3eb2b95f43ea61f51`,
temporary `fastboot boot` through the OnePlus 8T OTG host.

## Kernel side

```
2.627 s  evtlog_status: enable:0, panic:0, dump:2
2.9xx s  cold takeover markers (boot_ctl, boot_ctl_stopped,
         boot_link_dropped rc=0 pll_on=0, cold_takeover_ready)
```

The premature `kickoff_blocked` guard was removed in this image (no
`kickoff_blocked` in the log).  But there is **no** `cold_post_on`,
`cold_esd_read`, `delayed_status`, or HWC commit.  The panel never
receives DISPLAY_ON; the operator sees only the brief bottom flash
(panel reset/PPS), then black.

## Android graphics cohort

The vendor services start:

```
11.71 s  vendor.qti.hardware.display.allocator
11.75 s  vendor.qti.hardware.display.composer
```

but SurfaceFlinger and bootanimation cannot find the AIDL instances:

```
13.34 s  composer3.IComposer/default missing from VINTF
13.37 s  allocator.IAllocator/default missing from VINTF
13.37 s  allocator.IAllocator/default missing from VINTF
13.99 s  composer3.IComposer/default missing from VINTF
13.93 s  bootanim allocator.IAllocator/default missing
```

The vendor composer/allocator are HIDL services; the Android 17 system
expects AIDL composer3/allocator.  The legacy `SurfaceFlinger: Using
HWComposer service: default` fallback appears later, but the allocator
failure remains.  This is a system/vendor graphics-HAL cohort mismatch,
not a kernel display-driver fault.

## Conclusion

- E5at proved the complete kernel display path (cold takeover, LP 0x29,
  0x0A=0x9f, full panel) using the diagnostic DRM client.
- E5au/E5av removed the helper and the premature guard; the kernel side
  is healthy, but there is no Android HWC commit because the system and
  vendor graphics HALs do not match.
- The guard removal was a diagnostic; a production image should restore
  a proper output-readiness gate (or keep the proven guard) until HWC
  ownership is resolved.
- The next work is the Android system/vendor graphics cohort: identify
  the vendor composer/allocator versions and VINTF, then use a matching
  system/vendor image or add the required AIDL providers/compatibility.

The display bring-up kernel milestone stands; Android UI needs the HAL
cohort work, not another kernel module.
