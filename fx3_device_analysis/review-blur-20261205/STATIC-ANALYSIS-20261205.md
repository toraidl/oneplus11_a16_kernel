# Blur left/right half — static analysis (2026-12-05)

User correction: the blur is not top/bottom; the **left side is blurred, the right
side is not**, every time. Stock #155 is full-width.

## 1. Display scanout is identical on 5.15 and stock

DRM state (`/sys/kernel/debug/dri/0/state`) from the matched captures:

- Both kernels: `activeMode=1080x2412`, 120 Hz; planes split into two 540-wide
  halves (`crtc-pos=540x2412+0+0` and `540x2412+540+0`), AB24, UBWC
  (`modifier=0x500000000000001`), pitch 4352.
- Both have the same plane count/layout/format/modifier for the shade,
  status bar, wallpaper and client targets.
- 5.15 `qcom,sde-ubwc-version=0x40000000` (4.0); stock raw DT `0x00000400`
  (legacy compact 4.0). Both decode to the same 4.0 path.
- Therefore the dual-DSI split, scanout format, UBWC and plane geometry are
  **not** the left/right cause.

One difference: the 5.15 display mode list also exposes the native
**1440x3216** modes (group 1); stock #155 exposes only 1080x2412 modes. The
active mode is 1080x2412 on both, but the launcher/BlurService may query the
mode list/capabilities and select a different surface path.

## 2. The only half-size surface is on 5.15

SurfaceFlinger buffer list at the settled shade:

| buffer | 5.15 | stock #155 |
|---|---|---|
| `[BBQ] iconViewSurface` | **540x1206** | **absent** |
| `screenshot_-333` (BlurShot fallback) | 270x603 | 270x603 |
| `Wallpaper` (BLAST) | 1080x2412 (two) | 1080x2412 (two) |
| `LegacyFramebufferSurface` | 1080x2412 | 1080x2412 |
| NotificationShade layer | 1080x2412 | 1080x2412 |

`540x1206` is exactly half of the active 1080x2412 in both dimensions. The
stock capture has no `[BBQ] iconViewSurface` at all. If the Oplus
launcher/BlurShot path samples this half-size BBQ surface as the shade
backdrop, it fills only the left/top part of the blur and leaves the right
half black — exactly the reported left-blurred/right-not pattern.

## 3. Interpretation and limits

- This is a **userspace surface-selection difference**, not a scanout bug, but
  it is likely triggered by the 5.15 display/GPU capabilities: the 5.15
  display driver exposes the native 1440x3216 modes and the E5D9 KGSL, while
  stock 4.19 exposes only 1080x2412 modes and the stock KGSL. The launcher's
  BBQ/icon-view path is chosen from those capabilities.
- The static evidence does not yet prove the shade blur samples the BBQ
  surface rather than the full `Wallpaper`; the exact friendly state (launcher
  page, app drawer, QS depth) and the BlurShot eligible-layer list on the
  device are needed.
- The existing settled PNGs show left/right chroma already matching between
  5.15 and stock in the *captured* state, so the failing state must be
  reproduced exactly (the user sees it every time; our scripted first-pull
  state may differ, e.g. launcher page/app drawer/QS).

## 4. Next static/device checks

1. On 5.15, capture the exact state the user sees; list the eligible BlurShot
   layers and whether `[BBQ] iconViewSurface` or `Wallpaper` is the source.
2. Check the BBQ surface bounds/placement: if it is 540x1206 and placed at
   `0,0`, the right half is unfilled; if the source is the full wallpaper, the
   BBQ is a red herring.
3. Compare the launcher/BlurService source selection and the display mode
   list; the 1440x3216 native modes are the main 5.15 capability difference.
4. Fix candidates:
   - Userspace: make the shade BlurShot use the full 1080-wide wallpaper/
     backdrop instead of the half-size BBQ surface; or size the BBQ to the
     active mode.
   - Kernel/display: align the 5.15 display mode list/capabilities with stock
     if the launcher's BBQ path is chosen from the extra native modes (needs
     proof, not a blind change).
   - Do not change KGSL/UBWC: the GPU command trace and scanout are clean.

## 5. Captures used

- `capture-5v15/shade-held.sf.txt`, `shade-held.drm.txt`
- `capture-stock155/shade-held.sf.txt`, `shade-held.drm.txt`
- `capture-5v15/shade-held.png`, `capture-stock155/shade-held.png`
