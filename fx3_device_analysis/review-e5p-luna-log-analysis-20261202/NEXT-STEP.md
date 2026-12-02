# E5p next-step recommendation

## Recommendation

Prepare a **single revised MDP-only image** that moves creation of the display SMMU child devices from `msm_pdev_probe()` to the 4.19-like `_sde_kms_mmu_init()` component-bind timing. Keep DSI/WB paths skipped. This is the best next step because E5m without patch 1 reaches MDP MMIO and DRM setup, while E5n/E5o with the eager child-create patch stop committing records before any persisted display-SMMU client probe. E5n’s build report identifies patch 1 as its only source-level functional delta from E5m, so this is the leading cause to test, although the missing durable boundary marker prevents a conclusive attribution.

Before its one reviewed boot:

1. Preserve the exact final boot/module hashes and verify the only intended functional change is child-creation timing, unless the review deliberately includes the two E5m safety blockers below.
2. Make SDE and arm-smmu stage markers durable: acknowledge a reserve5 commit at `create_before`, `create_after`, client probe entry, runtime-PM get, SME allocation/write, device-link add, and `populate_exit`. The E5o printk markers are present in the exact modules, but the committed ring tail does not prove whether they ran; producer `total_seq` exceeded committed sequence.
3. Correct the E5m error unwind before any candidate can fail safely: `init_v1()` stores `ERR_PTR(-22)` and returns 0; `deinit_v1()` later treats non-NULL as a valid buffer, and E5m Oopses at `deinit_v1+0x24` while unwinding. Also resolve E5m’s `sde_plane_init: no valid formats for plane` / `modeset init failed: -22` before claiming functional MDP-only initialization.

## Success evidence

Require committed markers in this order:

`E5N-SDE populate_enter` → `create_before` → `create_after` → `E5N-SDE client_probe_enter` → `E5N-SMMU probe_enter` → `rpm_get_before/after` → `smes_before/after` and SME-write before/after → `link_before/after` → `populate_exit` → `skip connector` → `probing device ...` / `Created domain` → `mapped mdp address space` (MMIO) → no `failed to get aspace -22` / `Failed to allocate reg dma`.

A functional pass also requires DRM initialization to return, an expected MDP-only zero-connector device, usable boot/ADB, no cleanup Oops, and no watchdog reset.

## Fallback

If the one reviewed boot stops, preserve the raw first-run capture and stop. Use the last durably committed breadcrumb to localize the path: `create_before` without `create_after` points at `of_platform_device_create()` / `device_add()` / IOMMU configuration; `probe_enter` with `rpm_get_before` but no `rpm_get_after` points at runtime resume/reset; SME markers bracket SMR/S2CR programming; `link_before` without `link_after` brackets `device_link_add()`. A missing marker without an acknowledged commit is inconclusive. Do not repeat the same image.

This is an offline recommendation only; it does not authorize or perform a device run.
