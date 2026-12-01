# E2c 5.15 实时身份结果与 phase2-exit 事故

日期：2026-12-01  
镜像：`phase2-ufs-e2c-20261130/candidate/phase2-ufs-e2c.img`  
SHA-256：`48ea0ccb5564e572c5438b8dbcd11c3ef3d248a416c5e0a3c2e5f3c1d5be156f`  
方式：一次 `fastboot boot`，不刷写；自定义 ADB 只读查询。

## 5.15 结果

自定义 ADB serial `FX3ADB0001`，内核：

```text
Linux 5.15.197-o-g5f6c469e916c-dirty aarch64
boot_id c4cb272c-3378-44bb-8d3f-6f1f231da6a0
```

`sdf17`：

```text
MAJOR=259
MINOR=30
DEVNAME=sdf17
DEVTYPE=partition
DISKSEQ=38
PARTN=17
PARTNAME=opporeserve5

dev=259:30
partition=17
start=586248
size=131072
parent=sdf 8:80, size 860160, logical_block_size 4096
```

几何与 stock 完全一致：start 586,248 × 512 B = 300,158,976 B；
size 131,072 × 512 B = 67,108,864 B = 精确 64 MiB。

**关键差异**：5.15 custom kernel 暴露的 `PARTNAME` 是 **`opporeserve5`**；
stock 4.19 暴露的是 **`oplusreserve5`**。GPT 原始名称是 `opporeserve5`。
因此 U 的身份 gate 必须接受两种 PARTNAME，并继续按 PARTN、sysfs
start/size、父子 dev_t、GPT GUID/几何和 boot_id 绑定；不能只匹配
`oplusreserve5`。

## 事故：phase2-exit 挂起

查询完成后发送：

```text
adb -s FX3ADB0001 shell phase2-exit
```

随后 USB 变为 `22d9:2767`，长时间无 ADB、无 fastboot；用户物理强制
重启（长按电源）后 stock 恢复。没有执行 EDL、flash、erase 或分区写。

Stock 恢复：

```text
model PEDM00, device OP4E5D, kona
4.19.325-perf+ #155
build C.3601857-f47121-f4775e
boot_completed=1
boot_id b27de2ac-0653-4589-9dfd-c42ff579d133
```

## 恢复后核对

- 新 STOP 已写入
  `fx3_device_analysis/exp-boot1/device-logs/STOP_ALL_TESTS`，
  SHA-256 `2261eb0c6fd494e8bdce5157d4ed20a5e6225817cf5649882f0577ad57eaab85`，
  reason `phase2-exit hung after read-only 5.15 identity; user force-restarted;
  no partition write issued`。
- 恢复后的 stock `sdf17` 64 MiB：
  SHA-256 `582c8d1121fb83de0c632619e6c13527214b579d7c20437ad66ea2a1151c66f8`。
- `[62,64) MiB` tail 与 5.15 前 live image
  `4876e4fd8641409e51d815d8fb163c736e831ed71a9d2c27048090577ba1d6df`
  的 tail **逐字节相同**；没有 E4f 数据。
- 恢复后的 stock boot 正常写入 reserve5 header/slot：analyzer 显示
  slot 4 / bootcount 1652（前一个 stock 记录为 slot 3 / 1651，delta 1）。
  这是 stock writer 的预期变化，不是 5.15 写入。
- E2c custom init 的审计为只读；本次没有执行任何 pwrite/mount。

## 对 U 的影响

1. 5.15 目标已实测为 `PARTNAME=opporeserve5`；
   `sdf17` 字面名和 stock 的 `oplusreserve5` 都不能单独作为身份。
2. U host model 已更新为接受两种 PARTNAME；23/23 测试通过。
3. `phase2-exit` 不可靠，后续 E2c 运行必须准备物理恢复，不能把
   `phase2-exit` 当作可靠回 stock 路径。
4. U 仍 NO-GO：设备端 GPT reader、binary ADB 流、真实 pwrite/readback、
   H4 授权都未完成；STOP 已恢复。
