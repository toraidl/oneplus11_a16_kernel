# PEDM00 notification shade and Quick Settings blur

## Status

The reported split is left/right. The left side stays colorful and blurred, and the right side stays dark on 5.15. The user reports full-width blur on stock #155 in the same state. The exact shade depth is unverified. The archived first pulls show a similar lower-right chroma drop on both kernels. Fully expanded Quick Settings (QS) remains the main missing comparison. The earlier whole-shade gray frame is a separate observation. [Earlier matched capture](./BLUR-MATCHED-20261205.md)

The bridge check on 2026-12-05 reached the 8T at `192.168.144.228:5555`. Its ADB listed only `emulator-5554`, and fastboot listed no device. PEDM00 serial `7f95dee9` was absent. No new capture or boot was attempted. **Please wake and unlock the Find X3 or reconnect its USB-C cable to the 8T.**

## Device and boot records

The archived pair records `PEDM00`, `kona`, and build `PEDM00_17.0.1.203(CN01)` on both boots. The slot property was empty in both identity files. Available live identity, including slot if exposed, must be recorded after reconnection.

| Capture | Kernel | Boot ID | Uptime at identity capture |
|---|---|---|---:|
| Archived 5.15 KGSL candidate | `5.15.197-o-g5f6c469e916c-dirty #18` | `5eba7fae-7f22-4c66-a79e-716f5fd5271c` | 2350.48 s |
| Archived stock | `4.19.325-perf+ #155` | `553ff78f-0ff0-4c75-9b6e-6c649fa7eb88` | 99.97 s |

[5.15 identity](./capture-5v15/identity.txt) · [Stock identity](./capture-stock155/identity.txt)

The last known temporary boot was the amp-bus candidate. The current running kernel is unknown. The three host image hashes were verified locally. Hash and identify the bridge copy before any temporary boot.

| Image | SHA-256 |
|---|---|
| 5.15 amp-bus candidate | `5b75c55f2c7454a4b7b4c2398568a221f526c1dab999a17e25bc9a4394971f40` |
| 5.15 KGSL fallback | `31bff422c55f3921ff2448d2560fef0159e3ad678aadc776780f53584d0318e2` |
| Stock #155 boot image | `edc59e6afe62bfc2f98576b59d996b6a57226ae5afb3ca9804ac72911fdecb67` |

## Archived first-pull comparison

Both PNGs are `1080×2412`. For every column `x=0…1079`, take the median of the per-pixel chroma `max(R,G,B) − min(R,G,B)` over the selected vertical band. The data file also records median luma `0.2126R + 0.7152G + 0.0722B` in 8-bit code values. The two lower bands sample the background above the screen-decor region. The upper band includes shade UI. [Per-column data](./first-pull-column-chroma.csv) · [5.15 PNG](./capture-5v15/shade-held.png) · [Stock PNG](./capture-stock155/shade-held.png)

| Y band | Kernel | Median column chroma `x=360–659` | `x=660–719` | `x=720–899` | `x=900–1079` |
|---|---|---:|---:|---:|---:|
| `300–899` | Stock #155 | 35 | 49 | 39 | 23 |
| `300–899` | 5.15 KGSL | 32 | 47 | 34.5 | 21 |
| `1800–1999` | Stock #155 | 33.75 | 72 | 65 | 0 |
| `1800–1999` | 5.15 KGSL | 33.75 | 72 | 65 | 0 |
| `2000–2234` | Stock #155 | 48 | 47.5 | 4 | 1 |
| `2000–2234` | 5.15 KGSL | 48 | 47 | 4 | 1 |

In `y=2000–2234`, the last column with median chroma above 10 is `x=743` on both kernels. In `y=1800–1999`, it is `x=910` on both. The maximum absolute stock-to-5.15 difference in either lower band is one chroma point per column. The upper band has a median absolute chroma difference of two points and is darker on 5.15. These first-pull PNGs establish a shared, band-dependent transition. Panel appearance remains unverified.

### SurfaceFlinger, DRM and BlurService

| Stage | Archived 5.15 KGSL | Archived stock #155 | Finding |
|---|---|---|---|
| Shade layer | `VRI-NotificationShade#86`, buffer ID `21002390078233`, HWC layer `0x08e2` | `VRI-NotificationShade#81`, buffer ID `14864881811514`, HWC layer `0x0812` | Both use `DEVICE`, source crop and display bounds `[0,0,1080,2412]`, transform `0`, sRGB, premultiplied blend, alpha `1`, `isOpaque=false` and `backgroundBlurRadius=0`. |
| Separate QS or blur output | No separately named right-side QS or blur output in the active HWC table | Same | The tables cannot exclude content or an opaque scrim drawn inside the shade buffer. Offscreen blur output width, crop and material colors remain unknown. |
| DRM full-height split | FB `257`, planes `83` and `101` | FB `316`, planes `98` and `116` | Both split the same framebuffer into matching `540×2412` source and destination rectangles at `x=0` and `x=540`. The FBs are `1088×2416` `AB24` with modifier `0x500000000000001`, pitch `4352` and offset `0`. This geometry does not line up with the first-pull PNG's background transition. The dumps do not directly map the SF shade buffer IDs to those FBs. |
| BlurService | Session `VRI-NotificationShade`, empty-layer `-22`, legacy allocation `270×603` | Same | Allocation size matches quarter-resolution output. Actual source ROI, output content width and RenderKit sampling crop are unobserved. BlurService APK and SurfaceFlinger hashes match across both boots. |
| Blur properties | All four keys absent from the archived full property dump | Same | `persist.sys.oplus.blur.async_capture`, `ro.oplus.sf.blurshot_double_buffer`, `persist.sys.oplus.blur.capture_crop` and `persist.sys.oplus.blur.dirty_skip` were unset or unreported. Effective defaults remain unknown. |

[5.15 SF](./capture-5v15/shade-held.sf.txt#L312) · [Stock SF](./capture-stock155/shade-held.sf.txt#L303) · [5.15 DRM](./capture-5v15/shade-held.drm.txt#L81) · [Stock DRM](./capture-stock155/shade-held.drm.txt#L81) · [5.15 BlurShot](./capture-5v15/logcat.txt#L4873) · [Stock BlurShot](./capture-stock155/logcat.txt#L4224)

## Source comparison and fix decision

Both driver trees derive layout from framebuffer format, width, height and pitches, then populate linear or UBWC/tiled addresses. The inspected SSPP routines pack source and destination rectangles and plane pitches the same way for single and multirect pipes. The matching first-pull DRM rectangles give no row, crop or stride difference to repair in these routines. [5.15 layout](/home/bruce/kernel_build/oneplus11_a16/vendor/qcom/opensource/display-drivers/msm/sde/sde_formats.c:1087) · [4.19 reference layout](/home/bruce/android_kernel_oneplus_sm8250/techpack/display/msm/sde/sde_formats.c:1058) · [5.15 SSPP](/home/bruce/kernel_build/oneplus11_a16/vendor/qcom/opensource/display-drivers/msm/sde/sde_hw_sspp.c:813) · [4.19 reference SSPP](/home/bruce/android_kernel_oneplus_sm8250/techpack/display/msm/sde/sde_hw_sspp.c:641)

The writeback paths differ. The 4.19 reference selects full-frame or ROI-adjusted address layout based on `SDE_WB_XY_ROI_OFFSET`. The inspected 5.15 path populates full framebuffer layout, then passes the output dimensions to its ROI setup. Keep this difference as a lead only if a trace ties the failing BlurShot session to DRM writeback. The archived allocation logs supply no such link. [5.15 writeback](/home/bruce/kernel_build/oneplus11_a16/vendor/qcom/opensource/display-drivers/msm/sde/sde_encoder_phys_wb.c:463) · [4.19 reference writeback](/home/bruce/android_kernel_oneplus_sm8250/techpack/display/msm/sde/sde_encoder_phys_wb.c:306)

The failing stage and root cause remain open. No patch or offline build is justified by the first-pull pair. The existing KGSL ABI verification remains sufficient for that interface.

## Pending matched capture and verification

| UI state | 5.15 amp-bus | Stock #155 |
|---|---|---|
| Launcher immediately before shade gesture | Pending live capture | Pending matched live capture |
| First pull with notifications visible | Pending on amp-bus. Archived KGSL control available. | Pending matched live capture. Archived control available. |
| Second pull with QS fully expanded | Pending | Pending |

1. After reconnection, confirm the physical serial, model, SoC, slot if exposed, build, kernel, boot ID and `sys.boot_completed`. Record the current 5.15 identity before any reboot. Use the existing boot if it is the target. The return path from temporary boot is a plain reboot into stock #155, followed by identity verification. Any required candidate boot uses `fastboot boot` after hash verification. Preserve the first capture from each boot.
2. Match backdrop, portrait orientation, brightness, theme, notification state and the actual gesture the user reports. Capture launcher, then first pull and fully expanded QS at 2 s and 5 s after each state opens. Keep each state held for SF and DRM dumps. Save left/right crops and per-column chroma and luma in corresponding background-only bands, and compare the physical panel with the PNG by observation.
3. Save SF layer list and full dump for each state. Check for a separate right-side QS card or scrim and record its z-order, bounds, crop, alpha, opaque flag, material colors, transform, format, dataspace and composition. If drawn inside `VRI-NotificationShade`, obtain the corresponding material state or draw geometry for the controlled frame. Correlate BlurShot request ROI and produced buffer width/crop/format/stride with the consumed RenderKit texture and same-session log markers. Record the four blur properties, including any empty results.
4. Save DRM `state` and `framebuffer` via the existing root path. Map the shade or client target to FB, plane, modifier, pitch, offsets and left/right source rectangles. If the PNG and shade buffer carry full-width blur but the panel diverges, inspect the implicated HWC plane and SSPP programming. If the blur input is already clipped, compare requested and actual ROI through the producer and any traced writeback. If the input is full-width and the shade alone clips it, inspect the SystemUI/QS scrim and RenderKit sampling crop before choosing a userspace fix.
5. Verify a resulting fix on the exact failing UI state with stock-equivalent right-side blur, first-pull parity, matching PNG and panel, and clean DRM/GPU logs. Preserve capture filtering and secure-layer handling. Device comparison uses temporary boot and read-only diagnostics.
