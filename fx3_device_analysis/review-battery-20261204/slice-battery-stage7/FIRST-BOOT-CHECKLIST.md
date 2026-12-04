# Stage 7 first boot — BakaSU/KSU kernel + stage6 ramdisk

Status before boot: offline package verification **PASS** for
`boot.img` SHA-256 `1cf47edb43b58759a593b37de059e3bee6b0a2710ebd785dcb9d658c77a64703`.
This checklist is for a future explicitly approved temporary boot. It is not authorization
by itself.

## 1. Offline gate immediately before use

Run from the stage7 directory:

```bash
cd /home/bruce/kernel_build/fx3_device_analysis/review-battery-20261204/slice-battery-stage7
sha256sum -c SHA256SUMS
./pack-battery-stage7.py --verify
```

Stop unless the verifier ends with `VERIFY PASS` and the image hash is still
`1cf47edb43b58759a593b37de059e3bee6b0a2710ebd785dcb9d658c77a64703`.

Confirm the operator-approved run window, the current `STOP_ALL_TESTS` state, the exact
USB/fastboot hop, and the tested return path to stock #155. Preserve first-run evidence;
do not overwrite captures.

## 2. Device identity and temporary boot

Use the verified target serial `7f95dee9` (PEDM00 / OP4E5D / kona). If the only available
ADB path is the already validated inner path through the OnePlus 8T, keep that transport
fixed and translate only the transport prefix; keep the shell commands below unchanged.

Record stock identity, slot, build fingerprint, kernel release, boot ID, UTC, and the
reserve5 tail before transition. Then run the single approved temporary boot from the
verified fastboot hop:

```bash
fastboot -s 7f95dee9 boot /home/bruce/kernel_build/fx3_device_analysis/review-battery-20261204/slice-battery-stage7/boot.img
```

Record stdout, stderr, exit status, and UTC. Do not flash the image.

## 3. Boot identity capture

When ADB first responds, anchor all later evidence to one boot:

```bash
adb -s 7f95dee9 shell 'uname -r; cat /proc/version; getprop sys.boot_completed; getprop init.svc.adbd; getprop ro.build.fingerprint; cat /proc/sys/kernel/random/boot_id; uptime'
```

Required values:

- `uname -r` exactly `5.15.197-o-g5f6c469e916c-dirty`
- `sys.boot_completed` eventually `1`
- the same `boot_id` across all samples unless a reboot is being documented

Also capture module state for comparison with the stage6 baseline:

```bash
adb -s 7f95dee9 shell 'lsmod; printf "lsmod_count="; lsmod | tail -n +2 | wc -l'
```

## 4. KSU path evidence

Before root is available, record the raw permission/existence result without treating a
permission error as proof of absence:

```bash
adb -s 7f95dee9 shell 'ls -ld /data/adb/ksu /data/adb/ksud 2>&1; ls -la /data/adb/ksu 2>&1'
```

After root is authorized through the manager, repeat the check as root:

```bash
adb -s 7f95dee9 shell 'su -c "ls -ld /data/adb/ksu /data/adb/ksud; ls -la /data/adb/ksu"'
```

Acceptance evidence: `/data/adb/ksu` exists and is a directory. Record the exact owner,
mode, SELinux context if the device `ls` supports `-Z`, and any missing/denied result.
A missing directory is not automatically a KSU failure if no manager/ksud setup has run
yet; label it as inconclusive until the manager check below is completed.

## 5. Manager installation and detection

Install the reviewed BakaSU manager APK selected by the operator. The pinned source tree's
default package name is `com.resukisu.resukisu` unless the APK was built with a custom
`KSU_PACKAGE_NAME`; use the package name embedded in the actual APK. For the default APK:

```bash
adb -s 7f95dee9 install -r /path/to/BakaSU-manager.apk
adb -s 7f95dee9 shell 'pm list packages com.resukisu.resukisu; pm path com.resukisu.resukisu'
adb -s 7f95dee9 shell 'pm list packages | grep -Ei "resukisu|bakasu|kernelsu"'
```

Expected default detection line: `package:com.resukisu.resukisu`.

Launch the manager and capture the screen:

```bash
adb -s 7f95dee9 shell 'monkey -p com.resukisu.resukisu -c android.intent.category.LAUNCHER 1'
sleep 3
adb -s 7f95dee9 exec-out screencap -p > stage7-ksu-manager.png
```

Record whether the manager reports KernelSU/BakaSU as working, the reported kernel or
manager version, and any incompatibility banner. A successful manager working state is
positive evidence that the kernel manager channel is alive; package installation alone is
not sufficient.

## 6. Root policy smoke test

After the manager is installed, run:

```bash
adb -s 7f95dee9 shell 'su -c id'
```

If the manager displays an authorization prompt for the shell client, approve only that
test client and rerun the identical command. Acceptance evidence is a root identity,
normally starting with `uid=0(root) gid=0(root)`. Record the full exact output including
groups and SELinux context. Then capture KSU-related kernel log evidence:

```bash
adb -s 7f95dee9 shell 'su -c "dmesg | grep -i ksu | tail -80"'
adb -s 7f95dee9 shell 'su -c "cat /proc/version; uname -r; id"'
```

Do not install modules, change policies broadly, disable SELinux, alter vbmeta/verity,
unlock/relock anything, or persist the boot image during this smoke test.

## 7. Android regression snapshot

Confirm that the booted system remains at least equivalent to the stage6 full-boot proof:

```bash
adb -s 7f95dee9 shell 'getprop sys.boot_completed; getprop init.svc.bootanim; getprop sys.usb.config; getprop sys.usb.state; cat /sys/class/power_supply/battery/capacity 2>&1; cat /sys/class/power_supply/battery/status 2>&1'
```

Capture `logcat -b all -v epoch` and `dmesg -w` using the approved transport, plus the
first panic, hung task, RCU stall, soft lockup, SWT, or reboot if one occurs. Preserve the
first capture and return through the tested stock #155 path.

## 8. First-boot decision

Mark the runtime KSU check **PASS** only if all of these are true:

1. the booted `uname -r` is exact;
2. Android reaches boot completion;
3. `/data/adb/ksu` presence is established, or its absence is explained by a documented
   manager/ksud setup gap rather than a kernel hook failure;
4. the manager is installed and detects a working KSU kernel;
5. `su -c id` returns `uid=0` through ADB after manager authorization;
6. no new panic/stall cutoff appears relative to stage6.

Anything else is **FAIL** or **INCONCLUSIVE**, with the exact failing command output and
first-run logs preserved.
