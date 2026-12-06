# Confirmed fix: WCD938x reset pinctrl function (`func2` -> `gpio`)

Date: 2026-12-06. Diagnosis captured read-only by Antigravity Gemini 4 Neon
(`thought_level=medium`). Fix built and verified by the coordinator.

## Root cause

`pack-integrated-*.py` decodes the raw DTB with `dtc -s` (alphabetical node
sort) and recompiles that text. In `8f5378f8` (the v2.21 DTB that booted) the
`wcd938x_reset_active` / `wcd938x_reset_sleep` pinctrl nodes had `mux` before
`config`. The sort rewrote them to `config` before `mux` in the integrated
DTB.

Both `mux` subnodes carry `function = "func2"`, which does not exist in
`pinctrl-kona` for gpio32 (valid: `gpio` 98, `qup12` 114, `atest_usb03` 115).
Linux `create_pinctrl()` (`drivers/pinctrl/core.c`) overwrites `ret` on every
map entry and only checks the last one, so with `mux` last
`devm_pinctrl_get()` returned `-EINVAL`; `soc:msm_cdc_pinctrl@32` never probed;
`wcd938x_reset()` (return value ignored in `wcd938x.c`) left `gpio32` input
low, so the WCD938x stayed in hardware reset. Neither SoundWire slave could
enumerate, `snd_soc_register_card()` deferred forever, and the framework's
`SoundTriggerMiddlewareService.onStart` retried until Watchdog killed
system_server.

## Fix

In the final raw DTB, for both
`/soc/pinctrl@f000000/wcd938x_reset_active/mux` and
`/soc/pinctrl@f000000/wcd938x_reset_sleep/mux`:

```
- function = "func2";
+ function = "gpio";
```

`"gpio"` is the valid pinctrl-kona function for gpio32, so both mux and config
succeed and the result no longer depends on `dtc -s` node order. The two
property updates are allowlisted next to the six GENI I2C DMA deletions. No
kernel, module or framework change.

## Live verification (image `93c50214...`, uptime 142 s)

```
driver -> msm-cdc-pinctrl
gpio32  : out high func0 16mA no pull
pin 32 (GPIO_32): soc:msm_cdc_pinctrl@32 (GPIO UNCLAIMED) function gpio group gpio32
/proc/asound/cards: 0 [konamtpsndcard ]: kona-mtp-snd-card
sys.boot_completed=1, init.svc.bootanim=stopped
devices_deferred: no "sound", no "wcd938x-slave"
logcat: no SoundTriggerModule / getProperties_2_3 -19 / WATCHDOG KILLING
remoteproc: running
```

Large raw captures (`kmsg.txt`, `logcat_full.txt`, `logcat_filtered.txt`,
`kmsg_audio_grep.txt`, `kmsg_curboot_audio.txt`) remain on disk in this
directory but are not committed; their size is recorded in README.md.
