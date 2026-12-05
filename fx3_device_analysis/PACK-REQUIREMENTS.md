# Find X3 (PEDM00) 5.15 pack requirements

Mandatory baseline for **every** future candidate boot image. A pack that misses
either component is not a valid candidate.

| # | Component | Required artifact | SHA-256 |
|---|---|---|---|
| 1 | Verified KGSL ABI fix | `review-launcher-20261205/kgsl-fix/msm_kgsl.ko` | `a688a05500fd431da5f3591917ac2cdc2e6fcbb6166a3d37f716e1afc476bf1b` |
| 2 | Verified original upstream KernelSU v3.2.2 (NOT BakaSU) | KSU kernel Image from the KSU v3.2.2 build (image base `71340eb8`, Image `6f1c834c`) | carried in the base pack |
| — | Reference packed base (both present) | `review-launcher-20261205/kgsl-fix/boot-stage13-touch-neon4-ksu-v3.2.2-kgsl-abi-fix.img` | `31bff422c55f3921ff2448d2560fef0159e3ad678aadc776780f53584d0318e2` |

## Why

- **KGSL**: without the ABI list-size normalization (`count*32/32/24`), the GPU
  command stream desynchronizes and the launcher/system can stall. Verified
  runtime: 2794/2794 `GPU_COMMAND` ret 0, 363 aggregates queued, max wait 12 ms.
- **KSU (original upstream v3.2.2)**: the user runs the port as a rooted test
  unit; the verified integration returns `uid=0 context=u:r:ksu:s0` for
  `/system/bin/su -c id` and does not trigger the earlier ~4.5 s halt. BakaSU is
  not acceptable.

## Build/pack rules

1. Start from the KSU v3.2.2 ramdisk layout; keep KSU user-space files intact.
2. Rebuild or re-validate `msm_kgsl.ko` against the candidate kernel's
   `Module.symvers`; do not copy a module built against a different kernel
   without ABI validation.
3. If the kernel Image itself is rebuilt, confirm the KSU config/source is the
   original upstream v3.2.2 (no BakaSU), and record `CONFIG_KSU` plus the
   relevant KSU symbols/strings in the pack report.
4. The pack report must state: final image SHA-256 and size, `msm_kgsl.ko`
   SHA-256, KSU provenance and user-space payload, validation method, and the
   runtime checklist for the subsystem being fixed.
5. Offline validation gates: image boot header/ramdisk parse, module ABI check,
   `modinfo vermagic` match, and a scan confirming both components are present.
6. One reviewed device run per image; never overwrite first-run evidence.
