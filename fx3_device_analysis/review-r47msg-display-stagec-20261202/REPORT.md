# E5c display Stage C: DT patch layer, binding fixes, probe-ready image

**Result: offline PASS, runtime UNVERIFIED.**

The candidate is `E5c-display-dt.img` (`6f5e6a8c…`). It contains:

- the r47m Image (#8);
- the Stage B 69-module initramfs, with only `msm_drm.ko` replaced;
- the patched base DTB `dtb-e5c-display.dtb` (`9bb1f2e6…`);
- the r38 cmdline.

All offline gates pass:

- **Payload readback:** byte-for-byte.
- **vmlinux∩modules:** 0.
- **module∩module:** 0.
- **this_module:** 960 for all 69 modules.
- **CRC:** 0 mismatches, 0 unresolved, across 4766 version entries.
- **Load order:** 0 errors.
- **Unknown options:** 0.
- **DT gate:** 39/39.

The qcom-scm/qseecom/sg modules are unchanged: `55a3cfd9`, `d8f9b6ee`, `e507b5fc`. The `/firmware/qcom_scm` node is also unchanged.

The Codex handback said only a DT patch was missing. That is **not sufficient**. Three blockers sit in DTBO-owned properties or in driver logic, and each one alone would stop `msm_drm` from ever binding or would crash it. They required a small `msm_drm` source fix and a rebuild (§2).

## 1. Display/GPU binding deltas (effective stock DT vs 5.15 drivers)

The effective DT is `dtb-v3e-qos` plus the stock `dtbo.0`, merged with libufdt. It was compared with the 5.15 `display-drivers`, `mdss-pll` and the clock/ICC/RPMh drivers that are actually shipped. GCC, DISPCC and GPUCC indices were resolved from the **ELF clock tables of the shipped .ko files**, not from headers.

| # | Area | Effective stock DT | 5.15 requirement | Owner | Fix |
|---|---|---|---|---|---|
| 1 | DISPCC parents | only `cfg_ahb_clk = <gcc 0x18>` | `fw_name "bi_tcxo"`/`"bi_tcxo_ao"` have no `.name` fallback. Without them, PLL0/1, AHB/ESC/VSYNC RCGs are orphaned and MDP rate setting fails. | base | `clocks = <gcc 23>, <rpmh 0>, <rpmh 1>` with names `cfg_ahb_clk, bi_tcxo, bi_tcxo_ao`. Kona 0x18 is sm8250 `GCC_DISP_HF_AXI_CLK`. ID 23 `GCC_DISP_AHB_CLK` is unregistered (always-on), so the driver gets a NULL clock. |
| 2 | GPUCC parents | no clocks | `bi_tcxo`, `gcc_gpu_gpll0_clk_src`, `gcc_gpu_gpll0_div_clk_src` | base | `<rpmh 0>, <gcc 34>, <gcc 35>`, as in 5.15 `kona.dtsi` |
| 3 | MDP GCC clocks | Kona IDs 24/25/26 | the shipped `gcc-sm8250.ko` uses sm8250 IDs. Today `gcc_iface` gets HF_AXI, `gcc_bus` gets SF_AXI and `gcc_nrt_bus` gets NULL. | base | 23/24/25 → NULL(AHB, critical), `gcc_disp_hf_axi_clk`, `gcc_disp_sf_axi_clk` |
| 4 | GPU GCC clocks | kgsl/gmu/kgsl-smmu/kgsl-iommu use Kona 22/38/39 | 38 is SNOC_DVM, 39 is **NPU_AXI**, 22 is PCIe SF TBU | base | 21/37/38 → `gcc_ddrss_gpu_axi`, `gcc_gpu_memnoc_gfx`, `gcc_gpu_snoc_dvm_gfx` |
| 5 | ICC/bus | `qcom,sde-data-bus`/`reg-bus` children with msm-bus vectors. There is **no mmss_noc provider**. | `interconnects` + `qcom,sde-data-bus0/1`, `qcom,sde-reg-bus` + `qcom,sde-reg-bus,vectors-KBps` (8 cells). These are optional in the driver, but without them nothing votes the MDP path after the qnoc `sync_state`. | base | New `interconnect@1740000 qcom,kona-mmss_noc` in free phandle 0x66c, with `skip-qos` and the apps voter like the other providers. Paths: MDP0/MDP1 → mc_virt EBI1, gem_noc APPSS → cnoc DISPLAY_CFG. reg vectors 0/0, 0/76800, 0/150000, 0/300000 KBps, taken from the stock msm-bus table. |
| 6 | Display RSC | `rsc@af20000` uses the flat 4.19 layout: no `qcom,drv-count`, and `sde_rsc_rpmh` is a direct child | The 5.15 `qcom_rpmh` needs `qcom,drv-count` + `drv@0/channel@0`. `sde_rsc` needs `rpmh_dev[0]` from a `qcom,sde-rsc-rpmh` device **whose parent is drv@0** (`get_rpmh_ctrlr` uses `dev->parent` drvdata). Today `disp_rsc` fails at `drv-count`, `sde_rsc` probe returns `-EINVAL`, and the `sde_rscc` connector never binds. | base | Add `qcom,drv-count = <1>` and `drv@0 { drv-id 0; tcs-offset 0x1c00; channel@0 { tcs-config ACTIVE0 SLEEP1 WAKE1 CONTROL0 FAST_PATH0 } }`. Move `sde_rsc_rpmh` under `drv@0`. Add `clocks = <dispcc RSCC_AHB(52)>`, as in 5.15 `kona.dtsi`, so fw_devlink orders it after dispcc. |
| 7 | Connector list | `mdss_mdp/connectors` = dp_display, wb, dsi-primary, dsi-secondary, sde_rscc | This build has DP off, so `dp_display` never calls `component_add` and the component master never binds. | **DTBO** | driver: skip unavailable connectors and `qcom,dp-display` when `!CONFIG_DRM_MSM_DP` |
| 8 | DSI PLL model | standalone `qcom,mdss_dsi_pll_7nm_v4_1` nodes, served by `mdss-pll.ko` | The 5.15 `dsi_phy` has no `pll-label`, so `pll_revision` stays 0 = **4nm**. The catalog then installs the 4nm `configure/pll_toggle` ops, which write through NULL `pll_base` on the first link-clock enable. | driver logic | driver: a missing `pll-label` means an external provider (`DSI_UNKNOWN_PLL`), so the PLL catalog is skipped and the ops stay NULL |
| 9 | Panel clock selection | panel `qcom,dsi-select-clocks = "mux_byte_clk0","mux_pixel_clk0"`, display `clocks` → PLL `BYTECLK_MUX_0`(6)/`PCLK_MUX_0`(9) | 5.15 only recognises the `pll_byte*`/`pll_dsi*` prefixes. Otherwise `pll_clks` stay NULL and `clk_set_parent(byte0_clk_src, NULL)` fails. | **DTBO** | driver: also accept `mux_byte*`/`mux_pixel*`. These are `dsi0_phy_pll_out_byteclk`/`_dsiclk`, which are exactly the dispcc RCG parents (global-name fallback). |
| 10 | Panel | ABL appends `msm_drm.dsi_display0=qcom,mdss_dsi_oplus20061_samsung_1440_3216_dsc_cmd_dvt_id07:` | 5.15 finds it with `of_find_node_by_name(mdp, …)`. The DTBO node exists (ctrl/phy 0, DSC cmd, 1080×2412@120/90/60 + WQHD). | DTBO | none. It is delivered by first-stage libmodprobe from `/proc/cmdline`. This is a **runtime check** (§4). |
| 11 | DSI ctrl/phy | `qcom,dsi-ctrl-hw-v2.4`, `qcom,dsi-phy-v4.1`, Kona dispcc IDs | match the 5.15 tables. Dispcc Kona IDs were ELF-verified (byte0/pclk0/esc0/mdp/vsync/lut/rot/rscc). | base | none |
| 12 | SDE SMMU | `smmu_sde_unsec` (SID 0x820/0x402, earlymap), `smmu_sde_sec` (0x821, `qcom,iommu-vmid = 0xa`) | same binding as 5.15 kalama (minus `dma-coherent`) | base | none. The secure CB hyp-assign is a runtime item. |
| 13 | mdss-pll | `iface_clk` only, `pll_base/phy_base/gdsc_base/dynamic_pll_base` | matches the Codex port's probe contract | base | none (fixed by #1, its iface parent chain) |
| 14 | cont-splash memory | `cont_splash_region@9c000000` (Kona name) | the Codex `sde_kms.c` fallback. **It was absent from the Stage B packaged module**, which was built before that edit. | driver | included by this rebuild |

The DP PLL/`dp_display` GCC IDs (pipe 197, iface 24) are also Kona-numbered. They were left alone because DP is not built and nothing binds those nodes.

## 2. Patch layers

- **`patches/0001-base-dtb-display-gpu-bindings.dts.patch`** covers items #1–#6. It is applied to the round-trip-identical decompile of `f7686af1`.
  - The semantic diff is exactly 19 edits.
  - No existing phandle moved, and the max phandle stays 0x704, so the DTBO rebases unchanged.
  - The libufdt merge with the stock DTBO succeeds, and the merged diff equals the base diff.
  - The procedure is in `BUILD.md`.
- **`patches/0002-msm_drm-kona-legacy-dt-binding-compat.patch`** covers items #7–#9 and is +25/−7 lines across `msm_drv.c`, `dsi_phy.c`, `dsi_pll.c` and `dsi_display.c`.
  - Rebuild: rc 0, 0 warnings, same flags, vermagic, 960 B `__this_module` and `depends`.
  - Every change is a compatibility branch for a binding the 5.15 code did not recognise. Nothing fakes or short-circuits probe, mode or connector state.

## 3. Expected first-probe evidence (E5c run)

The kernel lines below are in module load order. The strings were checked in the shipped modules.

1. **DISPCC:** `disp_cc-sm8250 af00000.qcom,dispcc: Registered DISP CC clocks`, with no orphan `disp_cc_pll0` (`/sys/kernel/debug/clk/disp_cc_pll0` parent `bi_tcxo`).
2. **PLL:**
   - `dsi_pll_clock_register_7nm: Registered DSI PLL ndx=0, clocks successfully` (and `ndx=1`).
   - `dsi_phy`: `no pll-label: external DSI PLL provider` followed by `DSI_0: Probe successful` (`DSI_1` too).
3. **Display RSC:**
   - `rpmh-rsc af20000.rsc` probes with no `drv-count` error.
   - `sde rsc index:0 probed successfully`.
4. **Component binding:**
   - `msm_drm ae00000.qcom,mdss_mdp: skip connector /soc/qcom,dp_display@ae90000`.
   - `bound soc:qcom,wb-display@0`, `bound soc:qcom,dsi-display-primary`, `bound soc:qcom,dsi-display-secondary`, `bound af20000.qcom,sde_rscc`.
   - `Successfully bind display panel 'qcom,mdss_dsi_oplus20061_samsung_1440_3216_dsc_cmd_dvt_id07 …'`.
5. **SDE init:**
   - `sde hardware revision:0x60000000`.
   - `[drm] cont_splash enabled in 1 of 1 display(s)`.
   - **`[drm] Initialized msm_drm 1.4.0 20130625 for ae00000.qcom,mdss_mdp on minor 0`**. It reports 1.4.0 because the 5.15 driver declares 1.4; stock 4.19 prints 1.3.0. The vendor `drmOpen("msm_drm")` matches the name, not the version.
6. **Device nodes:**
   - `/dev/dri/card0` and `renderD128`.
   - `/sys/class/drm/card0-DSI-1` with status `connected` and modes including `1080x2412` @120.
   - `/sys/module/msm_drm/parameters/dsi_display0` = the dvt_id07 string.
7. **Composer, if E5c runs without `vendor.display.enable_null_display`:**
   - no `drmOpen failed`;
   - `HWInfoDRM`/`CoreImpl::Init` succeed;
   - `HWCSession::Init` creates the primary built-in display with no SIGSEGV at `Init+0x748`;
   - IComposer 2.4 is registered;
   - SurfaceFlinger sees the primary display.

   SurfaceFlinger is then expected to stop in RenderEngine or gralloc (§4, P0).

If any step stops, its absence localises the fault. Capture `/sys/kernel/debug/devices_deferred`, `/sys/kernel/debug/clk/clk_summary` (`dsi0_phy_pll_out_*`, `disp_cc_mdss_mdp_clk`) and `/sys/kernel/debug/interconnect/interconnect_summary` (qxm_mdp0/1).

## 4. Remaining blockers and risks (ranked)

- **P0, outside this image's scope:**
  - **GPU:** KGSL is loaded, but its DT is still 4.19. The `qcom,gpu-bus-table` msm-bus has no ICC `gpu_icc_path`. The zap/PAS firmware path, speed-bin/qfprom and the GMU are unverified, so `/dev/kgsl-3d0` is not expected yet.
  - **ION:** heap 25 (SYSTEM) is still missing from the `/dev/ion` shim.

  SurfaceFlinger/RenderEngine/gralloc will stop on these even if `msm_drm` binds.
- **P1, panel selection:** this depends on ABL appending `msm_drm.dsi_display0` on the 5.15 boot, and on first-stage libmodprobe forwarding it from `/proc/cmdline`. The 5.15 `/proc/cmdline` tail has never been captured in full; reserve5 truncates it. If the parameter is missing, the DSI parser path requests firmware `dsi_prop` and falls back to `qcom,dsi-default-panel` = **oppo19065**, which is the wrong panel. Check `/sys/module/msm_drm/parameters/dsi_display0`.
- **P1, secondary display:** `dsi-display-secondary` (default panel oppo19065, same ctrl/phy) must also probe and `component_add`, or the master stays unbound. Stock 4.19 bound it. Its 5.15 panel parse is unverified.
- **P1, PLL path:**
  - The ported 7 nm PLL handoff (VCO `recalc_rate`, which sets `handoff_resources`) and the first `clk_set_rate` through `dispcc byte0/pclk0 → dsi0_phy_pll_out_* → mux → src → VCO` are untested.
  - DFPS trim codes are deliberately not read.
  - SSC is on, as in stock.
- **P1, new MMIO and bus state:**
  - `qcom_rpmh` now probes `disp_rsc` (MMIO 0xaf20000). fw_devlink orders it after dispcc, and stock 4.19 reads the same register early.
  - `qnoc-kona` now registers `mmss_noc`. MM BCMs start at the ICC initial/max vote until `sync_state`.
  - Both are new hardware touch points relative to r47m-sg.
- **P2, display RSC solver mode:** there is no disp-voter path (`MASTER_MDP0_DISP` and the rest). Command-mode idle and RSC solver transitions may drop MMNOC/DDR votes. Watch for underflow or ping-pong timeouts after idle.
- **P2, SMMU:**
  - Splash scanout depends on how `arm_smmu` handled SID 0x820 at its earlier probe. This is a pre-existing state; check for context faults on cb for 0x820.
  - The secure CB (vmid 0xa) needs the `secure_buffer`/hyp-assign path to work for protected content. It is not needed for first light.
- **P2, interconnect migration:** the remaining 4.19 msm-bus vector nodes (rotator, rsc ebi/data bus, kgsl) are ignored by 5.15. The rotator is disabled.

No display success, connector or property has been faked. All of §3 is a prediction for one reviewed run.

## 5. Smallest next action

- Run E5c once under the standing authorization:
  - same runner;
  - TEE gate kept;
  - **`vendor.display.enable_null_display` NOT set**, so `HWCSession::Init` meets the real DRM.
- Capture the kernel lines in §3.1–§3.6, the debugfs files listed in §3, `/proc/cmdline`, and the composer/SurfaceFlinger log.
- The rollback order is unchanged: r47m-sg → stock #155.
