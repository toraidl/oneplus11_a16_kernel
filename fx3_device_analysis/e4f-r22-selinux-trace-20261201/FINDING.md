# E4f-r22：breadcrumb 定位到 bdev superblock 补标签（2026-12-01）

镜像：`candidate/phase2-ufs-e4f-r22.img`
SHA256：`827dce35b0c53eac629dc5d7dc1073af754c81f945e7e9cd2b23144dd39d829a`

## 1. 变量

- kernel：exact controlled 树副本（Image `5e97d120...` 的构建树），
  `.config`、`Module.symvers` 与原树字节一致；
- 仅 `security/selinux/{hooks.c,ss/services.c}` 增加 30 条 `pr_info`
  `FX3SEL` breadcrumb（SWE-2.1 Max 补丁）；
- initramfs（r17 CPIO）、QOS DTB、cmdline 均不变；
- 新 Image `0f5d33d7...`，版本仍为
  `5.15.197-o-g5f6c469e916c-dirty #4 SMP PREEMPT Sat Nov 28 11:19:39 CST 2026`。

## 2. 结果

日志 1428 条，最后一段：

```
FX3SEL commit install_policy_begin seqno=1 old=0
FX3SEL commit install_policy_end
... policy capability lines ...
FX3SEL commit policycaps_end
FX3SEL commit mark_initialized_begin
FX3SEL commit mark_initialized_end
FX3SEL commit complete_init_begin
FX3SEL complete_init iterate_supers_begin
FX3SEL complete_init sb_begin type=tmpfs id=tmpfs
FX3SEL complete_init sb_end type=tmpfs id=tmpfs
FX3SEL complete_init sb_begin type=rootfs id=rootfs
FX3SEL complete_init sb_end type=rootfs id=rootfs
FX3SEL complete_init sb_begin type=bdev id=bdev
```

**没有 `sb_end type=bdev`**，也没有后续 `iterate_supers_end` /
`synchronize_rcu_begin` / audit 1403/1404。

后镜像 `2b542087...`，tail `5ca31ce3...`；设备挂死，物理重启回 stock
4.19.325-perf+，boot_id `15dc7613-a290-4775-af03-9a027a9e1f02`。

## 3. 结论

卡点不在 policy 解析、capability、`mark_initialized` 或 RCU，而在
`selinux_complete_init()` 的 deferred superblock 补标签中，精确落在
**bdev superblock** 的 `selinux_set_mnt_opts()`/`sb_finish_set_opts()`
内部。`tmpfs`、`rootfs` 已完成；bdev 是 block device inode 的
superblock（包含 sda..sdf、dm-*、loop、zram 以及 logger 打开的
sdf17），其 inode 补标签路径没有返回。

下一步二选一：

1. 继续在 `sb_finish_set_opts()`/`inode_doinit_with_dentry()` 内加
   per-inode breadcrumb，定位具体 inode/dev；
2. 做一个受控的“跳过 bdev 补标签”实验（permissive 下），看 commit
   能否完成并推进到 second-stage。

## 4. 回退

设备已回 stock，STOP 已恢复；r22 仍是临时 fastboot boot；未
flash/erase/format/EDL。
