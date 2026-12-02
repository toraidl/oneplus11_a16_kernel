# E5aj result: stopped at primary-plane EBUSY, no commit, force-reset

Run `e4f-e5aj-run-20261202T071838Z`, image
`5969b15a666d80648116425f099639d3fa14af5acd1117e8d8fc96a6545940b5`.
Stock pre boot_id `cd2a2aab`, post `0b1cf350`.

## What happened

The merged helper started normally (watch 126, worker 218 at 3.4 s),
read the active route and GETCRTC, and logged:

```
initial_crtc conn=32 enc=31 crtc=126 pipe=0 fb=0 mode_valid=1
initial_mode 1080x2412x120cmd clock=347310
e5ag_target  1080x2412x120cmd clock=347310
mode_compare initial_listed=1 target_listed=1 target_equal=1
probe_stop step=primary errno=16
worker_idle ret=1 holding_card=1 until_ms=50000
```

`errno=16` is EBUSY from `find_primary`.  The current primary plane is
rejected because it has a non-zero `fb_id` (splash FB) or because a
second primary plane exists.  No guard, no buffer, no commit, no A
frame.  The debugfs panic guard was never exercised.

The worker then idled holding the DRM card fd and master until 50 s.
The system stayed alive (watch heartbeats through 41.4 s, Android
services in the captured dmesg), but the runner's one bounded
`adb reboot` did not take effect.  The operator force-reset at ~80 s;
stock 4.19 #155 returned (boot_id 0b1cf350).  The runner wrote
`result.code=0` because it only checked live/fault/stock flags; this
was **not** a clean return and must be recorded as a forced recovery.

No `PANEL_DEAD`, `rcg didn't update`, underflow, kickoff, reg-dump or
panic marker appears in the captured logs before the force-reset.

## What this changes

1. **The mode-change hypothesis is weakened.** The splash/initial CRTC
   mode is already `1080x2412x120cmd`, exactly the E5ag target.  The
   A-only test would not have changed the mode.  If the A underflow
   recurs, it is not caused by a mode switch; look at DSC/PPS, DSI
   clock/PHY, or the commit/kickoff path.
2. **The harness blocked the test.** `find_primary` must accept the
   splash primary plane (non-zero FB) when it is attached to the same
   CRTC; the atomic commit replaces the FB.  It should log every
   compatible primary plane and pick the one on the CRTC, not fail on
   the first busy one.
3. **Holding DRM master after a failed probe blocks the Android display
   stack and the reboot path.** On any `probe_stop`, the worker must
   `DROP_MASTER` and close the card fd immediately, then exit; only a
   successful commit may hold the fd for the evidence window.
4. The guard remains approved and untested; the next iteration must
   exercise it.

## Next (E5ak)

- `find_primary`: log `id/fb_id/crtc_id/possible_crtcs` for every
  primary plane; accept a plane on `out->crtc` even with a splash FB;
  choose the unique compatible primary; do not EBUSY on a replaceable
  FB.
- On `run_kms` failure: `DRM_IOCTL_DROP_MASTER`, close the card fd,
  mark `worker_exit_fail`, and let the watch reap; no 50 s master hold.
- Runner: add a dmesg tail to each poll; set `FORCED=1` when the
  `FORCE RESET NOW` message is printed and write result code 6; do not
  claim a clean return after a manual reset.
- A-only + guard at the same `1080x2412x120cmd` mode; no B.
