# Actual ELF and source audit

All binary checks used the module payloads extracted from the retained 31-module candidate CPIO (`6eff2406ced29781da105b659bae60b5134a2d1e78ce5525e6da2ea0aaa9137c`), not just the source tree.

## Packaged `usbpd.ko`

- SHA-256: `caf208afa13311f007025c47c4179e6f68f6703d79dd0e6b32907ef250fce811`.
- Actual ELF string table contains all 14 `usbpd_iio_channel_map` names in `policy_engine.c` order.
- Actual ELF imports `devm_iio_channel_get`, `iio_read_channel_processed`, and `iio_write_channel_raw`, confirming the consumer lookup and read/write call paths are present in the package.
- Source `policy_engine.c:4733–4742` loops `POWER_SUPPLY_IIO_PROP_MAX` and exits from `usbpd_create()` on the first failed named channel lookup.

## Packaged SMB5 IIO provider

- `qpnp-smb5-main.ko` SHA-256: `82113123b0b606f98ad512602ddc11322c2175262a89ac4a06b707e0fc8c081f`; its ELF contains the mapped SMB5 provider channel labels.
- `qpnp-smb5.c:smb5_iio_init()` creates channel specs from `smb5_chans_pmic`, sets their `channel`, `datasheet_name`, IIO type, and processed info mask, then calls `devm_iio_device_register()`.
- `smb5_of_xlate()` treats `iiospec->args[0]` as the provider channel number and scans `iio_chan_spec.channel`. It does not accept an ADC5 hardware channel index.
- `qpnp-smb5.c` contains no `iio_map_array_register()` call; the actual ELF imports no IIO map registration API.

## All packaged module map registrars

`readelf -Ws` was checked across every `.ko` in the CPIO. There are 31 modules and zero imports of `iio_map_array_register` or `iio_map_array_unregister`. The detailed machine-readable result is [`candidate/source-module-map-audit.json`](candidate/source-module-map-audit.json). This is a package-wide import audit; runtime registration is still not asserted.

The kernel's `drivers/iio/inkern.c` exports the legacy map registration API and searches `iio_map_list` only after OF channel lookup. The candidate fixes the direct OF route on the PDPHY DT node and uses the existing SMB5 provider.

## Module ABI

The independent module import audit ran `modprobe --show-modversions` on all 31 CPIO module payloads and compared every CRC with the pinned kernel/peer `Module.symvers` inputs.

- 1,448 imports checked
- 0 CRC mismatches
- 0 untracked imports
- `module_layout` present in all 31 modules

See [`source/module-abi-audit.json`](source/module-abi-audit.json). This is a static ABI check, not proof of module load or device probe success.

