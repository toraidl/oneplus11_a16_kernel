# reserve5 analysis report

Generated UTC: 2026-11-29T11:02:59+00:00
Identity: serial=7f95dee9; model=PEDM00; device=OP4E5D; SoC=kona; build=C.3601857-f47121-f4775e

## Inputs and geometry

- **pre:** `/home/bruce/kernel_build/fx3_device_analysis/exp-boot1/device-logs/usbfix-combined-armb-scm-stagea-r2-20261129/oplusreserve5-pre.raw` — 67108864 bytes, SHA-256 `3c3f96768fa968bc1fcff17a3b07a13f00d72a42acbad8807775cb52ef594b99`; geometry `validated_from_size_and_all_slot_headers`.
- **post:** `/home/bruce/kernel_build/fx3_device_analysis/exp-boot1/device-logs/usbfix-combined-armb-scm-stagea-r2-20261129/oplusreserve5-post.raw` — 67108864 bytes, SHA-256 `6ecb94d53ba1f1511c5219f54a0a85f977adceabca3dadae63681202aef060c8`; geometry `validated_from_size_and_all_slot_headers`.

## Slot chronology

| Slot | Bootcount | Kernel | Record class | Log number | Active end evidence | Marker locations (not boundaries) | Stale-tail candidates |
|---:|---:|---|---|---:|---|---|---|
| 7 | 1519 | `4.19.325-perf+` | `target_stock_4.19` | 7/8 | `unknown; <= 0x1401000`; slot header and writer start only; no uniquely bound block-count sidecar | normal_stop@0x1286291, call_trace@0x1207518 | system_server_timeout@0x1293f86 (unknown_without_final_writer_bound), system_server_timeout@0x12b7f96 (unknown_without_final_writer_bound), system_server_timeout@0x12c81b4 (unknown_without_final_writer_bound), call_trace@0x1207518 (unknown_without_final_writer_bound) |
| 0 | 1520 | `4.19.325-perf+` | `target_stock_4.19` | 0/8 | `unknown; <= 0x601000`; slot header and writer start only; no uniquely bound block-count sidecar | normal_stop@0x48897e | system_server_timeout@0x4b1c86 (unknown_without_final_writer_bound), system_server_timeout@0x4b8d36 (unknown_without_final_writer_bound), system_server_timeout@0x4beafc (unknown_without_final_writer_bound) |
| 1 | 1521 | `4.19.325-perf+` | `target_stock_4.19` | 1/8 | `unknown; <= 0x801000`; slot header and writer start only; no uniquely bound block-count sidecar | normal_stop@0x682834, call_trace@0x607519 | system_server_timeout@0x6b5c46 (unknown_without_final_writer_bound), call_trace@0x607519 (unknown_without_final_writer_bound) |
| 2 | 1522 | `4.19.325-perf+` | `target_stock_4.19` | 2/8 | `unknown; <= 0xa01000`; slot header and writer start only; no uniquely bound block-count sidecar | normal_stop@0x886a72 | system_server_timeout@0x8b52dd (unknown_without_final_writer_bound), system_server_timeout@0x8bcf29 (unknown_without_final_writer_bound) |
| 3 | 1523 | `4.19.325-perf+` | `target_stock_4.19` | 3/8 | `unknown; <= 0xc01000`; slot header and writer start only; no uniquely bound block-count sidecar | normal_stop@0xa85ddd | system_server_timeout@0xab821e (unknown_without_final_writer_bound), system_server_timeout@0xabc62c (unknown_without_final_writer_bound) |
| 4 | 1524 | `4.19.325-perf+` | `target_stock_4.19` | 4/8 | `unknown; <= 0xe01000`; slot header and writer start only; no uniquely bound block-count sidecar | normal_stop@0xc8b86d | system_server_timeout@0xcc808e (unknown_without_final_writer_bound) |
| 5 | 1525 | `4.19.325-perf+` | `target_stock_4.19` | 5/8 | `unknown; <= 0x1001000`; slot header and writer start only; no uniquely bound block-count sidecar | normal_stop@0xe87347 | system_server_timeout@0xf3b680 (unknown_without_final_writer_bound) |
| 6 | 1526 | `4.19.325-perf+` | `target_stock_4.19` | 6/8 | `[0x108f000, 0x1090000)`; same-boot /proc/boot_dmesg Finish! write_block_cnt | normal_stop@0x1086b09 | system_server_timeout@0x10bdebe (beyond_same_boot_writer_upper_bound) |

Chronology is ordered by embedded bootcount. A stop/panic string is only a message location; it is not treated as the active end or causal result unless a same-boot writer bound places it in context.

## Pre/post comparison

Changed slots: [5, 6]; byte-identical slots: [0, 1, 2, 3, 4, 7].

| Slot | Pre count | Post count | 2 MiB byte delta |
|---:|---:|---:|---|
| 0 | 1520 | 1520 | 0 |
| 1 | 1521 | 1521 | 0 |
| 2 | 1522 | 1522 | 0 |
| 3 | 1523 | 1523 | 0 |
| 4 | 1524 | 1524 | 0 |
| 5 | 1517 | 1525 | 268412 bytes, first at 0xe03c48 |
| 6 | 1518 | 1526 | 473926 bytes, first at 0x10037d8 |
| 7 | 1519 | 1519 | 0 |

## Interpretation limits

- `target_stock_4.19` is assigned only to the observed target release `4.19.325-perf+`; `experimental_5.15_candidate` identifies a release family and does not prove the image/configuration or a successful 5.15 boot.
- Sidecar writer extents are used only after bootcount, slot number, kernel release, and absolute writer start all match. Without a bound, the report leaves the active end unknown and flags old-tail candidates without attributing them to a boot.
- This tool reads input files only. It does not access a device or alter raw snapshots.
