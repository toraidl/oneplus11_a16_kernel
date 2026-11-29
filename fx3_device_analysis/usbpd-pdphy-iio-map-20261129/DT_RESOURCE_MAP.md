# USBPD → SMB5 IIO channel map

This is a static map for the exact `usbpd.ko` / `qpnp-smb5-main.ko` payloads in the retained 31-module candidate. Full rows, provider IDs, IIO types, handlers, and units are in [`source/usbpd-smb5-iio-map.json`](source/usbpd-smb5-iio-map.json). The actual ELF audit is in [`source/source-module-map-audit.json`](source/source-module-map-audit.json).

## Consumer names and SMB5 provider channels

`policy_engine.c` passes each left-hand name to `devm_iio_channel_get(parent, name)`. Those strings are the PDPHY consumer's `io-channel-names`; they are not the SMB5 provider's `datasheet_name`. The second and third columns show the exact SMB5 `smb5_chans_pmic` entry and `PSY_IIO_*` number used as the IIO specifier argument.

| USBPD consumer name | SMB5 provider datasheet name | `PSY_IIO_*` argument | IIO type | Consumer access | Provider value / unit |
|---|---|---:|---|---|---|
| `pd_active` | `usb_pd_active` | `0x04` | `IIO_INDEX` | read/write | QTI PD active enum: inactive/active/PPS active |
| `typec_cc_orientation` | `usb_typec_cc_orientation` | `0x03` | `IIO_INDEX` | read | orientation/status enum |
| `connector_type` | `usb_connector_type` | `0x0d` | `IIO_INDEX` | read | Type-C/Micro-USB enum |
| `typec_power_role` | `usb_typec_power_role` | `0x02` | `IIO_INDEX` | read/write | QTI Type-C role enum |
| `pd_usb_suspend_supported` | `usb_pd_usb_suspend_supported` | `0x1f` | `IIO_INDEX` | read/write | boolean status |
| `typec_src_rp` | `usb_typec_src_rp` | `0x1d` | `IIO_ACTIVITY` | read/write | Rp enum: default/1.5 A/3 A |
| `pd_in_hard_reset` | `usb_pd_in_hard_reset` | `0x1e` | `IIO_ACTIVITY` | read/write | boolean status |
| `pr_current_max` | `usb_pd_current_max` | `0x00` | `IIO_CURRENT` | read/write | microamps (µA) |
| `pr_swap` | `usb_pr_swap` | `0x20` | `IIO_ACTIVITY` | read/write | boolean status |
| `pd_voltage_min` | `usb_pd_voltage_min` | `0x0c` | `IIO_VOLTAGE` | read/write | microvolts (µV) |
| `pd_voltage_max` | `usb_pd_voltage_max` | `0x0b` | `IIO_VOLTAGE` | read/write | microvolts (µV) |
| `real_type` | `usb_real_type` | `0x0a` | `IIO_INDEX` | read | Qualcomm USB charger-type enum |
| `typec_mode` | `usb_typec_mode` | `0x01` | `IIO_INDEX` | read | QTI Type-C mode enum |
| `pe_start` | `usb_pe_start` | `0x07` | `IIO_ACTIVITY` | read | boolean/status |

All channels are declared by SMB5 `SMB5_CHAN_*` with `IIO_CHAN_INFO_PROCESSED`; SMB5's read callback returns the property integer directly. USBPD calls `iio_read_channel_processed()` for reads and `iio_write_channel_raw()` for writes. The current and voltage handlers use the charger driver's µA and µV values. Enum/activity values are integers, not ADC measurements.

## Why these specifier IDs are correct

The 5.15 binding `qcom/qpnp-smb5.txt` requires `#io-channel-cells` for other clients to query the charger. This SMB5 node already has phandle `0x6e4` in the candidate base DTB; the patch reuses it and adds only `#io-channel-cells = <1>`.

`smb5_of_xlate()` compares `iiospec->args[0]` with each `iio_chan_spec.channel`, populated from `smb5_chans_pmic[i].channel_num`. Those numbers come from `qti_power_supply_iio.h` (`PSY_IIO_*`). They are **not** ADC5 physical channel numbers. `qpnp-smb5.c` registers the IIO device and does not register an IIO legacy map.

The stock DTBO merge renumbers/replaces the SMB5 node phandle from base `0x6e4` to effective `0x7ab`. The consumer specifiers carry `0x7ab` so they resolve in the merged tree; this value is free in the candidate base and resolves to SMB5 after the selected stock overlay is applied. The retained stock DTBO image has one entry, entry 0. Base and merged effective trees both read back all 14 ordered names and pairs, with no phandle collision. See [`candidate/dtbo-iio-readback.json`](candidate/dtbo-iio-readback.json).

The `of_iio_channel_get_by_name()` walk starts at the PDPHY node. Neither it nor its ancestors (`/soc`, SPMI controller, PM8150B parent) has `io-channel-ranges`. The only such properties in the merged tree belong to the three separate PMIC VADC nodes listed in [`source/dt-ancestor-map-audit.json`](source/dt-ancestor-map-audit.json). Direct named OF channel entries now resolve without depending on those unrelated properties or on an IIO legacy map fallback.

## Source and binary proof

- Actual packaged `usbpd.ko` SHA-256: `caf208afa13311f007025c47c4179e6f68f6703d79dd0e6b32907ef250fce811`. Its ELF contains all 14 consumer names and imports `devm_iio_channel_get`, `iio_read_channel_processed`, and `iio_write_channel_raw`.
- Actual packaged `qpnp-smb5-main.ko` SHA-256: `82113123b0b606f98ad512602ddc11322c2175262a89ac4a06b707e0fc8c081f`. Its ELF contains the 14 provider channel labels.
- All 31 packaged module ELFs were checked for imports of `iio_map_array_register` and `iio_map_array_unregister`; none imports either symbol. SMB5 source and ELF show IIO-device registration, with no alternate map table.
- `drivers/iio/inkern.c` first resolves OF `io-channels` / `io-channel-names`, then only falls back to the legacy `iio_map_list` if no OF channel is returned. The current package has no module map registrar.

