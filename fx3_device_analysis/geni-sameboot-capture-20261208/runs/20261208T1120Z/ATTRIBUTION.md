# Same-boot image attribution — run 20261208T1120Z

**DEVICE_VERIFIED** — The capture ran on boot ID `3238efde-3f2f-4ad1-9b94-38e40b3e8e54`,
serial `7f95dee9`, PEDM00 / OP4E5D, slot `aonly`, Enforcing, boot_completed=1.

**The running boot is boot-45, not boot-28.** The collector pins boot-28 as its
baseline, so its own attestation path reports "image attribution unverified".
That gap is correct and is preserved. This file records the actual measurement
instead of substituting the pinned reference.

## Measurement (read-only, root, no writes)

The boot and dtbo partitions were read once, read-only, to host files:

```sh
adb -s 7f95dee9 exec-out su -c 'dd if=/dev/block/sde11 bs=1M 2>/dev/null' > boot.part
adb -s 7f95dee9 exec-out su -c 'dd if=/dev/block/sde19 bs=1M 2>/dev/null' > dtbo.part
```

`/dev/block/by-name/boot -> /dev/block/sde11` (100,663,296 B),
`/dev/block/by-name/dtbo -> /dev/block/sde19` (25,165,824 B).

| Datum | Value | Status |
| --- | --- | --- |
| boot partition, whole | `a82496364775811d2a98ee37465dc8827f3cbaeb760029d2b9faf2a36fa84fa8` | DEVICE_VERIFIED |
| boot partition, first 90,685,440 B | `786725219b4786857e9026450c20967a24acc606722fe5898d00fabaafd7a5f2` | DEVICE_VERIFIED |
| boot-28 image file (pinned baseline) | `802db247a7b23a16d6d40e386b0aad2a139d076d7ba402e0514ef45619b3857d` | SOURCE_VERIFIED |
| boot-45 image file | `boot-integrated-45-res-guard-refresh.img`, 91,033,600 B | SOURCE_VERIFIED |
| dtbo partition | `6bee2bd77ef98ac154fa26c6415605985270b804f3a8803e5b1a58ed29169f99` | DEVICE_VERIFIED |
| pinned DTBO (stock overlay rebuilt to partition size) | `6bee2bd77ef98ac154fa26c6415605985270b804f3a8803e5b1a58ed29169f99` | SOURCE_VERIFIED |

**Identification method.** Every `.img` under `fx3_device_analysis/` with size in
(50 MB, 100,663,296 B] was compared byte-for-byte with the live partition prefix
of its own length: 71 candidates, exactly one match,
`bringup-20261207/display-60hz-garble/boot45-res-guard-refresh/boot-integrated-45-res-guard-refresh.img`.
The dtbo partition hash equals the pinned reconstruction exactly, so the DTBO
identity is closed for this boot.

Note on the partition tail: the boot partition is 100,663,296 B but the flashed
image is 91,033,600 B. `fastboot` writes only the image bytes, so bytes past the
image are residue from an earlier, larger image and are **not** part of the
running image. The prefix comparison above is therefore the meaningful test.

## Why this transfers to the boot-28 baseline

| Item | boot-28 | boot-45 | Consequence |
| --- | --- | --- | --- |
| Kernel payload (first 42,023,424 B after the 4096 B header) | `6f1c834c48037d43175b3632437ddc2bf80ec042d2c0438ba2fa2c5cad2247f5` | same `6f1c834c…` | **Byte-identical kernel Image** |
| Ramdisk | `712130a6523729d519a2ac1275b2f3ceb7d7617fbc346d349cc7d256639d7e67` | `5b9e9aab926e5e66158ccbc07351fffe2a2ef9e6cc8f42a998e9fedc35104f88` | differs: display modules only (boot-45 adds the S6E3HC3 modeset work) |
| boot image size | 90,685,440 B | 91,033,600 B | ramdisk growth |

`i2c-qcom-geni` is **built in**, not a module: the live `/proc/modules` from the P
arm lists `msm_geni_serial` but no `i2c_qcom_geni`. The GENI I2C driver, the SPMI
PMIC stack and the SMB5 main module therefore come from the kernel payload,
which is bit-identical in boot-28 and boot-45.

**SOURCE_VERIFIED** — hash equality of the kernel payload (measured above).
**INFERRED** — behavioural equivalence for this gate: the capture evidences
driver behaviour that lives in identical kernel bytes; the differing ramdisk
cohort is display-only. This is an inference about the ramdisk cohort, not a
measured equality, and it is the reason the collector's own attestation gap is
left open rather than explained away.

## What remains unattributed

* `vendor.img` identity was not measured in this run (a multi-GB read was not
  justified for the GENI gate). Vendor identity stays **UNVERIFIED**.
* No load record ties the boot partition bytes to a specific flash command; the
  prefix match establishes identity, not provenance.
* Kernel boot start is missing from the dmesg ring (4 MB ring already rotated),
  so early probe ordering is outside this capture.
