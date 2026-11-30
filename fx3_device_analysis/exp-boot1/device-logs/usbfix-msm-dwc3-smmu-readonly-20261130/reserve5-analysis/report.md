# reserve5 analysis report

Generated UTC: 2026-11-30T07:07:43+00:00
Identity: serial=7f95dee9; model=PEDM00; device=OP4E5D; SoC=kona; build=C.3601857-f47121-f4775e

## Inputs and geometry

- **pre:** `/home/bruce/kernel_build/fx3_device_analysis/exp-boot1/device-logs/usbfix-msm-dwc3-smmu-readonly-20261130/oplusreserve5-pre.raw` — 67108864 bytes, SHA-256 `67ef2fc1823081c11b3f18920ed4f955a58997250c0c5c53e9aca3993b86a077`; geometry `validated_from_size_and_all_slot_headers`.
- **post:** `/home/bruce/kernel_build/fx3_device_analysis/exp-boot1/device-logs/usbfix-msm-dwc3-smmu-readonly-20261130/oplusreserve5-post.raw` — 67108864 bytes, SHA-256 `74f86b14faa5066b0d086be9d125314756db9e713e5ce2afc8f4c8452864d265`; geometry `validated_from_size_and_all_slot_headers`.

## Slot chronology

| Slot | Bootcount | Kernel | Record class | Log number | Active end evidence | Marker locations (not boundaries) | Stale-tail candidates |
|---:|---:|---|---|---:|---|---|---|
| 1 | 1617 | `4.19.325-perf+` | `target_stock_4.19` | 1/8 | `unknown; <= 0x801000`; slot header and writer start only; no uniquely bound block-count sidecar | normal_stop@0x6849f0 | system_server_timeout@0x6b5c46 (unknown_without_final_writer_bound) |
| 2 | 1618 | `4.19.325-perf+` | `target_stock_4.19` | 2/8 | `unknown; <= 0xa01000`; slot header and writer start only; no uniquely bound block-count sidecar | normal_stop@0x8856c5 | system_server_timeout@0x8b52dd (unknown_without_final_writer_bound), system_server_timeout@0x8bcf29 (unknown_without_final_writer_bound) |
| 3 | 1619 | `4.19.325-perf+` | `target_stock_4.19` | 3/8 | `unknown; <= 0xc01000`; slot header and writer start only; no uniquely bound block-count sidecar | normal_stop@0xa8569b, call_trace@0xa07519 | system_server_timeout@0xab821e (unknown_without_final_writer_bound), system_server_timeout@0xabc62c (unknown_without_final_writer_bound), call_trace@0xa07519 (unknown_without_final_writer_bound) |
| 4 | 1620 | `4.19.325-perf+` | `target_stock_4.19` | 4/8 | `unknown; <= 0xe01000`; slot header and writer start only; no uniquely bound block-count sidecar | normal_stop@0xc883c4 | system_server_timeout@0xcc808e (unknown_without_final_writer_bound) |
| 5 | 1621 | `4.19.325-perf+` | `target_stock_4.19` | 5/8 | `unknown; <= 0x1001000`; slot header and writer start only; no uniquely bound block-count sidecar | normal_stop@0xe8a347 | system_server_timeout@0xf3b680 (unknown_without_final_writer_bound) |
| 6 | 1622 | `4.19.325-perf+` | `target_stock_4.19` | 6/8 | `unknown; <= 0x1201000`; slot header and writer start only; no uniquely bound block-count sidecar | normal_stop@0x108625c | system_server_timeout@0x10bdebe (unknown_without_final_writer_bound) |
| 7 | 1623 | `4.19.325-perf+` | `target_stock_4.19` | 7/8 | `unknown; <= 0x1401000`; slot header and writer start only; no uniquely bound block-count sidecar | normal_stop@0x128b774 | system_server_timeout@0x1293f86 (unknown_without_final_writer_bound), system_server_timeout@0x12b7f96 (unknown_without_final_writer_bound), system_server_timeout@0x12c81b4 (unknown_without_final_writer_bound) |
| 0 | 1624 | `4.19.325-perf+` | `target_stock_4.19` | 0/8 | `[0x491000, 0x492000)`; same-boot /proc/boot_dmesg Finish! write_block_cnt | normal_stop@0x487019 | system_server_timeout@0x4b1c86 (beyond_same_boot_writer_upper_bound), system_server_timeout@0x4b8d36 (beyond_same_boot_writer_upper_bound), system_server_timeout@0x4beafc (beyond_same_boot_writer_upper_bound) |

Chronology is ordered by embedded bootcount. A stop/panic string is only a message location; it is not treated as the active end or causal result unless a same-boot writer bound places it in context.

## Pre/post comparison

Changed slots: [0, 7]; byte-identical slots: [1, 2, 3, 4, 5, 6].

| Slot | Pre count | Post count | 2 MiB byte delta |
|---:|---:|---:|---|
| 0 | 1616 | 1624 | 460489 bytes, first at 0x403e12 |
| 1 | 1617 | 1617 | 0 |
| 2 | 1618 | 1618 | 0 |
| 3 | 1619 | 1619 | 0 |
| 4 | 1620 | 1620 | 0 |
| 5 | 1621 | 1621 | 0 |
| 6 | 1622 | 1622 | 0 |
| 7 | 1615 | 1623 | 277267 bytes, first at 0x1203c48 |

## Interpretation limits

- `target_stock_4.19` is assigned only to the observed target release `4.19.325-perf+`; `experimental_5.15_candidate` identifies a release family and does not prove the image/configuration or a successful 5.15 boot.
- Sidecar writer extents are used only after bootcount, slot number, kernel release, and absolute writer start all match. Without a bound, the report leaves the active end unknown and flags old-tail candidates without attributing them to a boot.
- This tool reads input files only. It does not access a device or alter raw snapshots.
