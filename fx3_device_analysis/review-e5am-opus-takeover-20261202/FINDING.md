# E5am result: takeover works partially; DSI bit clock still 0

Run `e4f-e5am-run-20261202T075617Z`, image
`ce08366fd11d937b061d29bfec1a6386e039b43545ff945cc08ab488223eccc4`.
Stock pre boot_id `d44d8062`, post `71c13214`.

## Markers

```
initial_crtc crtc=126 fb=0 mode_valid=1
initial_mode 1080x2412x120cmd
guard_debugfs enable=0 panic=0 ok=1
takeover_off_begin crtc=126                    (t=3478 ms)
takeover_off_result rc=0 getcrtc_rc=0 fb=0 mode_valid=0
takeover_off_done                              (t=3978 ms, 500 ms gap)
setcrtc_begin frame=A fb=225
dsi bit clk has been configured to 0          (t=3997 ms)
5 x DSI FIFO underflow                         (t=3999-4003 ms)
setcrtc_result frame=A rc=0                    (t=4127 ms)
post_commit_crtc fb=225 valid=1 match=1
PANEL_DEAD conn_id=32 enc_id=31                (t=9408 ms)
master_release_begin/end                       (t=12000 ms)
worker_idle ret=0 holding_card=1
```

No `reg-dump`, `debug-bus`, `kickoff timed out` or `Kernel panic`; the
private debugfs guard worked.  No pclk0 RCG warning appears in this run
(E5al had one at 8.43 s).  The runner force-reset after the 20 s wait;
stock returned with `71c13214`; result code 6.

## Optical

The fastboot UI is gone.  The panel shows a large corrupted vertical
band on the left and black elsewhere, i.e. a partial A frame.  This is
different from the previous top-band corruption.

## Interpretation

- The helper-only takeover is **partially successful**: the inherited
  fastboot UI/splash route is torn down, the A commit is accepted, and
  the underflows drop from 12 to 5.
- The pclk0 RCG warning is gone, so the 500 ms off window improved the
  clock state.
- The remaining fault is the **DSI link bit clock 0 at pre-kickoff**
  (`dsi bit clk has been configured to 0`) plus 5 FIFO underflows and
  PANEL_DEAD.  The left band is the partially transmitted A.
- The next minimal change is the Opus dispcc `CLK_DONT_HOLD_STATE`
  module patch (pclk0/byte0/byte0_intf/esc0) with the same takeover and
  guard.  If the bit clock remains 0, Sol's `msm_drm` quiesce patch is
  the fallback.
