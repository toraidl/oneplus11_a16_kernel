# reserve5 analysis report

Generated UTC: 2026-11-29T07:11:11+00:00
Identity: serial=7f95dee9; model=PEDM00; device=OP4E5D; SoC=kona; build=C.3601857-f47121-f4775e

## Inputs and geometry

- **pre:** `/home/bruce/kernel_build/fx3_device_analysis/exp-boot1/device-logs/usbfix-ssphy-reg-contract-repair-reviewed-20261129/oplusreserve5-pre.raw` — 67108864 bytes, SHA-256 `0ea49b1956fc730e32b74965f4c7691f7572a5514d5f8748c036747f618db713`; geometry `validated_from_size_and_all_slot_headers`.
- **post:** `/home/bruce/kernel_build/fx3_device_analysis/exp-boot1/device-logs/usbfix-ssphy-reg-contract-repair-reviewed-20261129/oplusreserve5-post.raw` — 67108864 bytes, SHA-256 `4d81e87c463043928718f8c821c4e2fb27086728ca7263e089a530b3139e3261`; geometry `validated_from_size_and_all_slot_headers`.

## Slot chronology

| Slot | Bootcount | Kernel | Record class | Log number | Active end evidence | Marker locations (not boundaries) | Stale-tail candidates |
|---:|---:|---|---|---:|---|---|---|
| 3 | 1507 | `4.19.325-perf+` | `target_stock_4.19` | 3/8 | `unknown; <= 0xc01000`; slot header and writer start only; no uniquely bound block-count sidecar | normal_stop@0xa85ddd | system_server_timeout@0xab821e (unknown_without_final_writer_bound), system_server_timeout@0xabc62c (unknown_without_final_writer_bound) |
| 4 | 1508 | `4.19.325-perf+` | `target_stock_4.19` | 4/8 | `unknown; <= 0xe01000`; slot header and writer start only; no uniquely bound block-count sidecar | normal_stop@0xc883e1 | system_server_timeout@0xcc808e (unknown_without_final_writer_bound) |
| 5 | 1509 | `4.19.325-perf+` | `target_stock_4.19` | 5/8 | `unknown; <= 0x1001000`; slot header and writer start only; no uniquely bound block-count sidecar | normal_stop@0xe87347 | system_server_timeout@0xf3b680 (unknown_without_final_writer_bound) |
| 6 | 1510 | `4.19.325-perf+` | `target_stock_4.19` | 6/8 | `unknown; <= 0x1201000`; slot header and writer start only; no uniquely bound block-count sidecar | normal_stop@0x108a323 | system_server_timeout@0x10bdebe (unknown_without_final_writer_bound) |
| 7 | 1511 | `4.19.325-perf+` | `target_stock_4.19` | 7/8 | `unknown; <= 0x1401000`; slot header and writer start only; no uniquely bound block-count sidecar | normal_stop@0x1286291 | system_server_timeout@0x1293f86 (unknown_without_final_writer_bound), system_server_timeout@0x12b7f96 (unknown_without_final_writer_bound), system_server_timeout@0x12c81b4 (unknown_without_final_writer_bound) |
| 0 | 1512 | `4.19.325-perf+` | `target_stock_4.19` | 0/8 | `unknown; <= 0x601000`; slot header and writer start only; no uniquely bound block-count sidecar | normal_stop@0x4894dc | system_server_timeout@0x4b1c86 (unknown_without_final_writer_bound), system_server_timeout@0x4b8d36 (unknown_without_final_writer_bound), system_server_timeout@0x4beafc (unknown_without_final_writer_bound) |
| 1 | 1513 | `4.19.325-perf+` | `target_stock_4.19` | 1/8 | `unknown; <= 0x801000`; slot header and writer start only; no uniquely bound block-count sidecar | normal_stop@0x682834 | system_server_timeout@0x6b5c46 (unknown_without_final_writer_bound) |
| 2 | 1514 | `4.19.325-perf+` | `target_stock_4.19` | 2/8 | `[0x893000, 0x894000)`; same-boot /proc/boot_dmesg Finish! write_block_cnt | normal_stop@0x8889bd | system_server_timeout@0x8b52dd (beyond_same_boot_writer_upper_bound), system_server_timeout@0x8bcf29 (beyond_same_boot_writer_upper_bound) |

Chronology is ordered by embedded bootcount. A stop/panic string is only a message location; it is not treated as the active end or causal result unless a same-boot writer bound places it in context.

## Pre/post comparison

Changed slots: [1, 2]; byte-identical slots: [0, 3, 4, 5, 6, 7].

| Slot | Pre count | Post count | 2 MiB byte delta |
|---:|---:|---:|---|
| 0 | 1512 | 1512 | 0 |
| 1 | 1505 | 1513 | 278254 bytes, first at 0x603c48 |
| 2 | 1506 | 1514 | 486679 bytes, first at 0x8037d8 |
| 3 | 1507 | 1507 | 0 |
| 4 | 1508 | 1508 | 0 |
| 5 | 1509 | 1509 | 0 |
| 6 | 1510 | 1510 | 0 |
| 7 | 1511 | 1511 | 0 |

## Interpretation limits

- `target_stock_4.19` is assigned only to the observed target release `4.19.325-perf+`; `experimental_5.15_candidate` identifies a release family and does not prove the image/configuration or a successful 5.15 boot.
- Sidecar writer extents are used only after bootcount, slot number, kernel release, and absolute writer start all match. Without a bound, the report leaves the active end unknown and flags old-tail candidates without attributing them to a boot.
- This tool reads input files only. It does not access a device or alter raw snapshots.
