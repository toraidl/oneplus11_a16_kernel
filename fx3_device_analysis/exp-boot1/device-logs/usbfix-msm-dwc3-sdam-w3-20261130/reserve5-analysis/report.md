# reserve5 analysis report

Generated UTC: 2026-11-29T17:19:35+00:00
Identity: serial=7f95dee9; model=PEDM00; device=OP4E5D; SoC=kona; build=C.3601857-f47121-f4775e

## Inputs and geometry

- **pre:** `/home/bruce/kernel_build/fx3_device_analysis/exp-boot1/device-logs/usbfix-msm-dwc3-sdam-w3-20261130/oplusreserve5-pre.raw` — 67108864 bytes, SHA-256 `28564bafe23e450a13b3558d3fdf97d361beab5ba1d0839be05b30912fe5c371`; geometry `validated_from_size_and_all_slot_headers`.
- **post:** `/home/bruce/kernel_build/fx3_device_analysis/exp-boot1/device-logs/usbfix-msm-dwc3-sdam-w3-20261130/oplusreserve5-post.raw` — 67108864 bytes, SHA-256 `9807fcabd4453c802dcff42e9dee2ed82832b9d0f9581047d9f5f1cf520beefb`; geometry `validated_from_size_and_all_slot_headers`.

## Slot chronology

| Slot | Bootcount | Kernel | Record class | Log number | Active end evidence | Marker locations (not boundaries) | Stale-tail candidates |
|---:|---:|---|---|---:|---|---|---|
| 6 | 1566 | `4.19.325-perf+` | `target_stock_4.19` | 6/8 | `unknown; <= 0x1201000`; slot header and writer start only; no uniquely bound block-count sidecar | normal_stop@0x10888c1 | system_server_timeout@0x10bdebe (unknown_without_final_writer_bound) |
| 7 | 1567 | `4.19.325-perf+` | `target_stock_4.19` | 7/8 | `unknown; <= 0x1401000`; slot header and writer start only; no uniquely bound block-count sidecar | normal_stop@0x1285bc1 | system_server_timeout@0x1293f86 (unknown_without_final_writer_bound), system_server_timeout@0x12b7f96 (unknown_without_final_writer_bound), system_server_timeout@0x12c81b4 (unknown_without_final_writer_bound) |
| 0 | 1568 | `4.19.325-perf+` | `target_stock_4.19` | 0/8 | `unknown; <= 0x601000`; slot header and writer start only; no uniquely bound block-count sidecar | normal_stop@0x48695e, call_trace@0x407519 | system_server_timeout@0x4b1c86 (unknown_without_final_writer_bound), system_server_timeout@0x4b8d36 (unknown_without_final_writer_bound), system_server_timeout@0x4beafc (unknown_without_final_writer_bound), call_trace@0x407519 (unknown_without_final_writer_bound) |
| 1 | 1569 | `4.19.325-perf+` | `target_stock_4.19` | 1/8 | `unknown; <= 0x801000`; slot header and writer start only; no uniquely bound block-count sidecar | normal_stop@0x6868e4 | system_server_timeout@0x6b5c46 (unknown_without_final_writer_bound) |
| 2 | 1570 | `4.19.325-perf+` | `target_stock_4.19` | 2/8 | `unknown; <= 0xa01000`; slot header and writer start only; no uniquely bound block-count sidecar | normal_stop@0x888fa1, call_trace@0x807519 | system_server_timeout@0x8b52dd (unknown_without_final_writer_bound), system_server_timeout@0x8bcf29 (unknown_without_final_writer_bound), call_trace@0x807519 (unknown_without_final_writer_bound) |
| 3 | 1571 | `4.19.325-perf+` | `target_stock_4.19` | 3/8 | `unknown; <= 0xc01000`; slot header and writer start only; no uniquely bound block-count sidecar | normal_stop@0xa89bc8 | system_server_timeout@0xab821e (unknown_without_final_writer_bound), system_server_timeout@0xabc62c (unknown_without_final_writer_bound) |
| 4 | 1572 | `4.19.325-perf+` | `target_stock_4.19` | 4/8 | `unknown; <= 0xe01000`; slot header and writer start only; no uniquely bound block-count sidecar | normal_stop@0xc8535f, call_trace@0xc07518 | system_server_timeout@0xcc808e (unknown_without_final_writer_bound), call_trace@0xc07518 (unknown_without_final_writer_bound) |
| 5 | 1573 | `4.19.325-perf+` | `target_stock_4.19` | 5/8 | `[0xe90000, 0xe91000)`; same-boot /proc/boot_dmesg Finish! write_block_cnt | normal_stop@0xe8831b | system_server_timeout@0xf3b680 (beyond_same_boot_writer_upper_bound) |

Chronology is ordered by embedded bootcount. A stop/panic string is only a message location; it is not treated as the active end or causal result unless a same-boot writer bound places it in context.

## Pre/post comparison

Changed slots: [4, 5]; byte-identical slots: [0, 1, 2, 3, 6, 7].

| Slot | Pre count | Post count | 2 MiB byte delta |
|---:|---:|---:|---|
| 0 | 1568 | 1568 | 0 |
| 1 | 1569 | 1569 | 0 |
| 2 | 1570 | 1570 | 0 |
| 3 | 1571 | 1571 | 0 |
| 4 | 1564 | 1572 | 274443 bytes, first at 0xc03c48 |
| 5 | 1565 | 1573 | 476609 bytes, first at 0xe03e12 |
| 6 | 1566 | 1566 | 0 |
| 7 | 1567 | 1567 | 0 |

## Interpretation limits

- `target_stock_4.19` is assigned only to the observed target release `4.19.325-perf+`; `experimental_5.15_candidate` identifies a release family and does not prove the image/configuration or a successful 5.15 boot.
- Sidecar writer extents are used only after bootcount, slot number, kernel release, and absolute writer start all match. Without a bound, the report leaves the active end unknown and flags old-tail candidates without attributing them to a boot.
- This tool reads input files only. It does not access a device or alter raw snapshots.
