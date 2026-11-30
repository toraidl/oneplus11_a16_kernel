# Proposal: Android first-stage init static compatibility audit (offline, parallel to UFS prep)

Status: proposal only. No device operation authorized by this document.
Date: 2026-11-30

## Motivation

USB diagnostic channel is proven (enumeration M4, ADB shell session,
ICC votes R3). UFS bring-up is the next hardware stage and will consume
most near-term device boots. Android first-stage init cannot be tested
before UFS, but its failure modes are mostly static and knowable NOW:
SELinux domains, binder/binderfs, DMA-BUF heaps, vendor module ABI vs
5.15 GKI exports, init rc requirements, fstab/verity expectations.
Pre-clearing these turns the eventual first Android boot into a
de-mined experiment instead of a blind one.

## Scope (offline only, no device boots)

1. Vendor module ABI gap:
   - extract stock vendor/lib/modules list from the super partition image
     (requires a one-time read-only host-side dump, see Inputs)
   - compare required symbol imports against the frozen 5.15.197
     Module.symvers already audited in this project
   - classify: loadable / missing-symbol / CRC-mismatch / unclear
2. SELinux: stock sepolicy vs 5.15 GKI kernel policy expectations;
   first-stage init requirements (no enforcing policy needed for
   first-stage? verify), oplus/ColorOS specific domains that vendor
   init scripts reference.
3. init/fstab chain: first-stage init rc files in vendor ramdisk,
   fstab.kona entries, verity/avb flags, required /dev nodes
   (binderfs? dma-heaps? /dev/ion?), snapshot of what stock first-stage
   expects before switching root.
4. Kernel config gaps: compare live stock config.gz (saved in project)
   against the frozen experimental config for Android-critical options
   (ASHMEM/ion/dma-buf-heaps, binderfs, pidfd, loop, zram, cgroup v1
   hybrid expectations of Android 11/12 vendor).
5. Deliverable: a gap matrix (item, severity, evidence, suggested
   minimal repair, owner task), NOT a boot candidate. No device writes,
   no partition modifications, no boot image changes.

## Inputs needed (read-only)

- super partition image or its logical children (system/vendor/product).
  NOTE: not yet in the project inventory; only boot.img/dtbo.img exist
  under fx3_device_analysis/images/. Acquiring it is a separate
  read-only host-streamed operation (adb exec-out su -c cat) requiring
  main-thread authorization and device idle window; size is multi-GB.
  Until then, phases 1/2/3 can start from vendor_boot/odm metadata,
  the already-extracted vendor_meta/ directory, stock live-DT and
  config.gz already saved in the project.
- frozen Module.symvers + kernel config (already in project).

## Suggested routing per AGENTS.md cost policy

- inventory/symbol extraction, config diff: DeepSeek V4.1 Flash or
  Codex gpt-6-luna Max (cheap tier)
- sepolicy/init-rc analysis: gpt-6-luna Max
- final gap-matrix review: main thread, escalate to Codex 6.2 Sol only
  if contradictions appear
- keep concurrency within the independent-task rule; each agent owns a
  separate output directory android-firststage-audit-2026XXXX/
