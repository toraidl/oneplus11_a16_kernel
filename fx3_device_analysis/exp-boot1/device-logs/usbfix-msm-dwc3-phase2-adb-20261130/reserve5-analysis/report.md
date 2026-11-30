# reserve5 analysis report

Generated UTC: 2026-11-30T03:40:30+00:00
Identity: serial=7f95dee9; model=PEDM00; device=OP4E5D; SoC=kona; build=C.3601857-f47121-f4775e

## Inputs and geometry

- **pre:** `/home/bruce/kernel_build/fx3_device_analysis/exp-boot1/device-logs/usbfix-msm-dwc3-phase2-adb-20261130/oplusreserve5-pre.raw` — 67108864 bytes, SHA-256 `9103c9fd6ad78f026c0c8690935683e71ddfd56bfc3536ef3b9ca328a67f672b`; geometry `validated_from_size_and_all_slot_headers`.
- **post:** `/home/bruce/kernel_build/fx3_device_analysis/exp-boot1/device-logs/usbfix-msm-dwc3-phase2-adb-20261130/oplusreserve5-post.raw` — 67108864 bytes, SHA-256 `6dbccf89dcdbb39f97486040f084f5bade4b13c432c5d7fa1ff424b35de365a7`; geometry `validated_from_size_and_all_slot_headers`.

## Slot chronology

| Slot | Bootcount | Kernel | Record class | Log number | Active end evidence | Marker locations (not boundaries) | Stale-tail candidates |
|---:|---:|---|---|---:|---|---|---|
| 7 | 1599 | `4.19.325-perf+` | `target_stock_4.19` | 7/8 | `unknown; <= 0x1401000`; slot header and writer start only; no uniquely bound block-count sidecar | normal_stop@0x128b774 | system_server_timeout@0x1293f86 (unknown_without_final_writer_bound), system_server_timeout@0x12b7f96 (unknown_without_final_writer_bound), system_server_timeout@0x12c81b4 (unknown_without_final_writer_bound) |
| 0 | 1600 | `4.19.325-perf+` | `target_stock_4.19` | 0/8 | `unknown; <= 0x601000`; slot header and writer start only; no uniquely bound block-count sidecar | normal_stop@0x481f96 | system_server_timeout@0x4b1c86 (unknown_without_final_writer_bound), system_server_timeout@0x4b8d36 (unknown_without_final_writer_bound), system_server_timeout@0x4beafc (unknown_without_final_writer_bound) |
| 1 | 1601 | `4.19.325-perf+` | `target_stock_4.19` | 1/8 | `unknown; <= 0x801000`; slot header and writer start only; no uniquely bound block-count sidecar | normal_stop@0x6849f0 | system_server_timeout@0x6b5c46 (unknown_without_final_writer_bound) |
| 2 | 1602 | `4.19.325-perf+` | `target_stock_4.19` | 2/8 | `unknown; <= 0xa01000`; slot header and writer start only; no uniquely bound block-count sidecar | normal_stop@0x888994 | system_server_timeout@0x8b52dd (unknown_without_final_writer_bound), system_server_timeout@0x8bcf29 (unknown_without_final_writer_bound) |
| 3 | 1603 | `4.19.325-perf+` | `target_stock_4.19` | 3/8 | `unknown; <= 0xc01000`; slot header and writer start only; no uniquely bound block-count sidecar | normal_stop@0xa8569b | system_server_timeout@0xab821e (unknown_without_final_writer_bound), system_server_timeout@0xabc62c (unknown_without_final_writer_bound) |
| 4 | 1604 | `4.19.325-perf+` | `target_stock_4.19` | 4/8 | `unknown; <= 0xe01000`; slot header and writer start only; no uniquely bound block-count sidecar | normal_stop@0xc8a68a | system_server_timeout@0xcc808e (unknown_without_final_writer_bound) |
| 5 | 1605 | `4.19.325-perf+` | `target_stock_4.19` | 5/8 | `unknown; <= 0x1001000`; slot header and writer start only; no uniquely bound block-count sidecar | normal_stop@0xe8a347, call_trace@0xe07518 | system_server_timeout@0xf3b680 (unknown_without_final_writer_bound), call_trace@0xe07518 (unknown_without_final_writer_bound) |
| 6 | 1606 | `4.19.325-perf+` | `target_stock_4.19` | 6/8 | `[0x1091000, 0x1092000)`; same-boot /proc/boot_dmesg Finish! write_block_cnt | normal_stop@0x1087879 | system_server_timeout@0x10bdebe (beyond_same_boot_writer_upper_bound) |

Chronology is ordered by embedded bootcount. A stop/panic string is only a message location; it is not treated as the active end or causal result unless a same-boot writer bound places it in context.

## Pre/post comparison

Changed slots: [5, 6]; byte-identical slots: [0, 1, 2, 3, 4, 7].

| Slot | Pre count | Post count | 2 MiB byte delta |
|---:|---:|---:|---|
| 0 | 1600 | 1600 | 0 |
| 1 | 1601 | 1601 | 0 |
| 2 | 1602 | 1602 | 0 |
| 3 | 1603 | 1603 | 0 |
| 4 | 1604 | 1604 | 0 |
| 5 | 1597 | 1605 | 292631 bytes, first at 0xe0360e |
| 6 | 1598 | 1606 | 468899 bytes, first at 0x10037d9 |
| 7 | 1599 | 1599 | 0 |

## Interpretation limits

- `target_stock_4.19` is assigned only to the observed target release `4.19.325-perf+`; `experimental_5.15_candidate` identifies a release family and does not prove the image/configuration or a successful 5.15 boot.
- Sidecar writer extents are used only after bootcount, slot number, kernel release, and absolute writer start all match. Without a bound, the report leaves the active end unknown and flags old-tail candidates without attributing them to a boot.
- This tool reads input files only. It does not access a device or alter raw snapshots.
