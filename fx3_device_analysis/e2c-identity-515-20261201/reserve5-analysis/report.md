# reserve5 analysis report

Generated UTC: 2026-12-01T01:22:46+00:00
Identity: serial=unknown; model=unknown; device=unknown; SoC=unknown; build=unknown

## Inputs and geometry

- **pre:** `/home/bruce/kernel_build/fx3_device_analysis/phase2-ufs-e4f-reserve5-20261130/run1/recovery-captures/recovery-20261201T005713Z/raw/oplusreserve5-post.img` — 67108864 bytes, SHA-256 `4876e4fd8641409e51d815d8fb163c736e831ed71a9d2c27048090577ba1d6df`; geometry `validated_from_size_and_all_slot_headers`.
- **post:** `/home/bruce/kernel_build/fx3_device_analysis/e2c-identity-515-20261201/raw/oplusreserve5-post-stock.img` — 67108864 bytes, SHA-256 `582c8d1121fb83de0c632619e6c13527214b579d7c20437ad66ea2a1151c66f8`; geometry `validated_from_size_and_all_slot_headers`.

## Slot chronology

| Slot | Bootcount | Kernel | Record class | Log number | Active end evidence | Marker locations (not boundaries) | Stale-tail candidates |
|---:|---:|---|---|---:|---|---|---|
| 6 | 1646 | `4.19.325-perf+` | `target_stock_4.19` | 6/8 | `unknown; <= 0x1201000`; slot header and writer start only; no uniquely bound block-count sidecar | normal_stop@0x108b13d | system_server_timeout@0x10bdebe (unknown_without_final_writer_bound) |
| 7 | 1647 | `4.19.325-perf+` | `target_stock_4.19` | 7/8 | `unknown; <= 0x1401000`; slot header and writer start only; no uniquely bound block-count sidecar | normal_stop@0x1287181 | system_server_timeout@0x1293f86 (unknown_without_final_writer_bound), system_server_timeout@0x12b7f96 (unknown_without_final_writer_bound), system_server_timeout@0x12c81b4 (unknown_without_final_writer_bound) |
| 0 | 1648 | `4.19.325-perf+` | `target_stock_4.19` | 0/8 | `unknown; <= 0x601000`; slot header and writer start only; no uniquely bound block-count sidecar | normal_stop@0x48847a | system_server_timeout@0x4b1c86 (unknown_without_final_writer_bound), system_server_timeout@0x4b8d36 (unknown_without_final_writer_bound), system_server_timeout@0x4beafc (unknown_without_final_writer_bound) |
| 1 | 1649 | `4.19.325-perf+` | `target_stock_4.19` | 1/8 | `unknown; <= 0x801000`; slot header and writer start only; no uniquely bound block-count sidecar | normal_stop@0x6849f0 | system_server_timeout@0x6b5c46 (unknown_without_final_writer_bound) |
| 2 | 1650 | `4.19.325-perf+` | `target_stock_4.19` | 2/8 | `unknown; <= 0xa01000`; slot header and writer start only; no uniquely bound block-count sidecar | normal_stop@0x8887f6 | system_server_timeout@0x8b52dd (unknown_without_final_writer_bound), system_server_timeout@0x8bcf29 (unknown_without_final_writer_bound) |
| 3 | 1651 | `4.19.325-perf+` | `target_stock_4.19` | 3/8 | `unknown; <= 0xc01000`; slot header and writer start only; no uniquely bound block-count sidecar | normal_stop@0xa88c8a | system_server_timeout@0xab821e (unknown_without_final_writer_bound), system_server_timeout@0xabc62c (unknown_without_final_writer_bound) |
| 4 | 1652 | `4.19.325-perf+` | `target_stock_4.19` | 4/8 | `unknown; <= 0xe01000`; slot header and writer start only; no uniquely bound block-count sidecar | normal_stop@0xc8a614, call_trace@0xc07519 | system_server_timeout@0xcc808e (unknown_without_final_writer_bound), call_trace@0xc07519 (unknown_without_final_writer_bound) |
| 5 | 1653 | `4.19.325-perf+` | `target_stock_4.19` | 5/8 | `[0xe95000, 0xe96000)`; same-boot /proc/boot_dmesg Finish! write_block_cnt | normal_stop@0xe8c533 | system_server_timeout@0xf3b680 (beyond_same_boot_writer_upper_bound) |

Chronology is ordered by embedded bootcount. A stop/panic string is only a message location; it is not treated as the active end or causal result unless a same-boot writer bound places it in context.

## Pre/post comparison

Changed slots: [4, 5]; byte-identical slots: [0, 1, 2, 3, 6, 7].

| Slot | Pre count | Post count | 2 MiB byte delta |
|---:|---:|---:|---|
| 0 | 1648 | 1648 | 0 |
| 1 | 1649 | 1649 | 0 |
| 2 | 1650 | 1650 | 0 |
| 3 | 1651 | 1651 | 0 |
| 4 | 1644 | 1652 | 331254 bytes, first at 0xc012a6 |
| 5 | 1645 | 1653 | 578788 bytes, first at 0xe012a6 |
| 6 | 1646 | 1646 | 0 |
| 7 | 1647 | 1647 | 0 |

## Interpretation limits

- `target_stock_4.19` is assigned only to the observed target release `4.19.325-perf+`; `experimental_5.15_candidate` identifies a release family and does not prove the image/configuration or a successful 5.15 boot.
- Sidecar writer extents are used only after bootcount, slot number, kernel release, and absolute writer start all match. Without a bound, the report leaves the active end unknown and flags old-tail candidates without attributing them to a boot.
- This tool reads input files only. It does not access a device or alter raw snapshots.
