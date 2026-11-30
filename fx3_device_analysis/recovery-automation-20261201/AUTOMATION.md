# Find X3 恢复后只读取证自动化

范围：一次人工恢复到 stock Android 后，host 端只读采集完整 64 MiB `/dev/block/sdf17`、同 boot `/proc/boot_dmesg`、`/proc/cmdline` 与 pstore 列表；随后按现有 reserve5 analyzer、窄差异 validator 和 E4f tail parser 输出 A–E 判定。脚本不 reboot、flash、erase、format、push/sync，不在手机写临时文件，不清理 `STOP_ALL_TESTS`。

## 当前已知与证据标签

- **已观察**：run1 于 2026-11-30 22:06:47 离开 fastboot 后无 ADB/USB/FFS/fastboot/EDL，22:14:45 记录 `PARTIAL` 并留下 `STOP_ALL_TESTS`。这不能判定 hang 的具体阶段。
- **已证**：冻结 preimage 是 67,108,864 bytes，SHA-256 `2f07fb4ead8ca0cddac32462885844c3a4815465c9ae1cdc8003502a6f5a4449`，最新 bootcount 1650。此自动化固定绑定该 run1 preimage。
- **历史身份模板**：ADB serial `7f95dee9`、model `PEDM00`、device `OP4E5D`、platform/SoC family `kona`、kernel `4.19.325-perf+ #155`、build `C.3601857-f47121-f4775e`。脚本对 serial、model、device、kona、kernel、build、root uid、`sys.boot_completed=1` 做门控；slot 属性原样记录，空值不推断为某个 slot。
- **假设**：tail 无新数据与 PID1 wait deadlock 相容，但同样可能是早期故障或没有建立持久通道。有效 tail 也不等于 panic-safe 或根因证明。

## 只读采集

前提：现场人员已按既有恢复流程让设备正常启动 stock Android、设备解锁且 ADB 授权、root `su` 可读 block/proc、STOP 文件仍在。运行前先人工核实目标 USB serial。此脚本只在 host 写新 capture 目录。

```bash
cd /home/bruce/kernel_build
python3 -m py_compile fx3_device_analysis/recovery-automation-20261201/analyze_recovery.py
bash fx3_device_analysis/recovery-automation-20261201/capture_recovery.sh \
  --serial 7f95dee9 \
  --stop-file fx3_device_analysis/exp-boot1/device-logs/STOP_ALL_TESTS \
  --out-root /home/bruce/kernel_build/fx3_device_analysis/phase2-ufs-e4f-reserve5-20261130/run1/recovery-captures
```

脚本最后打印 `CAPTURE_DIR=/.../recovery-<UTC timestamp>`；将该路径传给后续 analyzer。退出码非零时停止；检查该目录的 `capture_manifest.json`、`command-status.tsv`、stderr 与已保留 raw 文件，不要覆盖或重试。每个 raw 文件均记录长度与两次 SHA-256；reserve5 必须恰为 67,108,864 bytes；boot_id 前后必须一致；STOP 文件前后 SHA-256 必须相同。

## 离线分析

```bash
python3 fx3_device_analysis/recovery-automation-20261201/analyze_recovery.py \
  /path/to/recovery-<UTC timestamp>
```

输出 `analysis/verdict.json`、`analysis/verdict.md`、analyzer/validator/parser 原始 stdout/stderr、tail 二进制与解析报告。analyzer 用同次 post sidecar 唯一绑定 post slot/bootcount，再以该 slot 的 final writer upper bound 作为 `SLOT_END`；若只有 Stop lower bound 或 sidecar 无法唯一绑定，不会伪造 end。Validator 仍执行既有“一次 stock writer boot”门槛：pre/post bootcount 必须正好差 1。bootcount 与 slot 均从数据推导，不硬编码 1651/slot 3。

## A–E 判定表

| 分支 | 可执行条件 | 结论边界 |
|---|---|---|
| A | post tail 与冻结 pre tail `[62,64) MiB` 逐字节相同 | 已正常回 stock；与 PID1 等待死锁相容，但不能排除早期故障或未建立持久通道。空 tail 不是“无错误”。 |
| B | tail 新数据；格式/header/block CRC、commit、boot_magic、记录序号无丢失；包含有序 `LOGGER_READY`、`SDF17_SEEN`、`RESV5_OPEN_OK`、5.15 来源记录 | 证明 tail 保存了符合格式的 E4f 记录；不单独证明故障根因、完整记录或 panic-safe。窄差异验收仍独立判定。 |
| C | post slot/count 从实际 reserve5 解析后不符合 pre 最新记录的一次 stock writer 步进（包含 delta≠1） | relaxed validator NO-GO；不要按历史 1651/slot 3 强行解释。若 B 同时为真，保留 B 的日志证据并单独标注验收失败。 |
| D | 采集失败、身份不符、post image 不完整，或未证明正常 stock Android 回归 | 停止并保留 raw；不得自动重启或切换到写操作。USB 沉默不能诊断原因。 |
| E | allowlist 外字节变化、无唯一 final writer bound、或 tail 新变化不能通过 E4f 格式/归因 | 归属未知；保留完整 pre/post/sidecar/hash，不扩大掩码。 |

分支标记可并存（例如 tail 有效但 bootcount 偏移时 B 与 C 的证据都会列出）；`primary` 是建议先处理的分支。窄 relaxed acceptance 是独立布尔结果。

## 验收与停止条件

允许变化严格限于：40-byte `PHOENIX2.0` header、实际 post count 对应 slot 的 same-boot final writer extent、以及 `[0x03e00000,0x04000000)` E4f tail。其余字节必须相同。尾区 parser valid、功能 marker、byte-diff、同 boot capture 是不同证据层。采集/分析失败、boot_id 变化、身份不匹配、尺寸/hash 错误、差异越界或边界无法唯一绑定，都保持 STOP。

禁止行为：清除 STOP；自动 retry/reboot；ADB push/sync；fastboot/EDL；flash/erase/format；把后续 boot 的 sidecar 配到当前 postimage。

## 离线 fake-test

```bash
python3 fx3_device_analysis/recovery-automation-20261201/fake_test_pipeline.py
```

测试只向 `/tmp` 写入 preimage 副本、合成 postimage 和捕获输出；mock adb 拒绝任何未列出的命令。场景包括 identical、一次 stock slot + E4f tail、tail-only E4f、wrong size、bootcount shift、missing sdf17，以及额外 UEFI byte diff（E 分支）。测试结束检查 STOP 测试副本仍存在且哈希不变。没有触碰设备、ADB server 或冻结 preimage 原件。

### 最近一次 fake-test 结果

2026-12-01 离线执行：7/7 场景通过，`STOP_ALL_TESTS` 副本在每例均存在且 SHA-256 不变；冻结 preimage 原件未修改。

| 合成场景 | capture rc | analyzer rc | 判定 | 窄差异 |
|---|---:|---:|---|---|
| identical pre/post | 0 | 1（预期未通过 one-stock-step） | A | false |
| 一次 stock slot + 有效 E4f tail | 0 | 0 | B | true |
| 仅 tail 有有效 E4f 数据 | 0 | 1（预期未通过 one-stock-step） | B | false；strict tail-only=true |
| reserve5 少 1 byte | 1（预期中止） | 2（D 报告） | D | false |
| bootcount 1652 / slot 4 | 0 | 1（预期 NO-GO） | C | false |
| 缺少 `/dev/block/sdf17` | 1（预期中止） | 2（D 报告） | D | false |
| allowlist 外 UEFI 字节变化 | 0 | 1（预期 NO-GO） | E | false |

另有 `bash -n` 与 Python `py_compile` 通过。返回非零代表该合成结果未通过设备验收策略，fake-test 将其作为预期行为核对，并非脚本故障。
