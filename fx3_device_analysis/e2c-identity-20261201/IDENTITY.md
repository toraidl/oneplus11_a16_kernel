# E2c `sdf` 身份冲突与 U 写入就绪判定

> **2026-12-01 实测更新：** 同 boot 只读采集已证明 `sdf17` 是
> `oplusreserve5`（stock 4.19）；5.15 custom kernel 暴露的 PARTNAME 是
> `opporeserve5`，GPT 原始名称也是 `opporeserve5`。stock 的
> `oplusreserve5` 是内核/Android 别名。U gate 必须接受两种 PARTNAME，
> 并继续按 PARTN、几何、父子 dev_t、GPT GUID 和 boot_id 绑定。详见
> `../e2c-identity-live-20261201/RESULT.md` 与
> `../e2c-identity-515-20261201/RESULT.md`。

日期：2026-12-01  
范围：离线核对指定计划、设计、日志、快照与静态构建证据。没有访问设备、运行 adb/fastboot/EDL、启动、写入或修改 E2c 镜像。本文仅新增在 `e2c-identity-20261201/`。

## 判定摘要

**当前 U：NO-GO（不能执行设备写入）。** `sdf17` 在 stock 快照中确实读出 64 MiB，且多次原始 FFS 与 E4 run2 的 `/proc/partitions` 显示父盘约 420 MiB、含 `sdf1..sdf18`；这些证据使 `sdf17=oplusreserve5` 成为合理且较强的推断。但本次目标 5.15 启动中没有 `PARTNAME=oplusreserve5`、分区起始/大小、父盘 `DISKSEQ` 或 GPT 原始字节，因而还不能证明 E2c 写入节点身份。

U 设计中的“唯一 `PARTNAME` + 父盘/分区身份元组 + 精确 64 MiB + 同 boot ID”闸门方向正确；若设备端按设计实现并通过只读身份采集，能够消除 `sdf` 字母漂移风险。精确 64 MiB 时，分区相对偏移 `0x03fff000` 正好是最后一个 4 KiB 页，范围合法。当前 E2c 镜像没有该身份/流式/写入实现；计划仍保留 STOP，也没有同 boot GPT 和节点绑定结果，所以不得把设计稿或旧路径名当作放行证据。

## 决策表

| 主张 | 状态 | 证据与边界 | 对 U 的含义 |
|---|---|---|---|
| E1 报告称 `sdf` 是 8 MiB、无分区 | **已报告；原始依据缺失且被其他证据反驳** | [E1-PARTNAME-RESULT.md](../review-ufs-avb-20261130/E1-PARTNAME-RESULT.md) 有该结论，但没有保存 uevent 原始输出，也未给 `sdf` 的 SCSI 地址、`DISKSEQ`、boot ID 或尺寸原值。该报告列出的两次 run 之原始 FFS 均记录 420 MiB 和 `sdf1..sdf18`；较早的 [review-ufs-avb/report.md](../review-ufs-avb-20261130/report.md) §3.1 也记作 `sdf=420 MiB`、`sdc=8 MiB`。 | 不能把“8 MiB 无分区”作为经核实的当前身份。需保留它作为未解报告冲突，不能据此写。 |
| E2c 活跃候选内核见到的 `sdf` 是 420 MiB，并扫描出 18 个子分区 | **已观察 / 字节核实** | 原始 FFS 在 `[18.973959]` 报 `0:0:0:5`、107520 × 4096 B = 440,401,920 B = 420 MiB；`[18.977180]` 列出 `sdf1..sdf18`。同样布局在本表下方的 clockfix、E1 两次、E2、E2b、qos、smmu 原始捕获中重复出现。没有 GPT 扇区或 PARTNAME。 | 证明这些镜像运行时的枚举结果；**不单独证明** `sdf17` 的标签、起始扇区、长度或可写身份。 |
| E4 run2 返回 stock 后，`sdf17` 是 64 MiB | **已观察 / 计数核实** | `exp-boot1/device-logs/ufs-e4-run2/adb-01/proc-partitions.txt` 的 stock post boot（boot ID `23ddc166-e935-4c2c-90a8-5b540cab5b97`）列出 `sdf=430080` KiB、`sdf1..sdf18`；`sdf17` 是 major:minor `259:1`、65536 KiB = 64 MiB。对应 E4 候选镜像 SHA-256 `92b7126d…5a11237b`，但该表是返回 stock 后采集，不是 E4 5.15 活跃内核中的 uevent/GPT。 | 与 reserve5 尺寸吻合，是有力旁证；`/proc/partitions` 不包含 `PARTNAME`、start 或 GPT GUID，不能单独放行。 |
| E2c 启动前 stock 的 `/dev/block/sdf17` 可读出完整 64 MiB | **已观察 / 文件长度核实** | E2c `pre-snapshot-manifest.json` 记载 boot ID `f387d994-a5ea-40b4-b4b4-9f135ca08a71`，命令为 `cat /dev/block/sdf17`，文件长度 67,108,864 B。它是 E2c 候选前的 stock boot；不是 E2c 活跃内核中对该节点的身份确认。 | 支持此目标设备上该路径曾指向 64 MiB 分区；不能跨 boot 把 `sdf17` 作为稳定身份键。 |
| 上述 64 MiB 子分区就是 `oplusreserve5` | **推断，未由本次 boot 的 PARTNAME/GPT 证明** | 64 MiB 长度、现有 reserve5 采集约定和 E4f 的 `sdf17` 路径相互吻合；但 E2c raw FFS 没有 `PARTNAME`、start/size、GPT 名称/唯一 GUID 或 by-name 映射。E4f 代码/手册沿用 `sdf17`，代码检查块节点和容量至少 64 MiB，不能替代 GPT 名称身份。 | 可用于排序解释，不可用作 U 写入的唯一身份条件。 |
| `sdf` 的 420 MiB / 18 分区与 8 MiB / 无分区可由“分区扫描状态不同”单独解释 | **否；不支持** | 分区扫描状态可以影响 `sdfN` 子节点是否出现；它不改变同一父块设备上报的总容量。420 MiB 与 8 MiB 是父设备容量冲突。不同枚举顺序可让字母 `sdf` 指向不同 LUN，但 E1 记录没有 SCSI 父路径，无法比较物理/逻辑 LUN 身份。 | 必须按当前 boot 的 GPT / sysfs 标签和几何绑定，而不是沿用磁盘字母或旧映射。 |
| 现有 U 立即可写 | **否 / NO-GO** | U 设计本身指出 E2c 的 ADB 只有小型命令通道、`cat` 限 3000 B，没有 64 MiB 流式传输或写接口；当轮 identity tuple/GPT 未采集；计划明确 STOP。 | 当前不启动、不写；先完成后文只读身份观测及候选实现/离线验证，并另行满足原计划授权门。 |

## 原始 FFS 中所有相关 `sdf` 记录

下列每组均来自保存的原始 `ffs-capture.bin`。时间是该内核日志的单调启动秒数，非墙钟时间。`pre_boot_id` 是 runner 记录的**候选启动前 stock boot ID**，不是 raw FFS 所属 5.15 内核的 boot ID；后者在 FFS/manifest 中没有单独记录。重复的 `ffs-capture-attempt-1.bin` 与对应主文件 SHA-256 完全相同，未产生新增行。

### clockfix（E1 前置 run）

- image SHA-256：`c501ac046fc191f35dcc15865d1530641ce478cf20bbbf62e3c14e34a9c9cd25`
- runner pre boot ID：`2264a2fd-333c-4027-9667-f698e02ab04b`
- raw FFS SHA-256：`e2a23deccc2523bd5c52124dda4579fdf1295238ae67f4c629b54df0fff77469`
- 文件：`exp-boot1/device-logs/usbfix-msm-dwc3-ufs-clockfix-20261130/ffs-capture.bin`

```text
[   18.968125][  T101] sd 0:0:0:5: [sdf] 107520 4096-byte logical blocks: (440 MB/420 MiB)
[   18.968378][  T101] sd 0:0:0:5: [sdf] Write Protect is off
[   18.968385][  T101] sd 0:0:0:5: [sdf] Mode Sense: 00 32 00 10
[   18.968545][  T101] sd 0:0:0:5: [sdf] Disabling FUA
[   18.968553][  T101] sd 0:0:0:5: [sdf] Write cache: enabled, read cache: enabled, doesn't support DPO or FUA
[   18.968597][  T101] sd 0:0:0:5: [sdf] Optimal transfer size 524288 bytes
[   18.971723][  T101]  sdf: sdf1 sdf2 sdf3 sdf4 sdf5 sdf6 sdf7 sdf8 sdf9 sdf10 sdf11 sdf12 sdf13 sdf14 sdf15 sdf16 sdf17 sdf18
[   18.973088][  T101] sd 0:0:0:5: [sdf] Attached SCSI disk
[   43.370094][    T1] sd 0:0:0:5: [sdf] Synchronizing SCSI cache
```

### E1 partnames run 1

- image SHA-256：同上，`c501ac046fc191f35dcc15865d1530641ce478cf20bbbf62e3c14e34a9c9cd25`
- runner pre boot ID：`e8940c26-09cf-4b07-a1c2-2cc3a9100eb2`
- raw FFS SHA-256：`8bb535f837a84657b41f2c9c8d3e6cfc2c68c0fece26bf56a791ff966071270b`
- 文件：`exp-boot1/device-logs/usbfix-msm-dwc3-ufs-partnames-20261130/ffs-capture.bin`

```text
[   18.967700][  T180] sd 0:0:0:5: [sdf] 107520 4096-byte logical blocks: (440 MB/420 MiB)
[   18.968051][  T180] sd 0:0:0:5: [sdf] Write Protect is off
[   18.968060][  T180] sd 0:0:0:5: [sdf] Mode Sense: 00 32 00 10
[   18.968450][  T180] sd 0:0:0:5: [sdf] Disabling FUA
[   18.968460][  T180] sd 0:0:0:5: [sdf] Write cache: enabled, read cache: enabled, doesn't support DPO or FUA
[   18.968512][  T180] sd 0:0:0:5: [sdf] Optimal transfer size 524288 bytes
[   18.971482][  T180]  sdf: sdf1 sdf2 sdf3 sdf4 sdf5 sdf6 sdf7 sdf8 sdf9 sdf10 sdf11 sdf12 sdf13 sdf14 sdf15 sdf16 sdf17 sdf18
[   18.972617][  T180] sd 0:0:0:5: [sdf] Attached SCSI disk
[   40.377796][    T1] sd 0:0:0:5: [sdf] Synchronizing SCSI cache
```

### E1 partnames run 2

- image SHA-256：同上，`c501ac046fc191f35dcc15865d1530641ce478cf20bbbf62e3c14e34a9c9cd25`
- runner pre boot ID：`6bfbed25-d1bd-4ac1-ab53-64d865dce63e`
- raw FFS SHA-256：`e46ef5135a4ab9769129d86818cc183de3ddc6a5c8931df7ea14b11b6aa6c027`
- 文件：`exp-boot1/device-logs/usbfix-msm-dwc3-ufs-partnames2-20261130/ffs-capture.bin`

```text
[   18.964727][  T180] sd 0:0:0:5: [sdf] 107520 4096-byte logical blocks: (440 MB/420 MiB)
[   18.964822][  T180] sd 0:0:0:5: [sdf] Write Protect is off
[   18.964833][  T180] sd 0:0:0:5: [sdf] Mode Sense: 00 32 00 10
[   18.964999][  T180] sd 0:0:0:5: [sdf] Disabling FUA
[   18.965010][  T180] sd 0:0:0:5: [sdf] Write cache: enabled, read cache: enabled, doesn't support DPO or FUA
[   18.965082][  T180] sd 0:0:0:5: [sdf] Optimal transfer size 524288 bytes
[   18.967643][  T180]  sdf: sdf1 sdf2 sdf3 sdf4 sdf5 sdf6 sdf7 sdf8 sdf9 sdf10 sdf11 sdf12 sdf13 sdf14 sdf15 sdf16 sdf17 sdf18
[   18.969611][  T180] sd 0:0:0:5: [sdf] Attached SCSI disk
[   39.861213][    T1] sd 0:0:0:5: [sdf] Synchronizing SCSI cache
```

### E2

- image SHA-256：`234625dbbc76b49329ff7694c5b0a33ff22e22f44b82894f59b61c8e98ebf134`
- runner pre boot ID：`26b57b4f-f065-4ed5-9c05-0c281e0ba006`
- raw FFS SHA-256：`2d544befd180618c7f218cc83b0fa21290fa7b4f374cae30794e920992e6e1d9`
- 文件：`exp-boot1/device-logs/usbfix-msm-dwc3-ufs-e2-20261130/ffs-capture.bin`

```text
[   28.842000][   T10] sd 0:0:0:5: [sdf] 107520 4096-byte logical blocks: (440 MB/420 MiB)
[   28.842204][   T10] sd 0:0:0:5: [sdf] Write Protect is off
[   28.842217][   T10] sd 0:0:0:5: [sdf] Mode Sense: 00 32 00 10
[   28.842491][   T10] sd 0:0:0:5: [sdf] Disabling FUA
[   28.842503][   T10] sd 0:0:0:5: [sdf] Write cache: enabled, read cache: enabled, doesn't support DPO or FUA
[   28.842621][   T10] sd 0:0:0:5: [sdf] Optimal transfer size 524288 bytes
[   28.845310][   T10]  sdf: sdf1 sdf2 sdf3 sdf4 sdf5 sdf6 sdf7 sdf8 sdf9 sdf10 sdf11 sdf12 sdf13 sdf14 sdf15 sdf16 sdf17 sdf18
[   28.847134][   T10] sd 0:0:0:5: [sdf] Attached SCSI disk
[   54.048566][    T1] sd 0:0:0:5: [sdf] Synchronizing SCSI cache
```

### E2b

- image SHA-256：`5a396211b2a20a93c48ff5b94aabb1f53e2b1002d56bc9123c30fd0d5eb07eea`
- runner pre boot ID：`96415ca3-35d1-4a19-b291-2597a81eae6c`
- raw FFS SHA-256：`8ce35b05031cd9458c494ebeb4337c60647753d06d795ec1468e2d488f40e864`
- 文件：`exp-boot1/device-logs/usbfix-msm-dwc3-ufs-e2b-20261130/ffs-capture.bin`

```text
[   38.955166][  T181] sd 0:0:0:5: [sdf] 107520 4096-byte logical blocks: (440 MB/420 MiB)
[   38.955562][  T181] sd 0:0:0:5: [sdf] Write Protect is off
[   38.955573][  T181] sd 0:0:0:5: [sdf] Mode Sense: 00 32 00 10
[   38.955937][  T181] sd 0:0:0:5: [sdf] Disabling FUA
[   38.955950][  T181] sd 0:0:0:5: [sdf] Write cache: enabled, read cache: enabled, doesn't support DPO or FUA
[   38.956009][  T181] sd 0:0:0:5: [sdf] Optimal transfer size 524288 bytes
[   38.959728][  T181]  sdf: sdf1 sdf2 sdf3 sdf4 sdf5 sdf6 sdf7 sdf8 sdf9 sdf10 sdf11 sdf12 sdf13 sdf14 sdf15 sdf16 sdf17 sdf18
[   38.961504][  T181] sd 0:0:0:5: [sdf] Attached SCSI disk
[   59.142372][    T1] sd 0:0:0:5: [sdf] Synchronizing SCSI cache
```

### E2c

- image SHA-256：`48ea0ccb5564e572c5438b8dbcd11c3ef3d248a416c5e0a3c2e5f3c1d5be156f`
- runner pre boot ID：`f387d994-a5ea-40b4-b4b4-9f135ca08a71`
- raw FFS SHA-256：`640c9258ef8b9202704508476cc289bb9840aeca1c415b9dc0af78873cd9da3a`
- 文件：`exp-boot1/device-logs/usbfix-msm-dwc3-ufs-e2c-20261130/ffs-capture.bin`

```text
[   18.973959][  T179] sd 0:0:0:5: [sdf] 107520 4096-byte logical blocks: (440 MB/420 MiB)
[   18.974027][  T179] sd 0:0:0:5: [sdf] Write Protect is off
[   18.974035][  T179] sd 0:0:0:5: [sdf] Mode Sense: 00 32 00 10
[   18.974125][  T179] sd 0:0:0:5: [sdf] Disabling FUA
[   18.974133][  T179] sd 0:0:0:5: [sdf] Write cache: enabled, read cache: enabled, doesn't support DPO or FUA
[   18.974179][  T179] sd 0:0:0:5: [sdf] Optimal transfer size 524288 bytes
[   18.977180][  T179]  sdf: sdf1 sdf2 sdf3 sdf4 sdf5 sdf6 sdf7 sdf8 sdf9 sdf10 sdf11 sdf12 sdf13 sdf14 sdf15 sdf16 sdf17 sdf18
[   18.978491][  T179] sd 0:0:0:5: [sdf] Attached SCSI disk
[   39.591216][    T1] sd 0:0:0:5: [sdf] Synchronizing SCSI cache
```

### qos

- image SHA-256：`3a5a8c8ef49b40533a8af1ba99dcf182535972d3d721301f6b4ee76520ba76a6`
- runner pre boot ID：`b3fb5dc7-6763-4aaf-82d1-8a5d612c97ca`
- raw FFS SHA-256：`5b847422e4d04d78617eb75192cf9ba408bdf33708aabc1b876dd92c9b316958`
- 文件：`exp-boot1/device-logs/usbfix-msm-dwc3-ufs-qos-20261130/ffs-capture.bin`

```text
[   18.966557][  T182] sd 0:0:0:5: [sdf] 107520 4096-byte logical blocks: (440 MB/420 MiB)
[   18.966612][  T182] sd 0:0:0:5: [sdf] Write Protect is off
[   18.966620][  T182] sd 0:0:0:5: [sdf] Mode Sense: 00 32 00 10
[   18.966726][  T182] sd 0:0:0:5: [sdf] Disabling FUA
[   18.966733][  T182] sd 0:0:0:5: [sdf] Write cache: enabled, read cache: enabled, doesn't support DPO or FUA
[   18.966790][  T182] sd 0:0:0:5: [sdf] Optimal transfer size 524288 bytes
[   18.969157][  T182]  sdf: sdf1 sdf2 sdf3 sdf4 sdf5 sdf6 sdf7 sdf8 sdf9 sdf10 sdf11 sdf12 sdf13 sdf14 sdf15 sdf16 sdf17 sdf18
[   18.970363][  T182] sd 0:0:0:5: [sdf] Attached SCSI disk
[   43.302228][    T1] sd 0:0:0:5: [sdf] Synchronizing SCSI cache
```

### smmu

- image SHA-256：`01641c21688d96f88e5890637bdd009b666d9624d6221501f387c721617fdf12`
- runner pre boot ID：`80d99d94-4d42-427c-a826-adc4fee8144c`
- raw FFS SHA-256：`fe5a97d5f7312d511a8229b824c5e883c87f8c197325ea5fbbf1d98df8375294`
- 文件：`exp-boot1/device-logs/usbfix-msm-dwc3-ufs-smmu-20261130/ffs-capture.bin`

```text
[   18.971659][  T101] sd 0:0:0:5: [sdf] 107520 4096-byte logical blocks: (440 MB/420 MiB)
[   18.971742][  T101] sd 0:0:0:5: [sdf] Write Protect is off
[   18.971750][  T101] sd 0:0:0:5: [sdf] Mode Sense: 00 32 00 10
[   18.971839][  T101] sd 0:0:0:5: [sdf] Disabling FUA
[   18.971847][  T101] sd 0:0:0:5: [sdf] Write cache: enabled, read cache: enabled, doesn't support DPO or FUA
[   18.971890][  T101] sd 0:0:0:5: [sdf] Optimal transfer size 524288 bytes
[   18.974677][  T101]  sdf: sdf1 sdf2 sdf3 sdf4 sdf5 sdf6 sdf7 sdf8 sdf9 sdf10 sdf11 sdf12 sdf13 sdf14 sdf15 sdf16 sdf17 sdf18
[   18.975912][  T101] sd 0:0:0:5: [sdf] Attached SCSI disk
[   43.301070][    T1] sd 0:0:0:5: [sdf] Synchronizing SCSI cache
```

## 能否为同一 LUN、相同分区状态

### 已证事实

1. 原始 FFS 中父盘报告 `107520 × 4096 B`，即 `440,401,920 B` / `420 MiB`；多次独立运行均是 SCSI address `0:0:0:5`，并报告 `sdf1..sdf18`。
2. E4 run2 返回 stock 后，`/proc/partitions` 的 `sdf` 总计 `430080 × 1024 B = 420 MiB`，子项到 `sdf18`。`sdf17=65536 × 1024 B = 64 MiB`，major:minor=`259:1`。
3. E2c 前置 stock boot 的 `/dev/block/sdf17` 一次完整读出 67,108,864 B；E2c 后置 stock boot同样读出 67,108,864 B。两份清单分别有 boot ID `f387d994-…`、`d40c47e9-…`，不能合并成同 boot 证据。
4. E1-PARTNAME 结果只把 `sda` 的 DISKSEQ 记为 33；没有给 `sdf` 或 `sdf17` 的 DISKSEQ、SCSI address、父子路径或 start/size。目录内没有 E1 的逐项 uevent 原文或 GPT dump。
5. E2c 的 FFS 是 4 MiB DBGC 原始内核捕获，不含 sdf 的 GPT sector。E2c 的只读探针访问的是 `sda7/sda10/sde11/sde16..19`，没有读 `sdf` GPT。
6. [phase2-ufs-e4/REPORT.md](../phase2-ufs-e4-20261130/REPORT.md) 是离线构建/静态报告，不是 E4 运行时分区表。实际 E4 run2 的 `proc-partitions` 是返回 stock 后的观测；`sdf17` 静态路径也见 [E4f RUNBOOK](../phase2-ufs-e4f-reserve5-20261130/RUNBOOK.md) 和 `source/init_e4f.c`，其中代码从 `/proc/partitions` 找 `sdf17`，再核对 block node 的 major:minor，容量条件是至少 64 MiB。它没有根据 GPT `PARTNAME` 动态找 reserve5。

### 排名解释

1. **最可能：E1-PARTNAME-RESULT 的 `sdf 8 MB` 是摘要/表格混淆（可能把 `sdc` 的 8 MiB 复制到 `sdf`）。** 支持点是同镜像的 E1 两个 FFS 均报 `sdf=420 MiB`，该结果报告之前的 `review-ufs-avb/report.md` 也把 `sdc` 列为 8 MiB、`sdf` 列为 420 MiB；E4 run2 的 stock post `/proc/partitions` 再次吻合。**这是高概率推断，不是被原始 E1 uevent 逐字节证明的事实。**
2. **次可能：E1 的 8 MiB observation 若属实，取自不同 boot / 不同枚举，名称 `sdf` 指向不同 SCSI LUN。** Linux `sdX` 字母由枚举分配，跨内核/启动不能作为持久身份。E1 摘要缺 SCSI parent path / LUN 地址，无法验证或排除。
3. **较低且无证据：同一 UFS 逻辑 LUN 在不同启动/内核下暴露了不同容量。** 不能仅凭现存文件排除设备配置差异或运行层异常；但这不是 partition scan 能解释的容量变化，也没有对应相同 parent path、WWID/LUN identity 的成对采样。

因此：**420 MiB/18 分区与 64 MiB `sdf17` 在几何上相容**（18 个分区总处于 420 MiB 父盘范围内，分区 17 大小也符合 reserve5）；已见信息没有 GPT entry start/end，不能验证其范围、标签或 checksum。**8 MiB 父盘不可能容纳 64 MiB 子分区**；若未来同一 boot 同时观测到 8 MiB `sdf` 与 `sdf17`=64 MiB，应视为身份/采集错误并零写中止。

## 写入前必须完成的同 boot、只读身份观察

此处是未来候选需要提供的观察结果，不是要求现在执行设备命令。

1. **快照 boot 身份和块设备全集**：记录当前 kernel/build、`/proc/sys/kernel/random/boot_id`、当前候选 image SHA、采集开始/结束时间；一次性保存 `/proc/partitions`，并枚举每个 SCSI disk 与 partition 的 `/sys/class/block/<name>/uevent`、`dev`、`size`、`start`、`ro`、`queue/logical_block_size`、`diskseq`（如内核提供）、canonical sysfs path。记录父路径中 `host:channel:target:LUN` 地址。任何文件/属性不可读均为 gate failure，不能以 sdX 名或大小猜测补齐。
2. **唯一 PARTNAME**：逐个 child 读取 uevent，要求恰好一个 `DEVTYPE=partition`、`PARTNAME=oplusreserve5`。记录 `PARTN`、child major:minor、parent canonical path / parent major:minor / `DISKSEQ`、LUN 地址。保存原始 uevent 文本。0 个或多个匹配项都零写。
3. **GPT 原文独立交叉核验**：只读目标 parent block device，依据该 parent 实际报告的 logical block size 解析 protective MBR、primary GPT header、entry array 和 backup GPT header/array；验证签名与 CRC，保存 disk GUID、partition type GUID、unique partition GUID、GPT UTF-16 名称、entry index、start/end LBA。不要固定假设 GPT LBA 以 512 B 计：先记录逻辑扇区大小，再用同一解析器把 GPT 起止换算成字节。GPT 名必须为 `oplusreserve5`，分区序号与 sysfs `PARTN` 一致，GPT start/length 与 sysfs `start/size` 换算后完全相同；父盘容量和 primary/backup GPT 边界也须自洽。
4. **严格几何与路径绑定**：sysfs `size` 使用 Linux 512-byte sector 单位时，要求 `size * 512 == 67,108,864`（即 131,072 个 512-byte sectors）；保存 start，验证 `start+size` 不越过 parent。当前唯一动态匹配到的 node 必须经 `stat`/`fstat` 证明是 block device，`st_rdev` major:minor 与 sysfs child `dev` 一致。若使用 `/dev/block/by-name/oplusreserve5`，还须解析 symlink 并证明最终目标 `st_rdev` 一致；优先通过已校验的 major:minor 打开匹配节点。任何父盘路径、DISKSEQ、GPT GUID、PARTNAME、start/size 或 boot ID 在读取 preimage 到写入前发生变化，立即 abort。
5. **固定已打开 fd**：在所有只读 gate 成功后才为写打开目标；open 后立即 `fstat` 校验类型与 major:minor，保持同一已校验 fd 执行单次 `pwrite`。紧邻写入前重查 boot ID 和 identity tuple。不得验证一个路径后再按硬编码 `/dev/block/sdf17` 打开；节点字母只作为 sidecar 的观测字段。
6. **写后同 boot 验证**：唯一一次 `pwrite(fd, page, 4096, 0x03fff000)` 必须返回 4096，`fsync` 返回 0；关闭重开只读并读回同页，随后同 boot 导出完整 64 MiB post。pre/post identity tuple 与 boot ID 相同，严格 diff 仅有该页，字节与预注册预期完全一致。失联、短写、错误、校验失败均 STOP，不重试或补写。

建议新增审计字段至少包括：`boot_id`、候选 image hash、全量原始 uevent、`PARTNAME`、`PARTN`、GPT disk/partition GUID 和 CRC、parent canonical path、SCSI LUN address、parent major:minor/`DISKSEQ`/logical block size/capacity、partition major:minor/start/size、`/dev` node 的 stat 与打开 fd 的 fstat。只有身份元组在 preimage、写前、post 三个边界相同，才可判定本次写目标唯一。

## U 设计与偏移审查

- **身份 gate：概念有效，尚未运行。** `e2c-probe-design-20261201/DESIGN.md` 要求唯一 `PARTNAME=oplusreserve5`、父/子设备号、parent path、`DISKSEQ`（当前文字写“如有导出”）、partition start/size、logical block size、boot ID、精确 64 MiB，以及目标节点与 major:minor 相符。以上比 E4f 直接找 `sdf17` 更可靠。建议把本报告上一节的 GPT 双向校验、唯一 GPT GUID、父 SCSI LUN 地址和打开 fd `fstat` 列为硬门；若 `DISKSEQ` 不可用，必须由 canonical path + 本 boot GPT GUID + major:minor/start/size 共同替代，不能静默略过字段。
- **offset：条件成立时有效。** `0x03fff000 + 4096 = 0x04000000`，恰为 64 MiB 末尾；它是**分区相对**偏移，要求唯一目标分区精确 67,108,864 B。若按 parent disk 的 `sdf` 直接使用该 offset，或只验 parent 容量 ≥64 MiB，均不安全。E2c 当前没有该分区身份和大小 gate 的实机证明。
- **reserve5 归属：推断很强但未同 boot 闭环。** stock `/dev/block/sdf17` 的两次 64 MiB 快照、E4 run2 的分区大小和 E4f 路径相互吻合；没有一个提供本次 5.15 boot 的 `PARTNAME=oplusreserve5` + GPT + start/size。E4f 静态实现还只要求容量“至少 64 MiB”，不应复用为 U 的身份标准。
- **尾区冲突：已知。** `0x03fff000` 是 E4f 的最后一个 4 KiB ring data block（index 510）。若 U 候选同时运行旧 E4f logger，必须先让 logger 永久跳过该页、将 `block_count` 从 511 调为 510 并更新 parser；否则 U 页与 logger 可竞争或被误解析。单独 E2c/U 候选不含该 logger时，不构成同一候选内冲突。
- **实现和就绪：未通过。** 当前 E2c 只有只读 header probe、ADB `echo` 等有限命令和 3,000 B `cat` 上限；没有 64 MiB raw streaming、page staging、一次性 `pwrite/fsync/readback` 或 U 的 identity JSON。设计中的 host fake-disk 10/10 只证明 host 工具，不证明设备执行、同 boot 身份或 UFS 写入。计划 rung U 还要求 STOP/授权/候选 hash/主机门与现场恢复条件通过；当前计划明确保持 STOP。

### 最终放行条件

**当前决策：NO-GO。** 不允许以 `sdf17` 字面路径、420 MiB 父盘容量、E1 摘要表或旧 reserve5 快照作为写入授权。只有未来一次授权 boot 中完成上述只读身份证据、唯一 GPT/PARTNAME 绑定、精确 64 MiB 几何与 fd major:minor 校验，U 新增实现离线审计通过且计划中其他启动/安全门解除后，才可重新评估一次 4 KiB 写探针。身份不唯一、8 MiB 再现、GPT/uevent 不一致、几何不符或字段缺失均为零写退出。
