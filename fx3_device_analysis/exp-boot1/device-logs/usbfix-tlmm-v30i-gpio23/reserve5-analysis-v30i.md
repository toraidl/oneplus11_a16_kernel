# v30i GPIO23 run: reserve5 pre/post analysis

Device scope: USB serial `7f95dee9`, PEDM00 / OP4E5D, incremental `C.3601857-f47121-f4775e`. Both snapshots are complete 64 MiB raw `/dev/block/sdf17` streams, captured on the host with `adb exec-out su -c 'cat /dev/block/sdf17'`; no device temp file or partition write was used.

- Pre: `oplusreserve5-pre.raw`, 67,108,864 bytes, SHA256 `44276cf6e73399e70fd6a80745506d575b345ad1d3da3e6dda35fd9e8cde4f28`.
- Post: `oplusreserve5-post.raw`, 67,108,864 bytes, SHA256 `f9e03f876bca8dade4959a8f616bb3d64a081c0414912dc9fcdfb145450c68cf`.
- Post same-boot `/proc/boot_dmesg-post.raw`: 2,091,674 bytes, SHA256 `f5e069d4197cd47b0ea0c515544646793cbb9a19c1d9db4965607bb6aa3f701f`.
- Geometry revalidated against both 64 MiB inputs: records start at `0x401000`, eight slots of `0x200000`; each embedded `log number` and `bootcount % 8` match the physical slot.

| Slot | Pre bootcount | Post bootcount | Post kernel | Pre/post slot bytes |
|---:|---:|---:|---|---|
| 0 | 1472 | 1480 | `4.19.325-perf+` | changed |
| 1 | 1473 | 1481 | `4.19.325-perf+` | changed |
| 2 | 1474 | 1474 | `4.19.325-perf+` | identical |
| 3 | 1475 | 1475 | `4.19.325-perf+` | identical |
| 4 | 1476 | 1476 | `4.19.325-perf+` | identical |
| 5 | 1477 | 1477 | `4.19.325-perf+` | identical |
| 6 | 1478 | 1478 | `4.19.325-perf+` | identical |
| 7 | 1479 | 1479 | `4.19.325-perf+` | identical |

The latest record is slot 1 / bootcount 1481, matching the post `/proc/boot_dmesg` writer header and `log number:[1 / 8]`. It starts at `0x601000`; the proc log records `system_server init ready, stop record`, then finish with `write_block_cnt: 138`. Treat bytes beyond that writer's active extent as stale. The only new records are stock 4.19 records. No 5.15 reserve5 record or TLMM fault PC was recovered, so reserve5 does not supply the failed 5.15 attempt's trace.
