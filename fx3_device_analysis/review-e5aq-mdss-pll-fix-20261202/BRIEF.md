# E5aq offline build brief — mdss-pll cached-rate restore fix

You are the same senior Linux kernel DRM/DSI/DPU engineer who built E5ap.
This follow-up fixes the single new fault seen on the E5ap device run.
Work offline only: no adb, fastboot, flashing or mounting stock images.

## E5ap run result (what changed)

E5ap (`22435f0a…`) booted 5.15 and reached ADB at 14 s.  Reserve5 proves
the cold takeover now works end to end:

```
FX3SEL E5AO intf_te_fallback intf=1 off=0x6e800
FX3SEL E5AO intf_te_fallback intf=2 off=0x6e900
FX3SEL E5AO boot_ctl id=1 top=0x20000 route=0x2 start=0x0 wb=0x0 cwb=0x0
FX3SEL E5AO boot_ctl_stopped id=1
FX3SEL E5AO boot_pll_on=1 phy_ver=3
FX3SEL E5AO boot_link_dropped rc=0 pll_on=0
FX3SEL E5AO cold_takeover_ready
FX3SEL E5AO panel_reset steps=3
FX3SEL E5AO pps_first rc=0 pic=1080x2412 slice=540x36 bpc=10 bpp_x16=128 ...
FX3SEL E5AO cold_dsi_enable rc=0
setcrtc_result frame=A rc=0; post_commit_crtc fb=43 valid=1 match=1
idle clock_count: all 9 DSI0 clocks prepare=0 enable=0
```

No FIFO underflow, no vblank -110, no PANEL_DEAD, no RCG/PLL warning.
Then at 8.171 s the ESD workqueue crashed:

```
Workqueue: events sde_connector_check_status_work [msm_drm]
pc : vco_7nm_prepare+0x58/0x37c [mdss_pll]
lr : vco_7nm_prepare+0x4c/0x37c [mdss_pll]
Call trace: vco_7nm_prepare <- clk_core_prepare (x5)
Internal error: Oops 0x96000005, NULL read at 0x8
```

## Root cause

`vco_7nm_prepare()` (`mdss-pll/dsi_pll_7nm.c:1585`) restores a cached rate
with `hw->init->ops->set_rate(...)`.  Kernel 5.15's CCF deliberately sets
`hw->init = NULL` after registration (`drivers/clk/clk.c:4066`), so this is
a guaranteed NULL dereference whenever the cached-rate branch runs.
E5am/E5an never hit it because the inherited PLL stayed prepared; E5ap
really drops the PLL, the first idle unprepare caches the rate, and the
ESD check-status worker is the first re-prepare.  This is a vendor
mdss-pll/5.15 compatibility bug, not a cold-takeover failure.

## Inputs — verify hashes before use

```
22435f0a0f2c985139a37d4445a772322aa3cfcfb5d8824604d4962273038aba  review-e5ap-devin-build-20261202/E5ap-cold-takeover.img
8efe92e0088d10e775e24c50feda42efe54f3e4d37d812c74a5b097308076ce7  review-e5ap-devin-build-20261202/work/initramfs-e5ap.cpio.gz
45ab9c59a5c2ce5dc72381e0bca0d56107f9d3cb00c90ab38fbe0c16220cde22  E5ap msm_drm.ko
dd866fe96ed273c77b425d9a8532295b1a0c1a88ef0b27260a6ec6713b5d8767  E5ap dispcc-sm8250.ko
129ed89e9a887a14c1e32f6f61373f999878d709b521875aa417cf0b72927a6c  E5ap fx3-drm-test
d8de2285dd9c883c304846e1251f714bc1f443f94fbd9ac45c8ec1374ef4263f  E5ap modules.options
031e057dc42fcbf0e0779b61f291f4a4433c0a7506aa4d309cca21c33277bcd6  review-r47msg-display-stageb-20261202/mdss-pll.ko (unpatched)
b19f767c1e5bedd6e0bbe08602333853dbe17d7bab0a2eb18652de990d75ea9e  review-r47msg-display-stageb-20261202/src/mdss-pll/dsi_pll_7nm.c
```

Patch (`review-e5aq-mdss-pll-fix-20261202/PATCHES/`):

```
f662d99ad1cb5ea1fc1aaa156e7926dc1ca0369ef7776fa03df966d2d475de90  0001-mdss-pll-restore-cached-rate.patch
```

The patch replaces the `hw->init->ops->set_rate` call with a direct
`vco_7nm_set_rate(hw, rate, rate)` call.  Since `vco_7nm_prepare` is only
installed in `clk_ops_vco_7nm` (whose `.set_rate` is exactly
`vco_7nm_set_rate`), this is semantically identical and removes the last
`hw->init` use in mdss-pll.

## Required output

Build `E5aq-cold-takeover.img` from the **E5ap** image, replacing only
`lib/modules/5.15/mdss-pll.ko` with the fixed build.  Leave `msm_drm.ko`,
`dispcc-sm8250.ko`, `fx3-drm-test`, `modules.options`, Image, DTB, cmdline,
init and every other newc record byte-identical.  Do not rebuild or touch
the E5ap payloads.

Work only under `fx3_device_analysis/review-e5aq-devin-build-20261202/`.
Read and adapt `review-r47msg-display-stageb-20261202/build.sh` (target
`pll`), `review-e5ap-devin-build-20261202/pack.sh`, `verify-target-abi.py`
and `verify-members.py`; do not modify any input directory.

## Gates — all must pass

1. Every input hash above matches.
2. `patch --fuzz=0 -p1` exits 0 on the Stage B mdss-pll source; record the
   applied diff and the staged source hash.
3. Build `mdss-pll.ko` with `VENDOR_KBUILD=1`: one MODPOST, zero warnings
   and zero undefined symbols; `this_module` 960; `module_layout` CRC
   `0x0222dd63`; vermagic flags match the kernel; ordered dependency
   closure unchanged.
4. Compare the new module against the Stage B `031e057d…` module: only
   `vco_7nm_prepare` code and its call/relocation should change; exported
   symbols, `__versions`, `this_module`, `.data` and the clock structures
   must be identical.  Explain any other section difference (debug info,
   build-id, scmversion only is acceptable).
5. Disassemble the new `vco_7nm_prepare`: the cached-rate branch must no
   longer load `hw->init`; it must call `vco_7nm_set_rate` directly.  Quote
   the instructions and relocations.
6. Strict newc comparison against the E5ap ramdisk: exactly one record
   (`lib/modules/5.15/mdss-pll.ko`) differs; the other 93 are raw-byte
   identical.  Boot v2 readback and the six `offline-gate.py` gates PASS.
7. `SHA256SUMS`, a one-member delta manifest, module ABI evidence, and a
   one-boot TEST-PLAN (34 s capture / 90 s recovery) whose markers include
   `cold_takeover_ready`, `panel_reset`, `pps_first rc=0`,
   `cold_dsi_enable rc=0`, `delayed_status conn=32 rc>0`, clock_count
   `after_esd_window`, no Oops through 34 s, and no underflow/-110/PANEL_DEAD.

If any gate fails, stop and write `BLOCKER.md` with the exact command and
output.  Do not fake a PASS and do not fall back to the unpatched module.

## Deliverables

Under `review-e5aq-devin-build-20261202/`: `E5aq-cold-takeover.img`,
`SHA256SUMS`, `REPORT.md`, `TEST-PLAN.md`, `delta-manifest.tsv`,
`module-abi.txt`, `pll-comparison.txt`, `disassembly.txt`, build/patch logs,
member readback, offline-gate output and ABI evidence.

## Forbidden

No device access, flashing, stock-image mount, slot/vbmeta/verity change,
subagents, commits or pushes.  Do not modify E5al/E5t/E5ap/E5an/Neon/Sol
directories or anything outside your build directory.
