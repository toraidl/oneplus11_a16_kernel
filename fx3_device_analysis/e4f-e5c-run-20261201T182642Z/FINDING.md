# E5c display probe: dispcc/RSC/DSI PHY good, msm_drm stops at gcc_iface

Image `E5c-display-dt.img`
`6f5e6a8c06fc118ac95563960b98e2543c4a42faf5222e3a2d383170ea2bf203`
(78,974,976 B), booted once via `fastboot boot`, no null-display
property. No flash, no slot/vbmeta change. Stock 4.19 #155 restored.

## What worked

- `dispcc-sm8250` registered (clock summary has `disp_cc_xo_clk_src`,
  `dsi1pll_*`; `gcc_disp_hf_axi_clk` enabled).
- `mdss-pll`: `Registered DSI PLL ndx=0` and `ndx=1`.
- DSI PHY 0/1: `no pll-label: external DSI PLL provider` and
  `Probe successful` (the patched msm_drm behavior works).
- RSC: `sde rsc init successfully done`, `sde rsc index:0 probed
  successfully` — the 5.15 RPMh RSC layout is accepted.
- Panel argument reaches the module:
  `msm_drm.ko with args "dsi_display0=qcom,mdss_dsi_oplus20061_samsung_1440_3216_dsc_cmd_dvt_id07:"`
  — the correct `…_dvt_id07` panel is selected.
- TEE intact: qseecomd 421, qseecom-service 422, vold 425,
  keystore2 505. Composer service started; SurfaceFlinger restarting.

## Exact failure

`msm_drm` did not bind. The MDP device `ae00000.qcom,mdss_mdp` has
`waiting_for_supplier=0` (all suppliers bound) and no driver: the probe
returned an error, it did not defer. The early log says:

```text
sde_power_resource_init+0x4a4/0xc04 [msm_drm]->msm_dss_clk_set_rate:
    'gcc_iface' is not available
[drm:sde_power_resource_init:722]: clock set rate failed rc=-1
sde power resource init failed
msm_drm: probe of ae00000.qcom,mdss_mdp failed with error -1
```

Root cause is the E5c DT patch's MDP clock hunk. It shifted the three
GCC display indices down by one:

```diff
- clocks = <0x16 0x18 0x16 0x19 0x16 0x1a ...>;
+ clocks = <0x16 0x17 0x16 0x18 0x16 0x19 ...>;
```

But the 5.15 `gcc-sm8250` header already matches the stock numbers:

- `GCC_DISP_HF_AXI_CLK` = 24 (0x18) — the first `gcc_iface` clock;
- `GCC_DISP_SF_AXI_CLK` = 25 (0x19);
- `GCC_DISP_XO_CLK` = 26 (0x1a).

Index 23 (`0x17`, `GCC_DISP_AHB_CLK`) has no entry in the shipped
`gcc-sm8250` clock table, so `devm_clk_get("gcc_iface")` returns NULL
and `sde_power_resource_init` fails with -EPERM. The GPU shift is
different: 4.19 38/39 vs 5.15 37/38, so the E5c GPU clock correction is
consistent; only the MDP hunk is wrong.

The DSI display devices then report `resources required for display
probe not present: rc=-517` because the MDP never bound. The two
composer processes and the restarting SurfaceFlinger are the userspace
consequence, not a separate fault.

## Next fix (smallest)

Revert only the MDP clock hunk to `<0x16 0x18 0x16 0x19 0x16 0x1a>`
(`gcc_iface`/`gcc_bus`/`gcc_nrt_bus`) in the base-DTB patch, rebuild the
DTB and the boot image with the same 69-module initramfs (`msm_drm.ko`
0a608d6c) and r47m kernel. Keep every other E5c edit. Then rerun; the
next expected stop is later in `sde_power_resource_init`, the SDE
hardware catalog, DSI display resource parse, or the panel bind.

The GPU chain is unchanged and still needs `qcom,iova-width = <49>` on
both GPU TBUs plus the `cpucc`/`qmp-aop` suppliers; that is a separate
GPU step, not this display fix.

## Recovery

Stock `4.19.325-perf+`, `sys.boot_completed=1`, boot_id
`8c5d7199-a3f2-40bb-a22e-f98817418ee3`. Post reserve5
`70bcf846…`, tail `e1ba4bfc…`, 9567 records valid, 0 lost. SELinux
restored to Enforcing.

## Evidence

- `console.log`, `live-display.txt`, `live-display2.txt`,
  `live-display3.txt`, `stock-identity.txt`
- `8t/run/`: `e5c-early.txt`, `e5c-display-params.txt`,
  `e5c-dmesg-display.txt`, `live-dmesg*.txt`, `fx3-events.txt`,
  `identity-*`, `pre.sha256`, `post.sha256`
- `post-parse/`: `reserve5-log.txt`, `reserve5-parse-report.json`
- Build/gates: `../review-r47msg-display-stagec-20261202/`
