# reserve5 analysis report

Generated UTC: 2026-11-30T01:45:38+00:00
Identity: serial=7f95dee9; model=PEDM00; device=OP4E5D; SoC=kona; build=C.3601857-f47121-f4775e

## Inputs and geometry

- **pre:** `/home/bruce/kernel_build/fx3_device_analysis/exp-boot1/device-logs/usbfix-msm-dwc3-s2-iommus-20261130/oplusreserve5-pre.raw` — 67108864 bytes, SHA-256 `1a59087d637820c6248fd5e0f1c3ef199f222f335638079a981e9e4722ec8cb5`; geometry `validated_from_size_and_all_slot_headers`.
- **post:** `/home/bruce/kernel_build/fx3_device_analysis/exp-boot1/device-logs/usbfix-msm-dwc3-s2-iommus-20261130/oplusreserve5-post.raw` — 67108864 bytes, SHA-256 `a4debf08b9cb8fd39752193c0ccf08d37e4a133e632e902b0c932ea4a4cf5855`; geometry `validated_from_size_and_all_slot_headers`.

## Slot chronology

| Slot | Bootcount | Kernel | Record class | Log number | Active end evidence | Marker locations (not boundaries) | Stale-tail candidates |
|---:|---:|---|---|---:|---|---|---|
| 3 | 1587 | `4.19.325-perf+` | `target_stock_4.19` | 3/8 | `unknown; <= 0xc01000`; slot header and writer start only; no uniquely bound block-count sidecar | normal_stop@0xa8569b | system_server_timeout@0xab821e (unknown_without_final_writer_bound), system_server_timeout@0xabc62c (unknown_without_final_writer_bound) |
| 4 | 1588 | `4.19.325-perf+` | `target_stock_4.19` | 4/8 | `unknown; <= 0xe01000`; slot header and writer start only; no uniquely bound block-count sidecar | normal_stop@0xc8535f, call_trace@0xc07519 | system_server_timeout@0xcc808e (unknown_without_final_writer_bound), call_trace@0xc07519 (unknown_without_final_writer_bound) |
| 5 | 1589 | `4.19.325-perf+` | `target_stock_4.19` | 5/8 | `unknown; <= 0x1001000`; slot header and writer start only; no uniquely bound block-count sidecar | normal_stop@0xe8a347 | system_server_timeout@0xf3b680 (unknown_without_final_writer_bound) |
| 6 | 1590 | `4.19.325-perf+` | `target_stock_4.19` | 6/8 | `unknown; <= 0x1201000`; slot header and writer start only; no uniquely bound block-count sidecar | normal_stop@0x1089047 | system_server_timeout@0x10bdebe (unknown_without_final_writer_bound) |
| 7 | 1591 | `4.19.325-perf+` | `target_stock_4.19` | 7/8 | `unknown; <= 0x1401000`; slot header and writer start only; no uniquely bound block-count sidecar | normal_stop@0x128b774, call_trace@0x1207518 | system_server_timeout@0x1293f86 (unknown_without_final_writer_bound), system_server_timeout@0x12b7f96 (unknown_without_final_writer_bound), system_server_timeout@0x12c81b4 (unknown_without_final_writer_bound), call_trace@0x1207518 (unknown_without_final_writer_bound) |
| 0 | 1592 | `4.19.325-perf+` | `target_stock_4.19` | 0/8 | `unknown; <= 0x601000`; slot header and writer start only; no uniquely bound block-count sidecar | normal_stop@0x485dcb | system_server_timeout@0x4b1c86 (unknown_without_final_writer_bound), system_server_timeout@0x4b8d36 (unknown_without_final_writer_bound), system_server_timeout@0x4beafc (unknown_without_final_writer_bound) |
| 1 | 1593 | `4.19.325-perf+` | `target_stock_4.19` | 1/8 | `unknown; <= 0x801000`; slot header and writer start only; no uniquely bound block-count sidecar | normal_stop@0x6849f0, call_trace@0x607519 | system_server_timeout@0x6b5c46 (unknown_without_final_writer_bound), call_trace@0x607519 (unknown_without_final_writer_bound) |
| 2 | 1594 | `4.19.325-perf+` | `target_stock_4.19` | 2/8 | `[0x890000, 0x891000)`; same-boot /proc/boot_dmesg Finish! write_block_cnt | normal_stop@0x88731a | system_server_timeout@0x8b52dd (beyond_same_boot_writer_upper_bound), system_server_timeout@0x8bcf29 (beyond_same_boot_writer_upper_bound) |

Chronology is ordered by embedded bootcount. A stop/panic string is only a message location; it is not treated as the active end or causal result unless a same-boot writer bound places it in context.

## Pre/post comparison

Changed slots: [1, 2]; byte-identical slots: [0, 3, 4, 5, 6, 7].

| Slot | Pre count | Post count | 2 MiB byte delta |
|---:|---:|---:|---|
| 0 | 1592 | 1592 | 0 |
| 1 | 1585 | 1593 | 298616 bytes, first at 0x6012a6 |
| 2 | 1586 | 1594 | 557737 bytes, first at 0x8012a6 |
| 3 | 1587 | 1587 | 0 |
| 4 | 1588 | 1588 | 0 |
| 5 | 1589 | 1589 | 0 |
| 6 | 1590 | 1590 | 0 |
| 7 | 1591 | 1591 | 0 |

## Interpretation limits

- `target_stock_4.19` is assigned only to the observed target release `4.19.325-perf+`; `experimental_5.15_candidate` identifies a release family and does not prove the image/configuration or a successful 5.15 boot.
- Sidecar writer extents are used only after bootcount, slot number, kernel release, and absolute writer start all match. Without a bound, the report leaves the active end unknown and flags old-tail candidates without attributing them to a boot.
- This tool reads input files only. It does not access a device or alter raw snapshots.
