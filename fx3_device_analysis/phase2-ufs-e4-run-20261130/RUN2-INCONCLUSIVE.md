# E4 run 2：harness 正确，但 E4 仍无 first-stage 证据

日期：2026-11-30  
标签：`ufs-e4-run2`  
镜像：`phase2-ufs-e4-20261130/candidate/phase2-ufs-e4.img`  
SHA256：`92b7126d507fcca16eda5a138f0165c729526a410f0fb16afcb1a2665a11237b`  
证据：`exp-boot1/device-logs/ufs-e4-run2/`

## 1. 结果

- `fastboot boot` 成功，设备在 t=4.1s 离开 fastboot；harness 没有在初始过渡阶段发 reboot。
- 之后 fastboot 未再出现，`fastboot_reboot_requested=false`；10 s handoff grace 生效。
- t=32.2s 出现 stock 4.19 ADB；完整 stock identity 校验通过：
  `4.19.325-perf+`、`#155 SMP PREEMPT Tue Nov 10 11:31:45 CST 2026`、
  `PEDM00`、`OP4E5D`、`kona`、`C.3601857-f47121-f4775e`。
- `sys.boot_completed=1`；无 STOP；metadata 只读 post 采集成功。
- E4 期间没有 ADB；没有 5.15 的 `/proc/cmdline`、`dmesg` 或 pstore 记录。
- `pstore-ls` 为空，`pstore-manifest.json=[]`。

harness 的 `RESULT: PASS` 只代表“stock 已恢复并验证”；**不是 E4
first-stage 或 AVB 验收**。

## 2. metadata

| 项 | pre-run2 | post-run2 |
|---|---|---|
| SHA256 | `189cf2cc…` | `d8f917fb…` |
| bytes | 16,777,216 | 16,777,216 |
| mount count | 799 | 801 |
| last mount time | 1970-04-09 14:20:35 | 1970-04-09 14:44:54 |

mount count +2、时间戳更新，证明 guest 侧 metadata 被挂载/写入；但仍
无法区分 E4 first-stage 与随后的 stock boot。按授权属于已接受副作用，
备份只作证据，不回写。

## 3. 时间线与解释

```
t=0.0   fastboot=yes
t=2.1   fastboot=yes
t=4.1   fastboot=-
...
t=32.2  stock 4.19 ADB
```

E4 在 fastboot 消失后约 28 s 内回到 stock。两种可能：

1. E4 内核启动后很快 panic/hang，硬件/PMIC watchdog 复位，stock 冷启动约 28 s；
2. E4 内核未被 bootloader 实际执行（但 `fastboot boot` 返回 OK，且
   fastboot 在 t=4s 消失，支持已 handoff）。

当前没有 5.15 日志，不能区分。

## 4. 关键发现：ramoops 地址冲突

5.15 clockfix DTB 的 ramoops：

```
ramoops@0xB0000000 {
    compatible = "ramoops";
    reg = <0x00 0xb0000000 0x00 0x400000>;
    record-size  = <0x40000>;
    console-size = <0x40000>;
    ftrace-size  = <0x40000>;
    pmsg-size    = <0x200000>;
    devinfo-size = <0x1000>;
};
```

stock 4.19 启动日志同样报告：

```
console [pstore-1] enabled
pstore: Registered ramoops as persistent store backend
ramoops: attached 0x400000@0xb0000000
```

两者使用**同一物理区域**。E4 失败后 bootloader 自动启动 stock 4.19，
stock 的 ramoops 驱动会重新 attach/使用该区域；因此 stock 上的 pstore
为空既可能是“E4 没有写”，也可能是“E4 写了但 stock 覆盖/清理”。
在没有 5.15 日志的情况下，pstore 空不能证明 E4 未 panic。

## 5. 下一步候选

1. **立即用现有 reader-only 镜像收割一次**：
   `exp-boot1/out/findx3-reader-only.img`
   SHA256 `9a5cabcbb6057965023007a9486e81f18e1f4863d83d7273235140ec0e7adc97`
   （stock 4.19 reader + `xamoops` 补丁 + `fx3roops`，FFS 4 MiB 只读
   捕获）。如果 E4 的 console 片段在 stock 启动后仍残留在
   `0xB0000000`，可直接得到失败原因。此启动不挂载 Android 分区。
2. **E4c：迁移 5.15 ramoops 到非冲突区域**（例如 `0xB0800000`，
   需先确认未被 stock memory map 使用），重建 E4 镜像；失败后 stock
   不再覆盖新区域，再用改地址的 `fx3roops` reader-only 收割。
   这是单变量 DTB 改动，但需要两次启动。
3. 停止 E4，保留“first-stage 未证明”的结论。

在获得额外启动授权前，不执行 reader-only 或 E4c。
