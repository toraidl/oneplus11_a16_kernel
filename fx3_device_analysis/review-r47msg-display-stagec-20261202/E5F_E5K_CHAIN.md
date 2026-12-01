# E5f–E5k: secondary DSI chain, and the E5k reset-GPIO hang

E5d (image `b23741e6`) proved the MDP and the primary DSI display bind:
`msm_drm` on `ae00000`, `drm_dsi_ctrl` on both DSI ctrls, primary
`soc:qcom,dsi-display-primary` on `msm-dsi-display`. No `/dev/dri`
because the DRM master still waited for `dsi-display-secondary`, which
failed at `dsi_ctrl_get` (the dvt_id07 panel has no
`qcom,dsi-sec-ctrl-num`).

The following images each fixed one parse barrier. E5f–E5j all returned
to stock (4.19 #155) and are safe. **E5k hung the X3**; it is the only
image that must not be repeated.

| Image | SHA | Change | Result |
|---|---|---|---|
| E5f | `877108e0` | secondary `qcom,dsi-sec-*-num` absent → use the display's `qcom,dsi-ctrl/-phy` index 1 (ctrl1/phy1) | secondary found ctrl/phy; default panel `AMS678UW01` failed vreg parse |
| E5g | `a8897120` | add `msm_drm.dsi_display1=<dvt_id07>` to the boot cmdline | init still passed only `dsi_display0`; same AMS678UW01 vreg failure |
| E5h | `b6737ea6` | secondary has no `dsi_display1` → reuse the primary boot display (dvt_id07) | panel became dvt_id07; vreg parse failed (secondary supply property) |
| E5i | `fc25f2a0` | secondary vreg: fall back to `qcom,panel-supply-entries` | vreg passed; `invalid reset gpio for the panel` |
| E5j | `b1a072c1` | reset GPIO `-EBUSY` sharing + skip free for non-primary | still invalid: the property is `qcom,platform-sec-reset-gpio`, absent on dvt_id07 |
| E5k | `306e7fa0` | secondary reset GPIO: fall back to `qcom,platform-reset-gpio` | **X3 hung early**; no 5.15 ADB; USB `18d1:d00d` then disconnect |

## The E5k failure

The E5k runner `fastboot boot`ed at 19:34:13 local. The X3 enumerated
once as `18d1:d00d` (Android) at 19:34:37 and disconnected at 19:34:46;
after that the 8T saw no X3 USB device at all (`lsusb` only the root
hubs). No 5.15 ADB, no post tail, no tombstone. The 8T's USB log is in
`e4f-e5k-run-20261201T193408Z/x3-usb-recovery.txt`.

The E5k change lets the secondary panel pass the reset validation and
then **drive the same physical reset GPIO as the primary**. The reset
GPIO is owned by the primary panel object; the secondary's
`dsi_panel_reset`/GPIO sequences touch it through a second panel object
(the `-EBUSY` owner is the primary). That shared ownership/sequence is
the most likely hang: the secondary's panel init runs while the primary
is already using the same panel and reset line.

This is a bring-up hazard, not a display success. **Do not repeat E5k
or the reset-sharing patch without a hardware-safe ownership model.**

## Recovery state

- The boot was a temporary `fastboot boot`; no partition was written.
  Stock 4.19 #155 partitions, slot, vbmeta/verity and userdata are
  untouched. A physical power-cycle/long-press should boot stock.
- The X3 is currently not on the 8T USB bus; it needs the physical
  power button. The 8T, the 5.15 reserve5 pre-image (`ab2a2f5f…`) and
  the run log are preserved.
- `STOP_ALL_TESTS` is set on the 8T (`e5k-display-reset-hang`), and
  `ALLOW_RUN` is removed. No further device run until the X3 is back on
  stock and the next approach is reviewed.

## What is proven

- The display DT/clock/ABI work is sound: MDP, both DSI ctrls, both
  PHYs/PLLs, the RSC and the primary dvt_id07 display all bind.
- The remaining blocker is the **secondary DSI display** and the
  dual-DSI panel sharing model. The secondary has to use ctrl1/phy1
  (done by E5f) and the same dvt_id07 panel (done by E5h); the panel
  power/supply parse can be shared (E5i), but the reset GPIO/panel
  object ownership is not safe to share naively (E5k hang).

## Next safe approach (not run)

1. Do not share the reset GPIO with a second panel object. Either:
   - skip the secondary connector/component for a first-light primary-only
     test (the E5c connector-skip logic already skips unavailable
     connectors), accepting that the second DSI link is unconfigured; or
   - share the **panel object** itself (not a second one) and give the
     secondary display its own ctrl1/phy1 link under one panel lock, with
     the primary owning the reset GPIO.
2. Test which of the two is viable on paper from the 5.15 `dsi_panel`
   object/lifetime model before another image. The reset line must have
   a single owner and a single sequence.
3. Keep E5d's safe state (MDP + primary) as the fallback; E5f–E5j prove
   the secondary parse path up to the reset line.

## Driver changes (reference)

The current `src/display-drivers/msm/dsi/dsi_display.c` and
`dsi_panel.c` contain the E5f–E5k edits. The cumulative diff against the
vendor source is `patches/0004-e5f-e5k-secondary-panel-driver.patch`;
it includes the E5c display hunks and the E5f–E5k secondary-panel
changes. The E5k reset-sharing hunk is **rejected** for future use.
