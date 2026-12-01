# E2c 实时身份结果（同 boot，只读）

日期：2026-12-01  
采集目录：`capture-20261201T011422Z`  
设备：PEDM00 / OP4E5D / kona，serial `7f95dee9`  
stock：`4.19.325-perf+ #155`，build `C.3601857-f47121-f4775e`  
boot_id：`3ce31b77-7bc4-4440-87f9-34e4ed52148f`（与 run1 恢复采集同一 boot）

## 判定

**`sdf17` 就是 `oplusreserve5`，本次 boot 身份已闭环。**  
GPT 原始名称是 **`opporeserve5`**，内核 uevent 暴露为
**`PARTNAME=oplusreserve5`**，by-name 也是
`oplusreserve5 -> /dev/block/sdf17`。两者是 OPPO 的命名映射，不是冲突；
任何要求 GPT UTF-16 名称必须等于 `oplusreserve5` 的 gate 都会误拒绝。

## 同 boot 证据

| 项 | 值 |
|---|---|
| `/proc/sys/kernel/random/boot_id` | `3ce31b77-7bc4-4440-87f9-34e4ed52148f` |
| 父盘 | `sdf`，8:80，SCSI `0:0:0:5`，860,160 × 512 B = 420 MiB |
| 父盘 logical block size | 4096 B |
| 分区 | `sdf17`，259:30，PARTN 17 |
| 内核 PARTNAME | `oplusreserve5` |
| by-name | `oplusreserve5 -> /dev/block/sdf17` |
| sysfs `start` / `size` | 586,248 / 131,072（512-byte sectors） |
| 字节几何 | start 300,158,976 B；size 67,108,864 B = 精确 64 MiB |
| GPT disk GUID | `2ec1c65a-881a-3ca1-569e-9acbf828adbc` |
| GPT entry 17 名称 | `opporeserve5` |
| GPT entry 17 type GUID | `56ff8b14-4a2e-4f8d-9d49-ddb4990961b3` |
| GPT entry 17 unique GUID | `30751469-f4a9-da0c-83d0-8b926d8865be` |
| GPT entry 17 LBA | first 73,281 / last 89,664（4096-byte sectors） |
| GPT entry 17 长度 | 16,384 × 4096 B = 67,108,864 B |
| primary/backup | 两份 header CRC、entries CRC、disk GUID、entry 17 完全一致 |

GPT 其余条目（同盘）依次为 `ALIGN_TO_128K_2`、`oppodycnvbk`、`oppostanvbk`、
`modemst1/2`、`fsg`、`fsc`、`mdm1m9kefs*`、`opporeserve1..4`、`opporeserve5`、
`DRIVER`；`opporeserve1..4` 对应内核 `oplusreserve1..4`。

## 哈希

- live `oplusreserve5` 64 MiB：SHA-256
  `4876e4fd8641409e51d815d8fb163c736e831ed71a9d2c27048090577ba1d6df`
  —— 与 `recovery-20261201T005713Z` 的 run1 postimage 完全一致，说明恢复后
  stock 未再改写 reserve5。
- GPT primary：`5d796175c9cdb2e8deadb5ba9a6ed920293da70d96f1d5faefb9b72f1ca176da`
- GPT backup：`56e7917d74b4aca2bf65ffc42962ab31963a8881a4aed79d4352ec036644d913`
- 采集目录 `SHA256SUMS` 覆盖全部文件。

## 对 U 设计的影响

1. 身份绑定应以 **内核 `PARTNAME=oplusreserve5` + `PARTN` + 父盘/子盘 dev_t +
   sysfs start/size + GPT unique GUID/几何 + boot_id** 为准。
2. GPT 名称按平台映射接受 `opporeserve5`（或显式别名 `oplusreserve5`），
   不能只匹配 `oplusreserve5`；否则会 false-fail。
3. 目标分区精确 64 MiB；`0x03fff000` 是分区相对末页，条件成立。
4. 本次仍**没有写入**；U 仍需设备端实现、H4 授权和 STOP 决策。

## 边界

- 本次只读；没有启动实验镜像、没有 pwrite、没有清 STOP。
- 身份只对本次 boot 成立；下一次 boot 必须重新绑定 boot_id 和 major:minor，
  不能复用 `sdf17`/259:30。
- GPT 名称映射是 OPPO 平台行为；若后续 stock/内核版本变化，需重新采集。
