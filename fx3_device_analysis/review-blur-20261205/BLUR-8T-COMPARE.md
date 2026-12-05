# Find X3 5.15 notification blur compared with OnePlus 8T

## Result

The screenshots of the two shades manually opened at **20:30:19 CST** show a visible difference. PEDM00 has a large pale, soft-edged area on the right and a dark lower-right corner. The 8T has many more notification cards and a different wallpaper and launcher layout. On PEDM00, blurred colored shapes remain visible to the right of the center line, including above and below the pale area. The upper-right and lower-right regions have very different chroma. A fixed loss of the right half does not appear in either this screenshot or the controlled first-pull and fully expanded QS screenshots. The user still reports a left-only blur on the physical panel. The physical-panel observation and the Android screenshots have yet to be compared on the same frame. [User-opened PEDM00](./capture-user-opened-shades-8ny0np4z/pedm00.png) · [User-opened 8T](./capture-user-opened-shades-8ny0np4z/8t.png)

The working 8T has the half-resolution launcher `[BBQ] iconViewSurface` that was previously suspected. In the archived 5.15 KGSL state it was a detached launcher layer, transformed into a 168×168 square at `x=825`. The live 5.15 ampbus dumps have no layer by that name, including the state the user opened. The surface's allocation dimensions and mere presence do not explain the reported split. [8T offscreen layer](./capture-8t-reference-oo_kakc6/first-pull.sf.txt#L824) · [Archived 5.15 offscreen layer](./capture-5v15/shade-held.sf.txt#L982) · [User-opened PEDM00 SF](./capture-user-opened-shades-8ny0np4z/pedm00.sf.txt)

## Devices and capture

| Device | Kernel and build | Boot |
|---|---|---|
| OnePlus 8T, KB2000, SM8250, Wi-Fi ADB `192.168.144.228:5555` | `4.19.325-perf+ #170`, `KB2000_17.0.2.301(CN01)`, slot `_a` | `a4bc0c33-2540-426b-be9a-020eaf54be19` |
| Find X3, PEDM00 / OP4E5D, SM8250, USB ADB `7f95dee9` | `4.19.325-perf+ #155`, `PEDM00_17.0.1.203(CN01)`, slot suffix property empty | `b313e1e4-675f-4844-979d-66a93f0b355b` |
| Same Find X3, temporary ampbus | `5.15.197-o-g5f6c469e916c-dirty #18`, same Android fingerprint as stock, slot suffix property empty | `4828392e-be58-4bd6-bfcc-a511bbaf07a2` |

The 8T was captured first. PEDM00 was already enumerated as `22d9:2769` on the first bridge query. OTG was enabled and no VBUS cycle was needed. All three bridge image hashes matched the expected values. One `fastboot boot` sent the ampbus image with SHA-256 `5b75c55f2c7454a4b7b4c2398568a221f526c1dab999a17e25bc9a4394971f40`. Android briefly dropped USB during startup, then re-enumerated and reached `sys.boot_completed=1` by uptime 116.64 s. The 8T started at 11% battery and was at 8% in the user-opened capture. The 8T was restored to Launcher after the controlled run. The user subsequently reopened both shades. The final check confirmed both notification shades still focused, the 8T bridge at 5% battery, and PEDM00 on the same temporary boot. [Bridge enumeration](./capture-8t-reference-oo_kakc6/bridge-before.txt) · [Image hashes](./capture-8t-reference-oo_kakc6/bridge-image-hashes.txt) · [Temporary boot](./capture-pedm00-stock155-_vrbnm4k/ampbus-temporary-boot.txt) · [Boot completion](./capture-pedm00-stock155-_vrbnm4k/ampbus-extended-readiness.txt) · [Final live state](./capture-pedm00-ampbus-timed-y87epo1i/final-device-state.txt)

| Capture | Launcher | First pull | Fully expanded QS |
|---|---|---|---|
| 8T controlled | [Home](./capture-8t-reference-oo_kakc6/home.png) | [2 s](./capture-8t-reference-oo_kakc6/first-pull-2s.png) · [5 s](./capture-8t-reference-oo_kakc6/first-pull-5s.png) | [2 s](./capture-8t-reference-oo_kakc6/qs-expanded-2s.png) · [5 s](./capture-8t-reference-oo_kakc6/qs-expanded-5s.png) |
| PEDM00 stock #155 | [Home with USB chooser](./capture-pedm00-stock155-_vrbnm4k/home.png) | [2 s](./capture-pedm00-stock155-_vrbnm4k/first-pull-2s.png) · [5 s](./capture-pedm00-stock155-_vrbnm4k/first-pull-5s.png) | [2 s](./capture-pedm00-stock155-_vrbnm4k/qs-expanded-2s.png) · [5 s](./capture-pedm00-stock155-_vrbnm4k/qs-expanded-5s.png) |
| PEDM00 5.15 ampbus | [Home](./capture-pedm00-ampbus-od888kte/home.png) | [2 s](./capture-pedm00-ampbus-timed-y87epo1i/first-pull-2s.png) · [5 s](./capture-pedm00-ampbus-timed-y87epo1i/first-pull-5s.png) | [2 s](./capture-pedm00-ampbus-timed-y87epo1i/qs-expanded-2s.png) · [5 s](./capture-pedm00-ampbus-timed-y87epo1i/qs-expanded-5s.png) |

The 8T and stock capture commands started at 2.00 s and 5.00 s on the host for both states. The initial ampbus host-side transfer overran the 5 s start, so the original evidence was retained and the two states were repeated on the same boot. Device uptime placed the repeat screenshot launches at +2.06/+5.06 s for the first pull and +2.05/+5.04 s for expanded QS. Each pair was byte-identical. A USB chooser behind the stock shade altered the backdrop in this run. Use the earlier dialog-free same-device first pull for a stock wallpaper control. [8T clocks](./capture-8t-reference-oo_kakc6/timing.txt) · [Original ampbus clocks](./capture-pedm00-ampbus-od888kte/timing.txt) · [On-device repeat clocks](./capture-pedm00-ampbus-timed-y87epo1i/on-device-uptime.txt) · [Archived same-device control](./BLUR-HALF-DEVICE.md#archived-first-pull-comparison)

## Per-column comparison

For every screenshot column `x=0…1079`, the CSV records median chroma `max(R,G,B) − min(R,G,B)` and median luma `0.2126R + 0.7152G + 0.0722B` within each selected vertical band. The upper gap and bottom strip sample shade background. The intermediate bands can include cards or controls. Chroma identifies the spatial distribution of color. Wallpaper, foreground content and tint affect it independently of the blur radius. [User-opened data](./capture-user-opened-shades-8ny0np4z/per-column-chroma.csv) · [Per-column chart](./capture-user-opened-shades-8ny0np4z/per-column-chroma.png) · [Controlled captures](./blur-comparison-per-column.csv) · [Timed ampbus repeats](./capture-pedm00-ampbus-timed-y87epo1i/per-column-chroma.csv)

| First pull opened by user | Y band | Left / right half median chroma | Median chroma at x=500–539 / 540–579 |
|---|---:|---:|---:|
| 8T | 350–389 | 14 / 8 | 14 / 12 |
| PEDM00 ampbus | 350–389 | 0 / 22 | 8.75 / 27.75 |
| 8T | 1800–1999 | 12 / 15 | 15 / 14.25 |
| PEDM00 ampbus | 1800–1999 | 19 / 39 | 34 / 36 |
| 8T | 2000–2234 | 30 / 8 | 11 / 10.5 |
| PEDM00 ampbus | 2000–2234 | 41 / 4 | 34 / 32 |
| 8T | 2260–2319 | 7 / 5 | 9 / 10 |
| PEDM00 ampbus | 2260–2319 | 17 / 0 | 10 / 4.75 |

The ampbus right half is more colorful in y=1800–1999 and darker toward the bottom-right. In y=2000–2234, chroma remains 34/32 immediately around the hardware split even though the right half as a whole drops to 4. On the timed expanded QS frame, the adjacent center strips are 34/36 in y=1800–1999 and 28.5/27.5 in y=2000–2234. The low-chroma area in these PNGs follows the scene content and changes with height across x=540. The dialog-free archived stock and KGSL first pulls also had a shared lower-right dark area well to the right of x=540. [Timed QS PNG](./capture-pedm00-ampbus-timed-y87epo1i/qs-expanded-5s.png) · [Archived profiles](./first-pull-column-chroma.csv)

## SurfaceFlinger, DRM and BlurShot

| Item | 8T working | PEDM00 stock #155 | PEDM00 5.15 ampbus |
|---|---|---|---|
| Active mode / advertised modes | 1080×2400 at 120 Hz. 60/120 Hz at that resolution. | 1080×2412 at 120 Hz. 60/72/90/120 Hz at that resolution. | 1080×2412 at 120 Hz. Additional 1440×3216 group-1 modes advertised. |
| Shade composition and crop | `VRI-NotificationShade#84`, `DEVICE`, transform 0, full 1080×2400 source and display rect. | `#83`, `DEVICE`, transform 0, full 1080×2412 source and display rect. | `#86`, `DEVICE`, transform 0, full 1080×2412 source and display rect at both depths and in the user-opened capture. |
| Launcher `[BBQ] iconViewSurface` | 540×1200, RGBA8888, compressed. Offscreen with `layer not reachable from root`, placed at `[825,1301,993,1469]`, scale 0.3111. | Absent in the held shade dumps. | Absent in the live home, held shade and user-opened dumps. An archived KGSL boot had 540×1206, compressed, with offscreen bounds `[825,760,993,928]`. |
| `screenshot_*` | `-336` and `-337`, 270×600, RGBA8888, uncompressed. | `-333`, 270×603, RGBA8888, uncompressed. | `-335` in controlled dumps and `-333` in the user-opened dump, all 270×603, RGBA8888, uncompressed. |
| Wallpaper and legacy framebuffer | 1080×2400 allocated. RGBA8888, compressed. | 1080×2412 allocated. RGBA8888, compressed. | 1080×2412 allocated. RGBA8888, compressed. |
| Full-height DRM plane pairs | 540+540 source and destination widths. 1088×2400 aligned framebuffer. | 540+540. 1088×2416 aligned framebuffer. | 540+540. 1088×2416 aligned framebuffer. |
| Full-height plane format | `AB24`, modifier `0x500000000000001` (UBWC), pitch 4352, offset 0. | Same. | Same. Planes 101 and 83 read x=0 and x=540 of FB 255 in the expanded and user-opened states. |

The active HWC table shows no separate right-side blur layer. The shade is nonopaque and uses premultiplied blending. The HWC source crop is for the final shade layer. The allocation names and dimensions do not expose the BlurShot request ROI, eligible layer list or the RenderKit texture crop. The 5.15 log probes supplied no matching event with those fields. Stock logs show `VRI-NotificationShade` opening a blur session, two empty-layer failures with `-22`, and a later `270×603` legacy allocation. The earlier 5.15 KGSL run recorded the same sequence. The successful or failed delivery of a particular BlurShot frame to the renderer cannot be assigned from those logs. [8T SF](./capture-8t-reference-oo_kakc6/qs-expanded.sf.txt) · [Stock SF](./capture-pedm00-stock155-_vrbnm4k/qs-expanded.sf.txt) · [Ampbus SF](./capture-pedm00-ampbus-od888kte/qs-expanded.sf.txt) · [User-opened ampbus DRM](./capture-user-opened-shades-8ny0np4z/pedm00.drm.txt#L73) · [Stock blur log](./capture-pedm00-stock155-_vrbnm4k/blur-log.txt#L1)

The four queried settings were empty on all three captures. They were `persist.sys.oplus.blur.async_capture`, `persist.sys.oplus.blur.capture_crop`, `persist.sys.oplus.blur.dirty_skip` and `ro.oplus.sf.blurshot_double_buffer`. The effective built-in defaults were unobserved.

- Both PEDM00 boots use `com.oplus.blur` 17.0.8 (170000008). BlurService APK SHA-256 is `8b7bad151a27486121c7a780fdff23de9e122d251cce5da9d65c18ef1c16bf11`. SurfaceFlinger SHA-256 is `d9c650d0378f148e76eb18fba54c0f21aa20615fdc6aab328692d3da96ef21b6`. [Stock package and hashes](./capture-pedm00-stock155-_vrbnm4k/blur-package.txt) · [Ampbus package and hashes](./capture-pedm00-ampbus-od888kte/blur-package.txt)
- The 8T uses 17.0.9 (170000009) with BlurService APK SHA-256 `eceb76078ae129e9f21e3fe4d5da480232de388fe68292b4c76ec85d0fbf2dc3` and SurfaceFlinger SHA-256 `18ce419605246959478bffa862666dcfb1c866712c8e1160992b381c9ec1132a`. The 8T is a working reference for buffer geometry. PEDM00 stock is the control for userspace parity. [8T package and hashes](./capture-8t-reference-oo_kakc6/blur-package.txt)

## Fix decision

No root cause or patch is supported yet. The extra 1440×3216 modes coexist with full-width blur in the ampbus screenshots, at an active 1080×2412. The offscreen launcher buffer, the mode list and the published DRM plane rectangles each fail to explain a persistent right-half loss on the evidence captured.

1. At the next physical observation, capture the panel optically and take a screenshot of the same held state. An external photo or video preserves the physical effect that ADB screencap may miss. Use PEDM00 stock and ampbus with the same launcher backdrop, theme, orientation, brightness, and pull depth. The two phones' notification content makes their screenshots a poor visual A/B for blur strength.
2. If the panel alone loses the right half while the same-state screenshot retains the right-side blur, compare the actual right-side HWC/SSPP programming and blend state against stock. Associate the full-width shade or client target with the DRM framebuffer, then check source X, UBWC metadata/address stride and the pipe's blend state before changing a kernel path.
3. If the same-state screenshot also shows a fixed half-screen failure, correlate the BlurShot request ROI, surviving layer IDs, produced buffer and the RenderKit input UV/crop for that frame. Fix the first incorrect boundary. A clipped producer ROI calls for a viewport/crop correction in BlurShot or the service. A complete input with a clipped rendered output calls for a SystemUI/RenderKit sampling or scrim correction. A display capability change is justified only if a controlled same-device test ties the failing geometry to mode selection.
