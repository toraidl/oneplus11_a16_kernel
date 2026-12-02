# E5at BLOCKER: the requested patch does not compile; the post-on set does not exist in this build

**Status: STOPPED.** No image was produced.

- No `E5at-cold-post-on.img` and no ramdisk.
- No initramfs edit, pack or offline gate ran.
- No device access, nothing flashed, nothing committed.

## Failing gate

Gate 1, the module build (`VENDOR_KBUILD=1 build-drm.sh drm`). It failed
after patch 0004 (`582d8922`) applied with `--fuzz=0` and no offset.

Command (from [stage-and-build.sh](stage-and-build.sh)):

```
cd review-e5at-cold-post-on-20261202 && VENDOR_KBUILD=1 bash build-drm.sh drm   # -> logs/build-drm.log, rc=2
```

Exact compiler output ([logs/build-drm.log](logs/build-drm.log)):

```
src/display-drivers/msm/dsi/dsi_display.c:9527:8: error: implicit declaration of function 'dsi_panel_tx_cmd_set' [-Werror,-Wimplicit-function-declaration]
                rc = dsi_panel_tx_cmd_set(display->panel, DSI_CMD_POST_ON_BACKLIGHT);
                     ^
src/display-drivers/msm/dsi/dsi_display.c:9527:45: error: use of undeclared identifier 'DSI_CMD_POST_ON_BACKLIGHT'
                rc = dsi_panel_tx_cmd_set(display->panel, DSI_CMD_POST_ON_BACKLIGHT);
                                                          ^
src/display-drivers/msm/dsi/dsi_display.c:9535:55: error: use of undeclared identifier 'DSI_CMD_POST_ON_BACKLIGHT'
3 errors generated.
make[2]: *** [.../scripts/Makefile.build:295: .../msm/dsi/dsi_display.o] Error 1
```

The patch line numbers include the `count=` marker that I added to the
brief's block. The brief's verbatim block fails the same way, because it
uses the same two identifiers.

## What passed before the failure

- **Inputs:** all 18 input hashes match, including E5as `e63dafa4`, its
  members, E5ap msm_drm `45ab9c59`, and patches 0001/0003
  ([logs/gate1-input-hashes.txt](logs/gate1-input-hashes.txt)).
- **Staged source:** 448 files, byte-identical to the E5ap staged
  0001+0003 source. Neon 0001 markers are present, and the reglog clear is
  at `sde_dbg.c:2802/2804` ([logs/stage.txt](logs/stage.txt)).
- **Control build:** the unpatched source built with the same path and
  recipe: rc=0, one MODPOST, giving `work/control/msm_drm.ko` `31194e94…`.
  The toolchain and recipe are therefore fine; only the new block fails.

## Root cause

This Kona build compiles out the OPLUS display code, including the
post-on set:

- [config/gki_konadispconf.h:20](src/display-drivers/config/gki_konadispconf.h)
  is force-included into every msm_drm object. It contains:
  ```c
  /* The vendor kernel defines this globally, including for external modules. */
  #undef OPLUS_FEATURE_DISPLAY
  ```
- **The enum member is gone.** `DSI_CMD_POST_ON_BACKLIGHT` is declared
  only under `#ifdef OPLUS_FEATURE_DISPLAY` (`msm/dsi/dsi_defs.h:403-404`).
- **The panel's property is never parsed.** Its DT name
  `"qcom,mdss-dsi-post-on-backlight"` sits in the same `#ifdef` in the
  parser table (`msm/dsi/dsi_panel.c:2275-2276`). The panel's
  `<0x05010000 0x0129>` therefore never becomes a command set.
- **The exported prototype is gone.** The non-static
  `dsi_panel_tx_cmd_set()` prototype is OPLUS-only (`dsi_panel.h:606-609`).
  Without it, the function is `static` in `dsi_panel.c` (nm shows
  `t dsi_panel_tx_cmd_set`).
- **The OPLUS objects are not linked.** `msm/Kbuild:166-185` adds them via
  `$(CONFIG_DRM_OPLUS)`. In a Makefile, `#ifdef` is only a comment, so the
  config symbol alone decides this.
- **The shipped module confirms all of this.** E5ap/E5aq/E5ar/E5as
  `msm_drm.ko` (`45ab9c59`) contains no `post-on-backlight` string, no
  `oplus_panel_*` symbol and no `oplus_panel_post_on_backlight`.

### What this means for the earlier runs (and corrects my E5ar analysis)

The E5ar analysis
([../review-e5ar-esd-analysis-20261202/REPORT.md](../review-e5ar-esd-analysis-20261202/REPORT.md))
traced 0x29 to `oplus_panel_post_on_backlight()`. That code is not in
this build, so a sysfs backlight write could never have sent 0x29. E5ar
and E5as would have kept reading 0x99 even if the backlight node had been
there in time. Without OPLUS, `dsi_display_set_backlight()` only sends
DCS 0x51 (brightness) through `mipi_dsi_dcs_set_display_brightness`.

The two facts behind the 0x99 diagnosis still hold:
- the sdc_fhd_120 on-command ends at 0x11, 0x35, 0x53 0x20 and 0x55 00,
  with no 0x29 (79 commands decoded);
- the panel has no `qcom,mdss-dsi-post-panel-on-command`.

What is wrong is only where 0x29 was assumed to come from.

## Proposed corrected patch (not built; needs coordinator approval)

[PROPOSED/0004-msm-drm-cold-display-on-dcs.patch](PROPOSED/0004-msm-drm-cold-display-on-dcs.patch)
(`76a51797…`). It applies to the staged E5ap `dsi_display.c` with
`--fuzz=0` (dry-run only).

It is in the same place as the brief's block: in `dsi_display_enable()`,
after the cmd/video engine if/else chain and before the final
`goto error;`. It has the same guard: `fx3_cold_takeover && panel &&
panel_mode == DSI_OP_CMD_MODE`. It sends DCS 0x29 directly, with no
dependence on the DT set:

```c
	if (display->fx3_cold_takeover && display->panel &&
	    display->config.panel_mode == DSI_OP_CMD_MODE) {
		struct mipi_dsi_device *dsi = &display->panel->mipi_device;
		unsigned long mode_flags;

		mutex_lock(&display->panel->panel_lock);
		mode_flags = dsi->mode_flags;
		dsi->mode_flags |= MIPI_DSI_MODE_LPM;
		rc = mipi_dsi_dcs_set_display_on(dsi);
		dsi->mode_flags = mode_flags;
		mutex_unlock(&display->panel->panel_lock);
		if (rc < 0) {
			DSI_ERR("[%s] cold DISPLAY_ON failed, rc=%d\n", display->name, rc);
			goto error_disable_panel;
		}
		rc = 0;
		pr_info_once("FX3SEL E5AO cold_post_on rc=0 dcs=0x29 lp=1\n");
	}
```

Notes:

- **Same transport as the backlight path.** It uses the same
  `panel->mipi_device` host path, and the same `panel_lock` and LPM
  toggling, as the existing non-OPLUS backlight write
  (`dsi_panel.c:786-790` and `:812`, `mipi_dsi_dcs_set_display_brightness`). LP
  matches the panel's DT set, which has no `-state` property, so it
  defaults to LP.
- **One new import, expected.** It adds `mipi_dsi_dcs_set_display_on`
  (vmlinux `EXPORT_SYMBOL`, CRC `0x9f71cebe` in the r47 kernel
  `Module.symvers:4595`). The control module does not import it today, so
  `__versions` gains exactly that entry. Gate 2 should allow it.
- **Brightness still comes from the helper.** The on-command sets 0x53
  0x20 (BCTRL on) but never writes 0x51. After the panel reset the
  brightness register is probably 0, so the panel may be on but dark until
  the helper writes `brightness` (0x51). ESD only reads 0x0A, so it should
  return 0x9f at about 8.4 s regardless. That makes the helper's
  `BL_WAIT_MS 6000` change (`0005`, `650ba82f`) still worth keeping: the
  node appears at about 8.27 s and the wait ends at about 9.1 s. Optical
  pass would then be expected only after the helper write, not at about
  3.3 s.
- **What `rc>0` means in the plan.** If the coordinator wants bars before
  the helper write, it needs a separate decision: a kernel 0x51 write of
  the DT default 400 at cold enable. I did not include it.

## To continue

Approve the proposed patch, or a variant. I will then rerun
[stage-and-build.sh](stage-and-build.sh) with `PATCHES/0004` replaced, and
complete the gates as briefed:
- the control-vs-candidate msm_drm diff, allowing the single new
  `__versions` import;
- the strict two-member delta against E5as;
- boot readback;
- offline-gate;
- the TEST-PLAN.

The staged source, control build and pristine copy are kept under `src/`
and `work/` for that rerun.
