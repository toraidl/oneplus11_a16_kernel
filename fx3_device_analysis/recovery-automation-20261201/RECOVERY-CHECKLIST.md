# 恢复后 10 分钟检查清单（run1）

**目标：先保住现场，不做任何写操作。** STOP 必须保持；不要 EDL、flash、erase、format、reboot 第二次。

## T-0 主机

- [ ] 手机 USB 已连接，主机 `adb devices -l` 只看到目标 serial（历史 `7f95dee9`）。
- [ ] `sha256sum fx3_device_analysis/exp-boot1/device-logs/STOP_ALL_TESTS` 仍为
      `5f681ba07018eb3c66e38e64238ab1951d954db2eb5ace826f948a993701959b`。
- [ ] 冻结 preimage 仍为
      `2f07fb4ead8ca0cddac32462885844c3a4815465c9ae1cdc8003502a6f5a4449`，67,108,864 B。
- [ ] 至少 200 MB 空闲空间（当前约 126 GB）。

## T+0 物理恢复

1. 长按电源 **10–15 秒**，不要按音量键。
2. 如果进入 recovery 菜单：只选 **Reboot system now**，绝不 wipe data/factory reset。
3. 等待正常 stock Android；记录屏幕现象、USB 重新枚举时间、是否经过 recovery。
4. 不要在采集前再次重启。

## T+1 身份与采集

```bash
cd /home/bruce/kernel_build
bash fx3_device_analysis/recovery-automation-20261201/capture_recovery.sh \
  --serial 7f95dee9 \
  --stop-file fx3_device_analysis/exp-boot1/device-logs/STOP_ALL_TESTS \
  --out-root fx3_device_analysis/phase2-ufs-e4f-reserve5-20261130/run1/recovery-captures
```

- 脚本要求 PEDM00/OP4E5D/kona、`4.19.325-perf+ #155`、build `C.3601857-f47121-f4775e`、
  root、`sys.boot_completed=1`、STOP 存在。
- 任何身份/尺寸/boot_id 不符会中止并保留已抓内容；**不要**绕过 gate 强行写。
- 记录脚本打印的 `CAPTURE_DIR=...`。

如果脚本因身份 gate 中止，只做手工只读采集，仍不要写/重启：

```bash
adb -s 7f95dee9 shell 'getprop ro.product.model; getprop ro.product.device; getprop ro.board.platform; uname -r; uname -v; getprop sys.boot_completed; cat /proc/sys/kernel/random/boot_id'
adb -s 7f95dee9 exec-out su -c 'cat /dev/block/sdf17' > /tmp/opencode/run1-post.img
adb -s 7f95dee9 exec-out su -c 'cat /proc/boot_dmesg' > /tmp/opencode/run1-boot_dmesg.txt
stat -c '%s' /tmp/opencode/run1-post.img
sha256sum /tmp/opencode/run1-post.img /tmp/opencode/run1-boot_dmesg.txt
```

## T+2 分析

```bash
python3 fx3_device_analysis/recovery-automation-20261201/analyze_recovery.py \
  <CAPTURE_DIR>
```

| 结果 | 下一步 |
|---|---|
| A：tail 与 pre 相同 | 与 PID1 死锁相容；不要称“无错误”。冻结本次 post 为新 pre，准备 U（必须先完成同 boot 身份 gate）。 |
| B：tail 有有效 E4f 数据 | 先看首个明确错误和最后成功阶段；可能直接得到 stock init 失败线索，暂缓 U。 |
| C：bootcount/slot 偏移 | 窄验收 NO-GO；保留数据，按实际值重建 pre/post，不补写历史期望。 |
| D：未正常回 stock/采集失败 | 停止；保留 raw，等待人工决定，不自动重试。 |
| E：allowlist 外变化/无唯一 writer bound | 归属未知；封存 pre/post/sidecar，不扩大掩码。 |

## 禁止

- 不清 STOP；不重启补证；不 push/sync；不 fastboot/EDL；不 flash/erase/format；
- 不用第二次 boot 的 sidecar 配第一次 postimage；
- 不在手机端创建临时文件。
