# Candidate 9073883 / SS-PHY resource confirmation (offline, no boot)

Scope: the packed SS-PHY provider candidate
`ssphy-provider-candidate-20261129`, image SHA-256
`9073883bb9c3e85afdf39b3fb905c70da4113f952c113947790e456ff249f947`.
No device command was run. This note answers the main-thread question: **what
does 194 actually bind to in the packaged GCC module, and what happens at
SS-PHY probe time?**

## Identity

| item | value |
|---|---|
| candidate image | `9073883bb9c3e85afdf39b3fb905c70da4113f952c113947790e456ff249f947` |
| candidate base DTB | `candidate/dtb-v3e.dtb` SHA-256 `fbbc3359587697fd572097014290f5f5a0efc0f30e8c3fd0902de136cc332aca` (same as baseline) |
| packaged GCC module | `modules/gcc-sm8250.ko` SHA-256 `fd5e24de433c4b9b22098928c626fdf08751696d9ad27d5311277aa23e9603b2` (same as baseline; **not** an old/compat-patched variant) |
| packaged PHY module | `modules/phy-msm-ssusb-qmp.ko` SHA-256 `a7c0f5db289182e1af1a77619aafe0b9708571c52b240029497bdddd597ded0d` |
| PHY source | `source/kernel/phy-msm-ssusb-qmp.c` SHA-256 `c1ee77d20b11b06528bb44d7838c45569a4291be07f77562041ee3023d4ab5b8`, byte-identical to `msm-kernel/drivers/usb/phy/phy-msm-ssusb-qmp.c` |
| effective DT | `source/dt/candidate-base-plus-stock-dtbo-effective.dts` |

## Packed effective DT (the exact cells)

`/soc/ssphy@88e8000` (line 17933 of the effective DTS):

```
clocks = <0x16 0xc2 0x16 0xc5 0x16 0xc6 0x16 0x01 0x15 0x00 0x16 0xc4>;
clock-names = "aux_clk\0pipe_clk\0pipe_clk_mux\0pipe_clk_ext_src\0ref_clk_src\0com_aux_clk";
resets = <0x16 0x24 0x16 0x26>;
reset-names = "global_phy_reset\0phy_reset";
extcon = <0x70a>;
```

`0xc2=194`, `0xc5=197`, `0xc6=198`, `0xc4=196`; `0x24=36`, `0x26=38`.
`/soc/ssusb@a600000` still has the stock `0xb6/0x0f/0x08/0xb8/0xbb/0xc7`.

## Artifact-level resolution of 194 (shipped ELF, not header)

Using the relocation-aware reader (`tools/elf_clock_name.py`) on the candidate's
`gcc-sm8250.ko`:

```
gcc_sm8250_clocks[194] clkr=.data+0x7c38 init=.rodata..compoundliteral.486+0x0
    name='gcc_usb3_sec_phy_pipe_clk'   enable_reg=0x1005c
gcc_sm8250_clocks[185] name='gcc_usb3_prim_phy_aux_clk'   enable_reg=0xf054
gcc_sm8250_clocks[188] name='gcc_usb3_prim_phy_pipe_clk'  enable_reg=0xf05c
gcc_sm8250_clocks[189] name='gcc_usb3_prim_phy_pipe_clk_src' (mux at 0xf060)
gcc_sm8250_clocks[197] name='gcc_video_axi0_clk'          enable_reg=0xb024
gcc_sm8250_clocks[198] name='gcc_video_axi1_clk'          enable_reg=0xb028
gcc_sm8250_clocks[196] NULL (no relocation)
gcc_sm8250_clocks[199] NULL (no relocation)
```

So the answer is not inferred from the 5.15 header and not affected by an old
module: the candidate's own GCC ELF maps **194 to the SEC PHY pipe branch at
`0x1005c`**, while the intended USB0 aux is **185 (`0xf054`)**.  The stock 4.19
`gcc-kona` header also has `GCC_USB3_PRIM_PHY_AUX_CLK = 194`; that is why the
stock-derived DTB carries `0xc2`.

## Probe-time consequence (not deferred to DWC3)

`msm_ssphy_qmp_get_clks()` (source lines 820-829) does, immediately in probe:

```c
phy->aux_clk = devm_clk_get(dev, "aux_clk");
if (IS_ERR(phy->aux_clk)) { ... }
clk_set_rate(phy->aux_clk, clk_round_rate(phy->aux_clk, ULONG_MAX));
```

With `aux_clk = 194`:

- `clk_set_rate()` does **not** enable the clock and does not call
  `usb_phy_init()`; the PHY register programming is still in
  `msm_ssphy_qmp_init()`, which this candidate does not invoke.
- It is nevertheless a wrong-resource rate request at probe. 194 is a branch
  (`CLK_SET_RATE_PARENT`) whose parent is `gcc_usb3_sec_phy_pipe_clk_src` (mux
  at `0x10060`).  The mux's 5.15 ext parent is the missing
  `usb3_uni_phy_sec_gcc_usb30_pipe_clk` fixed clock; the other parent is
  `bi_tcxo`.  The request can therefore select/retune the **SEC** pipe mux and
  returns an error that the caller ignores; it cannot turn on, or program, the
  USB0 SS PHY.
- The real USB0 aux clock (185) is never got, never enabled.  When the glue
  later calls `usb_phy_init()`, the PHY will program registers without the
  intended aux clock.  That is why the fix cannot be postponed to the DWC3
  stage for a *functional* SS PHY.

**Secondary PHY (88eb000) makes the probe-time effect broader.** The same
module matches/binds `ssphy@88eb000` when its supplies resolve (no `status`,
controller `ssusb@a800000` disabled).
Its `aux_clk` is `0x200=200` = `gcc_aggre_ufs_card_axi_hw_ctl_clk` (`0x750cc`,
a UFS-card AXI branch).  The probe-time `clk_set_rate()` can propagate to the
UFS-card AXI RCG (`gcc_ufs_card_axi_clk_src`).  This is the *UFS card* tree, not
the main UFS PHY storage tree, but it is still an unintended cross-subsystem
rate write.  The candidate's loader only gate-checks `ssphy@88e8000`; it does
not disable `88eb000`, so this applies if the module is loaded.

The probe does **not** fail: `clk_round_rate(NULL)` / `clk_set_rate(NULL)` return
0, and for a registered wrong clock the calls return a value that is ignored.
The candidate will therefore report a successful bind while the resource
contract is wrong.

The candidate's runtime gate (`ssphy_target_dt_ready()`,
`source/ssphy_runtime.c.inc:388-455`) checks compatible/reg/extcon/status and
logs `clocks_hex`/`resets_hex`, but it does not compare the clock ids with the
5.15 values.  The gate therefore passes with `aux_clk=194`; its own log will
show the wrong `clocks_hex` unless someone reads it against this table.

## SS-PHY full resource list (candidate effective DT)

| con_id | cell | 5.15 actual (packed ELF) | intended 5.15 | status |
|---|---:|---|---|---|
| aux_clk | 194 | `gcc_usb3_sec_phy_pipe_clk` 0x1005c | 185 `gcc_usb3_prim_phy_aux_clk` 0xf054 | wrong |
| pipe_clk | 197 | `gcc_video_axi0_clk` 0xb024 | 188 `gcc_usb3_prim_phy_pipe_clk` 0xf05c | wrong |
| pipe_clk_mux | 198 | `gcc_video_axi1_clk` 0xb028 | 189 `gcc_usb3_prim_phy_pipe_clk_src` 0xf060 | wrong |
| pipe_clk_ext_src | 1 | `gpll0_out_even` | DT fixed clock `usb3_phy_wrapper_gcc_usb30_pipe_clk` | wrong provider |
| ref_clk_src | 0 (RPMh) | `sdm845_bi_tcxo` (`xo.lvl`) | same | OK |
| com_aux_clk | 196 | NULL slot | 187 `gcc_usb3_prim_phy_com_aux_clk` 0xf058 | hole |
| global_phy_reset | 36 | `GCC_USB3_DP_PHY_PRIM_BCR` 0x50008 | same | OK |
| phy_reset | 38 | `GCC_USB3_PHY_PRIM_BCR` 0x50000 | same | OK |

## HS "BOUND but enable not tested" meaning

The baseline capture has `HSPHY-WAIT result=BOUND` and the live FDT bytes
`clocks_hex=0000001500000000`, `resets_hex=000000160000001b`.  That proves only:

- `devm_clk_get(dev, "ref_clk_src")` resolved RPMh CXO (id 0) and
  `devm_reset_control_get(dev, "phy_reset")` resolved GCC reset 27;
- the HS PHY driver bound.

It does **not** prove `clk_prepare_enable(ref_clk_src)`, the reset
assert/deassert sequence, or any HS PHY register programming: those run in
`msm_hsphy_init()`, which is called by the glue's `usb_phy_init()`, and the glue
is not loaded.  So HS clock/reset **get** is runtime-proven; the enable/init
sequence is not.

## Verdict for candidate 9073883

- The candidate's DTB and GCC module are byte-identical to the audited baseline,
  so every id→object row in `perresource-clock-reset.csv` applies unchanged.
- The candidate will bind `ssphy@88e8000` (and `88eb000`) without a clock error,
  but at probe it issues a rate request on the wrong aux clock (194), and the
  USB0 aux (185) is never acquired/enabled.  A successful bind is **not** a
  clock-contract validation.
- Do not boot this candidate as a "validated SS PHY" step.  If it is booted only
  as a read-only bind/resource observer, expect the wrong-resource rate touches
  described above; fixing the ids (or at least disabling `88eb000`) is the
  minimal de-risking step before any boot.  No boot is authorized by this note.
