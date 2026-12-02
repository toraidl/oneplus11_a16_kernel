# E5ah one-boot read-only capture plan

## Scope and stop conditions

Use one reviewed 5.15 boot only, after the device identity and image are confirmed by the run owner. Keep the capture read-only. Do not issue `setprop`, `ctl.start`, service restart, mount, push, flash, or reboot commands from this plan. Preserve the first capture as-is. If the target serial is not the authorized Find X3 or the boot image/build identity is unexpected, stop before probes. If ADB is unstable, capture only the available output and stop; do not loop/reboot to force a result.

The historical serial in E5af was `<device-serial>`; confirm the active serial before using it. The commands below do not assume the serial remains unchanged.

## Capture schedule

When ADB first becomes available, capture identity and current property/service state immediately. Repeat only the compact property/service-status snapshot around 13 s, 60-80 s, and 120-130 s after first-stage ADB becomes available. At the final snapshot capture the full read-only inventories and logs once. The goal is to distinguish early startup races from persistent missing services while preserving a single boot.

Set `S=<device-serial>` on the host after confirming it, then run:

```sh
adb -s "$S" shell 'id; getprop ro.product.device; getprop ro.product.vendor.device; getprop ro.boot.hardware; getprop ro.build.fingerprint; getprop ro.vendor.build.fingerprint; cat /proc/sys/kernel/random/boot_id; uname -a'
```

At each snapshot, run:

```sh
adb -s "$S" shell 'getprop sys.boot_completed; getprop sys.bootstat.first_boot_completed; getprop init.svc.zygote; getprop init.svc.zygote_secondary; getprop init.svc.system_server; getprop init.svc.surfaceflinger; getprop init.svc.bootanim; getprop init.svc.apexd'
adb -s "$S" shell 'service list'
adb -s "$S" shell 'service check android.hardware.graphics.composer3.IComposer/default; service check android.hardware.graphics.allocator.IAllocator/default; service check vendor.qti.hardware.perf2.IPerf/default'
adb -s "$S" shell 'ps -A -o PID,PPID,NAME,ARGS | grep -Ei "composer|allocator|perf|surfaceflinger|system_server|zygote|apexd"'
```

Interpretation:

- `sys.boot_completed=1` confirms Android reported boot completion. An empty value at early snapshots is expected; an empty value at 120-130 s is a persistent failure requiring correlation with SystemServer logs.
- `service check ... found` or a matching line in `service list` proves a service is registered in servicemanager. If found while runtime VINTF omits it, branch (d) is supported. If absent, it does not by itself distinguish never started, exited, or failed registration.
- A provider process present in `ps` while service check is absent supports “started but did not register” (c), pending logs. A provider process absent with a matching init service state `stopped` supports never started (a); init logs showing `exited` support (b). Do not infer these from a single process snapshot.
- `init.svc.<name>` values are useful only if `<name>` is the actual rc service name found in VINTF/rc inventory; service names can differ from interface descriptors.

At the late snapshot, collect HAL/VINTF and graphics state:

```sh
adb -s "$S" shell 'ls -l /vendor/etc/vintf /vendor/etc/vintf/manifest /odm/etc/vintf /odm/etc/vintf/manifest 2>&1'
adb -s "$S" shell 'find /vendor/etc/vintf /odm/etc/vintf /apex -type f -name "*.xml" 2>/dev/null | grep -Ei "vintf|manifest|composer|graphics|perf"'
adb -s "$S" shell 'grep -RniE "composer3|IComposer|IAllocator|perf2|IPerf|graphics" /vendor/etc/vintf /odm/etc/vintf 2>/dev/null'
adb -s "$S" shell 'lshal 2>&1 | grep -Ei "composer|allocator|perf"'
adb -s "$S" shell 'dumpsys SurfaceFlinger'
adb -s "$S" shell 'dumpsys -l | grep -Ei "apex|surface|activity|window|package"'
adb -s "$S" shell 'getprop init.svc.audioserver; getprop init.svc.vendor.audio-hal; getprop init.svc.vendor.audio-hal-aidl; getprop init.svc.vendor.audio-effect-hal-aidl; getprop init.svc.vendor.audio-hal-4-0-msd'
adb -s "$S" shell 'ls -l /odm/etc/init /odm/etc/init/hw /odm/etc/ueventd* /vendor/etc/init/hw/init.qcom.rc 2>&1; sed -n "1,100p" /odm/etc/init/occe_create.rc 2>&1'
```

Expected branches:

1. **Registered and declared:** `service check`/`service list` shows the exact AIDL name and merged vendor/odm VINTF has the matching AIDL HAL. The E5af lookup may have preceded provider startup; inspect init start/exit timing.
2. **Registered but undeclared:** exact service appears in `service list` while no matching declaration is visible in the merged vendor/odm fragment set. This supports branch (d), subject to confirming the service manager loaded all fragments.
3. **Started but not registered:** provider process exists or init reports it running, `service check` is absent, and logs show registration failure, VINTF rejection, binder/SELinux denial, or crash. This supports branch (c).
4. **Started then exited:** init records start and exit for the provider; process absent and service absent. This supports branch (b). Capture the exit status and immediately preceding linker/SELinux/crash lines.
5. **Never started:** no provider process, init reports its rc service stopped/not imported, and logs have no start event. This supports branch (a). If the rc or binary does not exist, record that separately.
6. **Legacy-only provider:** `lshal` lists `vendor.qti.hardware.display.*` or HIDL `vendor.qti.hardware.perf@2.2`, but the AIDL `service check` is absent. This confirms a protocol mismatch; adding the AIDL declaration alone is invalid.

Collect device-node and APEX status without changing anything:

```sh
adb -s "$S" shell 'ls -l /dev/loop-control /dev/loop* 2>&1; cat /proc/devices | grep -i loop'
adb -s "$S" shell 'getprop init.svc.apexd; ls -la /apex; ls -l /apex/apex-info-list.xml; dumpsys apexservice 2>&1'
adb -s "$S" shell 'cat /proc/mounts | grep -E " /apex/|loop"'
adb -s "$S" shell 'ls -ld /dev/stune /dev/stune/top-app /sys/fs/cgroup /sys/fs/cgroup/top-app 2>&1'
```

Expected APEX branch: E5af already records `Activated 39 packages`, successful `OnBootstrap`, and exit status 0 after the early loop-control messages. If the next boot also shows successful activation and expected APEX mounts, treat the loop-control messages as recovered startup noise. Keep it a blocker candidate only if a required APEX is absent or apexd later reports a failed activation/mount. The `dumpsys apexservice` command may be unavailable; preserve its exact error without trying a replacement that mutates state.

Capture logs once near the late snapshot:

```sh
adb -s "$S" logcat -b all -d -v monotonic > e5ah-logcat.txt
adb -s "$S" shell 'dmesg' > e5ah-dmesg.txt
```

On the host, filter the saved copies (not the live device):

```sh
rg -n -i 'composer|allocator|perf2|IPerf|servicemanager|hwservicemanager|init:|apexd|linkerconfig|CANNOT LINK|dlopen failed|system_server|zygote|FATAL EXCEPTION|Fatal signal|boot_completed|VINTF' e5ah-logcat.txt e5ah-dmesg.txt
```

`dmesg` may be denied to shell under the current SELinux setup; log the denial and retain the existing reserve5 capture path. Do not change SELinux to obtain logs.

## Decision gate after the one boot

- Record provider lifecycle only when service list, init state/logs, and process state agree. Mark conflicts as unresolved.
- Treat `sys.boot_completed=1` as Android framework completion only; it does not prove visual scanout or user-visible success.
- If `sys.boot_completed` is still empty at the late snapshot, prioritize SystemServer's fatal/boot-phase messages, vold/keystore/KeyMint persistence, and actually missing required APEXes, then SurfaceFlinger dependencies. Do not attribute the property delay to composer solely from the E5af lookup.
- For audio/ODM errors, distinguish missing optional rc imports from required service definitions; a running `vendor.audio-hal` and parsed `init.target.rc` are positive evidence that some vendor service startup path is active.
- Do not edit VINTF, rc, linkerconfig, kernel config, vendor or odm based only on this probe plan. Report the branch and exact evidence for review before the next intervention.
