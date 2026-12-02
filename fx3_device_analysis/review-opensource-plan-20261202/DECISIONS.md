# Project decisions (locked 2026-12-02)

These decisions close the four open questions in
[SUMMARY.md](SUMMARY.md); the rest of the plan follows the
recommendations in [OPEN-SOURCE-PLAN.md](OPEN-SOURCE-PLAN.md),
[DEVICE-SUPPORT.md](DEVICE-SUPPORT.md) and [RELEASE-CHECKLIST.md](RELEASE-CHECKLIST.md).

## D1 — Tree model: A, standalone + pinned manifest as provenance

Use the standalone repository **`android_kernel_sm8250`** (display name
**Kona Android Kernel 5.15**, maintenance branch **`sm8250/5.15`**) as
the public build and release tree. The kernel, source-built modules,
board DTS/DTSI, configs, build/pack/install scripts, tools and docs
live in this one repository; the release tarball is self-contained for
the covered sources.

Keep a pinned `inputs.lock.json` (or an archived vendor manifest XML)
as **provenance only**: it records the upstream/vendor projects,
revisions and how they map into the standalone tree. It is not the
public build input. The original `kernel_manifest`/`kernel_platform`
layout remains a private/vendor reference for the oneplus11_a16 tree
and any future full-ROM workflow; it does not gate the public kernel
release. See [TREE-LAYOUT.md](TREE-LAYOUT.md).

## D2 — License choice

| Component | License | Notes |
|---|---|---|
| Linux kernel, kernel modules, board DT/DTBO source | **GPL-2.0-only** | Preserve the kernel `COPYING`, per-file SPDX/copyright, `LICENSES/`, `NOTICE` and any existing vendor/third-party license. Do not relicense vendor files. |
| Original userspace helpers and diagnostics (early-adb, wrapper init where original, fx3-ion-probe, reserve5 logger, collector) | **Apache-2.0** | Permissive; compatible with the AOSP adb/init notices. Preserve AOSP/third-party notices for copied portions; check static-link compositions separately. |
| Original build, pack, verify and release scripts/tools | **Apache-2.0** | `pack_boot.py`, `edit-initramfs.py`, `verify-*`, `offline-gate.py`, target/build scripts and similar original work. Third-party tools keep their own licenses. |
| Documentation | **CC-BY-4.0** | README, docs and plan documents authored by the project; third-party quotations keep their notices. |
| AOSP/vendor/third-party code | **Existing license** | Apache-2.0, BSD, GPL-2.0, etc., as found; add `NOTICE`/`LICENSES` entries; no relicensing. |
| Firmware, stock ROM/partitions, proprietary userspace, vendor binaries without redistribution clearance | **Not distributed** | Document external prerequisites and lawful local extraction only; no bytes in the source or binary release. |
| AI-assisted contributions | **Human DCO/`Signed-off-by`** | Follow [AI-POLICY.md](AI-POLICY.md); no AI sign-off/`Co-developed-by`; scope disclosure and human review. |

Every new file gets an SPDX identifier and a copyright line. Generate
an SPDX SBOM and a `REUSE`-style license audit. The M1/M5 gates verify
the actual file-level ledger against this table.

## D3 — Run evidence stays private

Raw run evidence, pre/post reserve5 images, tails, dmesg/logcat,
tombstones, pstore, USB captures, device serials/IMEI/MAC/IPs, host
keys, adbkey pairs, signing material, AI prompts/transcripts and
operational runner data remain in private custody. The public release
contains only sanitized summaries, synthetic fixtures and the evidence
explicitly cleared by M1/M5. The private evidence repository is
separate from the source release; no public replica of the existing
`fx3_device_analysis` history. See
[EVIDENCE-SANITIZATION.md](EVIDENCE-SANITIZATION.md).

## D4 — AI policy adopted as written

Adopt [AI-POLICY.md](AI-POLICY.md). Human authors review and sign the
DCO; meaningful AI assistance is disclosed by role and scope; private
prompts, tool transcripts and credentials are not published; TEE/SCM/
DMA/IOMMU/ION/secure-path changes require independent human review.
The existing assisted-analysis work is recorded per patch in the
private ledger and summarized publicly after review.

## D5 — Target and release decisions

- Find X3 PEDM00 is the first bring-up and M0 target.
- OnePlus 8T (`kebab`, `kebab-kb2000`) is the first additional target
  after the Find X3; OnePlus 8, 8 Pro and 9R follow as independent
  candidates. 9/9 Pro are SM8350 and are out of scope.
- Each target qualifies independently: candidate → build verified →
  boot verified → release qualified.
- Release artifacts are target-specific:
  `sm8250-kernel-v1.0.0-<board>-<variant>-<profile>.zip` and
  `android-kernel-sm8250-v1.0.0-source.tar.xz`.
- M1 is the first release-engineering gate; M5 is the first public
  release authorization; M6 promotes qualified target assets only.
- Source-first release. Binaries only with matching source,
  reproducible build and the production profile.

## D6 — Remaining plan

Everything else follows the current plan: the ten post-boot actions,
the M0–M6 gates, the source-first release, the private evidence,
the upstream/downstream split, the AI policy and the target matrix.
No device, build or source-tree operation is authorized by this
document; the device tests continue under the existing STOP/ALLOW_RUN
and DEVICE_AUTHORIZATION rules.
