# QCA6390 WiFi candidate on touch-neon4

## Result

Produced an offline candidate boot image and a nine-module `/data` late-load
bundle. The boot image is a byte-preserving splice of the new kernel into the
touch-neon4 base: the boot header, ramdisk, DTB, and 140-byte footer are
identical. No phone was accessed, no partition was written, and no runtime
claim is made.

| Artifact | Bytes | SHA-256 |
|---|---:|---|
| `boot-stage13-wifi-1.img` | 98,693,120 | `9a1ca81083ba12fbef18f644471658cc5835f0f1ad71d11974b2f8bc5b097d43` |
| New kernel `Image` | 41,875,968 | `fe8186e98c22921ad249914b3110af2b10eafae109ac30ea585fd068d2613ec7` |

The base image SHA-256 was `775f4250d68dc3707e9a390bf19d4a8a21b001e078e2bcae113217b17bee2209`.
Readback validation confirms identical ramdisk SHA
`4934fc3d80d72d77a680d983d1b431aefdd54d1720d87b59349a498d6869c1ce`, DTB
SHA `3157c2de649fd5fe1124e6203709c13b57244a2445235947d4e8803ca38160d2`,
and footer SHA `87929f6a915f38953e0bccf23099acbce703c95e6d8981e7c6d7d7d2fa02a22c`.

## Build and config delta

The existing `/tmp/e5-wifi-out` was present, but it is not the source of this
candidate. Its config disables `CONFIG_I2C_QCOM_GENI`, unlike the working
touch-neon4 base. Its Image was not reused. I copied `.kernel-sources/e5-src`
into this deliverable's `build/kernel-src`, cleaned only that copy, and built
from the working `.config` with the original source edits and release marker.
The original source/output trees and touch-neon4 image were not changed.

Effective WiFi settings added or changed:

- `CONFIG_CFG80211=m`, `CONFIG_CFG80211_WEXT=y`
- `CONFIG_QRTR=m`, `CONFIG_QRTR_MHI=m`
- `CONFIG_MHI_BUS=m`, `CONFIG_QCOM_QMI_HELPERS=m`
- `CONFIG_UNUSED_KSYMS_WHITELIST` points at the prior delivery's focused WLAN
  whitelist because `CONFIG_TRIM_UNUSED_KSYMS=y` is retained.

The working `CONFIG_I2C_QCOM_GENI=y`, `CONFIG_PAHOLE_VERSION=131`, module
version-check bypass, and exact kernel release were preserved. The QMI helper
Kconfig symbol is hidden in the source, so the scratch copy adds a tristate
prompt; see `qcom-qmi-prompt.patch`. `config.delta.diff` records the full
olddefconfig result, including dependent symbols revealed by those settings.

The resulting release and module vermagic are exactly:

`5.15.197-o-g5f6c469e916c-dirty SMP preempt mod_unload modversions aarch64`

The clean kernel build completed and emitted Image, modules, and
`Module.symvers`. Its log contains nonfatal `resolve_btfids` unresolved-ID
warnings; the kernel and module post-processing completed successfully. The
kernel's Module.symvers SHA-256 is
`35967199d86dc27869ec1f318b20f37ff4dd0c8d1999484aa2e3bb425b3a1b93`.

## WiFi modules and ABI results

All nine modules were rebuilt from the existing WLAN source copy against the
new kernel output. `cfg80211.ko` and `qrtr-mhi.ko` came from this kernel build;
the CNSS and qcacld modules were freshly compiled and modposted against its
Module.symvers. The stripped delivery files are in `wifi-modules/`.

- 9/9 exact vermagic.
- Zero imported CRC mismatches against the new kernel, fresh peer-module
  symvers, and the pinned `pinctrl-msm` export.
- Zero unresolved ELF symbols with the same provider set.
- Numeric load order satisfies each `modinfo depends` entry. The base
  ramdisk already loads `qrtr`, `qrtr-smd`, `qmi_helpers`, `mhi`, and
  `pinctrl-msm` before the `/data` loader runs.
- The preserved touch module and three local audio modules were also checked.
  All 427 version records resolve: 391 against the new kernel Module.symvers,
  32 against unchanged base-ramdisk or local companion modules, and the four
  standard `module_layout` records. No mismatch or unresolved import was found.

There are **19 CRC differences** when the WiFi modules are compared with
same-named exports in the older modules already present in the unchanged base
ramdisk: five in `qrtr-mhi`, five in `cnss_plat_ipc_qmi_svc`, and nine in
`cnss2`, involving QRTR, QMI, and MHI. They match the newly built
Module.symvers, but the base modules were built from the older cross-tree
release. The working kernel source bypasses module version checks, so insertion
is not CRC-gated. This static result does not prove those older provider ABIs
are safe at runtime. Treat WiFi bring-up as unverified until the one-run device
check below confirms CNSS attach, firmware load, and interface creation.

The touch/audio comparison is separate: their imports that are absent or
different in the new kernel table match the exact preserved ramdisk or local
companion providers. The candidate preserves those providers byte-for-byte.

## Firmware search

The base image's unchanged bootconfig footer sets:

`kernel.firmware_class.path = "/vendor/firmware,/vendor/firmware_mnt/image"`

The CNSS2 QCA6390 source uses the `qca6390/` firmware subdirectory and
`request_firmware_direct`/`firmware_request_nowarn`; no DT `firmware-name`
override or new symlink is required for the firmware-class search path.
Existing device logs in
`review-e5bv-audio-qrtr-20261203/run1/dmesg-post.txt` record ueventd finding
`/vendor/firmware_mnt/image/qca6390/amss20.bin`, CNSS2 finding
`/mnt/vendor/persist/bdwlan.elf`, and M3 memory allocation. The supplied stock
inventory gives `amss20.bin` as 4,372,624 bytes. Stock firmware binaries are
not present in this offline workspace, so `m3.bin` and `aux_ucode.elf` could
not be independently hashed or inspected here. No vendor partition was
repacked.

## Fastboot command and first-boot checklist

The exact command for a later, separately authorized flash is:

```sh
fastboot flash boot /home/bruce/kernel_build/fx3_device_analysis/review-wifi-20261205/boot-stage13-wifi-1.img
```

Do not interpret this command as executed; this task performed no fastboot or
device operation. After an authorized boot, check in one captured run:

1. `uname -r`; confirm all nine `/data/local/tmp/fx3mods/*.ko` insertions,
   then preserve the first CNSS/firmware error if any.
2. Confirm `wlan0` (or the platform's WiFi interface), `dumpsys wifi`, a scan,
   association, DHCP address, and `adb connect <device-ip>:5555`.
3. Repeat the known touch interaction and audio playback checks; confirm
   Synaptics S3908 touch and the `kona-mtp-snd-card` audio path still work.

`validation.json`, `abi-check.txt`, the kernel/platform/qcacld build logs, and
`SHA256SUMS` contain the supporting readback and ABI evidence.
