# E4f-r22：SELinux policy commit breadcrumb（2026-12-01）

## 目标

用非功能性 `pr_info` breadcrumb 定位 r21 收敛出的窄窗口：capability
打印之后、`audit type=1403/1404` 之前，`selinux_policy_commit()` 到底
停在哪一步。

## 输入（单变量）

- kernel：exact controlled 树副本
  `usb-phy-core-controlled-pair-20261129/builds/src-controlled`
  （Image `5e97d120...`，`5.15.197-o-g5f6c469e916c-dirty #4`）；
- patch：`review-selinux-hang-devin-20261201/r22-selinux-commit-trace.patch`
  （仅 `security/selinux/{hooks.c,ss/services.c}` 的 `pr_info`）；
- initramfs：r17 CPIO 原字节（r14 wrapper，无 panic/watchdog 变量）；
- DTB：`dtb-v3e-qos.dtb`；
- cmdline：r17 cmdline（含 `printk.devkmsg=on`）。

构建环境与 exact build 完全一致：clang r450784e、`ARCH=arm64 LLVM=1
LLVM_IAS=1`、`KBUILD_BUILD_TIMESTAMP='Sat Nov 28 11:19:39 CST 2026'`、
`.version=3`、`.scmversion=-o-g5f6c469e916c-dirty`、`make -j12 Image modules`。

## 运行

与 r18/r21 相同的 fastboot boot 流程：归档 STOP、清 reserve5 尾部
2 MiB、抓 pre image、`fastboot boot`、等待 120 s、抓 post image 并
解析。

## 判别矩阵

| 最后 marker | 结论 |
|---|---|
| `complete_init sb_begin type=...` 无 `sb_end` | 某 superblock 的 `selinux_set_mnt_opts`/`sb_finish_set_opts` 补标签卡住；type 给出文件系统方向 |
| `commit synchronize_rcu_begin` 无 `_end` | RCU grace-period 等待；下一步抓 RCU stall/CPU 栈 |
| `notify ..._begin` 无对应 `_end` | avc_ss_reset / selnl / status / netlbl / xfrm / ima 之一卡住 |
| `commit exit` 但无 1403/1404 | commit 已返回，问题在 `sel_write_load` 尾部 audit/unlock 或 init 后续 |
| 完全没有 `FX3SEL` | patch 未进 Image 或 kmsg→reserve5 通道在 capability 后失效；先核对 Image 版本/字符串 |

## 回退

- r22 仍是临时 `fastboot boot`；不 flash/erase/format/EDL；
- 源码树副本在 `kernel/`（gitignored），原 exact 树不动；
- 若挂死，物理 PS_HOLD 回 stock；STOP 恢复后再做下一次。
