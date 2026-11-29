# reserve5 analysis report

Generated UTC: 2026-11-28T22:03:31+00:00
Identity: serial=7f95dee9; model=PEDM00; device=OP4E5D; SoC=kona; build=C.3601857-f47121-f4775e

## Inputs and geometry

- **pre:** `/home/bruce/kernel_build/fx3_device_analysis/exp-boot1/device-logs/usbfix-tlmm-v30j-prefix-28-repeat1/oplusreserve5-pre.raw` — 67108864 bytes, SHA-256 `ab0eb9270ea690d9611fd49ce4c34d616b5477e7c77e9304b970b30d27259315`; geometry `validated_from_size_and_all_slot_headers`.
- **post:** `/home/bruce/kernel_build/fx3_device_analysis/exp-boot1/device-logs/usbfix-tlmm-v30j-prefix-28-repeat1/oplusreserve5-post.raw` — 67108864 bytes, SHA-256 `491a53ae0d4dbf90af8cce586d16d69ab5225166ff9fd3e86c9cbc25d470287b`; geometry `validated_from_size_and_all_slot_headers`.

## Slot chronology

| Slot | Bootcount | Kernel | Record class | Log number | Active end evidence | Marker locations (not boundaries) | Stale-tail candidates |
|---:|---:|---|---|---:|---|---|---|
| 5 | 1485 | `4.19.325-perf+` | `target_stock_4.19` | 5/8 | `unknown; <= 0x1001000`; slot header and writer start only; no uniquely bound block-count sidecar | normal_stop@0xe86715 | system_server_timeout@0xf3b680 (unknown_without_final_writer_bound) |
| 6 | 1486 | `4.19.325-perf+` | `target_stock_4.19` | 6/8 | `unknown; <= 0x1201000`; slot header and writer start only; no uniquely bound block-count sidecar | normal_stop@0x1087cfd | system_server_timeout@0x10bdebe (unknown_without_final_writer_bound) |
| 7 | 1487 | `4.19.325-perf+` | `target_stock_4.19` | 7/8 | `unknown; <= 0x1401000`; slot header and writer start only; no uniquely bound block-count sidecar | normal_stop@0x1286291 | system_server_timeout@0x1293f86 (unknown_without_final_writer_bound), system_server_timeout@0x12b7f96 (unknown_without_final_writer_bound), system_server_timeout@0x12c81b4 (unknown_without_final_writer_bound) |
| 0 | 1488 | `4.19.325-perf+` | `target_stock_4.19` | 0/8 | `unknown; <= 0x601000`; slot header and writer start only; no uniquely bound block-count sidecar | normal_stop@0x487db2 | system_server_timeout@0x4b1c86 (unknown_without_final_writer_bound), system_server_timeout@0x4b8d36 (unknown_without_final_writer_bound), system_server_timeout@0x4beafc (unknown_without_final_writer_bound) |
| 1 | 1489 | `4.19.325-perf+` | `target_stock_4.19` | 1/8 | `unknown; <= 0x801000`; slot header and writer start only; no uniquely bound block-count sidecar | normal_stop@0x682834 | system_server_timeout@0x6b5c46 (unknown_without_final_writer_bound) |
| 2 | 1490 | `4.19.325-perf+` | `target_stock_4.19` | 2/8 | `unknown; <= 0xa01000`; slot header and writer start only; no uniquely bound block-count sidecar | normal_stop@0x8888e2 | system_server_timeout@0x8b52dd (unknown_without_final_writer_bound), system_server_timeout@0x8bcf29 (unknown_without_final_writer_bound) |
| 3 | 1491 | `4.19.325-perf+` | `target_stock_4.19` | 3/8 | `unknown; <= 0xc01000`; slot header and writer start only; no uniquely bound block-count sidecar | normal_stop@0xa85ddd | system_server_timeout@0xab821e (unknown_without_final_writer_bound), system_server_timeout@0xabc62c (unknown_without_final_writer_bound) |
| 4 | 1492 | `4.19.325-perf+` | `target_stock_4.19` | 4/8 | `[0xc93000, 0xc94000)`; same-boot /proc/boot_dmesg Finish! write_block_cnt | normal_stop@0xc8a615 | system_server_timeout@0xcc808e (beyond_same_boot_writer_upper_bound) |

Chronology is ordered by embedded bootcount. A stop/panic string is only a message location; it is not treated as the active end or causal result unless a same-boot writer bound places it in context.

## Pre/post comparison

Changed slots: [3, 4]; byte-identical slots: [0, 1, 2, 5, 6, 7].

| Slot | Pre count | Post count | 2 MiB byte delta |
|---:|---:|---:|---|
| 0 | 1488 | 1488 | 0 |
| 1 | 1489 | 1489 | 0 |
| 2 | 1490 | 1490 | 0 |
| 3 | 1483 | 1491 | 435025 bytes, first at 0xa0113f |
| 4 | 1484 | 1492 | 550978 bytes, first at 0xc031c8 |
| 5 | 1485 | 1485 | 0 |
| 6 | 1486 | 1486 | 0 |
| 7 | 1487 | 1487 | 0 |

## Interpretation limits

- `target_stock_4.19` is assigned only to the observed target release `4.19.325-perf+`; `experimental_5.15_candidate` identifies a release family and does not prove the image/configuration or a successful 5.15 boot.
- Sidecar writer extents are used only after bootcount, slot number, kernel release, and absolute writer start all match. Without a bound, the report leaves the active end unknown and flags old-tail candidates without attributing them to a boot.
- This tool reads input files only. It does not access a device or alter raw snapshots.
