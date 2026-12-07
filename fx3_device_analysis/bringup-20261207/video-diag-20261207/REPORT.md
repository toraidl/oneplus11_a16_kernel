# 红果短剧 video playback — live capture (2026-12-07 19:46-19:49)

Device: Find X3 `PEDM00` (`7f95dee9`, Wi-Fi `192.168.144.247:5555`), boot-36 kernel
`5.15.197-o-g5f6c469e916c-dirty`, runtime modem stack up (AMSS, baseband `Q_V1_P14`).

## Result: playback works on this device right now

Reproduction attempt:

1. `monkey -p com.phoenix.read -c android.intent.category.LAUNCHER 1` → app opened
   (`com.dragon.read.pages.main.MainFragmentActivity`).
2. Feed video: tapped centre (`input tap 540 1100`); two screenshots 3 s apart differ on
   **73.4 %** of pixels (frame advancing).
3. Tapped `观看完整短剧·全80集` → full player `第2集`; two screenshots 8 s apart differ on
   **71.1 %** of pixels; subtitles render; the player control shows `1.0x`.
4. Decoder in use: `c2.qti.hevc.decoder` (80 logcat hits, HEVC).
5. Audio: `dumpsys audio` shows an `AudioTrack` for `u/pid:10066/28751` (com.phoenix.read)
   `state:started`, `deviceIds:[2]` (speaker), 44.1 kHz stereo, audio focus held
   (`USAGE_MEDIA`), `STREAM_MUSIC Muted: false`.

## What is definitely NOT broken

- Software/HW Codec2 stack is alive: `media.codec`, `media.swcodec` and `media.hwcodec`
  processes run; `c2.android.avc.encoder` instantiated successfully for `screenrecord`;
  the swcodec APEX is mounted with `libcodec2_soft_avcdec.so` / `libcodec2_soft_hevcdec.so`.
- Widevine/ClearKey DRM services are running (`vendor.drm-widevine-hal-1-3`,
  `vendor.drm-clearkey-hal-1-3`, `drm`, `mediadrm`).
- No oops/SMMU fault; no media-related SELinux denial in the window.

## Observations that may matter for a different symptom

- The kernel has **no Qualcomm video driver**: no `CONFIG_MSM_VIDC*` in the pinned
  `.config`, no `drivers/media/platform/msm/vidc/` directory in this tree, no
  `/dev/video*` or `/dev/venus*`, no venus/vidc module or dmesg line. `c2.qti.hevc.decoder`
  therefore resolves through the vendor Codec2 store without a Venus device — worth
  re-checking if a different app asks for raw/secure hardware decode.
- `screenrecord --time-limit 3` produced a 0-byte file even though
  `c2.android.avc.encoder` started and ran; screen capture path may need a second look
  (not the same as playback).
- App/system logs contain two recurring OPPO/service gaps that are currently harmless but
  noisy: `get mediaturbo failed` (media turbo service missing) and
  `open sharedFd failed` / `gc_priority_optimize set UX fail-2` (perf service missing).

## Evidence

- `feed-diff.txt` — pixel-diff results for feed and full player.
- `logcat-codecs.txt` — codec/player lines (c2.qti.hevc.decoder, CCodec, encoder run).
- `audio-state.txt` — AudioTrack/audio-focus excerpt.
- `full-player.png` — screenshot of the playing full player (第2集).

To pin a real failure we need the failing case: which app/content, what is shown
(black screen / error toast / no audio / stall), and whether it still reproduces.
