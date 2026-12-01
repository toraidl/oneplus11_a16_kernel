# E5c display Stage C: build record

Offline only. No device, adb/fastboot, flash, module install or device write.
The r38 tree, vendor trees and the main repo were only read; nothing was committed.

## Inputs (pinned by SHA-256 in the scripts)

| Input | SHA-256 | Source |
|---|---|---|
| Base DTB `dtb-v3e-qos.dtb` | `f7686af1…` | `../phase2-ufs-qos-20261130/candidate/` |
| Stock DTBO entry `dtbo.0` (only entry, `qcom,kona-mtp`) | `568bfdda…` | `../dtbo/` (used only to simulate the bootloader merge) |
| Kernel `Image-r47m` (#8, 5.15.197) | `e1b813fd…` | `../review-r47m-qseecomd-20261202/` |
| Stage B 69-module initramfs | `aff94d92…` | `../review-r47msg-display-stageb-20261202/initramfs-e5c.cpio.gz` |
| r38 cmdline | `737a83ca…` (498 B) | `../review-dwc3-iommu-sol-20261201/r38-build/cmdline.txt` |
| Header reference `r47m-sg.img` | — | `../review-r47m-qseecomd-20261202/` |
| `dtc`, `ufdt_apply_overlay` | DTC 1.6.0-Android-build | `oneplus11_a16/kernel_platform/build/kernel/build-tools/path/linux-x86/` |

## How the runtime DT is produced

ABL loads the boot image's DTB and then applies the device's own stock `dtbo`
partition to it with libufdt. Boot header v2 has no DTBO slot for normal boot,
so the only patch layer that can be shipped without flashing is the **base DTB**.

1. `tools/build-dtb.sh` decompiles the pinned base DTB with the pinned `dtc`.
   It recompiles that DTS without edits and asserts the result is
   **byte-identical** to `f7686af1` (logged in `verification.txt`).
2. It applies `patches/0001-base-dtb-display-gpu-bindings.dts.patch` and compiles
   `dt/dtb-e5c-display.dtb` (`9bb1f2e6…`, 574,911 B).
3. It simulates the bootloader by running `ufdt_apply_overlay` against the stock
   `dtbo.0` for both the original and the patched base. The outputs are
   `work/effective-orig.dtb` and `dt/effective-e5c.dtb`/`.dts`.
4. `tools/dt-gate.py` checks the following:
   - The semantic base→patched diff is exactly the 19 reviewed edits.
   - The FDT header and memreserve fields are unchanged.
   - Node order is unchanged.
   - The only new phandle is 0x66c, which was previously free. The max phandle
     stays 0x704, so the stock DTBO is rebased exactly as before.
   - The merged diff equals the base diff, so the DTBO overrides none of the edits.
   - Every changed clock specifier resolves to the intended object. This is
     checked by ELF-decoding the clock tables of the shipped
     `gcc-sm8250.ko`/`dispcc-sm8250.ko`/`gpucc-sm8250.ko`, not the headers.
   - Every interconnect specifier resolves to the intended provider and node ID.

The previous note that "a dtc-recompiled DTB hangs" does not apply to dtc
itself. With this dtc the full dtb→dts→dtb round trip is byte-identical. The
DTB that hung (`3dd4e998`) had a semantic change: `/firmware/qcom_scm` was
renamed and disabled, which removed SCM. The qcom-scm/qseecom node is untouched here.

## msm_drm rebuild (required by binding, not optional)

Three binding gaps live in **DTBO-owned** properties or in driver logic, so no
base-DTB edit can fix them (see REPORT.md §2). The fix is
`patches/0002-msm_drm-kona-legacy-dt-binding-compat.patch`, applied to a copy of
the Stage B source in `src/display-drivers`. It touches 4 files, +25/−7 lines.

```bash
# same command line as Stage B (build-drm.sh == Stage B build.sh), private O= copy
VENDOR_KBUILD=1 ./build-drm.sh drm > logs/drm.log 2>&1   # rc 0, 0 warnings
cp src/display-drivers/msm/msm_drm.ko msm_drm.ko          # 0a608d6c…, 39,786,896 B
```

The toolchain and flags are the same as Stage B: Clang/LLD 14.0.7, ThinLTO,
CFI, the forced `gki_konadispconf.h`, OPLUS display off, and DP off. The module
keeps the 960-byte `__this_module`, the Stage A/SG vermagic and the same
`depends`.

The Stage B **packaged** `msm_drm.ko` (`d72cc0c0`) was built at 01:45. That is
before Codex's own `sde_kms.c` cont-splash fallback (01:48), so the shipped E5c
lacked that fallback. This rebuild includes it, which accounts for the only
import delta: `+of_machine_is_compatible`, 4765 → 4766 version entries, CRC-matched.

## Packaging

`./package.sh` is idempotent and removes only its own outputs. It runs these
steps in order:

1. `build-dtb.sh`.
2. `edit-initramfs.py`, which replaces only `lib/modules/5.15/msm_drm.ko` in the
   Stage B initramfs. All other records stay byte-identical: 93 entries, the
   same order, and the same `modules.load/dep/alias/softdep`.
3. `pack_boot.py`, with the r47m Image, the new initramfs, the patched DTB and
   the r38 cmdline.
4. `tools/verify-boot.py`, a local copy of the Stage-SG tool. Its only change is
   that the `dtb_size` header field at 1648 may also differ from `r47m-sg.img`.
5. `tools/ramdisk-readback.py`.
6. `offline-gate.py`.
7. `dt-gate.py`.

## Outputs

| File | SHA-256 |
|---|---|
| `E5c-display-dt.img` (78,974,976 B) | `6f5e6a8c06fc118ac95563960b98e2543c4a42faf5222e3a2d383170ea2bf203` |
| `dt/dtb-e5c-display.dtb` | `9bb1f2e6299c3119dc7a3cfe65b6a8dd5f0d97fb7c26f7cc8c73d72b2078c77e` |
| `initramfs-e5c-display.cpio.gz` | `7d14ed96ddb3fd359f74c4c6ac024f1db40990f286e83393dff438291e95dca7` |
| `msm_drm.ko` | `0a608d6c8136edb0406f1112d98e830fd6597176199a1c7cb0f70f8836478895` |

`work/vendor-out` (1.1 GB) and `src/` are private copies kept so the build can
be reproduced. They are not part of the evidence set.
