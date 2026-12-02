# E5ax run 3 (backlight/screencap): pure-black composition, Display 0 missing

Run `e4f-e5ax-run-20261202T151042Z`, image
`187e664d489c803366a22bb2fab738b400f76aaf5522845a60c67105d1d623ae`,
temporary `fastboot boot` via the 8T OTG host.  The bounded `adb reboot`
at 155 s was not acknowledged; the operator force-reset to stock 4.19.
No flash/erase/EDL/slot/vbmeta change.

## Optical / composition evidence

- `screen-30.png` and `screen-60.png` are **pure black 1080x2412 PNGs**
  (copied as `RUN-3-screen-30.png` / `RUN-3-screen-60.png`).  The user
  also saw only a brief initial flicker, then black.
- `backlight-30.txt` / `backlight-60.txt`:
  ```
  /system/bin/sh: can't create /sys/class/backlight/panel0-backlight/brightness: Permission denied
  /system/bin/sh: can't create /sys/class/backlight/panel0-backlight/bl_power: Permission denied
  brightness=4095
  actual=0
  bl_power=0
  /sys/class/backlight: panel0-backlight -> ...
  /sys/class/leds: total 0
  ```
  The early ADB shell is uid 2000 (shell); `panel0-backlight` is
  root-only, so the writes did not execute.  The backlight test is
  therefore inconclusive, but the **screencap is black regardless**.
- `sf-list.txt` at 90 s has only:
  `BootAnimation#1`, `[BBQ] BootAnimation#1#2`, `BootAnimation2#3`;
  **no `Display 0` layer**.
- `display.txt` at 90 s: `Can't find service: display`.
- The 30 s screenshot was taken at 23:11:39 and the 60 s at 23:12:10;
  the system_server's `StartAudioService` is 23:11:59 and the
  `SoundTriggerMiddlewareService` is 23:12:12.  The black composition
  at 30/60 s therefore predates the sound-trigger busy loop and the
  later Watchdog.  The `Display 0` layer is already absent at 90 s
  (23:12:40), before the Watchdog (30 s after 23:12:12).

## Kernel display path (unchanged, good)

- `cold_post_on rc=0 dcs=0x29 lp=1`, `cold_dsi_enable rc=0`,
  `stream_first roi=0,0 1080x2412`, `pps_first rc=0`, ESD
  `0x0A=0x9f`, link `1080x2412@120`.
- SDE commit thread is in
  `sde_encoder_helper_wait_for_irq` → `_sde_encoder_phys_cmd_wait_for_wr_ptr`
  → `_sde_encoder_phys_cmd_wait_for_commit_done`.
- qcom system heap allocations:
  `mask=0x2000000 flags=0x0 size=10592256 heap=qcom,system-uncached`
  (run 1) and `mask=0x2000000 flags=0x1 size=10498048 heap=qcom,system`
  (run 3); plus 32,768 B `qcom,system`.
- `sf-list` is served by the SF and contains the BootAnimation layers;
  the SF itself is up.

## Other crash loops (timeline)

- `subsys_daemon` SIGSEGV/SIGABRT loop from 23:11:38 onward
  (`fault addr 0x4/0x8/0x10/0x7265…`); `init.svc.subsys-sh=stopped`.
- `vendor.camera-provider-2-4` restarting; tombstone is
  `/vendor/bin/hw/android.hardware.camera.provider@2.4-service_64`
  aborting in `CamX::HwEnvironment::GetInstance()` (`camera.qcom.so`).
- `audioserver`, `vendor.audio-hal`, `adsprpcd`,
  `vendor.adsprpcd_audiopd` are running; no `init.svc.*soundtrigger`.
- Sound trigger is a passthrough HAL hosted by the audio service on
  stock (`lshal`: `FC ? android.hardware.soundtrigger@2.3 … 1254 1254`,
  `/vendor/bin/hw/android.hardware.audio.service`).
- `SoundTriggerMiddlewareDefaultHalFactory: Connecting to default
  soundtrigger-V2.x.ISoundTriggerHw` busy loop; Watchdog
  `pre_watchdog … Blocked in handler on main thread (main) for 30s`;
  system_server restarts.

## Hypotheses to settle

1. The black `screencap` could be:
   - the SF display layer (`Display 0`) not created / removed; the
     display service not up (`dumpsys display` no service);
   - the SF/GPU RenderEngine composition black (bootanimation layer
     rendered black; qcom system heap GPU import; kgsl);
   - the HWC/SDE scanout of the external buffer black;
   - the panel brightness 0 (the backlight write failed; but the
     screencap is independent of the panel brightness).
2. The `Display 0` layer absence at 90 s and the display service not
   found: is the display service after the sound-trigger point in the
   Oplus `startOtherServices` order, or did it crash?  Run 2 at 90 s
   had a full `Display 0` layer and a 36 KB `dumpsys display`; run 3
   has neither.  The restarted system_server in run 2 connected the
   display (`LocalDisplayAdapter` at 23:03:14).
3. The 30/60 s black predates the sound-trigger loop, so at least the
   30 s black is not a Watchdog consequence.  The 30 s screenshot is
   before the system_server 2518 startup (23:11:41), i.e. the display
   service may not exist yet; the 60 s screenshot is after
   `StartAudioService` but before `SoundTriggerMiddlewareService`.
4. The panel brightness path: `panel0-backlight` root-only,
   `actual=0`, `/sys/class/leds` empty; the stock `lcd-backlight` LED
   is missing; the stock DTB WLED is `qcom,pm8150l-spmi-wled`, the 5.15
   `qcom-wled.c` match is `qcom,pm8150l-wled`; the AMOLED brightness
   may be the DSI `0x51`/panel0-backlight, the WLED/leds, or the
   lights HAL.  This must be settled separately from the composition.

## Artifacts

- `RUN-3-screen-30.png`, `RUN-3-screen-60.png` (pure black)
- `RUN-3-backlight-30.txt`, `RUN-3-backlight-60.txt`
- `RUN-3-sf-list.txt`, `RUN-3-display.txt`
- Full run dir:
  `fx3_device_analysis/e4f-e5ax-bl-20261202T151042Z/run-e5ax-20261202T151042Z/`
  (`logcat-full.txt` 10.4 MB, `logcat-graphics.txt`, `poll-30s.txt`,
  `props.txt`)
- E5ax image: `review-e5ax-qcom-heap-20261202/E5ax-qcom-heap.img`
