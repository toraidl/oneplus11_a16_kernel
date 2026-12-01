# E4f-r23：bdev 完成，卡点移动到 aio（时序敏感）（2026-12-01）

镜像：`candidate/phase2-ufs-e4f-r23.img`
SHA256：`5b4eeff7216c15820c330b249967ab2cd44b9176659eb0864b7ab3c6a11c16b5`

## 1. 变量

r22 FX3SEL 树 + SWE-2.1 Max 的 r23 bdev 细粒度插桩（仅
`security/selinux/hooks.c`，14 个 bdev marker）。源码
`hooks.c` SHA256 `2cb11539...`，`.config`/`Module.symvers` 仍为
exact pinned 值。kernel Image `e0562f93...`（增量构建；
worker 验证构建为 `d9cd59f9...`，源码相同、构建元数据差异）。

## 2. 结果

bdev 这次**完整走完**：

```
FX3SEL bdev mnt_enter opts=0 initialized=1
FX3SEL bdev mnt_lock flags=0 behavior=0 sid=3
FX3SEL bdev fsuse_begin
FX3SEL bdev fsuse_end rc=0 behavior=5 sid=3
FX3SEL bdev finish_enter behavior=5 ... root_ino=1
FX3SEL bdev root_doinit_end ... init=1
FX3SEL bdev list_begin empty=0
FX3SEL bdev iter_pop iter=1 ino=1 ...
FX3SEL bdev iter_iput_end iter=1 ... rc=0
FX3SEL bdev list_end iter=1 rc=0
FX3SEL bdev finish_end rc=0
FX3SEL complete_init sb_end type=bdev id=bdev
```

随后 commit 继续：nsfs、securityfs、debugfs（66 ms）、sockfs、dax、
dmabuf、iomem、tracefs（**346 ms**）、pipefs、anon_inodefs，最后：

```
FX3SEL complete_init sb_begin type=aio id=aio
```

没有 `sb_end type=aio`，没有 `iterate_supers_end` / synchronize_rcu /
audit 1403/1404。设备挂死，物理重启回 stock，boot_id
`e181b8fd-e9e1-4ee3-85bf-63e36956e224`。

reserve5 1479 条记录；后镜像 `6ec170c8...`，tail `e12a32d7...`。

## 3. 结论

- bdev 的 r22 卡死是**时序敏感**的：r23 的额外 printk/日志 I/O 改变
  时序后，bdev 通过，卡点移动到 **aio**。
- 这不是“bdev 专属”问题；更像是 policy commit 的 deferred
  superblock 补标签与某个并发路径（logger 的 UFS 写、audit/AVC、
  workqueue）之间的竞态/锁反转。`tracefs` 346 ms 延迟与 2.082 s 的
  AVC 审计记录时间重合。
- bdev 的 deferred 列表只有 root inode（iter=1），logger 的 sdf17
  inode 不在其中；因此“logger 持有 sdf17 inode 锁”这一简单模型
  进一步弱化。

## 4. 下一步

1. SWE-2.1 Max 分析“移动卡点”与 audit/AVC/logger 竞态，设计 r24；
2. 并行单变量验证 `audit=0`（r22 树 + cmdline），若 commit 越过
   aio，则 audit 路径是必要因素；
3. 若 audit=0 无效，再对 aio/generic sb 做同样的 per-inode 插桩。

## 5. 回退

设备已回 stock，STOP 已恢复；仅临时 fastboot boot；未
flash/erase/format/EDL。
