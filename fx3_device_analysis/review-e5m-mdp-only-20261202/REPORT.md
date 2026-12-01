# Find X3 E5m MDP-only isolation

E5d (b23741e6) reached MDP, primary display, DSI controller/PHY/PLL and
RSC platform probe. The component master still waited for the secondary.
E5k reached past the secondary reset-GPIO parse barrier, then lost USB.
E5l (12d59d98, module ac1714f3) removed all secondary sharing and also
lost USB, roughly 9 seconds after 18d1:d00d enumeration. Neither failure
has a 5.15 dmesg or post tail. Secondary reset sharing is therefore
unnecessary for the observed failure. The first master bind and work
that follows it are the suspect interval. USB alone cannot distinguish a
fabric lockup, a kernel fault, a watchdog event or an isolated USB loss.

## First-bind path and ranked hazards

1. **MDP power and first MMIO, highest priority.** The SDE component
   master invokes `msm_drm_component_init`, which initializes MDSS and
   binds components, then calls the KMS helper and `sde_kms_hw_init`.
   That maps MDP, VBIF RT, optional REG_DMA and SID resources.
   `sde_hw_catalog_init -> sde_hw_ver_parse_dt` supplies the revision
   before resource-manager setup. Runtime resume reaches
   `sde_power_resource_enable` (regulators, core/bus clocks and
   interconnect bandwidth). Check DISP_CC GDSC/core and GCC HF/SF AXI
   readiness, mmss_noc paths and RPMh completion. A successful clock
   lookup in E5d says little about the first vote or first powered access.
   After MMU setup, REG_DMA, RM, interrupt, VBIF, UIDLE and SID setup
   run. The runtime POST_ENABLE callback touches IRQ state and, when
   splash is absent, runs `sde_vbif_init_memtypes`,
   `sde_kms_init_shared_hw` (including MDP top/UBWC setup), and LUTDMA
   VBIF remap. IRQ preinstall/install causes another runtime resume
   before registration. Suspend/power unwind can reach VBIF AXI halt
   when RSC is unavailable. MMIO against an unclocked target or a
   fabric transaction stalled behind an incomplete vote can block.
2. **Display SMMU, also before registration.** `_sde_kms_mmu_init`
   allocates address spaces, maps splash for the unsecure domain when
   present and calls `enable_smmu_translations` on 5.15. The effective
   DT has unsecure SID 0x820/mask 0x402 with early-map, and secure SID
   0x821/mask 0x400 with VMID 0xa. VMID 0xa belongs to the secure
   node. A bootloader splash stream changing translation state, stale
   stream routing, TBU/CB power or firmware ownership are plausible.
   An absent optional domain can be skipped; a translation-enable
   error follows cleanup. Secure display SCM transitions during
   protected commits need separate evidence.
3. **Primary DSI bind and splash.** `component_bind_all` reaches
   `dsi_display_bind` before SDE hardware init. It initializes the
   ctrl/PHY driver resources, registers clock-manager callbacks and the
   MIPI host. MIPI host registration is distinct from programming the
   host registers. If inherited splash is recognized, SDE RM inspects
   inherited CTL/interface state and `sde_kms_cont_splash_config` can
   reach `dsi_display_cont_splash_config` before `drm_dev_register`.
   That votes MDP and enables link clocks, exposing the DSI PLL and
   core clock path. With no inherited splash, panel first prepare is
   generally driven by the first modeset, which may come from boot
   clients immediately after registration. It reaches
   `dsi_panel_pre_prepare` and panel regulator/reset, DSI core clock
   and PHY enable, host configuration and link clock/PLL, host engines,
   panel prepare/enable command transfer and TE/vblank waits. Check
   the order against splash/VM branches. A missing TE or PLL lock can
   time out, while a power/interconnect or MMIO failure may leave the
   bus inaccessible. No evidence yet places E5l at reset, TE or commands.
4. **RSC and interconnect transitions.** E5d platform RSC completion
   lowers suspicion of standalone probe. First KMS votes can still
   take `sde_power_handle` through `icc_set_bw` and
   `sde_rsc_client_state_update`, touching Kona RSC v3 drv/wrapper
   at 0xaf20000/0xaf30000, with hardware waits and sleep/wake
   programming. RSC callbacks, bandwidth aggregation and power unwind
   remain candidates if first vote or first idle transition is the last
   recorded stage. A deadlock is a hypothesis.

## Isolation and expected observation

Cut at `component_bind_all -> dsi_display_bind` first. Remove both
qcom,dsi-display matches and return -ENODEV at the top of their
platform probe. Suppress the module's DSI ctrl/PHY registration so
those blocks cannot be initialized by this module before master bind.
The separate PLL provider in the unchanged initramfs can still register
its clocks. E5m removes DSI consumers and their normal PLL enable path.
Suppress virtual writeback matching and registration too, so the card
has no connectors. DP is already compiled out. RSC remains a real
component match, so the list is nonempty and can reach master bind.

SDE creates planes/CRTCs from the catalog even without encoders.
Zero splash displays bypass DSI splash configuration. Expected on
success is a registered DRM card (normally card0) with no connector
entries and usable ADB. A real power/catalog/MMU/IRQ error may instead
return through existing cleanup with no card. The KMS helper can log
the underlying error while the outer bind path returns the earlier
status, so retain both the bind logs and the actual card observation.
There is no source-mandated no-connector errno. This candidate still
exercises the shared MDP hardware and cannot establish runtime safety
offline. It provides no first-light or GPU acceptance.

If it hangs, stop. The smallest follow-up is to add persistent
before/after breadcrumbs around the first runtime resume, catalog
version read, MMU translation enable and IRQ install to localize the
failure before changing votes or programming another register block.
If E5m registers the card, the next isolation is primary bind with
splash link-clock handoff and atomic panel prepare gated separately.
