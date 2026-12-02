# E5av one-boot test

One temporary fastboot boot via 8T OTG; 50 s observation / 90 s
recovery; video.

Pass for the kernel path:
- evtlog_status enable:0 panic:0
- cold takeover markers
- cold_post_on rc=0 dcs=0x29 lp=1
- cold_esd_read 0x0A=0x9f, delayed_status rc=1
- no PANEL_DEAD/mismatch/underflow/Oops
Android HWC: record composer/allocator/surfaceflinger and any real
commit/present; Android UI is a separate pass.
Stop on cold_takeover_abort, mismatch/PANEL_DEAD, underflow, -110,
Oops/panic, or unsafe unresponsiveness.
