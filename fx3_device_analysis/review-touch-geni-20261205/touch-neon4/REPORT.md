# Find X3 5.15 Watchdog Disarm & Camera Loop Silence — `touch-neon4` (Offline Delivery)

**Build-only offline delivery. No device access, adb/fastboot, boot, or git commit was performed.**

## 1. Changes (Ramdisk-Only Delta Over `touch-neon3`)

Base image: `review-touch-geni-20261205/touch-neon3/boot-stage13-touch-neon3.img` (`8c78faeb629cbe2304b4a994bdc283e128709eeb94e00b30cddf05f73c32f181`, 98,693,120 B).

**Strict CPIO delta:** `added: []`, `removed: []`, `changed: ["fx3-persist.sh"]` ([fx3-persist.sh.patch](fx3-persist.sh.patch)). Kernel (`c64f82f9`), DTB (`3157c2de`), 140-byte bootconfig footer (`87929f6a`), `/fx3-drm-test`, `modules.load`, and all 157 CPIO members' order and `.ko` modules are **100% byte-identical** to `touch-neon3`.

1. **900 s Observation Watchdog Disarm on Healthy Boot:**
   - Added a background post-boot hygiene loop in `fx3-persist.sh` (syntax-checked with `sh -n`) that polls `getprop sys.boot_completed` every 2 s.
   - Only **after** `sys.boot_completed=1`, it creates `/dev/fx3-e5bq-watchdog.cancel` (`chmod 0644`) and logs `watchdog_cancel path=/dev/fx3-e5bq-watchdog.cancel rc=... exists=... uptime=...` to `/data/local/tmp/fx3log/boot.txt`.
   - `/fx3-drm-test` is untouched and `/data/local/tmp/fx3_wd_secs` is not pre-overridden at `t=15 s`, so the **900 s early-boot auto-reboot safety net remains active** if a boot ever hangs before `sys.boot_completed=1`.
2. **Camera HAL Crash Loop Silenced (5.15 Ramdisk Only):**
   - Immediately upon `sys.boot_completed=1`, `fx3-persist.sh` runs `/system/bin/stop vendor.camera-provider-2-4`, logs `rc` and `init.svc.vendor.camera-provider-2-4` to `/data/local/tmp/fx3log/boot.txt`, then re-checks 5 s later and retries once if `init` was mid-restart.
   - `/vendor` is untouched; stock 4.19 is unaffected.
3. **`FX3_KGSL stage 7/8/11` Prints (Intentionally Skipped):**
   - `msm_kgsl.ko` is an out-of-tree module built from the separate `review-e5av`/`review-e5bt`/`review-e5c2` stack (`vermagic 5.15.197-g8b939bbf6d30-dirty` + 4 E5BT patches + peer symvers). Left untouched in `touch-neon4` to keep the full module set 100% byte-identical and risk-free.

## 2. Validation & Hashes (`validation.json`, `SHA256SUMS`, `pack-validate.log`)

| Component | Size (B) | SHA-256 | Status |
|---|---:|---|---|
| `boot-stage13-touch-neon4.img` | 98,693,120 | `775f4250d68dc3707e9a390bf19d4a8a21b001e078e2bcae113217b17bee2209` | OK (`sha256sum -c`) |
| Kernel (`Image`) | 41,875,968 | `c64f82f99ab3632425696ecd05cb28cbe0e8937e87d3fa947ea2cbc982cca5ce` | Byte-identical to `touch-neon3` |
| DTB | 576,210 | `3157c2de649fd5fe1124e6203709c13b57244a2445235947d4e8803ca38160d2` | Byte-identical to `touch-neon3` |
| Ramdisk | 56,233,028 | `4934fc3d80d72d77a680d983d1b431aefdd54d1720d87b59349a498d6869c1ce` | Only `fx3-persist.sh` changed |
| Bootconfig footer | 140 | `87929f6a915f38953e0bccf23099acbce703c95e6d8981e7c6d7d7d2fa02a22c` | Byte-identical to `touch-neon3` |

## 3. Risks & Runtime Caveats

- `fx3-persist.sh` must be the script executed at boot (it already runs at `uptime ≈ 15.5 s`, as proven by `boot.txt` line 10). If a custom `/data/local/tmp/fx3log` script shadows it, verify `watchdog_cancel` and `stop_camera_provider` appear in `/data/local/tmp/fx3log/boot.txt`.
- `/dev/fx3-e5bq-watchdog.cancel` is checked by `/fx3-drm-test` (`FX3E5C4 watchdog cancel_check=%d`) at deadline; verify `ls -la /dev/fx3-e5bq-watchdog.cancel` exists after `boot_completed=1`.

## 4. Coordinator Boot & Runtime Verification Commands

```sh
fastboot boot /home/bruce/kernel_build/fx3_device_analysis/review-touch-geni-20261205/touch-neon4/boot-stage13-touch-neon4.img
```

Verify immediately after `sys.boot_completed=1`, and again at **uptime > 1000 s**:
```sh
uname -r
cat /proc/uptime                                          # must exceed 1000 s with no reboot
ls -la /dev/fx3-e5bq-watchdog.cancel                      # must exist
grep -E 'watchdog_cancel|stop_camera_provider' /data/local/tmp/fx3log/boot.txt
getprop init.svc.vendor.camera-provider-2-4               # expect: stopped
ls -lt /data/system/dropbox/ | head -n 10                 # expect: no new SYSTEM_TOMBSTONE after stop
ls -la /sys/bus/i2c/devices/3-004b/driver                 # expect: -> synaptics-s3908
cat /proc/bus/input/devices | grep -E 'Name=|Handlers='   # expect: touchpanel + touchpanel_kpd
cat /proc/asound/cards                                    # expect: kona-mtp-snd-card
```
