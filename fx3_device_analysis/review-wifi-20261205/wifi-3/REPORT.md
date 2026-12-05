# QCA6390 WiFi-3 candidate

## Result

Wi-Fi-3 applies the missing boolean `qcom,wlan` property to the existing CNSS
QCA6390 node. The raw and stock-effective DT comparisons each show exactly one
added property and no other node or property changes.

The candidate boot image is
`boot-stage13-wifi-3.img` (88,535,040 bytes), SHA-256
`32792c8602dab170d63d9980e4887d6816c6ddb5dc5e2c2b68e25c6aebf93054`.
It uses the touch-neon4 kernel Image and the coherent Route B ramdisk and nine
Wi-Fi modules. Relative to Route B, only the raw DTB and its header size field
change. The stock `dtbo.0` remains untouched and was merged after the local
overlay for effective-tree validation.

No device was accessed. No adb, fastboot, push, partition write, service stop,
or git commit was performed.

## Root cause and fix

The 5.15 CNSS helper modules scan for an available node with the exact
`qcom,wlan` property. The live-DT/source evidence in
[wifi-2-runtime-20261205/FINDINGS.md](../wifi-2-runtime-20261205/FINDINGS.md)
shows that `/soc/qcom,cnss-qca6390@b0000000` had the QCA6390 compatible and
other WLAN properties but lacked this boolean. The helpers therefore returned
`-ENODEV`, and later `cnss2`/qcacld loads failed through missing exports.

Wi-Fi-3 adds only `qcom,wlan;` to that node using the camera Stage-1 overlay
workflow:

1. Extract the hash-pinned raw DTB from touch-neon4.
2. Compile [qcom-cnss-qca6390-wlan.dts](dt/qcom-cnss-qca6390-wlan.dts) as a
   plugin overlay.
3. Apply the overlay to the raw DTB with `fdtoverlay`.
4. Apply the stock `fx3_device_analysis/dtbo/dtbo.0` to both the baseline and
   patched raw trees, then compare complete semantic node/property maps.

In both comparisons the exact diff is:

```text
addprop /soc/qcom,cnss-qca6390@b0000000 qcom,wlan (zero-length boolean)
```

The stock DTBO merge preserves the property. Input hashes, raw/effective tree
hashes, property proof, and complete diff rows are in
[work/dt-validation.json](work/dt-validation.json). The stock DTBO file and
bootloader overlay behavior are unchanged.

## Image, ramdisk, and ABI validation

- Kernel Image: unchanged, SHA-256
  `c64f82f99ab3632425696ecd05cb28cbe0e8937e87d3fa947ea2cbc982cca5ce`.
- DTB: exactly the one-property overlay result, SHA-256
  `7b56718bbeb6fe90f7347bc24e6b32dc0cf0a833053e122d07f90eff8f90e6a3`.
- Bootconfig/footer: unchanged, SHA-256
  `87929f6a915f38953e0bccf23099acbce703c95e6d8981e7c6d7d7d2fa02a22c`.
- Ramdisk: byte-identical to the booted Route B candidate. Its 34 existing
  provider/audio module replacements relative to touch-neon4 are unchanged;
  no CPIO members were added or removed. `modules.load` and `modules.dep` are
  unchanged.
- `fx3-persist.sh` is byte-identical to the touch-neon4 base, preserving its
  watchdog-cancel hygiene. No camera service configuration or init action was
  changed.
- All nine `/data` Wi-Fi modules are byte-identical to the Route B cohort and
  are in [wifi-modules/LOAD-ORDER.txt](wifi-modules/LOAD-ORDER.txt).
- The packed-image cohort ABI validator passes: 134 runtime module files
  audited, zero unresolved imports, zero CRC mismatches, zero ambiguous
  resolutions, exact rebuilt-module vermagic, and no export collisions.
- Image size is below the 100,663,296-byte boot partition limit.

See [validation.json](validation.json) for image readback, CPIO delta, provider
cohort results, and per-module ABI details. [scripts/pack-wifi3.py](scripts/pack-wifi3.py)
rebuilds and checks the packed image; [scripts/validate-wifi3.py](scripts/validate-wifi3.py)
performs the full active-cohort ABI audit.

## Firmware

The inherited firmware-class search path is `/vendor/firmware` and
`/vendor/firmware_mnt/image`; CNSS2 requests QCA6390 files under `qca6390/`.
The stock vendor partition was not modified or accessed. Runtime validation
must capture CNSS requests/results for `amss20.bin`, `m3.bin`, and
`aux_ucode.elf`.

## UI and boot-screen stall

The Route B runtime report says `boot_completed=1` at about 129 seconds, while
the boot screen remained visible long enough that the user force-rebooted. The
user also reports touch, audio, and watchdog behavior were fine. Wi-Fi-3 keeps
Route B's kernel, ramdisk, and footer byte-identical; its only semantic DT
change is the WLAN helper-discovery boolean. The DT diff contains no display or
UI nodes, so there is no evidence that this overlay fixes the boot-screen
stall. The supplied kernel log has 49 sampled SDE encoder IRQ/commit wait
stacks, but no explicit DRM timeout/error or GPU fault match under the static
review patterns. That is a display-triage lead only: no screenshot or Android
logcat timeline was supplied to tie it to the visible boot screen. The stall
cannot be reproduced or ruled out offline without device access, and this image
makes no such claim. See [ui-stall-static-review.txt](logs/ui-stall-static-review.txt).

During a later authorized runtime check, record when the boot animation ends,
when `sys.boot_completed` becomes `1`, whether the launcher is responsive, and
capture the first relevant logcat/dmesg errors. Keep the camera service running.

## Exact temporary boot command

For a later separately authorized run, the command is:

```sh
fastboot boot /home/bruce/kernel_build/fx3_device_analysis/review-wifi-20261205/wifi-3/boot-stage13-wifi-3.img
```

This command was not run.

## Runtime checklist

1. Confirm Android reaches the launcher and responds; log `sys.boot_completed`,
   display state, boot-animation completion, and UI responsiveness. Keep the
   camera service running and verify it remains available.
2. Load these nine files in numeric order and record each return code; all
   must be `rc=0`: `00-cfg80211.ko`, `10-qrtr-mhi.ko`,
   `20-cnss_prealloc.ko`, `30-cnss_utils.ko`,
   `40-cnss_plat_ipc_qmi_svc.ko`, `45-wlan_firmware_service.ko`,
   `50-cnss_nl.ko`, `60-cnss2.ko`, and `90-qca_cld3_wlan.ko`.
3. Confirm `cnss2` probes the QCA6390 node and `qca_cld3_wlan` attaches.
4. Capture firmware requests and successful loads for `amss20.bin`, `m3.bin`,
   and `aux_ucode.elf`.
5. Confirm `wlan0`, `cmd wifi status`, a scan with results, AP association,
   DHCP address, and `adb connect <device-ip>:5555` if wireless ADB is enabled.
6. Recheck Synaptics S3908 touch, `kona-mtp-snd-card` playback/capture, display,
   camera-service availability, and the watchdog-cancel behavior.

The checklist is prospective; this task performed no runtime test.
