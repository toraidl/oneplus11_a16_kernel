# reserve5 analysis report

Generated UTC: 2026-11-30T09:29:57+00:00
Identity: serial=7f95dee9; model=PEDM00; device=OP4E5D; SoC=kona; build=C.3601857-f47121-f4775e

## Inputs and geometry

- **pre:** `/home/bruce/kernel_build/fx3_device_analysis/exp-boot1/device-logs/usbfix-msm-dwc3-ufs-e2c-20261130/oplusreserve5-pre.raw` — 67108864 bytes, SHA-256 `4018f5b49f494e84e7d31d5ef13d753b367dc094e348e343833ff6295ecb6d2b`; geometry `validated_from_size_and_all_slot_headers`.
- **post:** `/home/bruce/kernel_build/fx3_device_analysis/exp-boot1/device-logs/usbfix-msm-dwc3-ufs-e2c-20261130/oplusreserve5-post.raw` — 67108864 bytes, SHA-256 `1a14fcc019d0eaa24f7f86db351a6c582ca4288ab11aca7a2697f6373cfc14cf`; geometry `validated_from_size_and_all_slot_headers`.

## Slot chronology

| Slot | Bootcount | Kernel | Record class | Log number | Active end evidence | Marker locations (not boundaries) | Stale-tail candidates |
|---:|---:|---|---|---:|---|---|---|
| 7 | 1639 | `4.19.325-perf+` | `target_stock_4.19` | 7/8 | `unknown; <= 0x1401000`; slot header and writer start only; no uniquely bound block-count sidecar | normal_stop@0x128b774, call_trace@0x1207518 | system_server_timeout@0x1293f86 (unknown_without_final_writer_bound), system_server_timeout@0x12b7f96 (unknown_without_final_writer_bound), system_server_timeout@0x12c81b4 (unknown_without_final_writer_bound), call_trace@0x1207518 (unknown_without_final_writer_bound) |
| 0 | 1640 | `4.19.325-perf+` | `target_stock_4.19` | 0/8 | `unknown; <= 0x601000`; slot header and writer start only; no uniquely bound block-count sidecar | normal_stop@0x486ee5 | system_server_timeout@0x4b1c86 (unknown_without_final_writer_bound), system_server_timeout@0x4b8d36 (unknown_without_final_writer_bound), system_server_timeout@0x4beafc (unknown_without_final_writer_bound) |
| 1 | 1641 | `4.19.325-perf+` | `target_stock_4.19` | 1/8 | `unknown; <= 0x801000`; slot header and writer start only; no uniquely bound block-count sidecar | normal_stop@0x6849f0 | system_server_timeout@0x6b5c46 (unknown_without_final_writer_bound) |
| 2 | 1642 | `4.19.325-perf+` | `target_stock_4.19` | 2/8 | `unknown; <= 0xa01000`; slot header and writer start only; no uniquely bound block-count sidecar | normal_stop@0x8882c6 | system_server_timeout@0x8b52dd (unknown_without_final_writer_bound), system_server_timeout@0x8bcf29 (unknown_without_final_writer_bound) |
| 3 | 1643 | `4.19.325-perf+` | `target_stock_4.19` | 3/8 | `unknown; <= 0xc01000`; slot header and writer start only; no uniquely bound block-count sidecar | normal_stop@0xa8569b, call_trace@0xa07518 | system_server_timeout@0xab821e (unknown_without_final_writer_bound), system_server_timeout@0xabc62c (unknown_without_final_writer_bound), call_trace@0xa07518 (unknown_without_final_writer_bound) |
| 4 | 1644 | `4.19.325-perf+` | `target_stock_4.19` | 4/8 | `unknown; <= 0xe01000`; slot header and writer start only; no uniquely bound block-count sidecar | normal_stop@0xc8a614 | system_server_timeout@0xcc808e (unknown_without_final_writer_bound) |
| 5 | 1645 | `4.19.325-perf+` | `target_stock_4.19` | 5/8 | `unknown; <= 0x1001000`; slot header and writer start only; no uniquely bound block-count sidecar | normal_stop@0xe8a347, call_trace@0xe07519 | system_server_timeout@0xf3b680 (unknown_without_final_writer_bound), call_trace@0xe07519 (unknown_without_final_writer_bound) |
| 6 | 1646 | `4.19.325-perf+` | `target_stock_4.19` | 6/8 | `[0x1094000, 0x1095000)`; same-boot /proc/boot_dmesg Finish! write_block_cnt | normal_stop@0x108b13d | system_server_timeout@0x10bdebe (beyond_same_boot_writer_upper_bound) |

Chronology is ordered by embedded bootcount. A stop/panic string is only a message location; it is not treated as the active end or causal result unless a same-boot writer bound places it in context.

## Pre/post comparison

Changed slots: [5, 6]; byte-identical slots: [0, 1, 2, 3, 4, 7].

| Slot | Pre count | Post count | 2 MiB byte delta |
|---:|---:|---:|---|
| 0 | 1640 | 1640 | 0 |
| 1 | 1641 | 1641 | 0 |
| 2 | 1642 | 1642 | 0 |
| 3 | 1643 | 1643 | 0 |
| 4 | 1644 | 1644 | 0 |
| 5 | 1637 | 1645 | 280712 bytes, first at 0xe03c48 |
| 6 | 1638 | 1646 | 479293 bytes, first at 0x1003e12 |
| 7 | 1639 | 1639 | 0 |

## Interpretation limits

- `target_stock_4.19` is assigned only to the observed target release `4.19.325-perf+`; `experimental_5.15_candidate` identifies a release family and does not prove the image/configuration or a successful 5.15 boot.
- Sidecar writer extents are used only after bootcount, slot number, kernel release, and absolute writer start all match. Without a bound, the report leaves the active end unknown and flags old-tail candidates without attributing them to a boot.
- This tool reads input files only. It does not access a device or alter raw snapshots.
