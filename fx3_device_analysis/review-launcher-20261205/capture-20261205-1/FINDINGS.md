# Launcher icon loss / slow home + slow screen-on, captured 2026-12-05 13:55-13:56

Device: Find X3 PEDM00, 5.15.197-o-g5f6c469e916c-dirty (touch-neon4 boot at the
time of the capture; the capture was started at 13:57 and its events buffer
contains the preceding ANR). Logcat epoch timestamps are Unix seconds.

## Direct root cause of icon loss / slow home: launcher ANR -> kill -> cold restart

    1796450159.118  screen_toggled: 1            (screen on after ~20 s off)
    1796450159.394  power_screen_state: [1,0,0,0,294]
    1796450166.723  am_anr: [0,30286,com.android.launcher,685260357,
                    Input dispatching timed out ([Gesture Monitor] swipe-up is
                    not responding. Waited ...)]
    1796450169.320  screen_toggled: 0
    1796450174.709  am_kill: [0,30286,com.android.launcher,0,
                    user request after error:Input dispatching timed out
                    ([Gesture Monitor] swipe-up is not re...)]
    1796450174.810  am_proc_died: [0,30286,com.android.launcher,0,5]

Earlier in the same buffer: com.android.systemui died at 1796450131.297, and
several cached processes died. The launcher was killed 8 s after the screen
came on, while the swipe-up gesture monitor was waiting; the restart is the
"icons disappear then slowly come back" symptom.

## Memory / load at the same time (sampler)

    MemTotal 7,669,820 kB; MemFree 290,740 kB; MemAvailable 2,934,396 kB;
    Cached 3,158,180 kB; SwapFree 0; pgmajfault 17,329; allocstall_normal 2
    lmkd    RSS 6,924 kB
    com.android.launcher RSS 371,264 kB
    system_server       RSS 854,432 kB
    surfaceflinger      RSS 88,620 kB
    kgsl gpuclk 150 MHz (low)
No OOM kill; the launcher kill is the ANR path, not LMKD.

## Slow screen-on (14:19-14:21 on the next camera-neon1 boot)

    dumpsys power: mWakefulness=Awake, display suspend blocker held
    dumpsys display: mScreenState=ON
    backlight: brightness=301, actual_brightness=0 (stayed 0 for a long time)
    kmsg: only dsi_display_set_mode 1080x2412@120 and dsi IRQ 471; no
    DSI/SDE/backlight/ESD error; display heartbeat gaps > 2 s: none
    logcat: DpcExtImpl brightness animation target ~7000+, handleAodChanged
The panel/backlight comes up late while the framework already reports ON; no
kernel display fault. Consistent with the OPLUS AOD/doze exit path plus system
load (launcher restart, camera-HAL crash loop, failed WiFi module loads on the
camera image), not a dead display driver.

## Notes

- The camera-neon1 boot had the 9 WiFi modules in /data/fx3mods; they fail at
  boot with qca_cld3_wlan Unknown symbol cnss_* (the provider ABI issue), which
  adds boot-time load. The camera loader log only reached begin + data_df, and
  no /dev/video*, /dev/media* or /dev/v4l-subdev* appeared.
- Neon (antigravity) quota is exhausted; this capture has not yet been handed
  to a replacement analyst.
