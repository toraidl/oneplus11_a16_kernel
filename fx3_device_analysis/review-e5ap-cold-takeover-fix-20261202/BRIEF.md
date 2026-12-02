# E5ap offline build brief — corrected Find X3 cold takeover

You are a senior Linux kernel DRM/DSI/DPU and Qualcomm display bring-up
engineer responsible for producing one offline, reviewable boot image.
This is an offline build task: do not touch the phone or any device
interface. The coordinator will review your output and run one temporary
`fastboot boot`.

## Why E5ap exists

E5ao (image `db30d1d4…`) booted the 5.15 kernel but died in `msm_drm`
bind at t≈3.09 s, before adbd. Reserve5 shows:

```
FX3SEL E5T splash_route ctl=1 lm=2 dsc=2
FX3SEL E5AM boot_ctl id=1 top=0x20000 route=0x2 start=0x0 wb=0x0 cwb=0x0
FX3SEL E5AM cold_takeover_abort rc=-95
msm_drm ... kms cont_splash config failed.
Oops: sde_reglog_log <- sde_reg_write <- sde_hw_sspp_setup_qos_ctrl
      <- sde_plane_destroy <- drm_mode_config_cleanup <- msm_drm_uninit
```

The CTL check passed; the abort came from
`sde_rm_quiesce_boot_cmd()` requiring every ping-pong's
`ops.setup_autorefresh`, which is NULL on Kona DPU 6.0 (TE lives on the
INTF). After that abort the driver uninit path used a freed reglog
pointer and oopsed, so the device never reached userspace.

The E5ap patch set fixes all known deterministic blockers:

1. `0001` (Neon, corrected): INTF-based autorefresh (PP ops only when
   present), PHY version range v4.0–v4.3.2, Kona INTF_TEAR fallback
   `0x6e800`/`0x6e900`, loud missing-tearcheck error, `FX3SEL E5AO`
   markers, and the cold DSI enable/kickoff guard.
2. `0002` (Neon): `CLK_DONT_HOLD_STATE` on all seven DSI0 clocks
   (3 RCG parents + 4 leaf branches), so `dsi0pll_vco_clk` can
   unprepare and `pll_on` can read 0.
3. `0003` (new): clear `sde_dbg_base_reglog` before freeing the reglog
   in `sde_dbg_destroy()`, so any bind failure no longer oopses in
   `drm_mode_config_cleanup()`.

## Inputs — verify hashes before use

```
5c98f545f1775d0a38285d65eb8398a7ffe57eb06bd8c97955f8be478c042657  fx3_device_analysis/review-e5al-legacy-setcrtc-20261202/E5al-legacy-setcrtc.img
b38a73039b3260a98f777acf984c798aefbeeed70ffc21f6911cd4c5958daf9b  fx3_device_analysis/review-e5al-legacy-setcrtc-20261202/work/initramfs-e5al.cpio.gz
cda298eef83b537fe06a02d6b10853bd06c7051e08a7830eccdd236850c9ba7c  fx3_device_analysis/review-e5t-dsi-build-20261202/msm_drm.ko
85991c6c4a54a289b7c6a2aa45549724bcc24246f1185636588748fb1627f83b  fx3_device_analysis/review-r47msg-display-stagea-20261202/dispcc-sm8250.ko
e1b813fd902f1cde815ce3f2371e150c5e46968bb15d09c3718194d7764dec56  fx3_device_analysis/review-r47m-qseecomd-20261202/Image-r47m
8a3ff3f664879d1ae295af34782131ef33ad005ff90dc8b1d9e934ea19728d66  fx3_device_analysis/review-e5t-dsi-build-20261202/dtb-e5s-display.dtb
7c6b20a43286f381bbb3f7cea218df958cb7999fddf484b065887ea69ce57827  fx3_device_analysis/review-dwc3-iommu-sol-20261201/r38-build/cmdline.txt
39f2523ea6bc136aab05ae2f2640ce2509f7e0400ad3ba0efa4878f4ed816de3  fx3_device_analysis/review-r47m-qseecomd-20261202/r47m-sg.img
```

Patch set (`review-e5ap-cold-takeover-fix-20261202/PATCHES/`):

```
74be962591ff96c6e42e058047a6e3a55d8cd014f54239a2ab3b0e1be5895f6e  0001-msm-drm-quiesce-firmware-command-route.patch
592718e6a5d7f8e1fa1de1a4266b760a19132671387678f6ed44d4deded4c783  0002-dispcc-kona-release-dsi0-handoff-votes.patch
4e8592172060137f14d91410482577bfc69d1f4ca8d366f1361af36cd7b900b8  0003-sde-dbg-clear-reglog-global.patch
464d37db88f9ee3440260df4feb0677e2d75732021abd42a26f193c8a3ca1a64  fx3-drm-test.c
d50edfa1f4f2d3bf83164d2876a863016dd8bcc2736af117cc183773fe722a3e  modules.options.append
```

Pristine source identities (E5t display tree / Stage A clocks):

```
365f7c2740f4d0b0fb5e8caae889afc4e2e7a6c98408297b08a7830abaa00a9b  src/display-drivers/msm/sde_dbg.c
833d14b333d009635954daa1004a4dc8f61808b1cfd1c2cd5c6f52586e0af663  src/display-drivers/msm/sde/sde_rm.c
ad8be199bc735065984e6f0798cf7878f21737ca4ff1c77aaeb263756a74a022  src/display-drivers/msm/dsi/dsi_display.c
8c99821fadc286b11f7274f0ca68e6e7c884a583be694379d9e843698c7e3049  src/clocks/dispcc-sm8250.c
```

Do not use the E5ao staged `src/` (it already has the Ergo patch), the
Ergo/Sol `0001`, the E5an 4-clock dispcc module, or the E5ao helper.
Start from the pristine E5t display source and Stage A clocks source.

## Required output image

Build one `E5ap-cold-takeover.img` from the E5al base with **exactly four
replaced initramfs members**:

| Member | Content |
|---|---|
| `lib/modules/5.15/msm_drm.ko` | pristine E5t display source + `0001` + `0003`, zero fuzz |
| `lib/modules/5.15/dispcc-sm8250.ko` | Stage A source + `0002` (7 clocks) |
| `fx3-drm-test` | static build from `PATCHES/fx3-drm-test.c` |
| `lib/modules/5.15/modules.options` | E5al content + `options msm_drm fx3_cold_takeover=1\n` |

Leave `Image-r47m`, `dtb-e5s-display.dtb`, the init script, cmdline,
other modules and Android/GPU payload byte-identical. No slot, vbmeta,
verity or boot-partition change.

## Build

Work only under `fx3_device_analysis/review-e5ap-devin-build-20261202/`
(create it). Read and adapt, do not modify:

- `review-e5ao-sol-build-20261202/build-drm.sh`
- `review-e5ao-sol-build-20261202/build-clocks-and-pack.sh`
- `review-e5ao-sol-build-20261202/verify-target-abi.py`
- `review-e5ao-sol-build-20261202/verify-dispcc-rebuild.py`
- `review-e5ao-sol-build-20261202/REPORT.md` and `TEST-PLAN.md`
- `review-e5ao-neon-analysis-20261202/SOLUTION.md`
- `review-e5ao-sol-build-20261202/FINDING.md`

The vendor kernel build tree is
`review-r47-qseecom-module-20261201/kernel/` (in-tree clang under
`oneplus11_a16/kernel_platform/prebuilts/clang/host/linux-x86/clang-r450784e`).
Use `VENDOR_KBUILD=1` with the E5ao scripts so `Module.symvers` and the
vendor `.config` match. Clean any stale `.o` files from the staged
display source before building.

## Gates — all must pass

1. Every input hash above matches.
2. `patch --fuzz=0 -p1` exits 0 for `0001`+`0003` (display tree) and
   `0002` (clocks tree); record `sha256sum` of every staged source and
   the applied diffstat.
3. `msm_drm.ko` and `dispcc-sm8250.ko` build with `MODPOST`, zero
   undefined symbols; `of_node_name_eq` resolves against the kernel
   `Module.symvers`; vermagic `5.15.197-o-g5f6c469e916c-dirty`; record
   `modinfo`, `__this_module` size/CRC and dependency closure.
4. `fx3-drm-test` builds static with `-O2 -Wall -Wextra -Werror`, zero
   warnings. Confirm the source contains the private debugfs guard
   (`dri/0/debug/enable=0`, `panic=0`, private mount namespace) and the
   `FX3SEL E5AO` marker prefix.
5. Strict newc comparison against `initramfs-e5al.cpio.gz`: exactly the
   four members above differ; every other record byte-identical (90
   others). Any extra/missing record is a hard failure.
6. Boot v2 verification plus all six whole-image ABI gates using
   `review-r47-qseecom-module-20261201/tools/offline-gate.py`; member
   readback for each replaced path.
7. DISPCC audit: compare the rebuilt 7-clock module against the Stage A
   unpatched `dispcc-sm8250.ko`. Only the seven clock `flags` constants
   (3 RCG + 4 branches) may differ; `.text`, relocations, symbol table,
   `__this_module` and ABI data must match. Explain every other section
   difference (provenance/build-id only is acceptable).
8. Static audit of `0001` in the built source: the INTF autorefresh path
   is used, PP `setup_autorefresh` is optional, the PHY gate accepts
   `DSI_PHY_VERSION_4_1`, the Kona fallback sets `te_irq_offset` before
   the existing `if (intf->te_irq_offset)` block that registers
   `SDE_INTR_HWBLK_INTF_TEAR` and sets `SDE_INTF_TE`, and `0003` clears
   `sde_dbg_base_reglog` before `vfree`. Quote the resulting lines.
9. Produce `SHA256SUMS` for the image and every replaced member, plus a
   four-member delta manifest and a text `abi-evidence.txt`.

If any gate fails, stop and write `BLOCKER.md` with the exact command,
output and file/line. Do not produce a partial image, do not fake a
PASS, and do not fall back to Ergo `0001`, the E5an dispcc module or the
E5ao helper.

## Deliverables

Under `fx3_device_analysis/review-e5ap-devin-build-20261202/`:

- `E5ap-cold-takeover.img` + `SHA256SUMS`
- `REPORT.md`: what changed, gate results, exact hashes, risks,
  deviations (if any)
- `TEST-PLAN.md`: one bounded temporary `fastboot boot`, 34 s capture
  deadline, 90 s stock recovery deadline, force-reset instructions,
  pass/fail/stop criteria and expected markers
- build scripts and text logs, `member-readback.tsv`, `offline-gate.txt`,
  `module-abi.txt`, `dispcc-comparison.txt`, `strict-delta.txt`,
  `abi-evidence.txt`
- `BLOCKER.md` only if a gate fails

## Expected device markers (for the later run, not now)

`FX3SEL E5AO boot_ctl` (CTL1, top BIT(17), route 0x2, start 0) →
`boot_ctl_stopped` → `boot_pll_on phy_ver=4` → `boot_link_dropped rc=0
pll_on=0` → `cold_takeover_ready` → `cold_initial fb=0 valid=0` →
`panel_reset` → `pps_first rc=0` (1080x2412, 540x36, 10 bpc, 2 slices)
→ `cold_dsi_enable rc=0` → `delayed_status conn=32 rc>0`; no
`fifo_first`, no `vblank failed ret:-110`, no `PANEL_DEAD` before A.
`pll_on=1`, `cold_takeover_abort`, `kickoff_blocked`, an Oops or
`loglevel`/reg-dump start are stop conditions.

## Forbidden

- No adb, fastboot, device access, flashing, mounting stock images,
  slot/vbmeta/verity changes.
- Do not modify the E5al/E5t/E5an/E5ao/Neon/Sol directories or anything
  outside your build directory.
- Do not start subagents.
- Do not commit or push; the coordinator reviews and commits.
