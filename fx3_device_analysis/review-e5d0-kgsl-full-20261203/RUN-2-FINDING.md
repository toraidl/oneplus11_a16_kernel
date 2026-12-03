# E5D0 run 2 (A+): pipe live, GPU idle, zero layers — black is content-side

Image `e9207919…` unchanged (ALLOW_RUN-2, attempt-e9207919/run.txt).
Booted once from stock #155 (`c1a86484…`); candidate
(`9b4db022…`) alive past 97 s device uptime with ADB.
`adb reboot` to stock #155 (`8c2fb5ba…`) afterwards.
No partition written.

Host Booting-OKAY 06:45:17 UTC (optical reference for the user video).

## Opus markers

- **M1 TRUE (pipe live):** first-ADB 7.07 s: `en=0 dis=0`,
  commits #1–5 `act=0` @3148 ms, DSI disabled, `bl_req=-1`
  (takeover teardown confirmed). By 44.6 s: `en=1`,
  `crtc_act=1`, `commits=25 kickoffs=1 pp_done=1`,
  `esd_0a=0x9f` (cnt 5→16), `fb=232:1088x2416
  fmt=0x34324241`, DSI enabled, `bl_req=400`. Frozen at
  commits=25 **with `kickoffs=1` (idle, no producer — E5BH with a
  running animation reached 1980; one black frame then idle is
  correct SF behaviour)** through 97 s.
- **M0 TRUE for SurfaceFlinger; bootanimation undetermined (correction
  per Opus review):** SF's renderer reads `GLES: Qualcomm, Adreno
  (TM) 650, OpenGL ES 3.2 V@0502.46` (`display-36/sf-full.txt:937`;
  E5BH-stub had an empty renderer name). SF holds three KGSL
  contexts' worth of command/GPU buffers plus one imported 10.6 MB
  output buffer, 3 open `/dev/kgsl-3d0` fds and 19 fences
  (`display-96/helper.txt:2334-2366`). `gpubusy 0` is expected with
  nothing to draw. The "zero Adreno/stub/GLES/BootAnimation lines"
  claim is weakened: `logcat-66.txt` covers only ~1 s
  (14:46:46.3–47.2, ~85 s uptime), ~5000 lines of it SoundTrigger
  spam. Vendor graphics DOES use KGSL; the "M0-false → KGSL
  interface" premise is refuted by this capture.
- **M2 FALSE:** three screencaps (36 s, C1, 96 s) byte-identical
  (`e1496ee9…`, 10245 B) — static black read-back.
- **M3/M4 UNAVAILABLE (not negative):** `service call
  SurfaceFlinger 1015` and `1008` both `Operation not permitted`
  as shell. Controls untestable, per runbook rule.

## Content side: nothing to show

- HWC layers table EMPTY (header, zero layers); zero
  `BootAnimation` layers in sf-list (25 RequestedLayerStates,
  all chrome/magnification/IME placeholders).
- `init.svc.bootanim=stopped`, `service.bootanim.exit=0`,
  `sys.boot_completed` empty at 44 s; system_server stuck in the
  SoundTrigger VINTF loop (logcat).
- SF active mode 1080x2412@120, 14 modes, HWC missed frames 0.

## Backlight: `actual_brightness=0` is a stub getter (correction per Opus
review) — the driver's `get_brightness` is hard-coded `return 0`.
The 400 was confirmed sent (`dcs_tx op=51 p=01,90 rc=0` at 24.020 s,
`bl_upd lvl=400 rc=0`, health reads stay `0x9f`). With zero layers,
brightness cannot explain black. No action.

## Per the decision table (re-scored per Opus review)

M0 TRUE for SF (Adreno 650 renderer, KGSL contexts/buffers/fences);
only bootanimation undetermined. M1 true + idle (`kickoffs=1`) =
pipeline proven, not stalled. **The black screen is caused by the
boot animation exiting, not by KGSL.** E5D2 stays off (re-trigger
only: live producer + black panel; `dis>0`/en-drop; or M3-black
with runnable root control). Next: run 3 boot-animation lifecycle
on unchanged E5D0 (streams + 0.5 s poll + controlled restart),
pending ALLOW_RUN-3.

## Deviations from the A+ runbook (all neutral or covered)

- 8T-host runner adapted to host adb paths; guards kept (SHA pin,
  attempt dir, stock #155 pre/post, stock recovery).
- No dmesg-follow stream (display images have no su for
  background streaming; covered by fx3_disp_trace + helper files
  + dmesg-96 which wrapped as predicted — 136 KB).
- Snapshots at first-ADB/36/96 + C1/C2 window (66 folded into
  logcat-66); C1/C2 denied as shell (recorded, not negative).
- Optical: user video pending — flash-window attribution
  (~3.1 s vs ~14.3 s) awaits user observation.

## Optical (user video frame, 00:23/01:04)

User photo of the handoff moment: fastboot UI text (`已进入Fastboot…`)
still legible on the upper half while the lower half shows a bright
green field with a diagonal tear line. Attachment:
`/home/bruce/.t3/userdata/attachments/3c4b4063-de7b-4122-82fc-647493fd0db5-345e58e4-fc30-4b39-9391-cd038f463f81.jpg`

Reading: the tear happens while the bootloader frame is still being
scanned out (text intact up top) — i.e. the link is cut mid-frame at
handoff, supporting cause 1 (kernel cold takeover ~3.1 s cuts the
live bootloader link, Opus §2.1) over cause 2 (~14.3 s power-on,
which would show reset not fastboot text). The green is BRIGHT, so
the backlight is physically ON at handoff — backlight hardware and
power path work; the later `actual_brightness=0` is a software/driver
state, not a dead rail. The green field itself is stale/garbage
scanout (link dead mid-frame), not kernel content.

## Preserved

`run2/identity-pre.txt`, `run2/host-times.txt`,
`run2/fastboot-boot.txt`, `run2/identity-candidate.txt`,
`run2/first-adb.txt`, `run2/display-36/` (sf-full, sf-list,
screen.png, boot-props, kgsl, helper, panel),
`run2/display-controls/` (backlight-pre, c1-on, state-c1,
screen-c1.png, c2-1008), `run2/logcat-66.txt`,
`run2/display-96/` (state, helper.txt 174 KB, screen.png,
dmesg-96.txt), `run2/identity-after.txt`.
