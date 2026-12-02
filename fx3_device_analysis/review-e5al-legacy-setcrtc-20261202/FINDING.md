# E5al result: guard works, A-only still 12 underflows + PANEL_DEAD

> Correction 2026-12-02 (device owner): the fastboot UI is expected with
> `fastboot boot` on this Find X3; a normal reboot is clean.  The top
> band is the 5.15 A/DSI output over or through the bootloader fastboot
> UI while the kernel fails to take over the display, not persistent
> panel damage.  The next investigation is display takeover/handoff, not
> panel recovery.



Run `e4f-e5al-run-20261202T073256Z`, image
`5c98f545f1775d0a38285d65eb8398a7ffe57eb06bd8c97955f8be478c042657`.
Stock pre boot_id `6a40c911`, post `81c9d21c`.

## Confirmed markers

```
initial_mode 1080x2412x120cmd clock=347310
plane_scan id=58 fb=0 crtc=126 possible=0x3f
debugfs source=private_mount fd_ok=1
guard_debugfs enable=0 panic=0 ok=1
guard_result debugfs=1
buffer frame=A fb=225 pattern=vertical
setcrtc_begin frame=A fb=225           (t=3323 ms)
12 x DSI FIFO underflow                 (t=3341-3346 ms)
setcrtc_result frame=A rc=0             (t=3460 ms)
post_commit_crtc fb=225 valid=1 match=1
master_release_begin/end                (t=12000 ms)
worker_idle ret=0 holding_card=1 until_ms=50000
```

Later, with no B and no mode change:

```
t=8429 ms  disp_cc_mdss_pclk0_clk_src: rcg didn't update ... after 500 us
t=8644 ms  esd check failed report PANEL_DEAD conn_id:32 enc_id:31
```

No `reg-dump logging`, `debug-bus`, `kickoff timed out`, `Kernel panic`
or `probe_stop` appears.  The private debugfs `enable=0`/`panic=0`
guard worked: the system stayed alive with the helper/watch through
15.3 s instead of entering the SDE dump/panic path.

The runner did not fault, but the stock did not return on its own; the
operator force-reset after the 20 s wait.  Stock returned with boot_id
`81c9d21c`; the runner wrote result code 6 (forced recovery).

## Optical

The panel still shows the same top-band corruption reported earlier,
not clean vertical bars.  The A FB is programmed
(`post_commit_crtc match=1`) but the DSI transport is corrupt: 12 FIFO
underflows at the first A transfer, then the pclk0 RCG timeout and
PANEL_DEAD in the ESD worker.

## Conclusions

1. **B is not the trigger.**  The E5ag repeat's B flip/panic is gone;
   A alone produces the underflows and PANEL_DEAD.
2. **The mode change is not the cause.**  The initial/splash mode is
   already `1080x2412x120cmd`; E5al committed the same mode.
3. **The atomic path is not the cause.**  Legacy SETCRTC returns 0 and
   GETCRTC matches; the failure is below KMS, in the DSI/DSC/PHY/clock
   path.
4. **The guard works.**  `enable=0`/`panic=0` prevented the SDE
   register dump/panic; the system survived the display fault.
5. **Correction (device owner): the fastboot UI is expected.**  On this
   Find X3 a `fastboot boot` leaves the bootloader in fastboot and
   displays that UI; a normal reboot is clean.  The top band is the
   5.15 A/DSI output over or through the bootloader fastboot UI while
   the kernel fails to take over the display, not persistent panel
   damage.

## Next

- Do not power-cycle or panel-recover as the primary step; the panel is
  healthy on a normal reboot.
- Investigate the display takeover/handoff, not another userspace
  commit: why the first A does not replace the bootloader fastboot UI,
  what DSI/panel/splash-route state the bootloader still holds, and why
  the first transfer underflows.  Then DSC/PPS, DSI byte/pixel clock and
  PHY PLL, and the pclk0 RCG/ESD revote.  The `CLK_DONT_HOLD_STATE`
  dispcc patch is a candidate only after the clock snapshot confirms the
  held link clock.
