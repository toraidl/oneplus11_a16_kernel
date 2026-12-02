# E5an result: dispcc branch hold has no observable effect

Run `e4f-e5an-run-20261202T080903Z`, image
`f86f096c02b061197fa2ad7ad325fa45aa15cd796c14f1b774ecb85715dab19b`.
Only `dispcc-sm8250.ko` differs from E5am (93 other newc records
byte-identical; six ABI gates PASS).  Stock pre boot_id `8d71cf5e`,
post `e15f5f4b`.

## Same markers as E5am

```
takeover_off_result rc=0 getcrtc_rc=0 fb=0 mode_valid=0
takeover_off_done (500 ms)
setcrtc_begin frame=A
dsi bit clk has been configured to 0 (cached field)
5 x DSI FIFO underflow (E5am: 5)
setcrtc_result rc=0; post_commit match=1
PLL turned on before configuring PHY   (t=9.198 s)
PANEL_DEAD conn=32 enc=31              (t=9.426 s)
master_release at 12 s; worker_idle
```

No pclk0 RCG warning (E5am also lacked it).  No reg-dump/panic; the
guard works.  The runner force-reset; stock returned; result 6.
Optical: the same large corrupted vertical band on the left, black
elsewhere.

## Conclusion

The `CLK_DONT_HOLD_STATE` change on pclk0/byte0/byte0_intf/esc0 did not
change the underflow count, the PLL-on warning, PANEL_DEAD or the
visible partial A.  The CCF branch hold is not the first-frame cause.
The remaining fault is the driver's inherited display route / cold DSI
and panel initialization, not the clock branch hold.

## Next

E5ao: Sol's `msm_drm` quiesce patch at bind time, plus the dispcc module
and the takeover helper/guard.  It stops the inherited CTL route and
inherited DSI state, requires the PLL enable bit to clear, then runs the
normal cold panel reset/init/PPS/PHY sequence for one guarded A.  If
that also leaves the PLL/underflow, the next fallback is the
flash-boot + normal-reboot test (stock boot backup `edc59e6a…` is
available; the fastboot UI is already gone via the helper takeover, so
this is a bigger, persistent step).
