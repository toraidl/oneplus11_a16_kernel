# E5BH display run 2: DBV correct, panel still optically black

Image `761c90b34437a744ca99e7b59d78e1aeb552dcfa36b9459a850e415b8732bd36`
(`E5BH-display-diag-dbv.img`), based on E5BG. First run was the reviewed
runner run (`run-20261202T221723Z-24786`, result 0, stock #155 returned).
The user then explicitly approved one manual observation boot of the same
image; it used `fastboot boot` directly, no runner attempt marker was
consumed, and the phone was returned to stock #155 (`d6fcfc78...`).

## Optical result

Both boots are black. On the manual boot the user reported: a slight flash
around the whole screen edge once, then fully black. The 1440x500 boot
animation strip is not visible.

## Software state says the panel is on

First run, from `device-run/display-96/disp-trace.txt`:

```
t=14320 dcs_tx op=11 ty=05 lp=1 len=1 p=00,00 rc=0
t=14450 dcs_tx op=53 ty=15 lp=1 len=2 p=20,00 rc=0
t=14451 dcs_tx op=55 ty=15 lp=1 len=2 p=00,00 rc=0
t=14451 dcs_tx op=11 ty=0a lp=1 len=128 p=00,00 rc=0
t=14451 dcs_tx op=29 ty=05 lp=1 len=1 p=00,00 rc=0
t=14451 br_pre_en flags=0x0 act=1 en_rc=0
t=14452 br_en poms=0; conn_en allow_bl=1 br=4095 poms=0
t=14453 dcs_tx op=51 p=0f,ff rc=0; bl_dcs req=4095 inv=1 wire=0f,ff rc=0
t=19430 dcs_rx 0a=9f cnt=1 rc=1
t=24008 dcs_tx op=51 p=01,90; bl_dcs req=400 inv=1 wire=01,90 rc=0
```

At 80 s: `en=1 dis=0 set_pwr=0 pwr_mode=-1 lp_prop=0 allow_bl=1
unset_bl=0 bl_inv=1 bl_req=400 bl_wire=0x9001 esd_0a=0x9f esd_cnt=12
commits=2004 kickoffs=1980 wr_ptr=1980 rd_ptr=7872 pp_done=1980
ctl_done=0 crtc_act=1 planes=2 fb=235:1088x2416 fmt=0x34324258
dropped=0`. There is no `0x28`/`0x10` after enable, `dis=0`, and the
panel keeps answering ESD `0x0A=0x9f`.

Manual boot at 24.7 s reproduced the same state: `en=1 dis=0
allow_bl=1 bl_req=400 bl_wire=0x9001 esd_0a=0x9f esd_cnt=2 commits=349
kickoffs=325 wr_ptr=325 rd_ptr=1283 pp_done=324 ctl_done=0
planes=2 fb=236:1088x2416`.

`ctl_done` stays 0 for every sample while `pp_done` tracks `kickoffs`.
Whether that is an instrumentation/mode artifact or a real missing
CTL_DONE is unresolved.

The DBV byte order is now correct for the DT's big-endian `0x51`
(`0x0fff` at 4095, `0x0190` at 400). This did not change the optical
result, so brightness byte order was not the black-screen cause.

## Why the screen is black: Android never finishes boot

SurfaceFlinger has the BootAnimation layer visible and DEVICE-composed
(buffer frame 2248, 1080x2412). The animation itself is only
`g 1440 500 0 921 30` at `/my_product/media/bootanimation`; its part0
frames are 0-7% non-black pixels, so the panel is mostly black by design
and only a 1440x500 strip around y=921 should carry the logo.

But `sys.boot_completed` is empty and `init.svc.bootanim=running` at
96 s. system_server loops in the SoundTrigger HAL from about +53 s:

```
SoundTriggerMiddlewareDefaultHalFactory: Connecting to default soundtrigger-V2.x.ISoundTriggerHw
SoundTriggerModule: Failed to init SoundTriggerHal.
SoundTriggerModule: com.android.server.soundtrigger_middleware.HalException: getProperties_2_3 (code -19)
  at SoundTriggerHw2Compat... -> SoundTriggerMiddlewareService$Lifecycle.onStart
  -> SystemServiceManager.startService -> SystemServer.startOtherServices(SystemServer.java:2752)
```

There are 218 failures by 66 s and 327 by 96 s, all on the system_server
main thread (2067/2036). No `BOOT_COMPLETED` is logged. The only content
on the panel is therefore the black boot-animation background; the logo
strip is not emitting.

## Relationship to E5at

E5at lit the full panel with colour bars using the cold-enable path at
3.3 s (`panel_reset`, DSC stream/PPS, `cold_post_on` 0x29 at 3.356 s,
`cold_esd_read 0x9f` at 8.4 s). The current image also sends 0x29 at
14.451 s, so the specific missing DISPLAY_ON step identified by E5at is
present, but the panel still does not emit. The remaining difference is
the normal Android enable/order after bootloader handover versus the early
cold takeover, plus the still-missing sound card that blocks boot.

## Next

- Optical/DSI analysis delegated to Antigravity Gemini 4 Neon Medium:
  `/home/bruce/kernel_build/fx3_device_analysis/review-e5bi-display-black-analysis-20261203/ANALYSIS.md`.
- Audio E5BI (GLINK SMEM start) is still with Codex GPT-6.2 Sol. Until the
  SoundTrigger HAL can return properties, Android will not complete boot
  and no UI/logo can be judged on the panel.
- Preserve the distinction: panel emission is still unproven on the normal
  Android path; the E5at colour bars remain the only optical success.
- Evidence: `device-run/` (269 files), `bootanimation-desc.txt`,
  `bootanimation-frames.txt`. 8T run dir
  `/data/local/tmp/fx3-e5bh/run-20261202T221723Z-24786`.
