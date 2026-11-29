# v30i GPIO35 run: reserve5 pre/post analysis

Device scope: USB serial `7f95dee9`, PEDM00 / OP4E5D, incremental `C.3601857-f47121-f4775e`. Both snapshots are complete 64 MiB raw `/dev/block/sdf17` streams captured directly to the host; no device temporary file or partition write was used.

- Pre: `oplusreserve5-pre.raw`, 67,108,864 bytes, SHA256 `f9e03f876bca8dade4959a8f616bb3d64a081c0414912dc9fcdfb145450c68cf`.
- Post: `oplusreserve5-post.raw`, 67,108,864 bytes, SHA256 `cfde3c6b12f2bacac1b5f65954d406ef47003acca2616d344fd8aaf0a9d577a6`.
- Post same-boot `/proc/boot_dmesg-post.raw`: 782,063 bytes, SHA256 `1ff11e161fa20788c088aefad830dd5b600440c64ab90ae7f42ca584c2447d35`.
- Geometry revalidated: record area starts at `0x401000`, eight `0x200000` slots; embedded slot and `bootcount % 8` agree for each valid slot.

| Slot | Pre bootcount | Post bootcount | Post kernel | Pre/post slot bytes |
|---:|---:|---:|---|---|
| 0 | 1480 | 1480 | `4.19.325-perf+` | identical |
| 1 | 1481 | 1481 | `4.19.325-perf+` | identical |
| 2 | 1474 | 1482 | `4.19.325-perf+` | changed |
| 3 | 1475 | 1483 | `4.19.325-perf+` | changed |
| 4 | 1476 | 1476 | `4.19.325-perf+` | identical |
| 5 | 1477 | 1477 | `4.19.325-perf+` | identical |
| 6 | 1478 | 1478 | `4.19.325-perf+` | identical |
| 7 | 1479 | 1479 | `4.19.325-perf+` | identical |

Post `/proc/boot_dmesg` agrees with active slot 3 / bootcount 1483 and `log number:[3 / 8]`; writer start is `0xa01000`, followed by `system_server init ready` and stop/finish with `write_block_cnt: 140`. Treat trailing bytes beyond that active extent as stale. Both new records are stock 4.19; no 5.15 reserve5 trace or fault PC was recovered.
