# E5at productionization audit

## Finding

E5at proves that the Find X3 command-mode panel can be cold-initialized, receive DISPLAY_ON, and show a complete 1080x2412 frame after a helper-issued DRM modeset. It does not yet prove the normal Android HWC first-modeset path or Android brightness control. The E5at capture showed `cold_post_on rc=0`, DCS status `0x0A=0x9f`, and a full-panel optical frame, while its helper timed out waiting for the backlight class node at 9.344 s.

All package facts below come from the E5at readback, its 94-record newc comparison, the inherited E5ap/E5aq gate reports, and the staged source. The image was not rebuilt or re-run for this audit.

## Image and payload identity

| Image member | E5at identity | E5at source and significance |
|---|---|---|
| Boot image | `E5at-cold-display-on.img`, SHA-256 `61e5d6b24ea5f565f7b6a54b573bdc9b21693d3f22281df286ac7f6ff3d50a75`, 79,908,864 bytes | [payload-readback.txt](../review-e5at-cold-post-on-20261202/payload-readback.txt) |
| Kernel Image | SHA-256 `e1b813fd902f1cde815ce3f2371e150c5e46968bb15d09c3718194d7764dec56`, 41,875,968 bytes | The r47m Image; byte-identical to the E5as baseline. |
| DTB | `dtb-e5s-display.dtb`, SHA-256 `8a3ff3f664879d1ae295af34782131ef33ad005ff90dc8b1d9e934ea19728d66`, 574,955 bytes | Unchanged through E5at. It contains the SDC FHD 120 Hz panel data and the existing `qcom,mdss-dsi-post-on-backlight` command; it has no `qcom,sde-intf-tear-irq-off`. |
| Packed initramfs | SHA-256 `c68963b293f56ad703688bab18cbe9d6ccdc7d35f3529daf682d145c30d5f54f`, 37,449,615 bytes | 94 newc records. E5at changed exactly two records from E5as. |
| Kernel cmdline | SHA-256 `737a83ca75a1599df0fe4fe19705448ded1c117a4b9453fd01993d9bb8872c7f` | Unchanged from E5as. |

### Display modules, option and helper

| Member | SHA-256 in E5at | Source location / line | Classification |
|---|---|---|---|
| `lib/modules/5.15/msm_drm.ko` | `e57aacfcd178510571791755b6510b1c91410a886389e19898f0b6a9ea9ef9a1` | Compiled from [E5at staged display source](../review-e5at-cold-post-on-20261202/src/display-drivers/msm/). E5ap predecessor `45ab9c59a5c2ce5dc72381e0bca0d56107f9d3cb00c90ab38fbe0c16220cde22`. | Keep functional cold route quiesce, PHY v4.1 acceptance, optional pingpong ops handling, and reglog lifetime fix. Replace the opt-in and hardcoded TE fallback as described below. Keep 0x29 behavior, then move it to a generic panel-command path. Remove `FX3SEL` diagnostics after the transition is accepted. |
| `lib/modules/5.15/dispcc-sm8250.ko` | `dd866fe96ed273c77b425d9a8532295b1a0c1a88ef0b27260a6ec6713b5d8767` | [dispcc-sm8250.c:291-301](../review-e5ap-devin-build-20261202/src/clocks/dispcc-sm8250.c:291), `:796-807`, `:876-887`, and branch definitions at `:1095-1434`. | The seven `CLK_DONT_HOLD_STATE` flags are a boot-clock handoff workaround with a demonstrated dependency: removing only the four leaves previously left the three RCG parents holding the PLL. Keep until explicit inherited-clock ownership replaces them or the boot path no longer hands off an active splash. |
| `lib/modules/5.15/mdss-pll.ko` | `8c0812509a4da3fdfbfd22a47d92e50975a75809a9b6b3adb6f6cbca6105ecd0` | [dsi_pll_7nm.c:1583-1590](../review-e5aq-devin-build-20261202/src/mdss-pll/dsi_pll_7nm.c:1583). | Keep. This fixes the 5.15 CCF cached-rate restore dereference of cleared `hw->init`, exercised after cold link drop. The call now invokes `vco_7nm_set_rate()` directly. |
| `lib/modules/5.15/modules.options` | `d8de2285dd9c883c304846e1251f714bc1f443f94fbd9ac45c8ec1374ef4263f` | [packed options](../review-e5ap-devin-build-20261202/logs/modules.options), final line: `options msm_drm fx3_cold_takeover=1`. | Test-only opt-in; remove only when the takeover is gated by real splash detection. Other existing module options are outside this display cleanup. |
| `fx3-drm-test` | `4d96068e6469256d9b94ce06b65b3879fa276868f4ef569e96f553fa37b359a5` | [helper source: guard and DRM commit](../review-e5at-cold-post-on-20261202/PATCHES/fx3-drm-test.c:373), [backlight wait/write](../review-e5at-cold-post-on-20261202/PATCHES/fx3-drm-test.c:562). | Test scaffolding. It mounts/uses debugfs to disable the dump panic guard, claims DRM master, performs the legacy SETCRTC modeset, draws the color-bar FB, writes brightness 400, watches the worker, then releases master. Remove from the production ramdisk. |

The exact E5as-to-E5at newc delta is in [delta-manifest.tsv](../review-e5at-cold-post-on-20261202/delta-manifest.tsv): only `msm_drm.ko` (`45ab9c59…` to `e57aacf…`) and `fx3-drm-test` (`746a6352…` to `4d96068e…`) changed. The delta preserves the rest of the record set and order.

### Inherited initramfs and diagnostics

These members are present in E5at but are not part of its two-record E5as delta:

| Member | E5at SHA-256 | Classification |
|---|---|---|
| `init` | `90d0087e369220b3c481333af19df6366168912228c8a9859036fbf7594aaf28` | Custom test init/wrapper. Transitional only; it participates in the early diagnostic path. |
| `init.stock` | `8773fd85c7cabc2172622a4afb8b4a7bc99da604c7338abf75bd33ce54b51285` | Preserved stock init payload. Keep for the test boot path; not a display fix. |
| `fx3-early-adb` | `f8506cdbf6c45a29a0484ae6c1494433032994b1d5a2d3ae7b44fe397a3c8537` | Test-only early access/logging path. Remove after standard Android ADB and log capture are proven. |
| `lib/modules/5.15/modules.load`, `.dep`, `.alias` | unchanged from E5as; `modules.load` SHA-256 `6424511d750da15acd5bdc7d569c15d37aba0ee0c6072014e843b6731c3dca28`; `.dep` `3f5c6bf73e27f1d172798d909b331ad76b67437c0cfbccf7ad861a905dd76df0`; `.alias` `f0bffc90a7b32aed2407b57ec7768266073a6c007308f7129878609f63647b2d` | Normal module loading metadata; keep and regenerate consistently when modules are replaced. |

The reserve5 logger and the `FX3ADB` stream are evidence-preservation scaffolding carried by the custom init/early-ADB path. Keep them for the first helper-free diagnostic boot if ordinary ADB cannot yet guarantee capture. They should not ship in the production image. The test runner’s reserve5 snapshots are host-side and are not image members.

## Source changes and classification

| Change | Exact implementation evidence | Class | Dependencies / disposition |
|---|---|---|---|
| Neon 0001 cold route takeover and quiesce | [sde_kms.c:3777-3781](../review-e5at-cold-post-on-20261202/src/display-drivers/msm/sde/sde_kms.c:3777), `dsi_display_fx3_drop_boot_link()` at [dsi_display.c:5784-5830](../review-e5at-cold-post-on-20261202/src/display-drivers/msm/dsi/dsi_display.c:5784), and `sde_rm_quiesce_boot_cmd()` at `sde/sde_rm.c:2344-2437`. Patch SHA-256 `74be962591ff96c6e42e058047a6e3a55d8cd014f54239a2ab3b0e1be5895f6e`. | Functional fix to keep; formalize. | Disables inherited command-mode autorefresh/CTL route, drops the active link vote before cold PHY preparation, accepts PHY 4.0–4.3.2, and tolerates absent pingpong autorefresh ops while requiring the INTF op. Currently runs only behind `fx3_cold_takeover=1`; automatic splash detection must replace the boolean gate before removing the option. |
| Kona TE offsets | [sde_hw_catalog.c:2367-2390](../review-e5at-cold-post-on-20261202/src/display-drivers/msm/sde/sde_hw_catalog.c:2367), with 0x6e800/0x6e900 fallback. Included in 0001. | Workaround to replace with DT data. | E5at sets `SDE_INTF_TE` and registers `SDE_INTR_HWBLK_INTF_TEAR`; current DT lacks the property. Add the aligned `qcom,sde-intf-tear-irq-off` values and delete the fallback. |
| DISPCC seven clock flags (Neon 0002) | The seven flags are visible in [dispcc-sm8250.c](../review-e5ap-devin-build-20261202/src/clocks/dispcc-sm8250.c); patch SHA-256 `592718e6a5d7f8e1fa1de1a4266b760a19132671387678f6ed44d4deded4c783`. | Workaround to replace or explicitly justify. | Required to let the inherited DSI0 RCG and branches release the PLL for `boot_link_dropped pll_on=0`. Do not remove the parent flags because the four leaf flags alone failed. Keep all seven during the first cleanup boots. |
| SDE reglog clear (Neon 0003) | [sde_dbg.c:2799-2804](../review-e5at-cold-post-on-20261202/src/display-drivers/msm/sde_dbg.c:2799); patch SHA-256 `4e8592172060137f14d91410482577bfc69d1f4ca8d366f1361af36cd7b900b8`. | Real lifetime bug fix to keep/upstream. | Nulls the global reglog pointer before freeing its buffer, preventing the known uninit/bind-failure use-after-free. Independent of takeover gating. |
| E5aq mdss-pll cached-rate fix | [dsi_pll_7nm.c:1583-1590](../review-e5aq-devin-build-20261202/src/mdss-pll/dsi_pll_7nm.c:1583), module hash above. | Real 5.15 compatibility bug fix to keep/upstream. | Required when the cold path unprepares then later prepares the DSI PLL; the old `hw->init->ops->set_rate` dereferences NULL after CCF registration clears `hw->init`. |
| Revised E5at cold DISPLAY_ON | [dsi_display.c:9522-9552](../review-e5at-cold-post-on-20261202/src/display-drivers/msm/dsi/dsi_display.c:9522); patch SHA-256 `582d89227adaaaf34919ff91d7bbf86c530ce9cecf6ce8959c7b721ce79ad27b`. | Proven functional behavior; replace special-case placement with generic panel data path. | Sends LP DCS `0x29` after PPS/command-engine setup and before ESD status polling. It is gated by the same test boolean. E5at readback `0x9f` and full-panel photo prove it worked in this cold path. |
| E5at `0x0A` read marker | [dsi_display.c:1028-1031](../review-e5at-cold-post-on-20261202/src/display-drivers/msm/dsi/dsi_display.c:1028). | Temporary diagnostic to remove after transition. | Logs the actual power-mode byte for `MIPI_DCS_GET_POWER_MODE`; useful until normal HWC boot and ESD are accepted. Do not leave high-specificity `FX3SEL` output in production. |
| Other `FX3SEL E5AO` markers | Added across 0001 in `dsi_ctrl.c`, `dsi_ctrl_hw_cmn.c`, `dsi_panel.c`, `dsi_drm.c`, `sde_connector.c`, and `sde_hw_catalog.c`; the source audit is [here](../review-e5ap-devin-build-20261202/source-audit.txt). | Test instrumentation. | Keep through the first helper-free boot. Then remove one marker set at a time while retaining standard DRM/DSI error logs and panic capture. |
| E5ap/E5at `modules.options` opt-in | [modules.options.append](../review-e5ap-devin-build-20261202/patches/modules.options.append), final packed option as above. | Test scaffolding. | Required for current quiesce and for current 0x29 gate; remove only after runtime splash detection owns the transition and the 0x29 command is no longer tied to test state. |
| E5as/E5at helper and private debugfs guard | [helper guard](../review-e5at-cold-post-on-20261202/PATCHES/fx3-drm-test.c:394), [guard result and stop-on-failure](../review-e5at-cold-post-on-20261202/PATCHES/fx3-drm-test.c:451). | Test scaffolding to remove. | The guard affects debugfs dump/panic behavior only while the helper runs. It is not a production fix. The separate SDE reglog lifetime fix remains in kernel code. |

## Dependency map

```text
live bootloader command-mode splash
  -> detected splash/CTL route
  -> quiesce CTL + INTF autorefresh
  -> release inherited DSI clock/PLL references
  -> reset + cold panel init + PPS
  -> DISPLAY_ON (currently E5at kernel special-case)
  -> Android HWC first atomic modeset / frame
  -> ESD 0x0A read returns 0x9f
```

The helper only supplies a lab DRM master, the initial SETCRTC/color-bar frame, and an optional brightness write. It does not provide the proven `0x29`: E5at sends it from the kernel. Conversely, the kernel cold takeover and the helper color-bar commit are distinct milestones; the E5at optical proof is after both.

