# SoundTrigger / WCD938x SWR Enumeration Read-Only Diagnosis (PEDM00, 5.15)

Date: 2026-12-06  
Device: OnePlus Find X3 (`PEDM00`, SM8250, serial `7f95dee9`) via USB bridge `192.168.144.228:5555`  
Mode: Strictly READ-ONLY on device (captured while live 5.15 image was up at uptime ~350s–850s; 900s watchdog rebooted to stock `4.19.325-perf+` at ~08:26:55, confirmed in `live_recheck_state.txt`).

## Captured Files

| File | Description |
|---|---|
| `adb_devices.txt` | Nested bridge `adb devices -l` |
| `basic_info.txt` | `uname -r` (`5.15.197-o-g5f6c469e916c-dirty`), `/proc/uptime` (`350.61`), `sys.boot_completed` (empty), `init.svc.audioserver`, `/dev/.fx3_audio_triggers_planted`, `/data/local/tmp` & `/data/local/tmp/fx3log` listings |
| `proc_snd_modules.txt` | `/proc/asound/cards` (`--- no soundcards ---`), `/dev/snd` (`timer` only), `/proc/modules` |
| `dmesg.txt` | Live `dmesg` snapshot (ring filled by `adsprpc` + `servicemanager` SoundTrigger spam at ~363s) |
| `devices_deferred.txt` | `/sys/kernel/debug/devices_deferred` (`soc:qcom,msm-audio-apr:qcom,q6core-audio:sound` and `wcd938x-slave.d01170223`) |
| `sysfs_audio_swr.txt` | Module `fx3_*` params, trigger files, `/sys/bus/soundwire`, and platform audio/SWR sysfs nodes |
| `audio_module_params.txt` | Parameters for `bolero_cdc_dlkm`, `q6_dlkm`, `swr_ctrl_dlkm`, `machine_dlkm`, `tx/wsa/va_macro_dlkm`, and trigger file contents |
| `debugfs_asoc_swr.txt` | `/sys/kernel/debug/asoc/components`, `/sys/kernel/debug/asoc/dais`, SWR runtime PM states (`rx_swr_ctrl`/`tx_swr_ctrl` suspended), `/sys/class/sound` |
| `swr_children.txt` | `/sys/bus/soundwire/devices` & `drivers` (`wcd938x-slave.d01170224` bound, `wcd938x-slave.d01170223` unbound), `bolero-cdc` & `wsa-macro` children |
| `wcd_reset_gpio_check.txt` | `wcd938x-codec/of_node` properties and `/sys/bus/platform/drivers/msm-cdc-pinctrl/` bindings (`soc:msm_cdc_pinctrl@32` missing!) |
| `wcd_rst_node_live.txt` | `/sys/devices/platform/soc/soc:msm_cdc_pinctrl@32` (`driver -> NONE`) vs `soc:msm_cdc_pinctrl_tert` (`driver -> msm-cdc-pinctrl`), `/sys/kernel/debug/pinctrl/f000000.pinctrl/pinmux-pins` (`pin 32 (GPIO_32): (MUX UNCLAIMED) (GPIO UNCLAIMED)`) |
| `gpio32_live_check.txt` | `soc:msm_cdc_pinctrl@32/waiting_for_supplier` (`0`), devlink status (`available`), `/sys/kernel/debug/gpio` (`gpio32 : in low func0 2mA pull down`) |
| `pinctrl_kona_func2.txt` | `/sys/kernel/debug/pinctrl/f000000.pinctrl/pinmux-functions` for `func2` / `gpio32` (proves `func2` does not exist; `gpio32` supports `gpio`, `qup12`, `atest_usb03`) |
| `kmsg.txt`, `kmsg_audio_grep.txt`, `kmsg_audio_clean.txt`, `kmsg_curboot_audio.txt`, `kmsg_curboot_audio_clean.txt` | Persistent `/data/local/tmp/fx3log/kmsg.txt` and filtered audio/SWR excerpts |
| `boot.txt`, `modload.log`, `heartbeat.log` | Persistent `/data/local/tmp/fx3log/` logs |
| `logcat_full.txt`, `logcat_filtered.txt` | Live `logcat -d` and filtered SoundTrigger/Watchdog/Audio excerpt |
| `v221_audio_timeline.txt`, `v221_audio_timeline_clean.txt` | Extracted v2.21 (`reserve5-v26-log.txt`) reference audio/SWR timeline |
| `live_dt_wcd_reset.txt`, `live_recheck_state.txt` | Post-900s-watchdog stock `4.19.325-perf+` confirmation (`sys.boot_completed=1`) |

## Exact Capture Commands Used

Bridge variables:
```bash
ADB=/home/bruce/android-sdk/platform-tools/adb
B=/data/adb/modules/adb-ndk/system/bin
# Unprivileged:
$ADB -s 192.168.144.228:5555 shell "su -c '$B/adb -s 7f95dee9 shell \"<cmd>\"'"
# KSU root (while 5.15 was up):
$ADB -s 192.168.144.228:5555 shell "su -c '$B/adb -s 7f95dee9 shell su -c sh'" <<'EOF'
<read-only commands>
EOF
```

All device commands were strictly read-only (`uname`, `cat`, `ls`, `find`, `readlink`, `getprop`, `dmesg`, `logcat -d`, `grep`).

## Root Cause Summary

`soc:msm_cdc_pinctrl@32` (the `qcom,wcd-rst-gpio-node` for `wcd938x-codec`, controlling TLMM `gpio32`) failed to probe with `-EINVAL` (`driver -> NONE`, not in `devices_deferred`), leaving `gpio32` in hardware default `in low func0 2mA pull down`. Because `wcd938x_probe()` ignores the return value of `wcd938x_reset(dev)`, `wcd938x` was never pulled out of hardware reset, so `rx_swr_ctrl` could never enumerate `0xd01170224`.

Why v2.21 worked while the integrated DTB failed:
1. Both `8f5378f8` (v2.21) and `final-raw.dtb` (integrated) have `function = "func2"` in `/soc/pinctrl@f000000/wcd938x_reset_active/mux` and `wcd938x_reset_sleep/mux`, which is invalid in `pinctrl-kona` (valid functions for `gpio32`: `gpio`, `qup12`, `atest_usb03`).
2. In Linux 5.15 `drivers/pinctrl/core.c:create_pinctrl()` (lines 1080–1106), `ret = add_setting(...)` overwrites `ret` on every map entry and only checks `if (ret < 0)` after the loop.
3. In v2.21 (`8f5378f8`), `mux` appeared **before** `config`, so `config`'s `ret = 0` overwrote `mux`'s `ret = -EINVAL`, allowing `soc:msm_cdc_pinctrl@32` to probe (`rc=0`) and drive `gpio32` high.
4. In `pack-integrated-gated.py` (line 260), decoding the DTB with `dtc -s` sorted child nodes alphabetically (`config` before `mux`), making `mux` (`func2`) the **last** map entry. `create_pinctrl()` therefore returned `ERR_PTR(-EINVAL)`, breaking `soc:msm_cdc_pinctrl@32` and holding WCD938x permanently in reset.

## Basic Fix

Change `function = "func2";` to `function = "gpio";` in `/soc/pinctrl@f000000/wcd938x_reset_active/mux` and `/soc/pinctrl@f000000/wcd938x_reset_sleep/mux` before compiling `final-raw.dtb`.
