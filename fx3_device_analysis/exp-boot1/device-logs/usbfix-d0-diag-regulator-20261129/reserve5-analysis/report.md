# reserve5 analysis report

Generated UTC: 2026-11-29T13:26:06+00:00
Identity: serial=7f95dee9; model=PEDM00; device=OP4E5D; SoC=kona; build=C.3601857-f47121-f4775e

## Inputs and geometry

- **pre:** `/home/bruce/kernel_build/fx3_device_analysis/exp-boot1/device-logs/usbfix-d0-diag-regulator-20261129/oplusreserve5-pre.raw` — 67108864 bytes, SHA-256 `7353ba57c42e2fdfbf22303235c80a0f1b8a1380671c47f2c14ed32d8491ea53`; geometry `validated_from_size_and_all_slot_headers`.
- **post:** `/home/bruce/kernel_build/fx3_device_analysis/exp-boot1/device-logs/usbfix-d0-diag-regulator-20261129/oplusreserve5-post.raw` — 67108864 bytes, SHA-256 `6f27287e9ca35cbd7a9db8e3b8dfd8cd874dde5e48232949ec05020a1393918d`; geometry `validated_from_size_and_all_slot_headers`.

## Slot chronology

| Slot | Bootcount | Kernel | Record class | Log number | Active end evidence | Marker locations (not boundaries) | Stale-tail candidates |
|---:|---:|---|---|---:|---|---|---|
| 6 | 1534 | `4.19.325-perf+` | `target_stock_4.19` | 6/8 | `unknown; <= 0x1201000`; slot header and writer start only; no uniquely bound block-count sidecar | normal_stop@0x1086b09 | system_server_timeout@0x10bdebe (unknown_without_final_writer_bound) |
| 7 | 1535 | `4.19.325-perf+` | `target_stock_4.19` | 7/8 | `unknown; <= 0x1401000`; slot header and writer start only; no uniquely bound block-count sidecar | normal_stop@0x12868c7 | system_server_timeout@0x1293f86 (unknown_without_final_writer_bound), system_server_timeout@0x12b7f96 (unknown_without_final_writer_bound), system_server_timeout@0x12c81b4 (unknown_without_final_writer_bound) |
| 0 | 1536 | `4.19.325-perf+` | `target_stock_4.19` | 0/8 | `unknown; <= 0x601000`; slot header and writer start only; no uniquely bound block-count sidecar | normal_stop@0x48618c | system_server_timeout@0x4b1c86 (unknown_without_final_writer_bound), system_server_timeout@0x4b8d36 (unknown_without_final_writer_bound), system_server_timeout@0x4beafc (unknown_without_final_writer_bound) |
| 1 | 1537 | `4.19.325-perf+` | `target_stock_4.19` | 1/8 | `unknown; <= 0x801000`; slot header and writer start only; no uniquely bound block-count sidecar | normal_stop@0x688d2a | system_server_timeout@0x6b5c46 (unknown_without_final_writer_bound) |
| 2 | 1538 | `4.19.325-perf+` | `target_stock_4.19` | 2/8 | `unknown; <= 0xa01000`; slot header and writer start only; no uniquely bound block-count sidecar | normal_stop@0x88b89d | system_server_timeout@0x8b52dd (unknown_without_final_writer_bound), system_server_timeout@0x8bcf29 (unknown_without_final_writer_bound) |
| 3 | 1539 | `4.19.325-perf+` | `target_stock_4.19` | 3/8 | `unknown; <= 0xc01000`; slot header and writer start only; no uniquely bound block-count sidecar | normal_stop@0xa8b67a | system_server_timeout@0xab821e (unknown_without_final_writer_bound), system_server_timeout@0xabc62c (unknown_without_final_writer_bound) |
| 4 | 1540 | `4.19.325-perf+` | `target_stock_4.19` | 4/8 | `unknown; <= 0xe01000`; slot header and writer start only; no uniquely bound block-count sidecar | normal_stop@0xc8b86d | system_server_timeout@0xcc808e (unknown_without_final_writer_bound) |
| 5 | 1541 | `4.19.325-perf+` | `target_stock_4.19` | 5/8 | `[0xe92000, 0xe93000)`; same-boot /proc/boot_dmesg Finish! write_block_cnt | normal_stop@0xe89135 | system_server_timeout@0xf3b680 (beyond_same_boot_writer_upper_bound) |

Chronology is ordered by embedded bootcount. A stop/panic string is only a message location; it is not treated as the active end or causal result unless a same-boot writer bound places it in context.

## Pre/post comparison

Changed slots: [4, 5]; byte-identical slots: [0, 1, 2, 3, 6, 7].

| Slot | Pre count | Post count | 2 MiB byte delta |
|---:|---:|---:|---|
| 0 | 1536 | 1536 | 0 |
| 1 | 1537 | 1537 | 0 |
| 2 | 1538 | 1538 | 0 |
| 3 | 1539 | 1539 | 0 |
| 4 | 1532 | 1540 | 261362 bytes, first at 0xc03c48 |
| 5 | 1533 | 1541 | 503483 bytes, first at 0xe03e12 |
| 6 | 1534 | 1534 | 0 |
| 7 | 1535 | 1535 | 0 |

## Interpretation limits

- `target_stock_4.19` is assigned only to the observed target release `4.19.325-perf+`; `experimental_5.15_candidate` identifies a release family and does not prove the image/configuration or a successful 5.15 boot.
- Sidecar writer extents are used only after bootcount, slot number, kernel release, and absolute writer start all match. Without a bound, the report leaves the active end unknown and flags old-tail candidates without attributing them to a boot.
- This tool reads input files only. It does not access a device or alter raw snapshots.
