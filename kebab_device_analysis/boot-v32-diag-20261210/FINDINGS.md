# v30/v31/v32 — ADC channel repair (R10) unblocks vadc→smb5; next stop is `qpnp-pdphy`

Status 2026-12-10 15:2x. Everything below is measured on `50a390b0`, always with
`fastboot boot` (no partition write; `boot_a` still `boot-kebab-v25.img`).

## What R10 does (`dt_migrate.py`, `kernel_sm8250_5.15`)

The 8T's PMIC tree only exists after the stock 4.19 DTBO is applied, so the channels
cannot be edited in the base DTB. R10 pre-creates the offending channel nodes under
`/soc/qcom,spmi@c440000/<pmic>/vadc@3100/` with `status = "disabled"`; the overlay
merges its `reg`/scaling/label into those nodes but leaves `status` alone, and 5.15
`qcom-spmi-adc5` walks channels with `for_each_available_child_of_node()`.

Validity reference: `adc5_chans_pmic[]` in
`oneplus11_a16/kernel_platform/msm-kernel/drivers/iio/adc/qcom-spmi-adc5.c`
(channels with a `datasheet_name`). A single channel outside that table aborts the whole
`vadc@3100` probe (`qcom-spmi-adc5.c:1008-1011`).

Channels disabled on 8T (all absent from the PMIC5 table):

| PMIC | node | reg |
|---|---|---|
| pm8150@0 | `vcoin@85` | 0x85 (only in the rev2 table) |
| pm8150b@2 | `chgID_voltage_adc` | 0x14 |
| pm8150b@2 | `usb_temp_adc` | 0x30 |
| pm8150b@2 | `board_id` | 0x12 |
| pm8150b@2 | `usb_supplementary_temp_adc` | 0x35 |
| pm8150l@4 | `board_id` | 0x12 |

**`chg_sbux@99` must NOT be disabled**: although the 4.19 node name looks odd, 0x99 is
`ADC5_SBUx` and smb5 requests it as IO channel `sbux_res`; disabling it made smb5 fail
with `ERROR: could not get IIO channel …:sbux_res(2)` (observed on v31). The valid set in
the tool now includes 0x99 and the reason is in a comment.

Post-merge gate: after `fdtoverlay`, the tool decompiles the merged blob and asserts each
stub is still `status = "disabled"`; if the overlay ever re-enables one, the build fails.

## Device runs

| Image | DTB | Result |
|---|---|---|
| v30-pure `02f20fa1…` | `b4ac8453…` (first R10, sbux wrongly disabled) | vadc no longer `-22`, but smb5 failed `sbux_res` |
| v31-diag `b726eceb…` | `b4ac8453…` | same, captured with the wrapper + auto-reboot |
| v32-diag `1422ed39…` | `eddc5607…` (sbux kept) | **vadc + smb5 both bind**; next failure is pdphy |

`devices_deferred` progression (same probe, three runs):

```text
v28: smb5 ← vadc@3100 ; pdphy ← smb5 ; ssphy/ssusb ← pdphy
v31: pdphy ← smb5     ; ssphy/ssusb ← pdphy         (vadc gone)
v32: ssphy/ssusb ← pdphy                             (smb5 gone, probes with
                                                      "read-only external bms
                                                       telemetry fallback")
```

v32 `/sys/class/extcon` now exposes `extcon0` **and** `extcon1`; `/sys/class/udc` is
still empty and `UDC` writes still return `-19`.

## Next blocker (measured, source-confirmed)

```text
[2.665859] qpnp-pdphy …:qcom,usb-pdphy@1700: usbpd_create failed: -19
```

`usbpd_create()` (`drivers/usb/pd/policy_engine.c:4670+`) gets `power_supply_get_by_name("usb")`
fine and then requires **14 IIO channels on the *parent* (pdphy) DT node**:

```c
for (i = 0; i < POWER_SUPPLY_IIO_PROP_MAX; i++) {
    pd->iio_channels[i] = devm_iio_channel_get(parent, usbpd_iio_channel_map[i]);
    if (IS_ERR(...)) { usbpd_err(...); ret = PTR_ERR(...); goto put_psy; }
}
```
`usbpd_iio_channel_map = "pd_active", "typec_cc_orientation", "connector_type",
"typec_power_role", …, "pe_start"` — provided by the **smb5 IIO device**
(`qpnp-smb5.c:2947 smb5_iio_init`, `devm_iio_device_register`). The 4.19 DTBO's pdphy
node has no `io-channels`/`io-channel-names` (neither does Find X3's), so the lookup
returns `-ENODEV` and `usbpd_create` aborts.

Consequences: `qpnp-pdphy` never binds → the DTBO-injected
`ssusb@a600000 extcon = <&pdphy &eud>` and `ssphy@88e8000 extcon = <&pdphy>` keep
`dwc3_msm_extcon_register()` returning `-EPROBE_DEFER`
(`dwc3-msm-core.c:4753-4776,6115`) → no UDC.

Note Find X3 survives because its DTBO does **not** inject `extcon` into `ssusb`, so
`of_property_read_bool(node, "extcon")` is false and dwc3 never touches pdphy.

## Options for the next iteration

1. **Rebuild `usbpd.ko` with the IIO loop tolerant** (log + `NULL` channel, continue).
   The 5.15 tree and toolchain are on this host
   (`oneplus11_a16/kernel_platform/msm-kernel`, `out/kona-thinlto/Module.symvers`,
   `prebuilts/clang/host/linux-x86/clang-r450784e`); the module ships in the ramdisk and
   can be overridden via `out/shared-ko`. Must keep `__versions` CRCs and vermagic.
2. **Rebuild `dwc3-msm.ko`** so a failing `extcon_get_edev_by_phandle()` (`-EPROBE_DEFER`)
   is treated as "no extcon" instead of aborting probe. Smallest blast radius for USB.
3. Add `io-channels`/`io-channel-names` to the pdphy node — correct DT-wise, but the
   provider (smb5 IIO) only exists after the DTBO merge, so it needs a phandle that can
   only be produced post-overlay (fragile with ABL's merge).
4. Leave USB for now and fix the display hang (SF is in `futex`, composer never
   registers `SurfaceFlingerAIDL`; see `../boot-v28-diag-20261210/README.md`).

Option 2 is the narrowest change that can put `adb` back on line; option 1 keeps the
driver contracts intact and is the better long-term fix if the IIO uses are NULL-safe.
