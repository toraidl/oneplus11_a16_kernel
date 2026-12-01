# E4f-r46：read-only root collector 成功；TEE/qseecom 仍缺失，真实 /data 未挂载（2026-12-01）

镜像：`review-adbd-exit-opus-20261201/r46-offline.045z9V/r46.img`
SHA256 `b3100b730925c9d8fc51d692cbfa7d8dda75e14838759bfa9d9076a247034227`；
8T host key blob `d0b8bb1d…`；pre reserve5 `36869411…`；
post reserve5 `1ec1d1d0…`；tail `f7c1ff8f…`；marker page `3734dac1…`。

## 引导

- 8T runner 在 `fastboot getvar unlocked` 超时后，下一次 `fastboot boot` 卡在
  `< waiting for 7f95dee9 fastboot >`；手动 `fastboot boot` 同一镜像成功
  （`Sending OKAY` / `Booting OKAY`）。
- 5.15 ADB 以 uid 2000 工作，boot_id `f3a1009b-ec1b-4551-92b2-1fafc96cf8c6`，
  `uname` 为 `5.15.197-o-g5f6c469e916c-dirty #5`。
- runner 的 `getvar` 段已删除；下一发直接 boot，并在 boot 前清掉残留
  `fastboot.bin`（`run-r46-8t.sh` `bf11943f…`）。

## Collector：在 PID 1 的全局 namespace 里跑通

`collector_start()` 在 helper 的 `wait_for_android()` 末尾、`unshare(CLONE_NEWNS)`
之前 fork；因此子进程天然继承 PID 1 的实时 mount/pid/net namespace，不需要
`setns`。collector 只读采样，输出 `FX3COL` 到 kmsg。

采样点与关键结果（`post/reserve5-log.txt`）：

| 时间 | 结果 |
|---|---|
| 6 s | `init.svc.keystore2=`、`init.svc.vendor.qseecomd=`（服务尚未启动）；`/dev/qseecom` ENOENT；keystore2 AIDL `not found` |
| 13 s | keystore2 / keymaster-4-1 / vold / logd / servicemanager / hwservicemanager 均 running；`vendor.qseecomd=restarting`；keystore2 AIDL `not found`；keymint AIDL `not found`；vold `found` |
| 25 s | 同上；`collector_done`；`sys.boot_completed` 为空 |

- `ns 1/mnt mnt:[4026531841]` 与 `ns self/mnt mnt:[4026531841]` 相同，证明
  collector 与 PID 1 同 mount namespace。
- `/dev/binder` 是符号链接，`/dev/binderfs` 已挂载；`/dev/qseecom` 不存在。
- PID 1 的 mountinfo 只有 `/dev`、`/metadata`、`/dev/binderfs`，**没有 `/data`
  挂载**；真实 userdata 仍未挂上。
- AIDL 服务表：`android.security.compat.IKeystoreCompatService`、
  `android.system.vold.IVold/default`、`vold`；没有
  `android.system.keystore2.IKeystoreService/default`，也没有
  `android.hardware.security.keymint.IKeyMintDevice/default`。
- `keystore2`（pid 475）和 `Binder:vold`（pid 446）都在
  `futex_wait_queue_me`；vold 持续等 keystore2。
- logcat 的 audit 行显示 `service` 以 `u:r:kernel:s0` 调用
  `u:r:keystore:s0` / `u:r:vold:s0` 的 binder，全部 `permissive=1`；
  lshal 在该镜像上返回 0 字节，HIDL keymaster 实例仍需 r47 侧确认。

## reserve5 尾部：510 页布局有效

`parse_reserve5_log.py` 对 `post/tail-post.bin` 的结果：

- `valid=true`、`valid_current_blocks=510`、`records=5152`、无 gap/loss；
- header `FX3E4LG1`、`block_count=510`、`head=0`、`written=510`；
- marker `FX3MKR01` 独立在 offset `0x03fff000`，不再覆盖 ring 的最后一页。
- collector 的 sample 1/2/3 与 `collector_done` 全部持久化。

**`window_end` 仍然没有出现**，但原因不是布局冲突：disk logger 在写满
510 个 block（约 72.6 s）后冻结，header 的 `written=510` 正好是上限；
marker 页在 120.813 s 仍有 `FX3SEL hb done`，说明 init/logger 活着。
也就是说 helper 的 85 s `window_end`（约 88 s）没有进入 ring，是
logger 容量/冻结策略导致的，和 r45 的 marker 覆盖问题是两回事。r47 若
需要窗口结束证据，必须减少日志量、让 ring 回绕，或把 `window_end` 写入
marker 页；不能只靠 2 MB tail。

## init 控制队列（第二个独立问题）

tail 在 72.5 s 仍记录：

```
init: Too many pending control messages, dropped 'interface_start'
for 'android.hardware.keymaster@4.0::IKeymasterDevice/default'
...
dropped 'interface_start' for 'aidl/android.system.keystore2.IKeystoreService/default'
```

风暴来源仍是 `vendor.qti.hardware.perf@2.2::IPerf/default` 的
`interface_start`。即使 TEE 修好，keymaster 4.0 的 compat 启动也会被这个
队列问题挡住；r47 需要把 perf HAL/队列压力作为独立项处理。

## 结论

- **r46 目标达成**：read-only root collector 在 PID 1 的全局 namespace 里
  跑通，拿到了同一次启动的 qseecom/keystore2/vold//data 证据；510 页
  tail 布局通过 `valid=true`。
- **第一个 blocker 仍是 TEE/qseecom**：`/dev/qseecom` 不存在，
  `vendor.qseecomd` 重启，keystore2 的 AIDL 服务未注册，真实 `/data`
  未挂载，vold 停在 late-fs。
- **第二个问题**：init 控制队列被 perf@2.2 刷满，丢弃 keymaster@4.0 和
  keystore2 的启动请求。
- **r47 方向**：按 Sol 的 r47 报告，先做 SCM + qtee_shmbridge +
  qseecomd listener 里程碑；在 wrapped-key UFS/ICE 路径确认之前，不对
  真实 userdata 做完整启动。

## 证据

- `live/live-dmesg.txt`：5.15 live dmesg（FX3ADB/FX3COL，976 行）
- `live/live-identity.txt`：uid 2000、5.15、boot_id
- `post/reserve5-log.txt`：5152 条解析记录（含 collector）
- `post/reserve5-parse-report.json`：`valid=true`、510 blocks
- `post/fx3-events.txt`：270 条 FX3ADB/FX3COL
- `post/post.sha256`：post/tail/marker 哈希
- `post/identity-post.txt`：stock 4.19 回退身份
- `8t/run.log`、`8t/fastboot-boot.txt`：runner 在 getvar 处卡住的现场
