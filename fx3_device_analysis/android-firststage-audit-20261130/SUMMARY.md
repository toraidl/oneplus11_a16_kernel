# Android first-stage static audit — cross-line summary

Date: 2026-11-30  
Inputs: `android-firststage-inputs-20261130/` (98 files hash-pinned)  
Nature: static gap matrix; **not** a boot candidate and not a device validation.

## Line status

| line | model | output | status |
|---|---|---|---|
| vendor ABI | SWE-2.1 MAX | `vendor-abi/module-matrix.tsv`, `vendor-modules-extracted.json` | matrix complete; no prose report yet |
| SELinux | Luna MAX | `selinux/report.md`, `selinux/gap-matrix.md` | complete |
| init/fstab | DeepSeek V4.1 Flash | `init-fstab/report.md`, `init-fstab/gap-matrix.md` | complete |
| kernel config | GLM-5.3 (2 attempts, no files) | `kernel-config/config-gap.tsv/json`, `report.md` | main-thread deterministic fallback |

GLM-5.3 produced no files in two attempts; the config matrix below is therefore
main-thread output, not a GLM deliverable. This is recorded rather than hidden.

## P0 — UFS/first-stage

### P0.1 UFS DT/DTBO is confirmed okay at runtime (not a blocker)

The base DTB `phase2-icc-r4p-20261130/candidate/dtb-v3e.dtb`
(SHA256 `49a1b51a…`) has UFS disabled:

```
/soc/ufshc@1d84000      status = "disabled"
/soc/ufsphy_mem@1d87000 status = "disabled"
```

The stock `images/dtbo.img` PEDM00 overlay (`oplus,dtsi_no=0x4e5d`)
fragment@63/64 enable UFS and add supplies; the custom DTB retains
`ufshc_mem`, `ufsphy_mem`, `ufs_phy_gdsc` labels. A read-only R4P boot
confirmed the bootloader applies the overlay:

```
live /soc/ufshc@1d84000/status      = ok
live /soc/ufsphy_mem@1d87000/status = ok
```

**CONFIRMED:** the base node is disabled, but the runtime DT is enabled by
the stock DTBO. Do not blindly edit the base DTB or merge a duplicate
overlay. Keep the stock DTBO and re-check live status on every future
image. The actual UFS P0 is module packaging/ramdisk, not DT status.

### P0.2 UFS module chain: resolved for block enumeration

Merged kona config (`out/kona-thinlto/msm-kernel/.config`, SHA256
`1be9c51b…`) has UFS host/PHY/crypto as modules.  The chain was rebuilt
against the controlled kernel (531 imports, 0 mismatch), packaged into
`phase2-ufs-firststage`, and after correcting the custom DTB's 4.19 GCC
clock IDs, UFS enumerated on hardware:

```
ufshcd-qcom 1d84000.ufshc -> scsi host0
sda 126 GB: sda1..sda11
sdb/sdc/sdd/sde/sdf LUNs attached
```

So UFS module packaging is no longer a P0.  The remaining first-stage P0 is
metadata/super/AVB mount and switch_root, which is not yet tested.  UFS bus
vote/QoS -22 (legacy msm-bus vs 5.15 ICC) is P1.

### P0.3 First-stage ramdisk: stock one is available; candidate lacks it

**Correction:** this device has no usable vendor_boot.  The boot image is
header v2, and the stock first-stage ramdisk was already unpacked locally:
`boot-unpack/ramdisk` (SHA256 `9a1c9875…`), with Android `init` 2.26 MB,
`/fstab.qcom` (`00fd600f…`), `/oplus.fstab` and `/avb/{q,r,s}-gsi.avbpubkey`.
The current 175 KB custom init cpio has none of these, so it structurally
cannot do first-stage mount/AVB.

E1 read-only uevent collection now maps the real partitions:

```
sda7 = metadata      sda10 = super       sda11 = userdata
sde11 = boot         sde16 = vbmeta_system
sde17 = vbmeta_vendor sde18 = vbmeta      sde19 = dtbo
```

So the names exist; the remaining work is content verification (super LP
metadata, metadata ext4, vbmeta `AVB0` descriptors) and E4: combine the
stock ramdisk's init/fstab/AVB with the UFS clockfix image.  Until E4,
first-stage mount/switch_root remains UNKNOWN.  The old claim that the
ramdisk must be "frozen" is superseded by
`review-ufs-avb-20261130/E1-PARTNAME-RESULT.md`.

## P1 — userspace/vendor gaps

- **Vendor ABI:** all 41 stock vendor `.ko` are 4.19.157 with module_layout
  `0xd17e7f2f`; target is 5.15.197 with `0x0222dd63`. All 41 are
  `NOT_LOADABLE_VERMAGIC_MISMATCH`; 0 are required for first-stage. They are
  P2/P3/P4 second-stage audio/WLAN/rmnet/diagnostics modules and must be
  rebuilt against 5.15 if stock Android userspace is kept. UFS is built into
  stock, so it is not in this vendor module set.
  **Correction:** the vendor report's first P0 used the GKI-only
  `dist-kernel.config`; the actual merged kona config has UFS host/PHY,
  clock, pinctrl, SPMI, MFD, RPMH and SDHCI as modules. Remaining real config
  questions are `REGULATOR_QCOM_SPMI`, GENI I2C/SPI and QMP/QUSB2 (not UFS),
  to be checked against actual consumers. See
  `vendor-abi/CONFIG-BASELINE-CORRECTION.md`.
- **ION:** stock `CONFIG_ION=y`; merged 5.15 has no ION, but
  `CONFIG_QCOM_DMABUF_HEAPS=m` and `QCOM_DMABUF_HEAPS_SYSTEM=y`. Stock
  `debug.c2.use_dmabufheaps=0` means at least codec2 used ION; verify
  gralloc/codec2 before switching.
- **zram/zsmalloc:** merged 5.15 has `# CONFIG_ZSMALLOC is not set` and no
  ZRAM; stock has both. This is a userspace memory/swap gap, not first-stage.
- **f2fs:** `/data` fstab uses `checkpoint=fs`, `fscompress`,
  `reservedsize=128M`; 5.15 f2fs source has no such tokens. Confirm whether
  stock fs_mgr filters them before changing the kernel.
- **SELinux:** policy API 30.0 has Android 17 mapping; kernel 5.15 does not
  change the CIL ABI. Specific static gaps: fstab `spunvm_file` vs vendor
  `vendor_spunvm_file`; `vendor-qti-testscripts` domain/type absent from
  frozen CIL. Full merged policy and first-stage init are not frozen.
- **vendor hooks:** merged 5.15 enables `ANDROID_VENDOR_HOOKS`; stock does
  not. Cross-check any needed hook symbols with the rebuilt vendor modules.

## P2/P3

- schedtune `/dev/stune` absent; rc writes will fail silently.
- serial console driver is a module without console; early serial log lost.
- vendor UFS feature/turbo-write symbols absent; confirm userspace need.
- DT `android,fstab` vendor entry conflicts with `fstab.qcom`; my_aimodel
  missing from fstab; A17 init support for `--early/--late` and `loop@`
  remains unverified.

## Corrected config baseline

`configs/dist-kernel.config` is GKI-only and lacks UFS. **Do not use it as
the boot baseline.** Use the merged kona config:

`oneplus11_a16/kernel_platform/out/kona-thinlto/msm-kernel/.config`
SHA256 `1be9c51b559fc69d0110954ddebfc6e0996b2ea74f973a3754538c4d16212ec1`.

## Recommended order

1. **Keep the stock DTBO**: live UFS status is already `ok`; record it on
   every image and do not merge a duplicate overlay.
2. **UFS packaging**: the controlled module chain and clockfix DTB are
   validated to enumerate storage; use the stock ramdisk's Android `init`,
   `/fstab.qcom`, `/oplus.fstab` and `/avb/*` rather than the 175 KB custom
   init for mount tests; freeze ueventd/device-node rules.
3. **E2/E3/E4**: read super LP metadata (sda10), metadata ext4 (sda7) and
   vbmeta descriptors (sde16/17/18); then combine the stock ramdisk with
   the UFS clockfix image for the first-stage mount/switch_root test.
4. **Userspace**: ION/dma-heaps, zram, f2fs params, vendor module rebuild.
5. **SELinux/init**: fix spunvm context and `vendor-qti-testscripts` only
   after the real merged policy/rc set is frozen; never disable SELinux.

## Limits

- No device boot, partition write or image flash was performed for this audit.
- Static audit ≠ boot validation; all mount/AVB/policy-load behavior remains
  HYPOTHESIS/UNKNOWN until a UFS-capable image is booted and logged.
