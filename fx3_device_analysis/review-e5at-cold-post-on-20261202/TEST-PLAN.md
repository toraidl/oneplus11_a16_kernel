# E5at one-boot test plan

One temporary fastboot boot via the 8T OTG; no flash.  34 s capture,
90 s stock recovery, video mandatory.

Pass markers:
- FX3SEL E5AO cold_post_on rc=0 dcs=0x29 lp=1 at ~3.3 s
- FX3SEL E5AO cold_esd_read cmd=0x0a value=0x9f at the ESD check
- backlight_wait ready=1 waited_ms~4800
- backlight_on level=400 write_errno=0
- delayed_status conn=32 rc>0, no mismatch/PANEL_DEAD
- full 1080x2412 vertical bars from ~8.3 s, stable through 12 s
Stop on cold_post_on absent/rc!=0, cold_esd_read value=0x99,
mismatch/PANEL_DEAD, underflow, -110, Oops or forced reset.
