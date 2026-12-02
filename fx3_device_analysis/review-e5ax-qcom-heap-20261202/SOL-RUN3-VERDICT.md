# Sol 6.2 verdict on E5ax run 3 (black capture + SoundTrigger)

## Confirmed

- E5ax fixed the gralloc allocation failure and reached HWC modeset:
  `cold_post_on`/`cold_dsi_enable`/ESD `0x9f`/`stream_first 0,0 1080x2412`.
- The Android boot blocker is ColorOS retrying
  `SoundTrigger getProperties_2_3()` after `-ENODEV` on the system_server
  main thread.  The shipped `services.jar` places
  `DisplayManagerService.systemReady()` and SystemUI startup after that
  call.
- The 30 s and 60 s `screencap` PNGs are byte-identical and **fully
  transparent** (every RGBA channel zero), not merely black.  The
  leading explanation is that no usable BootAnimation pixels reached the
  SF capture buffer.
- `screencap` gets a composed SF buffer and CPU-locks it; `--list` only
  proves requested layer names, not an active buffer, visible region,
  acquire fence, or contribution to the capture.
- The `Display 0` entry is a WindowManager `DisplayContent` container;
  SurfaceFlinger tracks its physical display separately, and
  BootAnimation can create surfaces before system_server.  Run 3 rules
  out the previously proposed display-service ordering.  The final
  dumps were taken at different points in a zygote/system_server restart
  (run 3 restart 23:13:32; run 2 restart 23:02:59, new system_server
  6365 discovering the display at 23:03:14).
- Brightness: the S6E3HC3 DTBO selects `bl_ctrl_dcs`;
  `panel0-backlight/brightness` → SDE backlight update →
  `dsi_display_set_backlight()` → DCS `0x51`.  `actual_brightness=0`
  is unavailable telemetry (the SDE getter returns 0); `brightness=4095`
  is the class default and `bl_power=0` means unblank.  The PM8150L WLED
  node is disabled and is the flash/torch path; adding its compatible
  and a WLED module would not repair the panel brightness.
- Run 3's backlight writes failed with EACCES because the early ADB shell
  is uid 2000.  The correct test is an init-owned one-shot write after
  the first completed HWC present.

## Ranked black-capture hypotheses

1. SF layer selection, latching, or capture rendering/readback.
2. BootAnimation EGL producer (texture upload/draw/swap; no proof of a
   successful swap or SF latch).
3. KGSL import or cache synchronization (allocation success precedes
   mapping/GPU execution/CPU readback; no positive fault in the filtered
   logs).
4. Missing WMS container or framework readiness (explains missing
   framework UI, not the transparent SF capture).
5. SDE scanout or panel luminance (can explain a dark physical panel,
   not a transparent SF capture; a stalled SDE present fence could
   indirectly starve producer/latch).

## Solution direction

- Smallest change: a capture + brightness probe image (init-owned
  one-shot `panel0-backlight` write; full SF layer/fence/HWC state;
  a known nonsecure CPU-filled color control buffer through SF; dma-buf
  inode/exporter/attachments, KGSL import/map, fence retirement).
- Full Android UI: a boot-only `services.jar` override in the live init
  mount namespace so `SoundTriggerMiddlewareService$Lifecycle.onStart()`
  publishes `soundtrigger_middleware` with an empty `HalFactory[]`
  instead of retrying the missing HAL.  Adds ART/preopt and mount risk.
- Real audio/DSP repair is larger: compare `/proc/asound`,
  `/dev/snd/controlC*`, FastRPC/ADSP/APR readiness and the first vendor
  HAL open error; run 3 records FastRPC opens returning ENOENT.
- Do not add the WLED module, a synthetic SoundTrigger HAL, or global
  heap/cache/VMID changes as the next step; the evidence is weaker.
