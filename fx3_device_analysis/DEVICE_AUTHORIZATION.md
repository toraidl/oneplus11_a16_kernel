# Device operation authorization

## Standing authorization (2026-11-29)

User granted standing approval for device operations on the Find X3
(`7f95dee9`, PEDM00 / OP4E5D / kona / SM8250):

> "后续可以直接推进项目，不用再向我询问手机操作授权，我允许你和子代理操作"
> "包括刷写"

### Covered
- adb read-only inspection and evidence capture
- `adb reboot bootloader` / `fastboot reboot`
- `fastboot boot <image>` temporary boots (no partition write)
- kexec-based second-kernel experiments and their capture/recovery loop
- the strict runner's STOP_ALL_TESTS lifecycle, including clearing it after a
  root cause is established and recorded
- `fastboot flash` of experimental images and partition writes, as explicitly
  extended by "包括刷写"

### Still requires explicit approval
- unlocking/relocking the bootloader or wiping userdata
- changing slot metadata or vbmeta/verity state
- any operation with no tested recovery path back to stock #155

### Rules that remain in force
- one reviewed run per image; no unbounded retries
- preserve first-run evidence; never overwrite a capture
- record root cause before clearing STOP_ALL_TESTS
- no secrets in delegated task text
- prefer `fastboot boot` (temporary) over `fastboot flash` unless persistence is
  actually required by the experiment, and state why when flashing

## Agent read-only device access (standing, 2026-12-06)

All delegated agents (Sol/Luna/Devin/DeepSeek/etc.) may access the Find X3
for READ-ONLY evidence without asking the coordinator to paste logs first.

Allowed, via the 8T bridge (192.168.144.228:5555, phone serial 7f95dee9,
bridge binaries in /data/adb/modules/adb-ndk/system/bin, `$B/adb -s 7f95dee9`)
or direct wireless adb (192.168.144.247:5555) when reachable:

- dmesg / persistent kmsg / logcat (all buffers), dumpsys, getprop
- /proc, /sys, /sys/kernel/debug, /sys/fs/pstore listings and reads
- lsmod, i2c/platform/PCI device trees, driver links, deferred list
- read-only `dd` + parse of oplusreserve5, never write to it
- read-only inspection of the audio/input/display/GPU/WiFi state

Forbidden for agents: any device write, flashing or partition write, reboot/
power control, insmod/rmmod or module replacement, service start/stop,
settings changes, bootloader/vbmeta/slot operations, or stopping the camera
service. Device writes stay coordinator-only under the authorization above.

If the phone or 8T is offline, agents should use the archived logs and retry
read-only access later; they must not block the analysis on device access.
