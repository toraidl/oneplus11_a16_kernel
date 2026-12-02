# Initramfs sanitization and public-package allowlist

Scope: E5s 5.15 boot cohort (`review-e5s-sol-splash-20261202`), ramdisk
`work/initramfs-e5s.cpio.gz`, sha256
`5f8a0a24cae2a8bd62d82aac749c13034932e6918623f7088dc8746dd419e533`.
The cohort `SHA256SUMS` also lists the E5s image as
`b8ff75f0d6db31934195842761e5dacbfb09628d6c66c6d341383bff32a02b12`;
both hashes were recomputed. The two replaced module hashes
(`2b340cbf...` for `msm_drm.ko`, `e4d0216d...` for `arm_smmu.ko`) match
the cohort manifest and the ledger.
Read-only analysis. The archive was extracted only into a private
`0700` temporary directory; no member bytes are copied into this
report or the repository.

## 1. Archive census

| Measure | Value |
|---|---|
| newc records incl. `TRAILER!!!` | 93 |
| filesystem members incl. `.` root | 92 |
| payload objects (excluding root) | 91 |
| regular files | 82 |
| directories | 10 (incl. root) |
| symlinks / device nodes / fifos | 0 / 0 / 0 |
| kernel modules (`*.ko`) | 69 |
| non-module regular files | 13 |
| firmware blobs in archive | 0 |

The task brief's "93 members" is the raw newc record count; the
`TRAILER!!!` record is not a filesystem member. The ledger has one row
per filesystem member (92 rows), with the trailer excluded.

The base E5c/E5d ramdisk
`review-r47msg-display-stagec-20261202/initramfs-e5c-display.cpio.gz`
hashes to `7d14ed96ddb3fd359f74c4c6ac024f1db40990f286e83393dff438291e95dca7`.
A byte comparison of all 82 regular files shows exactly two changes:

- `lib/modules/5.15/msm_drm.ko`
- `lib/modules/5.15/arm_smmu.ko`

All other 80 files are byte-identical. Therefore all 67 other modules,
both helper binaries, the stock init, both fstab files, the AVB keys and
the five module-metadata files are inherited unchanged from the E5c/E5d
base. No helper, script or configuration was rebuilt for E5s.

## 2. Member classes

### 2.1 Kernel modules — 69 files, quarantine all binaries

All 69 modules carry a GPL-family `MODULE_LICENSE` tag: 63 single
`GPL v2`, 2 duplicate `GPL v2` entries, 3 `GPL`, and `msm_drm.ko` carries
both `GPL` and `GPL v2`. A module tag is a kernel-loader declaration,
not proof of copyright ownership or redistribution rights. No module
contains a per-file copyright/NOTICE block that can be extracted from
the binary.

Origin evidence:

| Group | Count | Origin |
|---|---|---|
| `msm_drm.ko` | 1 | E5s build from `src/display-drivers/msm`; copied vendor display tree; no pinned upstream commit |
| `arm_smmu.ko` | 1 | E5s build from `arm_smmu-breadcrumb-20261129`; controlled anchor `c3cc9765f61c1d43b024abc9d521ec7fe5950be8` |
| all other modules | 67 | inherited unchanged from E5c/E5d base; exact source commit **unmapped** |

Disposition: **QUARANTINE_BINARY** for all 69. Do not publish any `.ko`
until each module has a source origin, per-file license/copyright
ledger and a corresponding-source path. The two E5s modules additionally
need their exact dirty build trees reconstructed (see M1-INVENTORY.md).

### 2.2 Stock/vendor material — exclude

| Path | Size | Why excluded |
|---|---:|---|
| `init.stock` | 2,263,824 | Stock/AOSP-derived Android init; stripped ELF; ELF note reports Android 30; OPPO build; no NOTICE; exact source/revision unknown |
| `fstab.qcom` | 11,129 | Qualcomm/Linux Foundation stock-derived fstab; embedded BSD-3-Clause-style notice; device mount layout |
| `oplus.fstab` | 5,069 | OPPO proprietary fstab; no license; contains an individual engineer name/email and OPPO mount layout — personal data |
| `avb/q-gsi.avbpubkey` | 1,032 | AOSP GSI test AVB **public** key (q); no notice; provenance presumed |
| `avb/r-gsi.avbpubkey` | 1,032 | AOSP GSI test AVB **public** key (r) |
| `avb/s-gsi.avbpubkey` | 1,032 | AOSP GSI test AVB **public** key (s) |

The three AVB blobs are 4096-bit public verification keys (`00 00 10 00`
length header), not secrets. They are excluded for provenance and to
avoid implying AOSP/Google endorsement, not because they are
confidential. `init.stock` and `fstab.qcom` are stock bytes and cannot be
redistributed without OEM/AOSP clearance.

### 2.3 Project helper binaries — private lab only

`init` (18,168 bytes) and `fx3-early-adb` (2,199,304 bytes) are original
project C, not AOSP binaries:

- `init` is built from
  `review-adbd-exit-opus-20261201/r46/init-r46.c` (symbol evidence:
  `init-r46.c`); it execs `/fx3-early-adb`, then `/init.stock`,
  and contains the reserve5/kmsg logger. Android clang 19.0.1 producer
  string; static NDK bionic libc code is included. **PRIVATE_LAB_ONLY.**
- `fx3-early-adb` is built, per `build-helper.sh`, from
  `review-e5b-20261202/src/helper/early-adb-e5b.c` plus
  `collector-r46.h`; NDK r28c; it configures the UDC/gadget, writes the
  ADB authorization line, then execs stock `/apex/com.android.adbd/bin/adbd`.
  No AOSP adb implementation is linked (no `adb_*`/`Adb*` symbols), but the
  static binary does include AOSP bionic property-parser code
  (`android::properties::*`), NDK libc++ and compiler-rt/scudo runtime
  portions. Those notices must accompany any future binary publication;
  the binary is private today.
  **PRIVATE_TRUST_BEARING** because it embeds the lab ADB **public**
  authorization line in a 716-byte `fx3_host_key` object. No PEM
  private-key markers, no `adbkey` strings and no private key were found
  in the binary. The key-generation path consumes only `adbkey.pub` and
  validates the RSA public-key parameters; `build-helper.sh` then consumes
  the generated public line. The private half remains on the lab
  host and was not in the archive.

Both binaries are lab control artifacts: early root, fixed lab trust and
stock-init handover. They are not production components and are not
public-allowlisted.

### 2.4 Module metadata — regenerate

`lib/modules/5.15/{modules.alias,modules.dep,modules.load,modules.options,modules.softdep}`
are generated data, byte-identical to the base. They reveal the module
set and diagnostic options but contain no secrets. Do not ship them as
source; regenerate from the final module cohort with `depmod` and the
packaging tool. `modules.options` contains lab diagnostic parameters
(e.g. `fx3_shmbridge_nodt=1`) and must not become a production default.

### 2.5 Directories

`sys`, `dev`, `proc`, `mnt`, `debug_ramdisk`, `avb`, `lib`,
`lib/modules`, `lib/modules/5.15` and the root `.` are empty structural
entries. Recreate them in packaging; no bytes to publish.

## 3. Sensitive-material handling

| Material | Location in this cohort | Handling |
|---|---|---|
| Lab ADB **public** authorization line (`fx3_host_key`, 716 bytes including NUL) | `fx3-early-adb` `.rodata` | Keep binary private. Do not publish the line, its base64 text, or a key fingerprint. If helper source is ever published, delete `#include "host-key.h"` and generate the line at build time from an operator-supplied `adbkey.pub`. |
| ADB private key / `adbkey` pairs | Not present in the ramdisk | Remains external. Never place in source, build args, logs or reports. |
| Engineer name/email | `oplus.fstab` comment | Personal data. Exclude file; redact if quoted. |
| Device serial/IMEI/MAC/IP values | None observed in text members | `fx3-early-adb` references the property name `ro.serialno` but embeds no value. Runtime collectors may print identity; those outputs are private evidence under D3. |
| AVB public keys | `avb/*.avbpubkey` | Public verification material, not secret; still excluded from the release. |
| Stock binaries/config | `init.stock`, `fstab.qcom` | Not redistributable without provenance/clearance. |

Marker scan result: no `BEGIN ... PRIVATE KEY`, `PuTTY-User-Key-File`,
`adbkey` or `ANDROID_AUTH` strings in any extracted member. This is a
marker scan only; it is not proof that no secret exists in 69 large
module binaries or the stripped stock init. See GAPS.md G14.

The SHA-256 in the ledger is the whole-member artifact hash used for
identity and integrity; it is not a key fingerprint and does not encode
the `fx3_host_key` value.

## 4. Public allowlist

### 4.1 Binary members approved for public redistribution: none

**0 of 82 regular files** are approved as public binary payload. This
includes all 69 modules, both helper binaries, `init.stock`, both fstab
files, the three AVB keys and the five metadata files.

### 4.2 Source-level allowlist (future public source package)

These are not ramdisk members; they are the source/tooling that may be
staged after cleanup. “Eligible” means eligible for review, not approved
today.

| Source | Proposed license | Conditions before staging |
|---|---|---|
| `phase2-ufs-e4-20261130/tools/pack_boot.py` | Apache-2.0 | Add SPDX/copyright; document the PEDM00 header constants as profile input; no third-party code |
| `review-r47-qseecom-module-20261201/tools/edit-initramfs.py` | Apache-2.0 | Add SPDX/copyright; keep newc format code original |
| `review-e5s-sol-splash-20261202/scripts/verify-boot.py` | Apache-2.0 | Add SPDX/copyright; remove stage-specific comments if generalized |
| `review-r47-qseecom-module-20261201/tools/offline-gate.py` | Apache-2.0 | Add SPDX/copyright; replace hardcoded `LLVM` path with `--llvm-bin`; keep `llvm-nm` as an external build tool |
| `scripts/package.sh` (rewritten) | Apache-2.0 | Remove absolute workspace paths, lab hashes, runner assumptions and one-shot names; take all inputs as arguments |
| `build-drm.sh` (rewritten) | Apache-2.0 | Remove absolute workspace paths; document exact kernel/source inputs; no private symvers paths |
| `init-r46.c`, `early-adb-e5b.c`, `collector-r46.h` | Apache-2.0 **hold** | Security review first; remove key include; replace lab trust with an operator-supplied key at build time; do not ship early-root behavior in production |

Documentation authored by the project is CC-BY-4.0 per D2. Kernel,
module and board-DT source remain under their existing GPL terms; no
relicensing.

### 4.3 Exclusion list

Exclude from every public source, binary, package or evidence export:

- `lib/modules/5.15/*.ko` — all 69 module binaries.
- `lib/modules/5.15/modules.{alias,dep,load,options,softdep}` — generated metadata.
- `init`, `init.stock`, `fx3-early-adb` — lab/stock binaries.
- `fstab.qcom`, `oplus.fstab` — stock/OEM configuration, personal data.
- `avb/*.avbpubkey` — stock/AOSP key material (public keys, still excluded).
- Any file containing `fx3_host_key`, `host-key.h`, `adbkey`, `adbkey.pub`, PEM/SSH/GPG/signing keys or generated key headers.
- `package.sh` and `build-drm.sh` **as currently written** (private paths).
- `run-e5s-workstation.sh`, `ALLOW_RUN`, test plans, run logs, dmesg, identity traces, reserve5 images, payload readback and offline-gate outputs.
- The private extraction directory and all raw `.cpio.gz`/`.img` files.

## 5. Future public ramdisk/package recipe

A public release must not be assembled by stripping a stock ramdisk. It
must be built from separately obtained, lawful inputs:

1. User supplies their own stock boot/ramdisk (or extracts from their
   device). The project ships no stock bytes and no downloader for
   proprietary partitions.
2. Kernel `Image`, DTB and modules are built from the published source,
   exact config and pinned toolchain; module source is mapped per module.
3. `modules.load`, `modules.options`, `modules.dep`, `modules.alias` and
   `modules.softdep` are regenerated from that build; production options
   contain no `fx3_*` diagnostic parameters.
4. If a redistributable ramdisk is ever required, use AOSP-built
   `init`/`adbd` with their NOTICE files, or document local extraction.
   Do not ship `init.stock`.
5. No ADB trust material is embedded. The operator injects their own
   public key locally; the private key never enters the build.
6. Run the ledger check, key-pattern scan, allowlist manifest and
   two-person review before packaging. The packager must fail closed on
   an unexpected member.

## 6. Verification performed

- `gzip -t` and cpio extraction succeeded; 93 newc records, 92 members.
- SHA-256 computed for all 82 regular files (see ledger).
- Base comparison: only `msm_drm.ko` and `arm_smmu.ko` differ; 80 files
  identical.
- `modinfo` license/author extracted for all 69 modules.
- `readelf`/`file`/`nm` used for ELF type, producer strings, and helper
  symbol/key-object inspection.
- Marker scan for private-key/PEM/adbkey strings across all members.
- No device, build, network or write to existing files was performed.
