# reserve5 analysis report

Generated UTC: 2026-11-29T02:48:37+00:00
Identity: serial=7f95dee9; model=PEDM00; device=OP4E5D; SoC=kona; build=C.3601857-f47121-f4775e

## Inputs and geometry

- **pre:** `/home/bruce/kernel_build/fx3_device_analysis/exp-boot1/device-logs/usbfix-iio-observer-smb5-reviewed-20261129/oplusreserve5-pre.raw` — 67108864 bytes, SHA-256 `45ac9d3c9e18503b87dd12c14f7c1430b438bf01e90490783606a390acdb1990`; geometry `validated_from_size_and_all_slot_headers`.
- **post:** `/home/bruce/kernel_build/fx3_device_analysis/exp-boot1/device-logs/usbfix-iio-observer-smb5-reviewed-20261129/oplusreserve5-post.raw` — 67108864 bytes, SHA-256 `80a744b8742720f15f1a5edecfdcb910b59fbfcd765806ae19d3aaa29fa4af55`; geometry `validated_from_size_and_all_slot_headers`.

## Slot chronology

| Slot | Bootcount | Kernel | Record class | Log number | Active end evidence | Marker locations (not boundaries) | Stale-tail candidates |
|---:|---:|---|---|---:|---|---|---|
| 1 | 1497 | `4.19.325-perf+` | `target_stock_4.19` | 1/8 | `unknown; <= 0x801000`; slot header and writer start only; no uniquely bound block-count sidecar | normal_stop@0x682834 | system_server_timeout@0x6b5c46 (unknown_without_final_writer_bound) |
| 2 | 1498 | `4.19.325-perf+` | `target_stock_4.19` | 2/8 | `unknown; <= 0xa01000`; slot header and writer start only; no uniquely bound block-count sidecar | normal_stop@0x889411 | system_server_timeout@0x8b52dd (unknown_without_final_writer_bound), system_server_timeout@0x8bcf29 (unknown_without_final_writer_bound) |
| 3 | 1499 | `4.19.325-perf+` | `target_stock_4.19` | 3/8 | `unknown; <= 0xc01000`; slot header and writer start only; no uniquely bound block-count sidecar | normal_stop@0xa85ddd | system_server_timeout@0xab821e (unknown_without_final_writer_bound), system_server_timeout@0xabc62c (unknown_without_final_writer_bound) |
| 4 | 1500 | `4.19.325-perf+` | `target_stock_4.19` | 4/8 | `unknown; <= 0xe01000`; slot header and writer start only; no uniquely bound block-count sidecar | normal_stop@0xc860d1 | system_server_timeout@0xcc808e (unknown_without_final_writer_bound) |
| 5 | 1501 | `4.19.325-perf+` | `target_stock_4.19` | 5/8 | `unknown; <= 0x1001000`; slot header and writer start only; no uniquely bound block-count sidecar | normal_stop@0xe87347 | system_server_timeout@0xf3b680 (unknown_without_final_writer_bound) |
| 6 | 1502 | `4.19.325-perf+` | `target_stock_4.19` | 6/8 | `unknown; <= 0x1201000`; slot header and writer start only; no uniquely bound block-count sidecar | normal_stop@0x1089b8b | system_server_timeout@0x10bdebe (unknown_without_final_writer_bound) |
| 7 | 1503 | `4.19.325-perf+` | `target_stock_4.19` | 7/8 | `unknown; <= 0x1401000`; slot header and writer start only; no uniquely bound block-count sidecar | normal_stop@0x1286291 | system_server_timeout@0x1293f86 (unknown_without_final_writer_bound), system_server_timeout@0x12b7f96 (unknown_without_final_writer_bound), system_server_timeout@0x12c81b4 (unknown_without_final_writer_bound) |
| 0 | 1504 | `4.19.325-perf+` | `target_stock_4.19` | 0/8 | `[0x490000, 0x491000)`; same-boot /proc/boot_dmesg Finish! write_block_cnt | normal_stop@0x4889c0 | system_server_timeout@0x4b1c86 (beyond_same_boot_writer_upper_bound), system_server_timeout@0x4b8d36 (beyond_same_boot_writer_upper_bound), system_server_timeout@0x4beafc (beyond_same_boot_writer_upper_bound) |

Chronology is ordered by embedded bootcount. A stop/panic string is only a message location; it is not treated as the active end or causal result unless a same-boot writer bound places it in context.

## Pre/post comparison

Changed slots: [0, 7]; byte-identical slots: [1, 2, 3, 4, 5, 6].

| Slot | Pre count | Post count | 2 MiB byte delta |
|---:|---:|---:|---|
| 0 | 1496 | 1504 | 524004 bytes, first at 0x403e13 |
| 1 | 1497 | 1497 | 0 |
| 2 | 1498 | 1498 | 0 |
| 3 | 1499 | 1499 | 0 |
| 4 | 1500 | 1500 | 0 |
| 5 | 1501 | 1501 | 0 |
| 6 | 1502 | 1502 | 0 |
| 7 | 1495 | 1503 | 275075 bytes, first at 0x1203c48 |

## Interpretation limits

- `target_stock_4.19` is assigned only to the observed target release `4.19.325-perf+`; `experimental_5.15_candidate` identifies a release family and does not prove the image/configuration or a successful 5.15 boot.
- Sidecar writer extents are used only after bootcount, slot number, kernel release, and absolute writer start all match. Without a bound, the report leaves the active end unknown and flags old-tail candidates without attributing them to a boot.
- This tool reads input files only. It does not access a device or alter raw snapshots.
