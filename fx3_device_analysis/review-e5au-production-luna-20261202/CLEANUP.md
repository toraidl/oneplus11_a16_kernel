# Ordered productionization plan

## Recommended sequence

### 0. First transition image: Android HWC owns the first modeset

Create a diagnostic image from the exact E5at inputs with only the `fx3-drm-test` newc record removed. Do not invoke or include any replacement DRM test helper. Keep the current kernel modules, DTB, cmdline, and module option unchanged for this first A/B. Keep the custom init, `fx3-early-adb`, and reserve5 evidence path for this one boot so a compositor crash is still recoverable. The purpose is narrow: verify that the regular Android display stack produces the first post-cold-takeover frame without a competing helper master.

Expected image members:

- `Image`: E5at r47m kernel, `e1b813fd…`.
- `msm_drm.ko`: E5at `e57aacfcd178510571791755b6510b1c91410a886389e19898f0b6a9ea9ef9a1`.
- `dispcc-sm8250.ko`: E5at `dd866fe96ed273c77b425d9a8532295b1a0c1a88ef0b27260a6ec6713b5d8767`.
- `mdss-pll.ko`: fixed E5aq `8c0812509a4da3fdfbfd22a47d92e50975a75809a9b6b3adb6f6cbca6105ecd0`.
- `modules.options`: retain `options msm_drm fx3_cold_takeover=1` for this controlled transition only.
- DTB: unchanged E5at `8a3ff3f664879d1ae295af34782131ef33ad005ff90dc8b1d9e934ea19728d66`.
- Ramdisk: remove only `fx3-drm-test`; retain module dependency/load metadata, custom init, stock init payload, early ADB, and reserve5 diagnostics temporarily. Repack and record the complete newc member/hash delta; do not hand-edit the boot header.

This avoids mixing removal of the helper with a new kernel or DT behavior. If normal Android does not issue a first modeset within the bounded test window, record that as an Android display integration failure. Do not add an automatic helper fallback.

### 1. Move Kona tear IRQ offsets into DT

In the SDE MDSS node, add the property consumed by `sde_hw_catalog.c` as a four-entry array aligned with the current `qcom,sde-intf-off` and `qcom,sde-intf-type` arrays (`dp`, `dsi`, `dsi`, `dp`):

```dts
qcom,sde-intf-tear-irq-off = <0x0 0x6e800 0x6e900 0x0>;
```

Verify the DT array ordering against the built DTB before shipping. Then remove the Kona `0x6e800/0x6e900` fallback block and its `intf_te_fallback` marker from `sde_hw_catalog.c`. Keep the normal `if (intf->te_irq_offset)` code that registers `SDE_INTR_HWBLK_INTF_TEAR` and enables `SDE_INTF_TE`. Device validation must show INTF_1 has the expected TE IRQ feature and that vblank waits no longer time out. INTF_2's unused value must still match stock wiring; it is not exercised by the single-panel display test.

### 2. Make DISPLAY_ON a generic, data-driven panel action

Keep the E5at ordering: send DCS DISPLAY_ON in LP after the panel ON commands and PPS, with the DSI command engine available, and before the first ESD status read. Do not simply append 0x29 to the existing SDC `qcom,mdss-dsi-on-command`: the current driver sends `DSI_CMD_SET_ON` before `dsi_panel_update_pps()`, while E5at proved the 0x29 after PPS.

Production change:

1. Preserve the panel command already encoded by `qcom,mdss-dsi-post-on-backlight = <0x5010000 0x129>` (`05 01 00 00 00 00 01 29`) as panel data.
2. Make parsing of this command available without `OPLUS_FEATURE_DISPLAY` and expose it as a normal DSI panel command set.
3. Send it once from the common cold DSI enable path after PPS, with LP mode set and panel lock/recovery checks preserved. Make the common path idempotent across normal resume/recovery; do not globally enable the large OPLUS display feature bundle just to reach this one command.
4. Remove E5at's `display->fx3_cold_takeover`-guarded `mipi_dsi_dcs_set_display_on()` block after the generic path is in place.

Test the built command bytes and order statically, then boot once: require the send success marker during bring-up, ESD `0x0A=0x9f`, no duplicate/malformed DCS transfer, and a complete optical frame. A short-lived generic `display_on` trace can replace the `FX3SEL` marker during the transition.

### 3. Replace static cold-takeover opt-in with runtime handoff detection

Use automatic detection integrated with the existing continuous-splash route, not a module option and not a DT property by itself. The DT may describe a panel/device quirk, but it cannot prove that the bootloader actually left a live splash on this boot.

Run the special takeover only when runtime evidence says all of these are true:

- an inherited splash display/route was discovered;
- it is the Find X3 Kona command-mode DSI display;
- the route matches the known single DSI0 path (CTL1, INTF1, expected 2 mixers/2 DSC, no VDC);
- controller/PHY/panel objects are present and the DSI PHY is in the supported 4.0–4.3.2 family;
- no trusted-VM path applies.

If there is no live splash, leave the standard cold panel enable path alone. If a splash exists but the route fingerprint does not match, fail safely with an explicit DRM error and preserve the normal contin-splash path; do not run a partial takeover. Once this is validated, remove `fx3_cold_takeover` from module parameters and `modules.options`, and remove the test-only field/gates that exist solely for the option. Keep functional route quiesce and the common panel DISPLAY_ON path.

### 4. Resolve the seven DISPCC handoff flags deliberately

Keep all seven `CLK_DONT_HOLD_STATE` flags through the first normal Android boots. The prior four-leaf-only variant failed: three boot-enabled RCG parents retained the DSI PLL prepare vote. Do not remove only the parent flags or only the leaf flags.

Before removal, replace the broad flag workaround with explicit ownership of the inherited boot display clock references in the clock/DSI handoff path, or demonstrate that the production bootloader no longer leaves these clocks boot-enabled. Then test the complete seven-clock cohort together through splash detection, cold link drop, ESD re-prepare, Android first modeset, display-off/on, and suspend/resume. Required evidence is no `pll_on=1` abort, no stuck-off branch, no `rcg didn't update`, no `PLL turned on before configuring PHY`, and correct reference counts after the ESD window. If that replacement is not ready, keep the seven flags; removing them is not a production cleanup requirement by itself.

### 5. Normalize initial brightness and stop depending on bootloader state

The panel being visibly bright in E5at came from inherited/default bootloader brightness; the helper's write never succeeded. Do not treat this as proof of the Android brightness path.

- Keep Android HWC/lights (or the device's actual display brightness HAL) as the owner of the user-requested steady-state brightness.
- Give the kernel panel/backlight path a safe deterministic initial level from panel DT (`qcom,mdss-brightness-default-level`, currently 400/0x190), rather than max brightness. In the E5ap/E5at non-OPLUS build, `sde_backlight_setup()` initializes `props.brightness` from `brightness_max_level`; change that policy deliberately and verify the backlight driver's first update semantics.
- Verify the HAL can discover/write the class node, that the correct SELinux label/permissions apply, and that brightness reaches the requested value after HWC starts. Do not ship the helper's hardcoded `400` write.

### 6. Remove test-only boot plumbing and markers in stages

After one helper-free Android boot passes:

1. Remove `fx3-drm-test` (already removed in step 0).
2. Replace custom init/early-ADB/reserve5 logging with the normal init path only after standard ADB, logcat, pstore, and the owner-approved reserve5 capture path preserve a full failed-boot record. Do not remove the backup capture source before proving its replacement.
3. Remove `FX3SEL E5AO` markers in a separate kernel image. Retain normal DRM/DSI error messages, useful rate-limited warnings, and panic/pstore capture.
4. Remove the helper's private debugfs guard with the helper. Keep the SDE reglog UAF fix; it is independent and permanent.
5. Remove the `fx3_cold_takeover` option only after step 3 has runtime splash detection and the tests cover both live-splash and no-splash boots.

Each image should have a strict newc/boot delta and a single owner-reviewed boot. Never combine TE DT migration, display-on relocation, splash auto-detection, and clock-flag removal in the same first transition image.

## 0x29 placement comparison

| Choice | Assessment |
|---|---|
| E5at kernel cold-enable path | Proven exact ordering and result (`0x29` after PPS, ESD byte `0x9f`). Good transitional implementation. Its `fx3_cold_takeover` condition is test-specific and does not express the panel's command sequence as data. |
| Append `0x29` to `qcom,mdss-dsi-on-command` | Standard panel data is attractive, but the driver sends `DSI_CMD_SET_ON` before PPS. This changes the tested order and is not the recommended exact patch unless the command-set order itself is deliberately changed and verified. |
| Generic post-enable command hook | Recommended production choice. Parse the existing panel command property without OPLUS, send at the proven post-PPS point in the common DSI enable path, preserve LP mode, lock and recovery behavior, and make it idempotent. This keeps device command bytes in DT and avoids enabling unrelated OPLUS features. |
| Enable `OPLUS_FEATURE_DISPLAY` | Reject as the 0x29 fix. It compiles a broad feature family and its post-on-backlight support, creating unrelated compatibility and ABI surface. Implement the needed command path independently. |

## Backlight class-node trace and policy

`sde_backlight_setup()` calls `backlight_device_register("panel0-backlight", ...)` at `sde/sde_connector.c:352-390`, and `sde_connector_init()` calls it at `:3726` before it returns. The SDE connector `.late_register` callback at `:2850-2853` only initializes connector debugfs; the generic DRM callback invokes it after adding connector sysfs at `drm_connector.c:508-536`. It does not register the backlight.

In the matching 5.15 DRM/backlight implementation, `backlight_device_register()` calls `device_register()` synchronously (`drivers/video/backlight/backlight.c:393-435`); DRM calls `drm_dev_register()` from `msm_drv.c:996`, and modeset connector registration happens in that registration path. This makes a delayed backlight node a probe/connector/device-registration timing observation, not evidence that ueventd creates it. ueventd may apply ownership/mode/SELinux handling based on device events and sysfs rules; it does not create the kernel class device or its `/sys/class/backlight` link.

E5at proves the helper could not access the class path at 9.344 s (`errno=2`) and the later capture shows the physical sysfs device path and `vendor_sysfs_graphics` audit messages. It does not provide a timestamped `device_add`/uevent trace, so the precise source of the delay is still unknown. The next diagnostic should timestamp SDE connector init, `backlight_device_register()` return, `drm_dev_register()`, class symlink visibility, and the matching uevent/SELinux rule. Do not add another fixed sleep or treat the helper's wait as a production brightness policy.

This is not a scanout blocker: DRM/HWC can modeset independently of the backlight class node. It may be a brightness-control blocker if this Android build's lights/display HAL uses that sysfs backlight interface. The first normal Android boot must prove that the composer starts, HWC scans out, and the brightness HAL successfully sets and reads a known level. E5at's full optical frame proves panel light output only, not Android control.

