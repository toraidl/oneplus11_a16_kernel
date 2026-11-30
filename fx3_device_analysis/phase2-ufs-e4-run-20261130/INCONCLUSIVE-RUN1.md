# E4 run 1：INCONCLUSIVE（harness 竞态，不是 E4 PASS/FAIL）

日期：2026-11-30  
镜像：`phase2-ufs-e4-20261130/candidate/phase2-ufs-e4.img`  
SHA256：`92b7126d507fcca16eda5a138f0165c729526a410f0fb16afcb1a2665a11237b`  
证据：`exp-boot1/device-logs/ufs-e4-run1/`

## 1. 实际发生

- `fastboot boot` 成功：`Sending 'boot.img' (52364 KB) OKAY`，`Booting OKAY`，rc=0。
- `fastboot boot` 返回后 0.1 s，harness 的 poll 仍看到 `fastboot devices` 枚举；
  它把“初始 fastboot 过渡”误判成“fastboot 返回”，立即执行了
  `fastboot -s 7f95dee9 reboot`。
- 该 `fastboot reboot` 在 3.2 s 后失败：
  `FAILED (reap_urb(0) failed: urb returned error: Protocol error)`。
  这通常表示设备已经在离开 fastboot/进入 kernel；不能据此判断 reboot
  命令是否真的送达。
- 之后约 30 s 没有 adb/fastboot；18:29:21 stock 4.19 ADB 恢复，
  `boot_completed=1`，harness 最终给出 `RESULT: PASS`（仅代表 stock 恢复）。
- E4 启动期间没有 ADB；`/sys/fs/pstore` 为空；`/proc/boot_dmesg`
  在 stock 下不可读。没有 5.15 的 first-stage 日志。

## 2. 结论

**INCONCLUSIVE。** 这次 run 不能证明 E4 内核是否真正执行，也不能证明
stock init 的模块加载、metadata/super/AVB、dm-linear 或 switch_root
任何一项。harness 的 `PASS` 只表示“stock 已恢复且无 STOP”，不是 E4
first-stage PASS。

## 3. metadata 变化

只读采集：

| 项 | pre | post |
|---|---|---|
| SHA256 | `2f672a58…` | `189cf2cc…` |
| bytes | 16,777,216 | 16,777,216 |
| mount count | 797 | 799 |
| last mount time | 1970-04-09 13:20:48 | 1970-04-09 14:20:35 |
| last write time | 1970-04-09 13:20:48 | 1970-04-09 14:20:35 |

mount count +2、时间戳更新，证明本次尝试期间确有 guest 侧 metadata
挂载/写入。可能是 E4 first-stage + stock recovery 各一次，也可能是
stock 单次启动的两次挂载；**不能**据此单独证明 E4 first-stage 成功。
按用户授权，这属于已接受的副作用；备份仍只作证据，不回写。

## 4. 已定位的 harness 缺陷

`phase2-ufs-e4-runner-20261130/reviewed_run_ufs_e4.py` 的 poll 逻辑：

```python
if in_fastboot and not state["fastboot_reboot_requested"]:
    state["fastboot_seen"] = True
    state["fastboot_reboot_requested"] = True
    runner.fastboot(["reboot"], timeout=30)
```

没有区分“刚执行完 `fastboot boot`、设备仍在 fastboot 过渡”与
“kernel 失败后重新枚举 fastboot”。修复方向：

1. `fastboot boot` 后先等待 fastboot 消失（至少一个 absent poll，或
   10–15 s grace），期间禁止任何 recovery reboot；
2. 只有“曾经消失、之后重新出现”的 fastboot 才允许一次 recovery
   `fastboot reboot`；
3. pstore 采集改用 `su -c`，否则 stock shell 的 permission denied
   会被误当成“无 pstore”；
4. 记录 fastboot 首次出现/消失/再次出现的时间线，作为下一次判据。

## 5. 下一步

需要用户明确授权第二次 one-shot（修复后的 harness），或先做独立的
capture 验证（panic/kmsg logger）再重跑 E4。不得自动重试；STOP 未置位。
