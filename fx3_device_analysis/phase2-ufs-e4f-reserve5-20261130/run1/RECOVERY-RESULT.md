# run1 恢复现场结果（A：tail 干净）

日期：2026-12-01  
采集目录：`recovery-20261201T005713Z`  
设备：PEDM00 / OP4E5D / kona，serial `7f95dee9`  
stock：`4.19.325-perf+ #155`，build `C.3601857-f47121-f4775e`，`sys.boot_completed=1`  
boot_id：`3ce31b77-7bc4-4440-87f9-34e4ed52148f`（采集前后一致）

## 判定

**A：`[62,64) MiB` tail 与冻结 preimage 逐字节相同。**  
`reserve5_analyze` 绑定到 post physical slot **3** / bootcount **1651**，pre 最新
记录为 slot 2 / 1650，delta=1；窄差异 validator `valid=true`；
`strict_tail_only=false`（slot 3 的 same-boot stock writer extent 变化属于预期）。
E4f tail parser `valid=false`、`new_e4f_data=false`、`LOGGER_READY` /
`SDF17_SEEN` / `RESV5_OPEN_OK` 均无。

这表示：**run1 的 E4f 没有在 reserve5 尾区留下可解析的持久数据。** 它与
Opus 5.5 的 PID1 pipe 死锁诊断相容；但空 tail 只能说明“没有可证实的持久
通道”，不能证明 5.15 没有早期崩溃，也不能单独定位 stock init 失败。

## 启动/复位原因

从同 boot `/proc/boot_dmesg`：

```text
B - 197121 - PM: POWER ON by KPDPWR,POWER OFF by RAW_DVDD_SHD
PonReason=0x80
COLD: power_on_reason is [0x80]
[PMIC reboot reason] CheckPMICRebootReason No data.
```

`/proc/cmdline` 同时有 `androidboot.startupmode=pwrkey`、`IsColdBoot=1`。
因此这次是**电源键冷启动**，没有 PMIC reboot reason 数据；没有 watchdog
复位证据。pstore 目录为空。

## 采集物与哈希

| 文件 | 大小 | SHA-256 |
|---|---:|---|
| `raw/oplusreserve5-post.img` | 67,108,864 | `4876e4fd8641409e51d815d8fb163c736e831ed71a9d2c27048090577ba1d6df` |
| `raw/proc-boot_dmesg-post.raw` | 848,311 | `c57f1477e1824a1bea92553f677fdd36b1634231f2bd43424a07445af081e756` |
| `raw/proc-cmdline.raw` | 1,886 | `7180654b435b81b9d945e179519b07f12dc817f6621ab34491bdac154e0ba4ce` |
| `raw/pstore-listing.txt` | 99 | `79c7a5bb20401c3183b34a33075c583621325a5bf8e35c8a628a50756e1c343b` |

冻结 preimage 仍为
`2f07fb4ead8ca0cddac32462885844c3a4815465c9ae1cdc8003502a6f5a4449`
（67,108,864 B）；pre 最新 slot 2 / bootcount 1650。  
STOP 文件未改动：
`5f681ba07018eb3c66e38e64238ab1951d954db2eb5ace826f948a993701959b`。

采集目录内 `SHA256SUMS` 覆盖全部 59 个文件（包括 raw）；raw 大文件不进入 git，
仅以哈希固定。

## 边界

- **已证实**：设备以电源键冷启动回到正常 stock；同 boot 完整 64 MiB 采集成功；
  post slot 3/1651、delta=1；窄差异通过；尾区与 pre 逐字节相同。
- **未证明**：5.15 是否进入 stock init、init 失败在哪个阶段、run1 的 PID1
  死锁是否在手机上精确发生。空 tail 不能当作“没有错误”。
- **未验证**：E4f logger 的 reserve5 写通道仍未被证明；U 仍需同 boot
  `PARTNAME`/GPT/父设备/start/size 身份绑定和受控单页写入。

## 下一步

1. 保留 STOP，直到用户明确决定。
2. 将本次 postimage 作为 **run1 post** 存档；下一次实验前重新采集同 boot
   preimage，不要直接把本次 post 当作下一次 pre 而不复核。
3. 若要继续：先完成 U 的设备端身份/流式/单页写实现与授权；H5 仍需用户
   选择 A/B/C。
4. 不自动重启、不补跑、不扩大窄差异掩码。
