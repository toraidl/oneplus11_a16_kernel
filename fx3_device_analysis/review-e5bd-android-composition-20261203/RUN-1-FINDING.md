# E5BD run 1: BootAnimation is visible and DEVICE-composed; black is downstream

Image `001e0bf9b12a3683a029e3df5edb63d838908709df863b97cd673615c44cb0fb`.
Samples: `device-run/display-{early,36,66,96}/` and `dmesg-*` /
`logcat-final.txt` pulled from the 8T run dir.

## BootAnimation

- `sf-layers.pb` (display-66): `Layer [2] [BBQ] BootAnimation#1#2`,
  `visible reason= buffer=5214090297346 frame=1406 contentDirty`,
  `bounds={0,0,1080,2412}`, `composition type=DEVICE (2)`,
  `isVisible=true isOpaque=true dataspace=V0_SRGB`.
- `Layer [3] BootAnimation2#3` is the black background,
  `composition type=SOLID_COLOR (3)`, below the animation.
- `logcat-final.txt`: `BootAnimation: system is not ready, the frame is:
  25/26/27` at 05:23:42, i.e. the animation is running and advancing.
- The 10,245 B transparent `screencap` is the expected result of
  capturing DEVICE-composed layers through the SF screenshot path; it is
  not proof that the panel is black.

## What remains

- `Has 1 unfired fences`; `Total missed frame count: 4`, `HWC missed
  frame count: 3`; `activeMode=1080x2412@120`; the BootAnimation is
  DEVICE.  The black panel is downstream of the layer: HWC
  present/client target or the DRM/SDE/DSI scanout, or panel DCS
  brightness.
- `system_server` still loops on `SoundTriggerModule: getProperties_2_3
  (code -19)`; the UI never starts and BootAnimation keeps saying
  "system is not ready".  FastRPC/audio is the system-side prerequisite.
- The 5.15 early dmesg capture is truncated by the permissive audit flood;
  no SDE/DSI line was recovered.  The next display diagnostic must
  capture the DRM/SDE/DSI state directly and must write the panel DCS
  0x51 through `1/root/sys/class/backlight/...` (400), logging `bl_write
  rc` and the immediate readback.

## Next

- Display: identify the unfired fence and the HWC present/client-target
  path; capture `/sys/kernel/debug/dri/0/state`, SDE/DSI wr_ptr/TE/commit
  and the DRM plane/FB; then the DCS 0x51 test (400), then 0x53/0x55/ACL.
- System: A4 ADSP start (FastRPC) is still the prerequisite for the
  SoundTrigger/UI path.
