# E4f-r2 运行结果：stock init 前进到 SMMU sCR0 写后 hard reset

日期：2026-12-01  
镜像：`phase2-ufs-e4f-reserve5-20261130/candidate/phase2-ufs-e4f.img`  
SHA-256：`7aea45bdb2f7c55e2d0b2132952d41071cfeda3cdcc91356632ddd6f08edcdad`  
授权：H5 option B，一次性 metadata-only；其余分区不写。

## 结果

- fastboot boot 成功；约 32 s 后回到 stock，新 boot_id
  `72dc129b-83ca-4ac7-b7c9-8079b5003085`，`boot_completed=1`。
- stock 复位原因：`PM: HARD RESET by PS_HOLD`，`PonReason=0x1`，
  `androidboot.startupmode=hard_reset`。
- reserve5 tail 有有效 E4f 日志：34 个有效块、614 条记录、无 seq gap、
  `lost_count=0`，parser `valid=true`。
- 最后一条记录是：

```text
SMMU-PROBE-BREADCRUMB step=reset_scr0_write_before ret=0
```

没有 `reset_scr0_write_after`，随后设备 hard reset。日志还包括 stock init
`init first stage started!`、`qcom-scm`/`qcom_ipc_logging`/`regmap-spmi`/
`spmi-pmic-arb` 加载、以及 `qti-regmap-debugfs.ko` 的依赖探测
（RPMh/SPMI/SMMU）。

## 判读

**首个明确失败点：`arm_smmu_device_reset()` 写 sCR0 后 hard reset。**
这比“UFS logger 通道”更具体；日志中 `disk` 写入在 SMMU 前仍正常，说明
reserve5 logger 至少工作到该点。`HARD RESET by PS_HOLD` 是复位路径，不是
普通 reboot。

**metadata 变化不能归给 5.15。** pre/post metadata 差 40,325 B；但 5.15
日志停在约 1 s 的 SMMU reset，stock 4.19 返回后也会正常挂载/写 metadata，
且 stock `boot_dmesg` 明确是 hard_reset 后的正常启动。现有证据不能证明
5.15 到过 metadata；H5-B 的放宽在本轮没有被 5.15 实际使用到。

## Parser 修复

原 parser 在一个越界 `payload_len` 的 foreign block 上直接
`unpack_from` 崩溃（`4048 > 4032`）。已改为按实际 payload 长度边界解析，
越界时记录 block error 而不是抛异常；修复后 34 块/614 记录 valid。
block 510 是 U-lite probe 页，被正确标为 `stale_or_foreign_blocks`。

## 哈希

- pre reserve5：`4239df67a33afbcd1caf3408f81f1b30073f76658a80009cb7255bdb11636efd`
- post reserve5：`b48fee466c2d93a0584c46d47095cfc8dd95a7cf034e8d3bba712797be674c04`
- pre/post boot_dmesg 和 metadata 见 `pre.sha256` / `post.sha256`
- tail parser：`tail-parse/reserve5-parse-report.json`

## 下一步

E4f-r4 候选已构建：`qcom,skip-init` 时只跳过最终 sCR0 写，其余 reset 不变；
镜像 `c3c9a2e0...`。需要设备重新上线后单次启动验证：
- 若出现 `reset_scr0_write_after` 并继续，sCR0 是触发点；
- 若仍 hard reset，下一步检查 TLBI/secure SMMU 配置。

设备目前不在 USB 上；STOP 已恢复。不要重复启动旧 E4f-r2 镜像。
