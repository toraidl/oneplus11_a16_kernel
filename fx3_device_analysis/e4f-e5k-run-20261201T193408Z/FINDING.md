# E5k: secondary reset-GPIO sharing hung the X3

Image `E5k-display.img`
`306e7fa0e92056aa9fd49ad4fcf2eeb9a46148bef506d1e036db00609b379dde`
(78,974,976 B). Booted once via `fastboot boot` at 19:34:13 local.

## Result

- No 5.15 ADB within 120 s (runner exit 3).
- The 8T USB log shows the X3 enumerate once as `18d1:d00d`
  (Android) at 19:34:37 and disconnect at 19:34:46; after that the 8T
  sees no X3 USB device at all (`lsusb` only the root hubs).
- No post tail, no tombstone. The reserve5 pre-image and the runner
  log are preserved.

## Cause

E5k is the first image where the secondary `dsi-display` panel gets past
the reset-GPIO validation and actually drives the same physical reset
GPIO as the primary panel from a second panel object. The secondary's
reset sequence runs while the primary owns the shared line; the X3 hung
before it could enumerate USB again. This is a shared-panel ownership
bug, not a display success.

## Recovery

- Temporary `fastboot boot` only: no partition was written. Stock
  4.19 #155 partitions, slot, vbmeta/verity and userdata are untouched.
- The X3 is not on the 8T USB bus; a physical power-cycle/long-press is
  required to return to stock.
- **Recovery confirmed 2026-12-02 07:2x local:** X3 stock
  `4.19.325-perf+`, `sys.boot_completed=1`, boot_id
  `983e6cf7-f25d-440c-b0d2-bc284bf2723e`, USB `22d9:2765`.  E5l was
  then attempted and hung again (see its own FINDING).
- `STOP_ALL_TESTS` is set on the 8T (`e5k-display-reset-hang`) and
  `ALLOW_RUN` is removed. No further run until the X3 is back on stock.

## Rejected change

The `dsi_panel.c` reset-GPIO sharing hunks (EBUSY keep, skip free,
`qcom,platform-reset-gpio` fallback) are rejected for future images.
The next safe approach is a primary-only first light that **disables
the secondary display device before its panel/ctrl parse** and skips
the secondary connector in `msm_drm`, or a single shared panel object
with one reset owner. Do not probe the secondary panel with a second
object.

## Evidence

- `console.log` (runner), `8t/run/run.log`, `8t/run/fastboot-boot.txt`,
  `8t/run/identity-pre.txt`, `8t/run/pre.sha256`
- `post-run-usb.txt`, `x3-usb-recovery.txt`, `usb-check-late.txt`
- Pre-image: `ab2a2f5f…` (8T run dir)
