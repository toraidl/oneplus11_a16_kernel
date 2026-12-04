# KSU INTEGRATION BRIEF (BakaSU into the GKI 5.15 boot Image)

You are a senior Linux kernel build engineer. Your job is to add BakaSU (a KernelSU
downstream) to the GKI 5.15 boot kernel that this project already boots on a OnePlus
Find X3, and to prove that doing so does not break the existing 126 vendor DLKMs.
You own the build and the offline ABI verification. No device access.

## Established facts (verified by the coordinator; re-check, do not assume)

- The boot Image is built from the **GKI `common` tree**:
  `/home/bruce/kernel_build/oneplus11_a16/kernel_platform/common`
  git HEAD `5f6c469e9...` ("...android13-5.15-2026-03_r13"), working tree dirty.
- Current pinned build output: `/tmp/e5d9-v8-kernel-out`
  - `include/config/kernel.release` = `5.15.197-o-g5f6c469e916c-dirty`
  - `arch/arm64/boot/Image` SHA-256 `94c4cc162a5891b9a116fdfd3e1af230874e5a6faccf829ff9a9ba0c6143ef53`
  - `vmlinux` SHA-256 `e301aa127094b0c4226fb79b5f3b4f2b0b53b0bcda638233e6c4f88a5c48bb92`
  - This directory is the CONTROL. Do not modify it. Build into a NEW output dir.
- Toolchain: `/home/bruce/kernel_build/oneplus11_a16/kernel_platform/prebuilts/clang/host/linux-x86/clang-r450784e/bin`
  (Android clang 14.0.7 + LLD). Add it to PATH.
- Existing build command shape (adapt only the O= directory):
  `make -C <common> O=<new out> ARCH=arm64 LLVM=1 LLVM_IAS=1 CROSS_COMPILE=aarch64-linux-gnu- -j12 Image`
- The vendor modules are built against this kernel and carry
  `vermagic 5.15.197-o-g5f6c469e916c-dirty SMP preempt mod_unload modversions aarch64`.

## Task

1. Fetch BakaSU, pinned: `git clone https://github.com/Baka-SU/BakaSU` and record the
   exact commit used. Integrate the **kernel** part per its documentation for a
   GKI 2.0 arm64 kernel (Tracepoint Syscall Redirect hook). Use a copy of the GKI
   tree if you prefer, but the resulting Image must be built from the same HEAD
   `5f6c469e9` with the same `.config` plus only the KSU-related options.
2. Build a new output directory (suggest `/tmp/e5-ksu-out`) seeded with a copy of
   `/tmp/e5d9-v8-kernel-out/.config`, then enable the KSU options
   (`CONFIG_KSU=y`; keep SUSFS disabled unless the docs require it).
   Build `Image` only (modules are NOT rebuilt in this task).
3. Prove the ABI did not move:
   - `include/config/kernel.release` MUST equal `5.15.197-o-g5f6c469e916c-dirty`.
     If git describe changes it, pin the version the way the prior controlled builds
     did (`.scmversion` / `CONFIG_LOCALVERSION`) and say exactly what you did.
   - Diff `Module.symvers` between `/tmp/e5d9-v8-kernel-out/Module.symvers` and your
     new build. For every symbol imported by the existing module set, the CRC must be
     identical. Produce a machine-checkable list (symbol, old CRC, new CRC) and a
     PASS/FAIL summary. If any imported symbol's CRC changed, that is a blocker:
     report it and do not claim success.
   - Confirm `modinfo -F vermagic` of an existing module still equals the new
     kernel's `vermagic` string (they must be byte-identical).
4. Record what the KSU code changed in the tree (`git status`, `git diff --stat`,
   and a full patch file), the enabled config options, and any hooks it installs.

## Constraints

- Do not modify `/tmp/e5d9-v8-kernel-out` (control) and do not rebuild/reship modules.
- Do not commit, do not push, do not touch the vendor `msm-kernel` tree, and do not
  change any config option that is not required for KSU.
- No device operations. No secrets. No paid billing. No further delegation.
- Work only in your deliverable directory plus the scratch output dir.

## Deliverable

New directory `/home/bruce/kernel_build/fx3_device_analysis/review-ksu-20261204/`:
- `Image-ksu` (the new boot kernel) + `SHA256SUMS`
- `KSU-REPORT.md`: BakaSU commit, integration steps, config diff, kernel.release
  proof, the symbol-CRC diff table + verdict, the vermagic proof, hooks added,
  residual risks (what only a device boot can prove), and explicit blockers.
- `ksu-tree.patch` (full patch of all source edits) and `build-ksu.sh` (repeatable).
- `verify-abi.py` (or equivalent) that reproduces the CRC comparison.

## Forbidden

No flashing, no adb/fastboot, no commits/pushes, no bootloader/vbmeta changes,
no secrets in files, no new paid billing, no sub-delegation.
