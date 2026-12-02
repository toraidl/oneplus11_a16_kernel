# SM8250 Android 5.15 release plan at a glance

**Status at planning time.** The workspace contains a 5.15.197 OnePlus Android vendor baseline, privately iterated Find X3 boot cohorts, real and offline evidence, and parallel SCM/SG/ION, DRM/DT and KGSL experiments. No normal 5.15 boot or compliance decision is established here. Plans and test gates apply to the exact future accepted cohort.

**Decisions locked (2026-12-02).** Standalone `android_kernel_sm8250` + pinned manifest as provenance; kernel/modules/DT GPL-2.0-only; original userspace helpers and scripts Apache-2.0; docs CC-BY-4.0; AOSP/vendor/third-party code under its existing terms; firmware/proprietary blobs not distributed; raw run evidence private; AI policy adopted. [Decisions](DECISIONS.md)

**Recommendation.** Publish **Kona Android Kernel 5.15** as an unofficial `android_kernel_sm8250` vendor-fork repository with curated baseline history, covered modules, device tree sources, configs and complete build/install tooling. Keep a pinned manifest as provenance for the original split OnePlus/Qualcomm layout. Keep stock firmware/ROMs, proprietary modules, raw run evidence, lab runners and keys in private custody. Use local stock input packaging and prefer a source-first public release. Qualify Find X3 first, with OnePlus 8T proposed as the first additional target. Track the OnePlus 8, 8 Pro, 9R and further SM8250-family boards individually. Attach audited target-specific binaries with matching source.

**First action after boot.** Preserve the exact 5.15 evidence and freeze the Image, modules, effective DT, ramdisk and source/toolchain inputs. M1 approves inventory, origin/rights and the private staging allowlist. M5 authorizes the first public release, after normal-profile validation, reproducibility, docs and compliance/sanitization.

**Top release blockers.** Private ADB trust material and possible historical copies, exact source for donor modules and DT edits, persistent dependence on permissive/headless/debug paths, physical display/GPU and real TEE/ION/RPMB acceptance. An offline module gate proves import closure for a specified cohort. Physical acceptance requires its own evidence.

**Document map.** [Main plan](OPEN-SOURCE-PLAN.md) · [Tree layout](TREE-LAYOUT.md) · [Targets and naming](DEVICE-SUPPORT.md) · [Decisions](DECISIONS.md) · [File-level cleanup](CODE-CLEANUP.md) · [Compliance](COMPLIANCE.md) · [Evidence sanitization](EVIDENCE-SANITIZATION.md) · [Release gates and checklist](RELEASE-CHECKLIST.md) · [AI policy](AI-POLICY.md).
