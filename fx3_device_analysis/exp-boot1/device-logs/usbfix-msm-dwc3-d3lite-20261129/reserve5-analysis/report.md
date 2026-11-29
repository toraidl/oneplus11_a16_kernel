# reserve5 analysis report

Generated UTC: 2026-11-29T14:27:37+00:00
Identity: serial=7f95dee9; model=PEDM00; device=OP4E5D; SoC=kona; build=C.3601857-f47121-f4775e

## Inputs and geometry

- **pre:** `/home/bruce/kernel_build/fx3_device_analysis/exp-boot1/device-logs/usbfix-msm-dwc3-d3lite-20261129/oplusreserve5-pre.raw` — 67108864 bytes, SHA-256 `34c0ba5681c1dcc34f5236e39a63a28e87f0fbb1c700b6d9496092f7e216e4d1`; geometry `validated_from_size_and_all_slot_headers`.
- **post:** `/home/bruce/kernel_build/fx3_device_analysis/exp-boot1/device-logs/usbfix-msm-dwc3-d3lite-20261129/oplusreserve5-post.raw` — 67108864 bytes, SHA-256 `0eddddc94b2e8313fd22e66b15f54288daf118d809a82161df45e77d7c468dc5`; geometry `validated_from_size_and_all_slot_headers`.

## Slot chronology

| Slot | Bootcount | Kernel | Record class | Log number | Active end evidence | Marker locations (not boundaries) | Stale-tail candidates |
|---:|---:|---|---|---:|---|---|---|
| 5 | 1541 | `4.19.325-perf+` | `target_stock_4.19` | 5/8 | `unknown; <= 0x1001000`; slot header and writer start only; no uniquely bound block-count sidecar | normal_stop@0xe89135 | system_server_timeout@0xf3b680 (unknown_without_final_writer_bound) |
| 6 | 1542 | `4.19.325-perf+` | `target_stock_4.19` | 6/8 | `unknown; <= 0x1201000`; slot header and writer start only; no uniquely bound block-count sidecar | normal_stop@0x1088481 | system_server_timeout@0x10bdebe (unknown_without_final_writer_bound) |
| 7 | 1543 | `4.19.325-perf+` | `target_stock_4.19` | 7/8 | `unknown; <= 0x1401000`; slot header and writer start only; no uniquely bound block-count sidecar | normal_stop@0x12868c7 | system_server_timeout@0x1293f86 (unknown_without_final_writer_bound), system_server_timeout@0x12b7f96 (unknown_without_final_writer_bound), system_server_timeout@0x12c81b4 (unknown_without_final_writer_bound) |
| 0 | 1544 | `4.19.325-perf+` | `target_stock_4.19` | 0/8 | `unknown; <= 0x601000`; slot header and writer start only; no uniquely bound block-count sidecar | normal_stop@0x4877d3 | system_server_timeout@0x4b1c86 (unknown_without_final_writer_bound), system_server_timeout@0x4b8d36 (unknown_without_final_writer_bound), system_server_timeout@0x4beafc (unknown_without_final_writer_bound) |
| 1 | 1545 | `4.19.325-perf+` | `target_stock_4.19` | 1/8 | `unknown; <= 0x801000`; slot header and writer start only; no uniquely bound block-count sidecar | normal_stop@0x688d2a | system_server_timeout@0x6b5c46 (unknown_without_final_writer_bound) |
| 2 | 1546 | `4.19.325-perf+` | `target_stock_4.19` | 2/8 | `unknown; <= 0xa01000`; slot header and writer start only; no uniquely bound block-count sidecar | normal_stop@0x88c0e5 | system_server_timeout@0x8b52dd (unknown_without_final_writer_bound), system_server_timeout@0x8bcf29 (unknown_without_final_writer_bound) |
| 3 | 1547 | `4.19.325-perf+` | `target_stock_4.19` | 3/8 | `unknown; <= 0xc01000`; slot header and writer start only; no uniquely bound block-count sidecar | normal_stop@0xa8b67a, call_trace@0xa07519 | system_server_timeout@0xab821e (unknown_without_final_writer_bound), system_server_timeout@0xabc62c (unknown_without_final_writer_bound), call_trace@0xa07519 (unknown_without_final_writer_bound) |
| 4 | 1548 | `4.19.325-perf+` | `target_stock_4.19` | 4/8 | `[0xc90000, 0xc91000)`; same-boot /proc/boot_dmesg Finish! write_block_cnt | normal_stop@0xc879be | system_server_timeout@0xcc808e (beyond_same_boot_writer_upper_bound) |

Chronology is ordered by embedded bootcount. A stop/panic string is only a message location; it is not treated as the active end or causal result unless a same-boot writer bound places it in context.

## Pre/post comparison

Changed slots: [3, 4]; byte-identical slots: [0, 1, 2, 5, 6, 7].

| Slot | Pre count | Post count | 2 MiB byte delta |
|---:|---:|---:|---|
| 0 | 1544 | 1544 | 0 |
| 1 | 1545 | 1545 | 0 |
| 2 | 1546 | 1546 | 0 |
| 3 | 1539 | 1547 | 295525 bytes, first at 0xa012a6 |
| 4 | 1540 | 1548 | 555534 bytes, first at 0xc012a6 |
| 5 | 1541 | 1541 | 0 |
| 6 | 1542 | 1542 | 0 |
| 7 | 1543 | 1543 | 0 |

## Interpretation limits

- `target_stock_4.19` is assigned only to the observed target release `4.19.325-perf+`; `experimental_5.15_candidate` identifies a release family and does not prove the image/configuration or a successful 5.15 boot.
- Sidecar writer extents are used only after bootcount, slot number, kernel release, and absolute writer start all match. Without a bound, the report leaves the active end unknown and flags old-tail candidates without attributing them to a boot.
- This tool reads input files only. It does not access a device or alter raw snapshots.
