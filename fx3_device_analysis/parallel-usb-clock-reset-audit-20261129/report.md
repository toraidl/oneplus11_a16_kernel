# USB0 clock/reset digital-contract audit (packed base DTB + frozen stock DTBO)

Date: 2026-11-29. Offline, read-only analysis. No device, ADB, fastboot, ARTEMIS,
build, or shared-tree modification. This directory is the only write target.
The baseline image/module/DTB bytes, the runtime capture, and the frozen stock
DTBO were not changed.

## 0. Result first

**The USB0 clock specifiers in the packed base DTB are still the stock 4.19
`gcc-kona` numbers, but the candidate binds them to the 5.15 `gcc-sm8250`
provider.  The numbers were not translated when the provider compatible was
renamed.**  Every USB0 controller clock and every USB0 SS-PHY clock therefore
resolves to a different 5.15 clock object (or to a NULL registration slot).
All six audited GCC **reset** specifiers are correct.

This is not a name-similarity argument: the 5.15 id→object mapping was read out
of the shipped `gcc-sm8250.ko` (ELF relocation table), and the 4.19 id→object
mapping was read from the 4.19 `gcc-kona` source whose numeric ids are embedded
in the stock-derived DTB.  The two sides are compared by register offset.

Consequences, in order of importance:

1. **Do not boot the DWC3 glue (`dwc3-msm.ko`) stage on this base DTB yet.**
   No clock lookup will fail, so the glue probe will not be stopped by these
   clocks once its other suppliers are ready; but its runtime-resume path
   votes the wrong clocks; the PRIM master branch at `0xf010` is never enabled
   by this driver.
   `dwc3_msm_core_init()` then initializes the PHYs and populates the DWC3 child,
   whose register accesses would run without the controller master clock
   (hang/abort risk; the bootloader's leftover state is unknown and is not a
   contract).  This is a **pre-controller-init blocker**, not a UDC result.
2. **The SSPHY-only candidate can still be built/booted, but its bind is not a
   clock-contract validation.** `phy-msm-ssusb-qmp` only *gets* clocks at probe;
   it enables them in `usb_phy_init()`, which the glue calls later.  With the
   current ids it will bind and look healthy, then use the wrong clocks at init.
3. The USB0 SS-PHY also needs two provider-shape changes, not just id swaps:
   the 5.15 pipe-clock external input is a **DT fixed-clock node**, while the
   stock DTB uses `<&gcc 1>` (4.19 dummy clock).  The GCC node also lacks that
   clock input, so the pipe mux cannot resolve its 5.15 parent.
4. EUD clock 42 is a NULL slot in 5.15; this is consistent with the prior EUD
   finding and is **not** probe-blocking (`devm_clk_get()` returns NULL and
   `clk_prepare_enable(NULL)` is a no-op).  It is recorded here only to keep the
   clock namespace complete; SCM/EUD implementation is not re-audited.

Machine tables: [`perresource-clock-reset.csv`](perresource-clock-reset.csv) /
[`perresource-clock-reset.json`](perresource-clock-reset.json).  Early alert:
[`EARLY_ALERT.md`](EARLY_ALERT.md).

## 0.1 Candidate 9073883 (SS-PHY provider) — same contract, probe-time touch

The SS-PHY provider candidate image
`9073883bb9c3e85afdf39b3fb905c70da4113f952c113947790e456ff249f947` uses the
**same** base DTB (`fbbc3359…`) and the **same** packaged GCC module
(`fd5e24de…`) as the audited baseline; only `phy-msm-ssusb-qmp.ko`
(`a7c0f5db…`) is added.  Its effective DTS still has
`aux_clk=<0x16 0xc2>` (194), `pipe_clk=0xc5` (197), `pipe_clk_mux=0xc6` (198),
`pipe_clk_ext_src=0x01`, `com_aux_clk=0xc4` (196), and resets `0x24/0x26`
(36/38).  Its effective `gcc` node also still has only the three-entry
`clocks`/`clock-names` property (no USB pipe-clock inputs), so the same
provider-shape gap described in §12 applies.

Artifact-level answer for 194, from the candidate's own GCC ELF (not the
header): `gcc_sm8250_clocks[194]` points to the object whose embedded
`clk_init_data.name` is **`gcc_usb3_sec_phy_pipe_clk`**, `enable_reg=0x1005c`.
`gcc_sm8250_clocks[185]` is **`gcc_usb3_prim_phy_aux_clk`**, `enable_reg=0xf054`.
The module is the baseline build, not an old/compat-patched variant.

`msm_ssphy_qmp_get_clks()` calls
`clk_set_rate(aux_clk, clk_round_rate(aux_clk, ULONG_MAX))` **during probe**.
It does not enable the clock or run `usb_phy_init()`, but it is a wrong-resource
rate request at probe:
- 194 is a SEC-PHY pipe branch (`CLK_SET_RATE_PARENT`) under the SEC pipe mux
  at `0x10060`; it can select/retune that mux, and the error is ignored. It does
  not turn on or program the USB0 SS PHY.
- The same module also matches/binds `ssphy@88eb000` when its supplies resolve (enabled, controller disabled);
  its `aux_clk=200` is `gcc_aggre_ufs_card_axi_hw_ctl_clk` (`0x750cc`) and the
  probe-time rate request can propagate to the UFS-card AXI RCG.  This is the
  UFS-card tree, not the main UFS-PHY storage tree, but it is an unintended
  cross-subsystem write.  The candidate's loader only gate-checks 88e8000, so
  88eb000 is not disabled.

No probe failure results (`clk_set_rate(NULL)`/`clk_round_rate(NULL)` return 0;
a registered wrong clock returns values that are ignored), so **a successful
bind is not a clock-contract validation**.  The USB0 aux (185) is never acquired
or enabled; when the glue later calls `usb_phy_init()` the PHY would program
without it.  Do not boot this candidate as a "validated SS PHY" step; fix the
ids (or at least disable `88eb000`) first.  Full note:
[`evidence/candidate-9073883-ssphy-clock-reset.md`](evidence/candidate-9073883-ssphy-clock-reset.md).

The candidate's runtime gate (`ssphy_target_dt_ready()`,
`source/ssphy_runtime.c.inc:388-455`) checks compatible/reg/extcon/status and
logs `clocks_hex`/`resets_hex`, but it does not compare the clock ids with the
5.15 values.  The gate therefore passes with `aux_clk=194`; its own log will
show the wrong `clocks_hex` unless someone reads it against this table.

HS "BOUND" means only the **get** phase: RPMh CXO (clock 0) and GCC reset 27
resolved, and the HS driver bound.  `clk_prepare_enable(ref_clk_src)` and the
reset assert/deassert run in `msm_hsphy_init()` via the glue's
`usb_phy_init()`, which has not run.  HS enable/init remains untested.

## 1. Identity of the audited artifacts

| item | value |
|---|---|
| packed base DTB | `usbpd-pdphy-iio-live-gate-20261129/candidate/dtb-v3e.dtb`, SHA-256 `fbbc3359587697fd572097014290f5f5a0efc0f30e8c3fd0902de136cc332aca` |
| baseline boot image | `49a2b1f4a5d7a650cfe7975209da6f6863aef2e33f7cd662c576c8b31199c5af` (31 modules) |
| exact kernel Image | `0ff4cfba48ec933b9aa5683a3ccd0240e0f1640ea1cd1c544fc261e29448de0d` |
| runtime capture | `…/usbfix-usbpd-pdphy-iio-live-reviewed-20261129/ffs-capture.bin`, SHA-256 `4bbfc4b2b333b6a0d81a9cee575565adb4c6bc0b0ea70acf04ab69c7ba71f094` |
| frozen stock DTBO | `dtbo/dtbo.0`, SHA-256 `568bfdda1182c544dff3c6b3d5f1aeed0c75210b4c59b5435527c967792c1cf6` |
| stock 4.19 base DTB | `boot-dtb-split/dtb.0`, SHA-256 `32b1340b802f6254bde06ddf74b3350d40905544733a438854f7e0d5923a08eb` |
| offline base+stock-DTBO merge | SHA-256 `28386b83550287c64ee767cb8494d150f68e2e60864f4bda477aab32f8586c93` |

The candidate USB clock/reset property bytes are **byte-identical to stock
`dtb.0`** (see [`evidence/dtb-vs-stock-usb-props.txt`](evidence/dtb-vs-stock-usb-props.txt)).
For these USB properties the only relevant shim was the provider-compatible
rename; the clock/reset cells were not edited.  `PROGRESS.md:3068` records the
rename step (two compatible renames, no clock/reset edits).  That is the root
cause of this finding.

## 2. Method (why the mapping is not guessed from names)

1. **Packed DTB, not a re-decompiled text file.** A small FDT reader
   (`tools/fdt_parse.py`) reads the actual DTB and records every property's
   absolute byte offset.  Phandles are resolved inside the same blob:
   - `0x16` → `/soc/qcom,gcc@100000`, `compatible="qcom,gcc-sm8250","syscon"`,
     `#clock-cells=<1>`, `#reset-cells=<1>`.
   - `0x15` → `/soc/rsc@18200000/drv@2/clock-controller`,
     `compatible="qcom,sm8250-rpmh-clk"`, `#clock-cells=<1>`.
2. **Actual provider table from the shipped module.** `gcc-sm8250_clocks[]` is
   a 210-entry pointer array. In the linked `gcc-sm8250.ko`, each non-NULL slot
   has an `R_AARCH64_ABS64` relocation to the `.clkr` member of a static clock
   object; NULL slots have no relocation.  `tools/elf_clk_table.py` reconstructs
   id→object from those relocations, so the "actual" column is artifact
   evidence, not source reading.  `tools/elf_clock_name.py` additionally follows
   `&obj.clkr -> clkr.hw.init -> clk_init_data.name` through the ELF
   relocations, so the object names quoted below are the module's own strings.
   The reset map is read from `.rodata` with `tools/elf_reset_table.py`.
3. **Module provenance.** The packaged `gcc-sm8250.ko` (extracted read-only from
   the candidate CPIO) has SHA-256
   `fd5e24de433c4b9b22098928c626fdf08751696d9ad27d5311277aa23e9603b2`, byte-identical
   to `oneplus11_a16/kernel_platform/out/kona-thinlto/msm-kernel/drivers/clk/qcom/gcc-sm8250.ko`;
   its `.cmd` records the `msm-kernel` source path, and its vermagic is
   `5.15.197-g8b939bbf6d30-dirty`, matching the exact Image.
4. **Old side.** The 4.19 id→object table comes from the 4.19.325
   `gcc-kona` source (git object store, see
   [`evidence/4.19-source-provenance.md`](evidence/4.19-source-provenance.md)).
   The stock kernel image is 4.19.325 and contains `qcom,gcc-kona` /
   `qcom,kona-rpmh-clk` strings.  The old-target physical identity is
   cross-checked by identical register offsets in the 5.15 same-named objects;
   no mapping is accepted from name resemblance alone.
5. **Overlay.** The frozen stock DTBO entry 0 was merged offline
   (`ufdt_apply_overlay` output already retained by the iio-map candidate).
   `dump_dtb_contract.py` compares each USB node's `clocks`/`resets`/`status`
   bytes before and after the merge: **no change**; only `extcon` is added to
   `usb0` and `usb_qmp_dp_phy`; fragment 11 adds an extcon to the unrelated
`sde_dp` display node.

## 3. Provider and namespace results

- **Clock and reset are separate namespaces.**  GCC clock id 34 is
  `GCC_GPU_CFG_AHB_CLK` in the 4.19 clock namespace and
  `GCC_GPU_GPLL0_CLK_SRC` in 5.15; GCC **reset** id 34 is
  `GCC_USB30_PRIM_BCR` in both.  The shipped ELF clock table at index 34 is
  `gcc_gpu_gpll0_clk_src`; the shipped reset table at 34 is `0xf000`.  Any
  analysis that mixes the two numbers will be wrong.
- **RPMh clock 0** is `RPMH_CXO_CLK` in both 4.19 and 5.15 headers; the shipped
  `clk-rpmh.ko`'s `sm8250_rpmh_clocks[0]` is `sdm845_bi_tcxo` (the `xo.lvl`
  resource), registered (artifact table:
  `evidence/clk-rpmh-sm8250-elf-clock-table.json`).  This is the one clock row
  that is numerically and physically correct.
- **Registered empty slots** in the shipped 5.15 GCC module (binding ids with no
  table entry): 42 (`GCC_NPU_CFG_AHB_CLK`), 196 (`GCC_VIDEO_AHB_CLK`),
  199 (`GCC_VIDEO_XO_CLK`).  The artifact array is 210 entries; these three have
  no relocation and therefore return NULL from `qcom_cc_clk_hw_get()`.
- Reset ids 27/34/36/38/39/41 are present with the same offsets in the 5.15
  reset table and in the 4.19 source.

## 4. USB0 controller (`/soc/ssusb@a600000`, clocks at DTB offset `0x4244c`)

`dwc3-msm.ko` gets these by name in `dwc3_msm_get_clk_gdsc()` at probe; it
enables them in `dwc3_clk_enable_disable()` on runtime resume / link reset.

| con_id | DT id | 5.15 actual object (shipped .ko) | actual offset | intended 5.15 | intended offset | verdict |
|---|---:|---|---:|---|---:|---|
| core_clk | 182 | `gcc_usb30_sec_mock_utmi_clk_src` (rcg2) | 0x10038 | `gcc_usb30_prim_master_clk` (173) | 0xf010 | WRONG |
| iface_clk | 15 | `gcc_cfg_noc_usb3_sec_axi_clk` | 0x1007c | `gcc_cfg_noc_usb3_prim_axi_clk` (14) | 0xf07c | WRONG |
| bus_aggr_clk | 8 | `gcc_aggre_usb3_sec_axi_clk` | 0x10080 | `gcc_aggre_usb3_prim_axi_clk` (7) | 0xf080 | WRONG |
| utmi_clk | 184 | `gcc_usb30_sec_sleep_clk` | 0x10018 | `gcc_usb30_prim_mock_utmi_clk` (175) | 0xf01c | WRONG |
| sleep_clk | 187 | `gcc_usb3_prim_phy_com_aux_clk` | 0xf058 | `gcc_usb30_prim_sleep_clk` (178) | 0xf018 | WRONG |
| xo | 199 | **NULL / unregistered** | — | `gcc_usb3_sec_clkref_en` (190) | 0x8c010 | HOLE |
| core_reset | 34 | `GCC_USB30_PRIM_BCR` | 0xf000 | same | 0xf000 | OK |

Notes:

- The six clocks are the stock 4.19 values `0xb6/0x0f/0x08/0xb8/0xbb/0xc7`.
  The 4.19 driver objects at those ids are exactly the intended PRIM clocks
  (`0xf010/0xf07c/0xf080/0xf01c/0xf018/0x8c010`); the 5.15 provider renumbered
  the same physical objects to `0xad/0x0e/0x07/0xaf/0xb2/0xbe`.
- `dwc3-msm-core.c` has **no `devm_clk_get(..., "xo")`** at all (grep: zero
  hits).  The `xo` mismatch therefore does not affect this driver's probe; it
  also means the intended `GCC_USB3_SEC_CLKREF_EN` is not voted through this
  property in either mapping.  Whether that branch needs a separate explicit
  vote is outside this audit.
- At probe, `clk_set_rate(core_clk, …)` targets the **SEC** mock-UTMI root, and
  `clk_set_rate(sleep_clk, 32000)` targets the **PRIM PHY COM AUX** branch/source
  (its `CLK_SET_RATE_PARENT` flag attempts to propagate).  Both are
  wrong-resource side effects, not merely "unused clocks".
- At runtime resume, the intended PRIM master branch `0xf010` is never enabled.
  The controller's own register block is then touched by the child probe.
- Object shape/parent chain (full fields in the CSV): 182 is an `clk_rcg2`
  root-generator with `HW_CLK_CTRL_MODE`, not a branch gate; 15 and 8 are
  branches parented to the **SEC** master source; 184 is a parentless SEC sleep
  branch; 187 is a branch parented to the PRIM PHY AUX source with
  `CLK_SET_RATE_PARENT`; 197/198 are VIDEO AXI branches (`198` has no
  `set_parent` op).  Voting 182/184 therefore cannot close the PRIM master gate.
- `USB3_GDSC-supply`/`dpdm-supply` and the PHY LDOs are outside this
  clock/reset audit; their individual binding state is not re-claimed here.

## 5. HS PHY (`/soc/hsphy@88e3000`, DTB offset `0x42a00`)

| con_id | DT id | provider / object | offset | verdict | runtime |
|---|---:|---|---:|---|---|
| ref_clk_src | 0 | RPMh `RPMH_CXO_CLK` / `sdm845_bi_tcxo` | `xo.lvl` | OK | **BOUND**, get proven |
| phy_reset | 27 | `GCC_QUSB2PHY_PRIM_BCR` | 0x12000 | OK | **BOUND**, get proven |

Live FDT evidence from the 49a2b1f4 capture:
`HSPHY-DT-LIVE … clocks_hex=0000001500000000 reset_names=phy_reset resets_hex=000000160000001b`
and `HSPHY-WAIT result=BOUND`.  This proves the *get* phase and the device's
actual property bytes for this node.  It does **not** prove `msm_hsphy_init()`
clock enable/reset assert (the glue is unloaded, so init has not run).

## 6. USB0 SS PHY (`/soc/ssphy@88e8000`, DTB offset `0x43060`)

| con_id | DT id | 5.15 actual | actual offset | intended 5.15 | intended offset | verdict |
|---|---:|---|---:|---|---:|---|
| aux_clk | 194 | `gcc_usb3_sec_phy_pipe_clk` | 0x1005c | `gcc_usb3_prim_phy_aux_clk` (185) | 0xf054 | WRONG |
| pipe_clk | 197 | `gcc_video_axi0_clk` | 0xb024 | `gcc_usb3_prim_phy_pipe_clk` (188) | 0xf05c | WRONG |
| pipe_clk_mux | 198 | `gcc_video_axi1_clk` (branch, no set_parent) | 0xb028 | `gcc_usb3_prim_phy_pipe_clk_src` (189) | 0xf060 | WRONG |
| pipe_clk_ext_src | 1 | `gpll0_out_even` | 0x0 | DT fixed-clock `usb3_phy_wrapper_gcc_usb30_pipe_clk` | — | WRONG PROVIDER |
| ref_clk_src | 0 | RPMh `RPMH_CXO_CLK` | `xo.lvl` | same | same | OK |
| com_aux_clk | 196 | **NULL / unregistered** | — | `gcc_usb3_prim_phy_com_aux_clk` (187) | 0xf058 | HOLE |
| global_phy_reset | 36 | `GCC_USB3_DP_PHY_PRIM_BCR` | 0x50008 | same | same | OK |
| phy_reset | 38 | `GCC_USB3_PHY_PRIM_BCR` | 0x50000 | same | same | OK |

Notes:

- In 4.19, `&gcc 1` is the dummy `usb3_phy_wrapper_gcc_usb30_pipe_clk` (a GCC
  clock).  In 5.15 that clock moved to a **DT fixed-clock node**; the 5.15
  `kona-usb.dtsi` references `<&usb3_phy_wrapper_gcc_usb30_pipe_clk>` as the
  fourth clock.  The base DTB has no such node (`grep` = 0), so id 1 now resolves
  to `gpll0_out_even` — a registered but entirely wrong object.
- Even after swapping `198 → 189`, `clk_set_parent(pipe_clk_mux, gpll0_out_even)`
  would fail because the mux's 5.15 parent is the fixed clock, not GPLL0.  The
  fixed-clock node and the GCC node's clock input are both required.
- Probe itself only gets clocks/resets (`msm_ssphy_qmp_get_clks()`); enable is
  in `msm_ssphy_qmp_init()` → `msm_ssphy_qmp_enable_clks(true)`, called from
  `usb_phy_init()` in the glue's `dwc3_msm_core_init()`.  So an SSPHY-only boot
  can show a successful bind with all of these clocks still wrong.

## 7. Secondary SS PHY (`/soc/ssphy@88eb000`) — out of USB0, but it binds

`ssusb@a800000` (USB1 controller) is `status="disabled"`, but the QMP-v2 PHY node
`ssphy@88eb000` has no status and the same `phy-msm-ssusb-qmp` driver matches it.
Its clocks are also stock 4.19 ids and are wrong in 5.15:

| con_id | DT id | 5.15 actual | intended 5.15 |
|---|---:|---|---|
| aux_clk | 200 | `gcc_aggre_ufs_card_axi_hw_ctl_clk` | `gcc_usb3_sec_phy_aux_clk` (191) |
| pipe_clk | 203 | `gcc_ufs_card_ice_core_hw_ctl_clk` | `gcc_usb3_sec_phy_pipe_clk` (194) |
| pipe_clk_mux | 204 | `gcc_ufs_card_phy_aux_hw_ctl_clk` | `gcc_usb3_sec_phy_pipe_clk_src` (195) |
| pipe_clk_ext_src | 2 | `gpll4` | fixed-clock `usb3_uni_phy_sec_gcc_usb30_pipe_clk` |
| ref_clk_src | 0 | RPMh `RPMH_CXO_CLK` | same (OK) |
| ref_clk | 199 | **NULL / unregistered** | `gcc_usb3_sec_clkref_en` (190) |
| com_aux_clk | 202 | `gcc_ufs_card_axi_hw_ctl_clk` | `gcc_usb3_sec_phy_com_aux_clk` (193) |

Resets 39 (`GCC_USB3_PHY_SEC_BCR`, 0x5000c) and 41
(`GCC_USB3PHY_PHY_SEC_BCR`, 0x50010) are correct.

Why this matters even for a USB0-only bring-up: if `phy-msm-ssusb-qmp.ko` is
loaded, it matches/binds this node too when its supplies resolve.  Probe does
`clk_set_rate(aux_clk, clk_round_rate(aux_clk, ULONG_MAX))`; here `aux_clk` is a
UFS-card AXI branch, so the USB1 PHY probe would retune a UFS clock.  It does
not enable clocks at probe, so the risk is limited, but it is an unintended
cross-subsystem touch.  A USB0-only candidate should either fix these ids or
add `status = "disabled"` to `ssphy@88eb000` (standard property; not done by
this audit).

## 8. EUD clock (existing finding, not re-audited)

`/soc/qcom,msm-eud@ff0000` has `clocks = <&gcc 42>`,
`clock-names = "eud_ahb2phy_clk"`, `status="ok"`, no resets.

- 5.15 GCC id 42 is `GCC_NPU_CFG_AHB_CLK`; the shipped module has **no entry**
  at index 42 → NULL slot.
- 4.19 source id 42 is `GCC_NPU_BWMON_CFG_AHB_CLK`; neither 4.19 nor 5.15 has
  a GCC clock macro named `eud_ahb2phy`.  So this was already a semantic
  mismatch in the stock numbering, not a simple kona→sm8250 shift.
- `eud.c` only gets this clock when `qcom,eud-clock-vote-req` is present (it
  is), and then checks `IS_ERR()`.  A NULL slot returns NULL, `IS_ERR(NULL)` is
  false, and `clk_prepare_enable(NULL)` is a no-op.  This is **not** a probe
  failure; it means no AHB2PHY vote.  Whether EUD's SCM/IRQ path needs that vote
  is in the DeepSeek EUD scope, not here.
- Do not confuse this with **reset** id 42: `GCC_USB_PHY_CFG_AHB2PHY_BCR`
  (offset `0x6a000`) exists and is correct in the reset namespace.  Same number,
  different resource; it is not a clock and the EUD node has no resets.
- No DT id swap exists for this row: 5.15 gcc-sm8250 registers no EUD/AHB2PHY
  clock at all.  The only standard-DT options are to drop/mark the clock
  optional (driver review) or leave it (current behavior).  This draft invents
  nothing.

## 9. Why no clock error will appear at probe (important for gates)

The 5.15 qcom provider returns **NULL** (not `ERR_PTR`) for an unregistered
slot: `qcom_cc_clk_hw_get()` returns `cc->rclks[idx] ? &…->hw : NULL`
(`common.c:283-297`).  `clk_get()` passes that to `clk_hw_create_clk()`, whose
`IS_ERR_OR_NULL(hw)` branch returns `ERR_CAST(hw)` — i.e. NULL.  `devm_clk_get()`
checks `IS_ERR()`, which is false for NULL.  `clk_prepare()`, `clk_enable()`,
`clk_round_rate()` and `clk_set_rate()` all return 0 for NULL.

Therefore:

| failure class | probe result | later result |
|---|---|---|
| wrong but registered id | valid clk; probe proceeds | wrong clock voted / wrong rate propagated |
| unregistered hole | NULL clk; probe proceeds | silent no vote |
| wrong provider shape (pipe ext) | valid wrong clk (gpll0/gpll4); probe proceeds | `clk_set_parent()` fails/ignored; pipe clock wrong |

This is the opposite of a fail-fast error.  A "bind success" gate, including the
SSPHY-only candidate's bind, cannot validate this contract.

## 10. What is runtime-proven, what is only parsed

| row group | evidence level |
|---|---|
| GCC and RPMh provider identity/binding | **runtime**: `gcc BOUND` in the 49a2b1f4 capture; RPMh CXO is the HS PHY clock and HS is BOUND |
| HS PHY clock 0 + reset 27 | **runtime get**: live FDT bytes match the packed DTB; driver BOUND. Enable/assert phases not run |
| USB0 controller clocks/reset | **static + artifact**: packed DTB + shipped `gcc-sm8250.ko` table; glue not loaded, probe not attempted |
| USB0 SS PHY clocks/resets | **static + artifact**: packed DTB + shipped table + merged overlay; driver not loaded |
| SS PHY1 clocks/resets | **static + artifact**; driver not loaded |
| EUD clock 42 | **static + artifact**; driver not loaded |
| device actual FDT for ssusb/ssphy/EUD | **unknown**: only the HS PHY node was dumped live; the bootloader's actual overlay application for the other nodes is not independently established |

## 11. Overlay (before/after) result

The frozen DTBO adds only `extcon` to `usb0` (fragment 9) and to
`usb_qmp_dp_phy` (fragment 10); fragment 11 adds an extcon to `sde_dp`, which
is display/DP, not a USB controller.  It does
not set `clocks`, `clock-names`, `resets`, `reset-names`, `status`, or any
fixed-clock/pipe-clock node.  Offline merge check:
`overlay_property_change = {}` for all audited nodes.  So the mismatch is in the
base DTB, not introduced or repaired by the overlay.  It also means a target-DT
fix to these properties will not be overwritten by the stock overlay.

## 12. Minimal fix (target DT only; private draft, not applied)

The full draft is [`draft/usb0-clock-reset-fix.dtsi`](draft/usb0-clock-reset-fix.dtsi).
It was compiled in `/tmp` against the current base DTS for syntax and decoded
with the shipped ELF table; the result is
[`evidence/draft-validation.txt`](evidence/draft-validation.txt).  Nothing was
applied to the shared tree or any boot image.

Minimal USB0 changes:

| resource | change |
|---|---|
| ssusb clocks | `182→173`, `15→14`, `8→7`, `184→175`, `187→178`, `199→190` |
| ssusb reset | none (34 correct) |
| ssphy0 clocks | `194→185`, `197→188`, `198→189`, `196→187`; replace `<&gcc 1>` with the fixed-clock phandle |
| ssphy0 resets | none (36/38 correct) |
| gcc node | add `usb3_phy_wrapper_gcc_usb30_pipe_clk` (and `usb3_uni_phy_sec_gcc_usb30_pipe_clk`) to `clocks`/`clock-names` |
| fixed-clock nodes | add the two `fixed-clock` nodes under `/soc/clocks` (1000 Hz, as in 5.15 `kona.dtsi`) |
| EUD clock | no id swap exists; leave or make optional in a separate EUD review |
| ssphy1 | fix ids (`200→191`, `203→194`, `204→195`, `199→190`, `202→193`, ext fixed clock) or add `status="disabled"` for USB0-only work |

The draft also adds the missing argument cell for the existing `sleep_clk`
entry in the gcc `clocks` property (`<0x373 0x00>`); `sleep-clk` advertises
`#clock-cells=<1>` but the stock DTB supplied none.  This is a separate,
pre-existing malformed specifier, but it must be fixed when appending the new
pipe-clock entries, otherwise the parser can consume the next phandle as the
missing argument and misalign every following specifier.

## 13. Limits and non-claims

- This audit does **not** claim the controller or UDC has failed.  The glue has
  not been loaded in the baseline (`a600000.ssusb not-bound`,
  `a600000.dwc3 not-bound`, `UDC absent` are "not attempted", not "tried and
  failed").
- It does not re-audit EUD/SCM implementation, dr_mode/role-switch, IOMMU/SMMU,
  PDPHY/IIO, TLMM, or the seven IRQs.  The GLM main review's corrections are
  respected: no EUD load is authorized by this report, and no UDC conclusion is
  drawn.
- It does not use the polluted `common/.config`.  Configuration claims, where
  any, are from the exact vmlinux IKCONFIG snapshot used by the GLM audit.
- The 5.15 "actual" side is artifact-proven; the 4.19 "old target" side is
  source-proven from 4.19.325 `gcc-kona` (the exact OOS source is not in the
  workspace).  The register-offset equality with the 5.15 same-named objects
  is the cross-check that avoids name-similarity guessing.
- The actual device FDT is only known for `hsphy@88e3000` (live dump matches
  the packed DTB).  For `ssusb`, `ssphy@88e8000`, `ssphy@88eb000` and EUD the
  analysis uses the packed base DTB plus the offline stock-overlay merge;
  bootloader-side application of entry 0 for those nodes is not re-proven here.

## 14. Files

| file | content |
|---|---|
| `report.md` | this report |
| `EARLY_ALERT.md` | short pre-controller-init warning |
| `perresource-clock-reset.csv` | 27-row per-resource contract table |
| `perresource-clock-reset.json` | same rows, typed |
| `evidence/dtb-usb-clock-reset-contract.json` | packed DTB + merged DTB node/property/offset dump, phandle resolution |
| `evidence/dtb-vs-stock-usb-props.txt` | candidate USB props byte-identical to stock `dtb.0` |
| `evidence/gcc-sm8250-elf-clock-table.json` | id→object (+NULL holes) from shipped module relocations |
| `evidence/candidate-9073883-elf-clock-name.txt` | per-index `clk_init_data.name` strings resolved from the candidate's GCC module |
| `evidence/gcc-sm8250-elf-reset-table.json` | reset offset/bit table read from shipped module `.rodata` |
| `evidence/clk-rpmh-sm8250-elf-clock-table.json` | RPMh `sm8250_rpmh_clocks` from shipped `clk-rpmh.ko` (index 0 = `sdm845_bi_tcxo`) |
| `evidence/provider-source-extract.json` | parsed 5.15/4.19 clock objects, tables, resets, headers |
| `evidence/gcc-sm8250-key-lines.txt` | source line anchors |
| `evidence/header-id-lines.txt` | 5.15 vs 4.19 header id anchors, including 185/194 |
| `evidence/consumer-phases.txt` | get/enable/reset phases and NULL semantics |
| `evidence/runtime-capture-excerpt.txt` | baseline bind/DT evidence, 88eb000 caveat |
| `evidence/dtbo-usb-fragments.txt` | stock overlay fragments + merge result |
| `evidence/4.19-source-provenance.md` | 4.19 reference identity/limits |
| `evidence/candidate-9073883-ssphy-clock-reset.md` | candidate 9073883: same DTB/GCC module, 194 ELF proof, probe-time rate effects, HS bound/enable meaning |
| `evidence/candidate-9073883-elf-clock-name.txt` | raw per-index ELF `clk_init_data.name` resolution for the candidate's GCC module |
| `evidence/draft-validation.txt` | draft compile/decode check |
| `evidence/input-hashes.txt` | all input/module/source hashes |
| `draft/usb0-clock-reset-fix.dtsi` | private, unapplied target-DT draft |
| `tools/` | reproducible read-only parsers/builders |
