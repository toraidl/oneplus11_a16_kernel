# Matched stock #155 vs 5.15 blur comparison (2026-12-05)

## Result

Controlled captures, same PEDM00, same ColorOS 17 userspace, same shade depth.

| Capture | y300-900 chroma (median/p90) | y2000-2350 chroma |
|---|---:|---:|
| Stock #155, settled shade | 31 / 57 | 21 / 57 |
| 5.15 KGSL, settled shade | 28 / 50 | 21 / 57 |
| 5.15 KGSL, early boot (58 s, before boot_completed) | 0 / 0 | 0 / 0 |
| 5.15 KGSL, rapid opens after boot_completed (159 s) | 28 / 50 | 21 / 57 |
| 5.15 KGSL, first open after SystemUI restart (3 s and 10 s) | 28 / 49 | 21 / 57 |

Stock and settled 5.15 shades are visually colorful (pink/red/green/blue wallpaper
blur). Both kernels log the same `empty layers after pop` → `ScreenCaptureInternal
-22` → `[BlurShot] alloc legacy buffer size=270x603` sequence. The 5.15 rapid test
at 58 s, before the system reached `boot_completed`, produced a fully gray (0/0)
shade; the same test after boot and after a SystemUI restart was colorful.

The earlier 18:29 gray screenshot was not reproduced after a SystemUI restart or
in the settled/rapid tests. It is consistent with a first-capture fallback taken
while the eligible backdrop layers were not yet ready (early boot or a wake/open
state), not with a persistent 5.15 rendering defect.

## Conclusion

- The KGSL GPU path is clean for this workload (726/726 GPU_COMMAND returns 0,
  0 aggregate lists, max wait 7.6 ms, 0 faults).
- The gray shade is a first-capture/fallback transient; stock recovers and the
  5.15 recovers once the system/launcher is ready or a new blur session opens.
- No kernel, DTB, gralloc or composer patch is justified by the matched captures.
- If the gray is reproduced in a specific user sequence, the evidence still
  points at the Oplus BlurService/SurfaceFlinger BlurShot capture path: retry on
  the next eligible-layer latch, replace the fallback on the first successful
  capture, preserve the session/filter and secure-layer checks (BLUR-ANALYSIS.md,
  conditional row 2). This is a userspace change, not the KGSL ABI fix.

## Captures

- `capture-5v15/` — first 5.15 capture (home/open/held, SF/DRM/logcat).
- `capture-stock155/` — matched stock #155 capture.
- `capture-5v15-rapid-early/` — 58 s rapid test (0/0 gray).
- `capture-5v15-rapid-settled/` — 159 s rapid test (colorful).
- `capture-stock155-rapid/` — stock rapid test (colorful).
- `capture-5v15-first/` — SystemUI restart first open, 3 s and 10 s (colorful).
