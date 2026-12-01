# E4f-r30..r34：DWC3 runtime PM 是 ~1.8 s 系统死亡根因；新卡点 = vendor AVB + UFS flush（2026-12-01）

## 关键突破

- r30 把心跳从 policy commit 提前到 late_initcall，覆盖 1.8 s 前窗口。
  死亡前最后心跳（1.775 s）：T1 R/CPU4，kworker D 态在
  `dwc3_core_soft_reset <- dwc3_core_init <- dwc3_core_init_for_resume
  <- dwc3_resume_common`；T1 在 `init_module [dwc3_msm]` /
  `dwc3_msm_kretprobe_init`。**SELinux policy load 只是下一个没执行到的
  init 步骤，不是死锁点。**
- r33 在 `drivers/usb/dwc3/core.c` 增加 `fx3.dwc3_no_autoresume=` 门控，
  设置时 `dwc3_runtime_suspend()` 返回 -EBUSY，阻止 runtime suspend/resume。
  Image `19a95612...`（kernel `b5d2ba47...`）**不再发生 ~1.8 s 系统死亡**。
- r33 首次越过该点，stock init 挂载 system/system_ext/product 后卡在新的
  `/vendor` AVB 失败：

```
[libfs_avb]ERROR_VERIFICATION / PUBLIC_KEY_REJECTED isn't allowed
Failed to open AvbHandle: No such file or directory
Failed to setup verity for '/vendor': No such file or directory
Failed to mount /vendor: No such file or directory
Failed to mount required partitions early ...
InitFatalReboot: signal 6
```

  心跳显示 T1 在 `blk_freeze_queue <- ... <- ufshcd_wl_shutdown <-
  device_shutdown <- kernel_restart`，即 init 主动 fatal reboot，不是死锁。

- r34 用缩短 cmdline（去掉末尾 qcom-scm.*，已在 modules.options）复跑
  同 kernel，结果 logger 的 fsync 卡在 UFS/block 层：

```
t1=R/4/1 ... D0=124:init:submit_bio_wait
dstk=...submit_bio_wait<blkdev_issue_flush<blkdev_fsync<__arm64_sys_fsync
```

  心跳停在 1.774 s；init 的 fatal reboot 也可能堵在 `blk_freeze_queue`。
  这是 **UFS flush/block 层卡死**，不是 DWC3。

## 其他负结果

- r31（从 modules.load 移除 dwc3-msm.ko）：reserve5 全零，boot 未到
  logger，不能作为 DWC3 结论。
- r32（skip_phy_runtime 模块）：死亡仍在 1.775 s，vendor 的 PHY skip
  不影响 core runtime resume。

## 当前结论

1. **~1.8 s 系统死亡 = DWC3 core runtime suspend/resume**，已用
   `fx3.dwc3_no_autoresume=1` 绕过。
2. 新卡点 1：`/vendor` 的 AVB/verity 设置失败（PUBLIC_KEY_REJECTED /
   AvbHandle 缺失），导致 init fatal reboot。
3. 新卡点 2：logger 的 sdf17 fsync 会触发 UFS flush 卡死
   （`blkdev_issue_flush`/`submit_bio_wait`），并可能堵住 init 的
   `blk_freeze_queue` reboot。

## 镜像

- r30 `eb568611...`（kernel `c280487f...`，early hb）
- r31 `6833539b...`，r32 `65dc9234...`
- r33 `19a95612...`（kernel `b5d2ba47...`，DWC3 no-autoresume）
- r34 `fd429d42...`（r33 kernel + 缩短 cmdline）

STOP 已恢复。Antigravity Gemini 4 Neon（high）接手
DWC3/UFS-flush/vendor-AVB 的根因与 r35 方案。
