# Gaps and blockers — M1 initramfs/toolchain inventory

Status: **M1 remains OPEN.** Nothing in this package authorizes a
repository, release, binary publication or device operation. Severity is
relative to a future public source/binary release.

## Blockers

### G01 — 67 inherited module binaries have no source mapping
**Evidence.** E5s differs from the E5c/E5d base only in `msm_drm.ko` and
`arm_smmu.ko`; the other 67 modules are byte-identical to the base.
`modinfo` gives a GPL-family tag and, for some, an author string, but no
source commit, per-file copyright or build record. M1-INVENTORY.md
already records that the 69-module cohort's individual source/license is
not inventoried.
**Impact.** No corresponding source for GPL modules; a binary release
would fail GPL §3 and the project's own source-first rule. A tag is not a
rights clearance.
**Action.** Map every `.ko` to its source project/commit, config,
`Module.symvers`, build log and per-file license. Rebuild the cohort from
clean source; quarantine any binary that cannot be mapped.

### G02 — `msm_drm.ko` source is a copied, unpinned vendor tree
**Evidence.** Built from `src/display-drivers/msm`; the tree contains
generated object/module metadata and a copied vendor display source. No
pinned upstream commit or file-level license ledger accompanies it.
E5s patches 0002–0009b affect the output.
**Impact.** The largest module (39.8 MB) cannot be published as a binary
or source import until origin and ownership are fixed.
**Action.** Import an origin-pinned clean source snapshot; keep only
reviewed P-candidate patches; do not stage `.ko`, `.o`, `.symversions`,
generated `.mod.c` or debug output.

### G03 — `arm_smmu.ko` is a bring-up experiment
**Evidence.** Built from `arm_smmu-breadcrumb-20261129` at controlled
anchor `c3cc9765f61c1d43b024abc9d521ec7fe5950be8`; E5s changes 0001 and
0009a implement firmware SMR/S2CR handoff and splash direct-map
reservation.
**Impact.** Board/boot-state-sensitive; not production code and not a
release binary.
**Action.** Keep the clean upstream implementation plus exact patch
provenance private; require independent IOMMU/security review before
promotion.

### G04 — `init.stock` has no source/revision provenance
**Evidence.** Stripped AArch64 ELF, ELF note reports Android 30, build ID
`1e3445cdb85ef91b679b3fbcac382e32`, OPPO build, no NOTICE.
**Impact.** Stock init bytes cannot be redistributed; a public ramdisk
cannot simply reuse them.
**Action.** Document local extraction from the user's own device only; for
a redistributable ramdisk use AOSP-built init/adbd with notices, or ship
no ramdisk.

### G05 — `fx3-early-adb` embeds lab ADB trust and early-root behavior
**Evidence.** `fx3_host_key` is a 716-byte public ADB authorization line
in `.rodata`; source includes `host-key.h`. No private key/PEM was found.
The helper writes `/data/misc/adb/adb_keys`, configures the UDC/gadget,
sets `u:r:adbd:s0`, and execs stock `adbd`. It is lab-only.
**Impact.** Publishing the binary leaks the lab host authorization line
and exposes an early-root/trust-injection path. The private half is not in
the archive, so this is not a private-key disclosure, but it is still
sensitive operational material.
**Action.** Keep binary and `host-key.h` private. If source is ever
published, remove the key include and inject an operator-supplied
`adbkey.pub` at build time. Rotate the lab key if the binary left custody.
Never publish the key line, its base64 text or a key fingerprint.

## High

### G06 — `oplus.fstab` contains personal data
**Evidence.** The file contains an individual engineer name/email and an
OPPO mount layout. No license.
**Impact.** Privacy and provenance issue.
**Action.** Exclude; redact personal data if any excerpt is used. Do not
stage the file.

### G07 — AVB key provenance is presumed
**Evidence.** `avb/{q,r,s}-gsi.avbpubkey` are 1,032-byte AVB public key
blobs with a 4096-bit length header; filenames and contents are consistent
with AOSP GSI test keys, but no notice or source reference is embedded.
**Impact.** Public keys are not secret, but redistribution could imply
AOSP/Google endorsement and lacks provenance.
**Action.** Exclude from the release. If ever needed, fetch the exact
AOSP test-key source at a pinned revision and record the notice.

### G08 — dtc prebuilt has no bundled notice and a restricted metadata flag
**Evidence.** `dtc` 1.6.0-Android-build is GPL-2.0-or-later (source
headers); `libfdt` is GPL-2.0-or-later OR BSD-2-Clause. The prebuilt tree
has no `NOTICE`/`COPYING`. The source `external/dtc/METADATA` says
`license_type: RESTRICTED`. The prebuilt manifest pins `external/dtc`
`f500e27127cc8f2e9345fceedf2cef604eb38c9d`; the only local source
checkout is `7d93a906f90ff0613866b167871a5bbba47ed320`, so the local tree
cannot be assumed to be the binary source.
**Impact.** GPL source obligation and notice path are unresolved; the
binary-to-source link is not verified.
**Action.** Prefer external prerequisite, not redistribution. If
mirroring, ship the GPL text, dtc copyright, exact corresponding source
for the manifest-pinned revision and a §3 mechanism; record the libfdt
license election. Do not treat the local checkout as the binary source
without verification.

### G09 — libufdt has no local source or notice
**Evidence.** `ufdt_apply_overlay` is built from AOSP
`platform/system/libufdt` pinned at
`7d17937247d20a948e3d395c921fc00e67783bdd`; no local checkout or NOTICE;
the prebuilt statically contains libfdt.
**Impact.** Apache-2.0 notice and libfdt BSD notice are missing from any
mirror; the Apache claim is upstream-canonical, not locally verified.
**Action.** Fetch the pinned libufdt source/NOTICE; include Apache-2.0 and
libfdt BSD-2-Clause if redistributing; otherwise list as an external
build tool.

### G10 — Helper toolchain is not pinned in the release tree
**Evidence.** `init` and `fx3-early-adb` were built with NDK r28c
(28.2.13676358, clang 19.0.1, based on r530567e), not the kernel
toolchain clang-r450784e (14.0.7). `build-helper.sh` hardcodes a private
NDK path. `fx3-early-adb` also contains an additional clang 20.0.0 producer
string whose source object is unidentified, and statically includes AOSP
bionic property-parser symbols, NDK libc++ and compiler-rt/scudo runtime
code.
**Impact.** The helper binaries cannot be reproduced from the public
toolchain inventory; a public helper source release would have an
unpinned build environment and missing AOSP/NDK notices.
**Action.** Pin NDK version and hashes in `inputs.lock.json`; record the
exact helper compile command; publish only source, not binaries; resolve
the second producer string; include AOSP bionic/libbase and NDK notices if
a helper binary is ever published.

## Medium

### G11 — Scripts lack SPDX/copyright and path hygiene
**Evidence.** `pack_boot.py`, `edit-initramfs.py`, `verify-boot.py`,
`offline-gate.py`, `package.sh`, `build-drm.sh` have no SPDX or copyright
line. `offline-gate.py` hardcodes the private clang path in `LLVM=...`.
`package.sh`/`build-drm.sh` assume the private workspace layout and peer
`Module.symvers` paths.
**Impact.** D2 cannot be audited; private paths leak into a public tree;
tools fail outside the lab.
**Action.** Add SPDX/copyright, parameterize all paths, add `--llvm-bin`,
fail closed on missing tools/inputs, and test on synthetic data.

### G12 — Module metadata was not regenerated for E5s
**Evidence.** The five `modules.*` files are byte-identical to the base,
although two modules were replaced. The offline gate passed on the
assembled set, but the gate checks symbols/CRCs/options, not metadata
freshness, and the metadata was not rebuilt.
**Impact.** Reproducibility and future module changes; a changed alias or
dependency would silently ship stale metadata.
**Action.** Regenerate `depmod` output from the final cohort in the
packaging step; diff and review.

### G13 — No SBOM/NOTICE index yet
**Evidence.** No SPDX document, `LICENSES/`, `THIRD-PARTY.md` or
file-level release ledger exists for this cohort.
**Impact.** Cannot demonstrate GPL/Apache/BSD compliance or map binaries
to source.
**Action.** Generate the SPDX 2.3 SBOM and NOTICE index described in
TOOLCHAIN-LICENSES.md §3.3; link every artifact hash.

### G14 — Secret scan is marker-only
**Evidence.** The archive was scanned for PEM/private-key, `adbkey`,
`host-key.h` and `ANDROID_AUTH` markers; the marker scan found none. The
known public ADB line was identified separately by `nm` symbol inspection
of `fx3-early-adb`, not by the marker scan. No exhaustive binary-safe
entropy/key scan was run over 69 modules and `init.stock`.
**Impact.** Absence of a marker is not proof of no embedded secret.
**Action.** Run Gitleaks/TruffleHog in controlled offline mode plus a
binary-safe scan (binwalk/strings heuristics) on an isolated copy; keep
results private; do not publish matched values.

## Low / watch items

### G15 — `fstab.qcom` modification provenance
The file carries a Linux Foundation BSD-3-Clause-style notice, but it is
stock-derived and the local modifications/additions are not separately
recorded. Exclude from the release; if ever used, diff against the stock
file and document changes.

### G16 — Archive normalization
Modules use mtime 0 and uid/gid 0; `init.stock`/fstab use a 2026-11-17
timestamp. This is reproducible-friendly but not uniform. Document the
normalization policy in the packager and verify it on rebuild.

### G17 — No `LICENSES/` or REUSE audit
The project has no `LICENSES/` directory or REUSE-style per-file audit.
Add both before the first public source drop; unknown-license files block
publication.

## Gate recommendation

Do not advance the E5s ramdisk or any module binary to a public package.
The next M1 actions are: (1) map/rebuild the 69-module cohort from clean
source, (2) replace the stock ramdisk path with local extraction or
AOSP-built components, (3) remove lab trust from any helper source, (4)
resolve dtc/libufdt notices and source pins, and (5) generate the
SBOM/NOTICE index and run the full secret scan.
