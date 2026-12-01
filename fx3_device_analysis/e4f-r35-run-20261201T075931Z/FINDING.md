# E4f-r35：越过 SELinux + /vendor，进入 second-stage init（2026-12-01）

镜像：Neon 的 `review-dwc3-ufs-avb-neon-20261201/candidate/phase2-ufs-e4f-r35.img`
SHA256 `dfc15495...`；kernel `39e2eeef...`；wrapper `1965cccf...`。

## 组合

- `fx3.dwc3_no_autoresume=1`：阻止 DWC3 core runtime suspend/resume；
- `fx3.ufs_no_pm=1`：关闭 UFS clk-gating/hibern8/aggr PC，rpm active，ahit=0；
- `fx3sel.permissive=1`：阻止 userspace 切 enforcing，保持 permissive；
- `fx3sel.lazy_label=1` + `fx3sel.hb_ms=250`：首次 commit 延迟标签 + 心跳；
- wrapper：去掉每块 fsync（header 后单次）、处理 kmsg EACCES、sleep 15 ms；
- cmdline 精简，`androidboot.verifiedbootstate=orange` 提前。

## 结果

- 心跳 `FX3SEL hb ... ph=c:exit ... pr=388`：SELinux policy commit 完成。
- `/vendor` 成功挂载；`/vendor/etc/selinux/vendor_file_contexts`、
  `/vendor/ueventd.rc`、`/vendor/etc/init/hw/init.qcom.rc` 已加载。
- ueventd、apexd-bootstrap、vendor early-init 运行。
- 最后记录 ~3.18 s：init 正在启动 `exec 2 (modprobe audio_...)`；
  ~2.83 s 心跳见 `D0=270:apexd:blk_freeze_queue`、
  `D1=272:apexd:blk_freeze_queue`（nD=5）。
- 设备随后挂死，用户物理重启回 stock。

## 结论

- 旧卡点（DWC3 runtime resume + UFS flush + SELinux/AVB）已被 r35 组合越过；
- 新卡点在 **second-stage vendor early-init / apexd / vendor modprobe**
  阶段（~3.2 s），不是 SELinux，也不是 /vendor 挂载；
- 下一步针对 apexd 的 `blk_freeze_queue` 与 vendor modprobe/模块加载，
  以及 block/loop/dm 队列冻结路径。

## 回退

设备已回 stock；STOP 恢复；未 flash/erase/EDL。
