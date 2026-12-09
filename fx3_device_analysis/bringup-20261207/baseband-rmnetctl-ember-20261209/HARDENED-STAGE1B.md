# 加固版 Stage 1b：IND/END_MARKER 带内-only ACK（绝不回 ctl）

- 日期：2026-12-09；范围：只改 `fx3_rmnet_ctl`，离线构建+ABI 校验完毕。
  **未碰设备、未刷机、未 commit。**
- 背景（Neon 已核实的新实机证据）：stub 无 ACK 时 ctnet 负载下
  `mhi1_IP_HW0` UL 环 512 TRE 填满（558 sent / 46 completed）、
  `netif_stop_queue` 不唤醒 → NetworkMonitor INVALID → DATA_STALL →
  拆链 → QMI_WDS 死锁 rc=-3 → 后续全 0xffff，约 10 分钟后 modem 断电 + warm-SSR -25；
  stage1（ctl ACK）在 12:22 疑似触发 mdm_errfatal（H1，未最终定案）。
  结论：ACK 必须走带内，且 IND/END_MARKER 的 ACK **绝不能回退 ctl**，
  故在 stage1b（v1，ctl 兜底版）上做本轮 4 处加固 + 2 处计数器改动。

## 1. 四处代码改动 + 两处计数器（逐行指认，源文件为最终版 fx3_rmnet_ctl.c）

规范源：`fx3_device_analysis/bringup-20261207/modem-r5/work/rmnet-ctl/fx3_rmnet_ctl.c`
增量补丁：`0003-fx3-rmnet-ctl-hardened-stage1b.patch`（对 stage1b v1）；
全量补丁 `0001-...` 已刷新为 stub→最终版。副本在 `work/fx3_rmnet_ctl/`
（含 `.c.stage1b-v1` 快照、`.c.stage1`、`.c.orig`）。

1. **`fx3_rmnet_ctl_send_ack()` 增加 `allow_ctl_fallback` 参数**（签名 L256，
   丢弃逻辑 L264–267）：带内失败时若 `allow_ctl_fallback == false`，
   直接 return（失败已在 `tx_inband_err` 计数），绝不走 ctl；
   仅允许回退的调用方才计 `tx_ctl_fallback` 并走 `tx_frame`。
2. **DFC_IND 合法 ACK 带内-only**（L340：`send_ack(..., QMAP_CMD_ACK, true, false)`）。
3. **DFC_IND 短帧 INVALID 带内-only**（L314：短帧分支由原 ctl `tx_frame`
   改为 `send_ack(..., QMAP_CMD_INVALID, true, false)`；4.19 原机 IND 回复
   一律带内含 INVALID，与此一致）。
4. **END_MARKER 合法 ACK 带内-only**（L359：`send_ack(..., QMAP_CMD_ACK, true, false)`；
   对应 4.19 confirm 带内路径）。
   保持不变：END_MARKER 短帧 INVALID 仍走 ctl `tx_frame`
   （L350–354 未动，4.19 非 IND 回复走 `dfc_qmap_send_cmd` 的 ctl 路径），
   CONFIG/QUERY/POWERSAVE/LL/UNKNOWN 回复仍走 ctl `tx_frame`。

计数器（2 处）：
- `tx_inband()` 成功路径按 `ack_type` 分流（L242–245）：ACK → `tx_inband_ack++`，
  INVALID → `tx_inband_invalid++`（新增字段 L140、init L552、debugfs 输出 L506）。
- 所有失败路径统一计 `tx_inband_err`：查不到 `rmnet_mhi0`（-ENODEV）、
  `alloc_skb` 失败（-ENOMEM）、`dev_queue_xmit` 返回错误——三条路径均已补计数。

验收恒等式：带内全成功时 **`tx_inband_ack == rx_dfc_ind + rx_end_marker`**
（两边分别只计合法 REQUEST 的 IND 与 END_MARKER，ACK 一一对应）；
`tx_inband_invalid == rx_dfc_ind_short` 为短帧对照式；
失败时差额应等于 `tx_inband_err` 中对应帧数（`tx_ctl_fallback` 应保持 0，
若非 0 说明有旧路径误走 ctl）。

## 2. 构建与 ABI/CFI/vermagic 校验（BUILD-EVIDENCE.txt 末节）

- 配方：`make -C .kernel-sources/e5-src O=.kernel-sources/e5d9-v8-kernel-out
  ARCH=arm64 M=work/fx3_rmnet_ctl CC=clang LD=ld.lld OBJCOPY/OBJDUMP/STRIP=llvm-*
  KBUILD_EXTRA_SYMBOLS=peer-mhi.symvers modules`，CC/LTO/MODPOST/LD/BTF 全过。
- 新 .ko：**sha256 `cfce29d6f51e694813443d79b71b63020563ec86b8a9d0838f2dbe0d63b5d94b`**，
  大小 **537,128 B**。modinfo：name=fx3_rmnet_ctl，depends=mhi，
  alias=mhi:RMNET_CTL，license=GPL v2，
  vermagic=`5.15.197-o-g5f6c469e916c-dirty SMP preempt mod_unload modversions aarch64`（精确匹配）。
- modversions：36 条导入全 CRC 匹配（30 vmlinux + 6 mhi peer），零 miss/零 mismatch；
  `module_layout = 0x0222dd63`；`__cfi_check` 存在（llvm-nm -a）。
- 版本对照：stub `b2c35591…`（无 ACK）；stage1 `7f3b1923…`（ctl ACK，设备在用）；
  stage1b v1 `90dba3df…`（带内优先+ctl 兜底，本轮作废）；加固版 `cfce29d6…`。三者 vermagic 一致。

## 3. 部署方式（待设备窗口批准后执行；活体 rmmod/insmod 已证伪勿用）

以 vroot2 为基底，四件套打包：**factory qca `b6adc329…` + 本加固版
fx3_rmnet_ctl.ko `cfce29d6…`（537,128 B）+ stock ini `202fbf62…`**：

```sh
# 宿主机，先备份 vroot2 内现行 fx3_rmnet_ctl.ko 哈希作为回滚点
sha256sum /home/bruce/vendor-build-20261208/vroot2/vendor/lib/modules/5.15/fx3_rmnet_ctl.ko
cp /home/bruce/vendor-build-20261208/vroot2/vendor/lib/modules/5.15/fx3_rmnet_ctl.ko /tmp/opencode/fx3_rmnet_ctl.ko.rollback
# 替换：新 .ko（cfce29d6…）、factory qca（b6adc329…）、stock ini（202fbf62…）就位后复核三者哈希
cp <加固版 fx3_rmnet_ctl.ko> /home/bruce/vendor-build-20261208/vroot2/vendor/lib/modules/5.15/fx3_rmnet_ctl.ko
# modules.dep 不变（同名同 depends=mhi），仅复核 fx3_rmnet_ctl 行存在
grep fx3_rmnet_ctl /home/bruce/vendor-build-20261208/vroot2/vendor/lib/modules/5.15/modules.dep
# 重打 vendor.img 后经 fastbootd 只刷 vendor（独立批准窗口）
cd /home/bruce/coloros_port && bash mk_erofs.sh vendor /home/bruce/vendor-build-20261208/vroot2
```

刷后验收（只读抓取，协调窗口内）：
```sh
adb -s 7f95dee9 shell 'su -c "cat /sys/kernel/debug/fx3_rmnet_ctl/stats"'
# 受控 ctnet 负载 + teardown 后复读，判据：
#   tx_inband_ack == rx_dfc_ind + rx_end_marker（差额为 0）
#   tx_ctl_fallback == 0（绝不回 ctl 的运行时证据）
#   deactivate DISCONNECTING→DISCONNECTED < 2s（基线 stub 挂死/rc=-3，stage1 约 128s）
adb -s 7f95dee9 shell 'logcat -b radio -d -v time | grep -E "deactivateDataCall|qmi_client_send_msg_sync returns|respErr" | tail -30'
adb -s 7f95dee9 shell 'ping -c2 -W3 223.5.5.5'
```
回滚：备份 .ko 放回 vroot2 同路径重打 vendor.img 刷回（基底镜像即回滚点）。

## 4. 交付物

- `HARDENED-STAGE1B.md`（本文件）
- `0003-fx3-rmnet-ctl-hardened-stage1b.patch`（stage1b v1 → 加固版增量）
- `0001-fx3-rmnet-ctl-qmap-ack.patch`（stub → 加固版全量，已刷新）
- `BUILD-EVIDENCE.txt` 末节（加固版构建/校验记录、新旧哈希）
- `work/fx3_rmnet_ctl/`：最终源码 + `.c.stage1b-v1` / `.c.stage1` / `.c.orig` 快照、Kbuild、peer-mhi.symvers
- 规范源码已就地修改（未 commit；.ko 产物已删不入 git）
