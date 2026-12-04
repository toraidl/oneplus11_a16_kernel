# fx3log — persistent capture for the Find X3 candidate

Why: the candidate has no WLAN driver and its USB has died in several runs, so
host-side capture disappears exactly when it matters. With KSU root the device can
write its own evidence to /data, which survives a USB loss, a system_server restart
and a hard freeze; after any reset it is readable from stock.

Files:
- `fx3log/module.prop`, `post-fs-data.sh`, `service.sh` — KSU module wrapper.
- `fx3log/capture.sh` — the capture itself (copy of
  `fx3_device_analysis/tools/fx3-persist-capture.sh`).

Install (needs the KSU kernel + manager):
1. `adb push kmod/fx3log /data/adb/modules/fx3log` (manager-visible after reboot),
   or `mkdir -p /data/adb/modules/fx3log` and push the four files.
2. Reboot; `service.sh` starts it in late_start as root.
3. Verify: `ls /data/adb/fx3log` shows `boot.txt logcat.txt kmsg.txt state.txt`.

Manual start without a module:
```
mkdir -p /data/adb/fx3log
adb push fx3-persist-capture.sh /data/adb/fx3log/capture.sh
adb shell "su -c 'chmod 755 /data/adb/fx3log/capture.sh; nohup /data/adb/fx3log/capture.sh >/dev/null 2>&1 &'"
```

What it captures, and why each stream:
- `logcat -b all -v epoch -f ... -r 8192 -n 6` — userspace last words; logcat owns
  the file so rotation is atomic (a shell pipe would lose the tail on a hard stop).
- `dmesg -w` — kernel last words, rotated at 32 MiB.
- `state.txt` every 5 s — the cross-check if a stream dies: uptime, capacity,
  wakefulness, backlight, top activity, system_server pid, adbd, UDC, wlan, loadavg.
- `sync` every 10 s — bounds how much a hard freeze can lose.
