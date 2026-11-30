# reserve5 analysis report

Generated UTC: 2026-11-30T08:37:38+00:00
Identity: serial=7f95dee9; model=PEDM00; device=OP4E5D; SoC=kona; build=C.3601857-f47121-f4775e

## Inputs and geometry

- **pre:** `/home/bruce/kernel_build/fx3_device_analysis/exp-boot1/device-logs/usbfix-msm-dwc3-ufs-partnames-20261130/oplusreserve5-pre.raw` — 67108864 bytes, SHA-256 `f18a4b1c51cb739667f9141722785120f57823053f48021fef01b69679512ace`; geometry `validated_from_size_and_all_slot_headers`.
- **post:** `/home/bruce/kernel_build/fx3_device_analysis/exp-boot1/device-logs/usbfix-msm-dwc3-ufs-partnames-20261130/oplusreserve5-post.raw` — 67108864 bytes, SHA-256 `57924e70020b30191fa0f6c0bf00047ddf8644fd7894701066bc9e4e7239e370`; geometry `validated_from_size_and_all_slot_headers`.

## Slot chronology

| Slot | Bootcount | Kernel | Record class | Log number | Active end evidence | Marker locations (not boundaries) | Stale-tail candidates |
|---:|---:|---|---|---:|---|---|---|
| 3 | 1627 | `4.19.325-perf+` | `target_stock_4.19` | 3/8 | `unknown; <= 0xc01000`; slot header and writer start only; no uniquely bound block-count sidecar | normal_stop@0xa8569b, call_trace@0xa07519 | system_server_timeout@0xab821e (unknown_without_final_writer_bound), system_server_timeout@0xabc62c (unknown_without_final_writer_bound), call_trace@0xa07519 (unknown_without_final_writer_bound) |
| 4 | 1628 | `4.19.325-perf+` | `target_stock_4.19` | 4/8 | `unknown; <= 0xe01000`; slot header and writer start only; no uniquely bound block-count sidecar | normal_stop@0xc861bb | system_server_timeout@0xcc808e (unknown_without_final_writer_bound) |
| 5 | 1629 | `4.19.325-perf+` | `target_stock_4.19` | 5/8 | `unknown; <= 0x1001000`; slot header and writer start only; no uniquely bound block-count sidecar | normal_stop@0xe8a347 | system_server_timeout@0xf3b680 (unknown_without_final_writer_bound) |
| 6 | 1630 | `4.19.325-perf+` | `target_stock_4.19` | 6/8 | `unknown; <= 0x1201000`; slot header and writer start only; no uniquely bound block-count sidecar | normal_stop@0x1087ff5 | system_server_timeout@0x10bdebe (unknown_without_final_writer_bound) |
| 7 | 1631 | `4.19.325-perf+` | `target_stock_4.19` | 7/8 | `unknown; <= 0x1401000`; slot header and writer start only; no uniquely bound block-count sidecar | normal_stop@0x128b774 | system_server_timeout@0x1293f86 (unknown_without_final_writer_bound), system_server_timeout@0x12b7f96 (unknown_without_final_writer_bound), system_server_timeout@0x12c81b4 (unknown_without_final_writer_bound) |
| 0 | 1632 | `4.19.325-perf+` | `target_stock_4.19` | 0/8 | `unknown; <= 0x601000`; slot header and writer start only; no uniquely bound block-count sidecar | normal_stop@0x489051 | system_server_timeout@0x4b1c86 (unknown_without_final_writer_bound), system_server_timeout@0x4b8d36 (unknown_without_final_writer_bound), system_server_timeout@0x4beafc (unknown_without_final_writer_bound) |
| 1 | 1633 | `4.19.325-perf+` | `target_stock_4.19` | 1/8 | `unknown; <= 0x801000`; slot header and writer start only; no uniquely bound block-count sidecar | normal_stop@0x6849f0, call_trace@0x607518 | system_server_timeout@0x6b5c46 (unknown_without_final_writer_bound), call_trace@0x607518 (unknown_without_final_writer_bound) |
| 2 | 1634 | `4.19.325-perf+` | `target_stock_4.19` | 2/8 | `[0x891000, 0x892000)`; same-boot /proc/boot_dmesg Finish! write_block_cnt | normal_stop@0x8886a7 | system_server_timeout@0x8b52dd (beyond_same_boot_writer_upper_bound), system_server_timeout@0x8bcf29 (beyond_same_boot_writer_upper_bound) |

Chronology is ordered by embedded bootcount. A stop/panic string is only a message location; it is not treated as the active end or causal result unless a same-boot writer bound places it in context.

## Pre/post comparison

Changed slots: [1, 2]; byte-identical slots: [0, 3, 4, 5, 6, 7].

| Slot | Pre count | Post count | 2 MiB byte delta |
|---:|---:|---:|---|
| 0 | 1632 | 1632 | 0 |
| 1 | 1625 | 1633 | 292888 bytes, first at 0x603c48 |
| 2 | 1626 | 1634 | 527446 bytes, first at 0x803e12 |
| 3 | 1627 | 1627 | 0 |
| 4 | 1628 | 1628 | 0 |
| 5 | 1629 | 1629 | 0 |
| 6 | 1630 | 1630 | 0 |
| 7 | 1631 | 1631 | 0 |

## Interpretation limits

- `target_stock_4.19` is assigned only to the observed target release `4.19.325-perf+`; `experimental_5.15_candidate` identifies a release family and does not prove the image/configuration or a successful 5.15 boot.
- Sidecar writer extents are used only after bootcount, slot number, kernel release, and absolute writer start all match. Without a bound, the report leaves the active end unknown and flags old-tail candidates without attributing them to a boot.
- This tool reads input files only. It does not access a device or alter raw snapshots.
