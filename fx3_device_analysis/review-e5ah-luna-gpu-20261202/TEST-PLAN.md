# E5ah GPU enumeration: one reviewed boot plan

**Not executed.** This plan is for one temporary `fastboot boot` of a candidate based on the current E5t display image, with the GPU-only DT overlay and ABI-gated module-order change. Do not flash or change slots, vbmeta, verity, or userdata. Stock 4.19 #155 remains the recovery path.

## Candidate prerequisites

1. Rebuild/package is out of this review's scope. Produce exactly one candidate from the current E5t base, not the old E5e image. Preserve E5t kernel/display module bytes and DTB nodes outside the GPU overlay. Record candidate SHA-256 and component hashes.
2. Merge the overlay in `PATCHES/gpu-probe-overlay.dtso` as a layered DT overlay. Verify its target paths exist and its numeric phandles still resolve against base DTB SHA-256 `8a3ff3f664879d1ae295af34782131ef33ad005ff90dc8b1d9e934ea19728d66`. Confirm the empty `mboxes` override removes the GMU-to-QMP supplier link, every active pwrlevel has `qcom,acd-level = <0>`, and no overlay target changes display/DSI nodes. Do not rebuild the vendor DTB with `dtc`.
3. Add `nvmem_qfprom.ko`; move existing `gcc-sm8250.ko` then `gpucc-sm8250.ko` before `arm_smmu.ko`; keep `arm_smmu.ko` before `msm_kgsl.ko`, with ICC providers loaded before KGSL. Add the QFPROM module to `modules.dep`/`modules.alias` through the candidate packager. Run the exact Image/module vermagic, CRC, unresolved-symbol, dependency-closure and module-option gate before authorizing this boot. The platform dist copy alone is not proof of matching ABI.
4. Confirm a clean candidate hash, the expected target identity, and that there is no active STOP marker. If any candidate or module gate fails, stop before device selection. Preserve the existing E5af captures unchanged.

## Device preflight

Use the already authorized Find X3 device only. Identify the serial before any task. If more than one Android/fastboot device is present, stop and select the exact PEDM00/OP4E5D serial; do not rely on ARTEMIS automatic selection. Confirm current model, SoC, slot/build and fastboot state, and verify that the tested stock #155 recovery path remains available. Do not unlock, wipe, flash, change slots, or alter vbmeta/verity.

Suggested read-only preflight after selecting the serial (commands are examples for the test owner; none were run here):

```sh
adb devices -l
fastboot devices
fastboot -s <SERIAL> getvar product
fastboot -s <SERIAL> getvar current-slot
adb -s <SERIAL> shell getprop ro.product.device
adb -s <SERIAL> shell getprop ro.boot.hardware
adb -s <SERIAL> shell getprop ro.build.fingerprint
```

Stop if identity is not the authorized Find X3/PEDM00/OP4E5D target, recovery state is unclear, the serial is ambiguous, the candidate hash differs from the reviewed hash, or any STOP condition is present.

## Single run

Use exactly one reviewed temporary boot for this image:

```sh
fastboot -s <SERIAL> boot <E5ah-GPU-candidate.img>
```

Do not repeat this candidate boot after a failure. If it hangs, panics, or loses ADB, preserve the first-run host/serial evidence and use only the already tested stock recovery procedure. Record no conclusions from a later stock boot as candidate success.

After Android reaches its normal post-switch-root shell, take the first snapshot immediately, ideally before 35 seconds from boot. Do not mount debugfs before switch-root; read the deferred list only if the path is already available. Do not exercise rendering, force a clock, or write KGSL sysfs controls in this enumeration test.

## Captures

Save one immutable run directory named with UTC timestamp and serial. Capture raw output before filtering:

```sh
adb -s <SERIAL> shell 'cat /proc/uptime; cat /proc/modules' > modules.txt
adb -s <SERIAL> shell 'cat /sys/kernel/debug/devices_deferred' > devices_deferred.txt
adb -s <SERIAL> shell 'ls -l /dev/kgsl-3d0; ls -l /sys/class/kgsl/kgsl-3d0' > kgsl-nodes.txt
adb -s <SERIAL> shell 'for f in gpu_model gpu_available_frequencies gpuclk gpu_clock; do p=/sys/class/kgsl/kgsl-3d0/$f; if [ -r "$p" ]; then echo ===$f; cat "$p"; fi; done' > kgsl-sysfs.txt
adb -s <SERIAL> shell dmesg > dmesg.txt
adb -s <SERIAL> shell 'cat /proc/device-tree/soc/kgsl-smmu@3da0000/gfx_0_tbu@3dc5000/qcom,iova-width; cat /proc/device-tree/soc/kgsl-smmu@3da0000/gfx_1_tbu@3dc9000/qcom,iova-width' > tbu-widths.bin
```

If `devices_deferred` is unavailable because debugfs is not mounted, record that fact and preserve the existing boot logs; do not mount it in early init. The run is then **inconclusive**, not a pass. Keep the raw binary TBU property capture and decode it as big-endian `49` on the host.

## Pass/fail markers

**Pass for enumeration only:**

- `/sys/kernel/debug/devices_deferred` is empty. In particular, the KGSL SMMU, both context banks, GMU, QFPROM and GPU must not remain deferred.
- The two GPU TBU nodes expose width 49; GCC and GPUCC are bound; and `arm_smmu` has bound the KGSL SMMU.
- `/dev/kgsl-3d0` exists and the KGSL class device is present.
- `gpu_model` is nonempty and identifies the A650 family; given the DT chip ID `0x06050002`, `Adreno650v3` is an expected fallback string if socinfo provides no part name.
- `gpu_available_frequencies` is nonempty and shows the characterized capped range from 150 MHz through 587 MHz. Read `gpuclk`/`gpu_clock`; an idle instantaneous value may be zero, so the frequency table and node existence are the registration criteria.
- No new KGSL/SMMU probe error, kernel warning/oops, or SMMU fault is present in the raw dmesg capture.

**Fail/stop:**

- Any entry remains in `devices_deferred`; either TBU still reports missing width; GCC, GPUCC or QFPROM is unbound; ICC, powerlevel, clock, or GMU component probe reports an error; `/dev/kgsl-3d0` is absent; model/frequency attributes are absent; or the device crashes/hangs.
- Do not clear STOP markers or rerun. Preserve the first raw snapshot, classify the exact failing supplier/probe point, and prepare a new reviewed candidate before any future device run.

## Scope boundary

This run checks KGSL enumeration and static sysfs reporting only. It does not prove GMU firmware/HFI startup, GPU command submission, rendering, ACD, stable performance, or any display/DSI/vblank behavior. The DSI/DRM path is not modified by this overlay and should remain with its existing owner.
