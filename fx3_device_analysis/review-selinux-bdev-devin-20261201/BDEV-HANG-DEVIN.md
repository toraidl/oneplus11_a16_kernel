# Find X3 / SM8250(kona) Linux 5.15 首阶段 SELinux bdev 挂起：r23 实验设计（离线分析）

日期：2026-12-01  
作者：Devin（研究子代理；未访问设备，未 adb/fastboot/EDL，未 boot/flash，未 git commit）

## 0. 结论摘要

**推荐 r23 采用方案 A：在 `selinux_set_mnt_opts()`、`sb_finish_set_opts()`、`inode_doinit_with_dentry()` 内加入仅针对 `bdev` 的细粒度 breadcrumb。**

不推荐把 r23 直接做成“跳过 bdev 补标签”或“暂停/关闭 logger 写 sdf17”：这两个实验都能提供因果信息，但分辨率高。当前 r22 只知道进入了 bdev superblock，尚不知道停在：

1. `sbsec->lock` mutex；
2. `security_fs_use()` 的 fsuse/genfs 策略查找；
3. root inode 初始化；
4. deferred inode list 的某个具体 inode；
5. `inode_doinit_with_dentry()` 的 dentry/xattr/genfs 分支；
6. `iput()` 触发的 inode eviction/writeback 等待。

r23 补丁为：

- [r23-selinux-bdev-trace.patch](/home/bruce/kernel_build/fx3_device_analysis/review-selinux-bdev-devin-20261201/r23-selinux-bdev-trace.patch)
- SHA256：`a39cd6e8dd2ed38efe054e42be3c17c485e5098e8d3720c679f6db673540acbe`

该补丁只加 `pr_info`，不改变 SELinux 行为、不跳过补标签、不改变 logger、不改变 cmdline；因此是单变量、低风险、信息量最大的下一次运行。

## 1. 输入证据

r22 证据：

- [FINDING.md](/home/bruce/kernel_build/fx3_device_analysis/e4f-r22-selinux-trace-20261201/FINDING.md)
- [MANIFEST.json](/home/bruce/kernel_build/fx3_device_analysis/e4f-r22-selinux-trace-20261201/MANIFEST.json)
- [reserve5-log.txt](/home/bruce/kernel_build/fx3_device_analysis/e4f-r22-selinux-trace-20261201/run-20261201T051128Z/tail-parse/reserve5-log.txt)
- [r22 breadcrumb patch](/home/bruce/kernel_build/fx3_device_analysis/review-selinux-hang-devin-20261201/r22-selinux-commit-trace.patch)

r22 最后记录：

```text
FX3SEL complete_init sb_begin type=bdev id=bdev
```

随后没有：

- `FX3SEL complete_init sb_end type=bdev id=bdev`
- `iterate_supers_end`
- `synchronize_rcu_begin`
- audit `type=1403/1404`

时间上看，`sb_begin type=bdev` 距 rootfs `sb_end` 只有约 5 µs，说明卡点极早；但由于 logger 本身也可能卷入块设备/写回路径，**“没有后续日志”不能单独证明全内核硬死，只能证明 kmsg→reserve5 通道停住**。

## 2. 对 exact 5.15 源码路径的分析

分析树：

- [exact controlled kernel tree](/home/bruce/kernel_build/fx3_device_analysis/e4f-r22-selinux-trace-20261201/kernel/)
- 重点文件：`security/selinux/hooks.c`、`security/selinux/ss/services.c`、`block/bdev.c`、`block/fops.c`、`fs/inode.c`

### 2.1 r22 后剩下的精确调用链

`selinux_complete_init()` 调用 `iterate_supers()`。对 bdev superblock，r22 的 `sb_begin` 打印后进入：

```text
selinux_set_mnt_opts(sb, NULL, 0, NULL)
  -> mutex_lock(&sbsec->lock)
  -> security_fs_use(&selinux_state, sb)      [如果 sbsec->behavior == 0]
  -> sb_finish_set_opts(sb)
       -> sb_check_xattr_support()            [仅 SECURITY_FS_USE_XATTR]
       -> inode_doinit_with_dentry(root_inode, root)
       -> while (!list_empty(&sbsec->isec_head))
            list_del_init()
            igrab(inode)
            inode_doinit_with_dentry(inode, NULL)
            iput(inode)
```

r22 粒度只能知道进入这个调用链，无法区分上述哪一步没有返回。

### 2.2 本策略里 bdev 没有 genfscon/fsuse 覆盖

在 first-stage 输入 CIL 中：

- `tmpfs` 有显式 `(fsuse trans tmpfs ...)`；
- `rootfs` 有 `(genfscon rootfs "/" ...)`；
- **没有任何 `fsuse ... bdev` 或 `genfscon bdev ...`**。

相关文件：

- [plat_sepolicy.cil](/home/bruce/kernel_build/fx3_device_analysis/android-firststage-inputs-20261130/system/etc/selinux/plat_sepolicy.cil)
- [vendor_sepolicy.cil](/home/bruce/kernel_build/fx3_device_analysis/android-firststage-inputs-20261130/vendor/etc/selinux/vendor_sepolicy.cil)
- [plat_pub_versioned.cil](/home/bruce/kernel_build/fx3_device_analysis/android-firststage-inputs-20261130/vendor/etc/selinux/plat_pub_versioned.cil)

因此 `security_fs_use("bdev")` 预期找不到专用条目，最终走到：

```c
sbsec->behavior = SECURITY_FS_USE_NONE;  /* 数值 5 */
sbsec->sid = SECINITSID_UNLABELED;
```

这有两个重要含义：

1. **正常语义下 bdev 不应进入 xattr/genfs 慢路径**，`inode_doinit_with_dentry()` 应走 default/USE_NONE 分支，直接给 inode 继承 superblock 的 unlabeled SID；
2. bdev 是 tmpfs/rootfs 之后第一个“没有现成策略条目”的 superblock，所以它会完整扫描/ miss fsuse/genfs 查找路径。若 4.19 时代 vendor policy 在 5.15 上产生异常链表、映射或兼容性问题，bdev 会比 tmpfs/rootfs 更容易暴露。

unknown policy capability 9/12 已证明该策略包含此 5.15 内核不认识的新/旧厂商能力位，但这本身不等于挂起原因；r23 的 `fsuse_begin/fsuse_end` 正是为了判别这一段。

### 2.3 `SECCLASS_BLK_FILE` 只在真正处理块设备 inode 时重要

exact 树中：

- `SECCLASS_DIR = 8`
- `SECCLASS_BLK_FILE = 12`

bdev pseudo filesystem root inode 是目录类；真实块设备 inode 的 `i_mode = S_IFBLK`，首次 `inode_doinit_with_dentry()` 会把 `isec->sclass` 从 generic FILE 修正为 `SECCLASS_BLK_FILE`。

但关键点：**`/dev/sdf17` 这个设备节点 inode 与 bdev pseudo filesystem 中的 block-device inode 不是同一个 inode**。`/dev/sdf17` 路径节点属于 rootfs/devtmpfs；`blkdev_open()` 通过 `inode->i_rdev` 找到/打开 bdev inode，并把 `filp->f_mapping` 改到 `bdev->bd_inode->i_mapping`。因此 bdev inode通常没有普通 dentry alias。

所以在 `SECURITY_FS_USE_NONE` 预期路径下：

- dentry alias 查找根本不会执行；
- `SECCLASS_BLK_FILE` 只作为字段被记录，不应触发策略计算；
- 如果 r23 显示 behavior 不是 5，或者进入 xattr/genfs dentry 分支，那本身就是异常且高价值证据。

### 2.4 logger 写 `/dev/sdf17` 与 i_rwsem/dentry alias 的直接死锁可能性低

exact 树 `block/fops.c` 的 `blkdev_write_iter()` 明确不拿 bdev inode 的 `i_rwsem`；注释写明 block device 不需要普通文件写锁。它调用的是：

```text
__generic_file_write_iter()
```

而不是会 `inode_lock()` 的 `generic_file_write_iter()`。

因此“logger 正持有 bdev inode i_rwsem，SELinux 补标签同锁互斥”这个简单模型**不成立**。同时，块设备 inode通常没有 dentry alias，dentry alias 也不是首要嫌疑。

但 logger 仍然可能间接相关：

1. logger 高频 `pwrite()`/`fsync()` 使 bdev inode mapping 持续脏页/写回；
2. deferred list 若引用了一个当前零引用或可驱逐的 bdev inode，`sb_finish_set_opts()` 的 `igrab()` 后再 `iput()` 可能把引用降回零；
3. `iput()` 可睡眠。若最终引用归零并进入 eviction，`evict()` 会等待 writeback，bdev eviction 又会 truncate page cache；
4. 若写回依赖的 UFS/块层路径被卡住，或 logger/写回/SELinux commit 形成跨进程资源循环，表面现象就是停在 bdev 补标签。

所以 **i_rwsem 不是主嫌疑，`iput()`→eviction/writeback 是最重要的 inode 级嫌疑**。r23 在每次 `iput()` 前后都打印，且 post-iput 只使用预先保存的 `ino/rdev/iter/rc`，不会在 iput 后解引用可能已释放的 inode。

### 2.5 deferred list 与 bdev inode数量的不确定性

`sb_finish_set_opts()` 的 while 循环本身无 `cond_resched()`。若 bdev 的 `isec_head` 很长、持续被并发补入、或链表损坏，commit 线程可能长期循环。正常运行中，活动磁盘/分区 inode由块设备对象持有引用，不一定能被最终 eviction；但 first-stage 已创建/扫描过大量 UFS 分区、dm-*、loop/zram 相关对象，不能预先假定 list 为空或很短。

r23 每处理一个 inode 打印：

- iteration count；
- inode number（bdev 中通常等于 devt）；
- major:minor；
- `i_state`；
- `i_count`；
- `i_mode`；
- `sclass`；
- `sid`；
- `initialized`；
- doinit/iput 阶段和返回值。

这可以直接判断是空 list、首个 inode、某个固定 major:minor、还是无限/超长迭代。

### 2.6 KASAN

该内核启用 `CONFIG_KASAN=y`、`CONFIG_KASAN_HW_TAGS=y`。KASAN 会显著放大策略链表扫描、内存访问和 printk 成本，但不会把一个有限、微秒级的 USE_NONE 路径合理放大成 120 秒级挂死。KASAN 更可能的作用是：

- 放大了原本存在的竞态窗口；
- 在 use-after-free/list corruption 时改变内存布局或更早暴露；
- 让大量 printk 对时序产生可观影响。

因此 r23 的解释必须区分“最后 marker 真表示阻塞点”与“新增 printk 改变时序/日志通道本身受阻”。

## 3. 候选实验排序

### 第 1 名（推荐）：bdev-only 细粒度 breadcrumb

优点：

- 保持单变量：只增加日志，不改变 SELinux 决策；
- 能一次性区分 mutex、policy fsuse/genfs、root inode、per-inode loop、dentry/xattr/genfs 分支、`iput()`；
- 对 bdev 限定打印，避免遍历所有 superblock 造成无关噪声；
- 不改变 logger 观测通道。

缺点：

- 增加 printk 可能改变竞态时序；
- 若问题在 printk/console/kmsg→reserve5 通道本身，解释需谨慎。

**这是推荐 r23。**

### 第 2 名：cmdline gated skip bdev deferred labeling

优点：

- 若跳过 bdev 后 commit 完成并进入 second stage，可强证明 bdev 路径是必要卡点；
- 可快速测试 boot 能否推进。

缺点：

- 即使成功，也不知道是 mutex/fsuse/root/list/iput 哪一步；
- 会让 bdev inode保持 unlabeled，改变后续访问控制状态；
- 需要额外 cmdline 变量，破坏“其余输入不变”的对照；
- 若仍挂，无法区分“跳过未生效”与“真正卡点在 bdev 之外”。

适合作为 r24 的因果验证，而不是当前最佳 r23。

### 第 3 名：logger-side 暂停/关闭 sdf17 写

优点：

- 直接测试 logger 写路径是否参与死锁。

缺点：

- 关闭或暂停 logger 会削弱/破坏当前唯一可靠观测通道；
- 即使 boot 前进，也只能说明有交互，不能定位内核机制；
- 若日志缺失，实验解释力反而下降。

适合作为细粒度定位之后的确认实验。

## 4. r23 补丁设计

补丁文件：[r23-selinux-bdev-trace.patch](/home/bruce/kernel_build/fx3_device_analysis/review-selinux-bdev-devin-20261201/r23-selinux-bdev-trace.patch)

它是**叠加在 r22 已打 breadcrumb 的 exact controlled 树**上的增量补丁，只修改 `security/selinux/hooks.c`。

### 4.1 关键 breadcrumb

外层 `selinux_set_mnt_opts()`：

```text
FX3SEL bdev mnt_enter opts=... initialized=...
FX3SEL bdev mnt_lock flags=... behavior=... sid=...
FX3SEL bdev fsuse_begin
FX3SEL bdev fsuse_end rc=... behavior=... sid=... flags=...
FX3SEL bdev finish_begin behavior=... flags=... sid=...
FX3SEL bdev finish_end rc=...
```

`sb_finish_set_opts()`：

```text
FX3SEL bdev finish_enter behavior=... flags=... sid=... def=... root_ino=...
FX3SEL bdev root_doinit_begin ...
FX3SEL bdev root_doinit_end ... aux=<rc>
FX3SEL bdev list_begin empty=<0/1>
FX3SEL bdev iter_pop iter=N ino=... rdev=major:minor state=... count=... mode=... sclass=... sid=... init=...
FX3SEL bdev iter_igrab_null iter=N ino=... rdev=major:minor
FX3SEL bdev iter_doinit_begin iter=N ... aux=<IS_PRIVATE>
FX3SEL bdev iter_iput_begin iter=N ... aux=<doinit_rc>
FX3SEL bdev iter_iput_end iter=N ino=... rdev=major:minor rc=<doinit_rc>
FX3SEL bdev list_end iter=N rc=...
```

`inode_doinit_with_dentry()`：

```text
FX3SEL bdev doinit_entry ... aux=<opt_dentry-present>
FX3SEL bdev doinit_unlock ... aux=<behavior>
FX3SEL bdev doinit_xattr_dentry ... aux=<dentry-present>
FX3SEL bdev doinit_dentry_name ino=... dentry=...
FX3SEL bdev doinit_xattr_end ... aux=<rc>
FX3SEL bdev doinit_genfs_dentry ... aux=<dentry-present>
FX3SEL bdev doinit_genfs_sid ... aux=<rc>
FX3SEL bdev doinit_out ... aux=<rc>
FX3SEL bdev doinit_invalid ... aux=<rc>
```

behavior 数值含义：

| behavior | 含义 |
|---:|---|
| 1 | `SECURITY_FS_USE_XATTR` |
| 2 | `SECURITY_FS_USE_TRANS` |
| 3 | `SECURITY_FS_USE_TASK` |
| 4 | `SECURITY_FS_USE_GENFS` |
| 5 | `SECURITY_FS_USE_NONE` |
| 6 | `SECURITY_FS_USE_MNTPOINT` |
| 7 | `SECURITY_FS_USE_NATIVE` |

对本策略的 bdev，理论预期是 `behavior=5`。

## 5. 预期 marker 与解释矩阵

| 最后 marker / 现象 | 解释 | 下一步 |
|---|---|---|
| 有 `mnt_enter`，无 `mnt_lock` | `sbsec->lock` mutex 被持死或锁状态异常；不是 per-inode 问题 | 查 mutex owner/锁初始化，考虑 lockdep 构建 |
| 有 `mnt_lock`，无 `fsuse_begin` | 在进入 fsuse 前的 mount-option 早退路径异常；与 r22 现象不符，需复核日志完整性 | 检查 `SE_SBINITIALIZED`/mount data 分支 |
| 有 `fsuse_begin`，无 `fsuse_end` | 卡在 `security_fs_use()`：fsuse/genfs 链表扫描或 SID 转换；指向 4.19 vendor policy/5.15 policydb 兼容性，而非 inode/iput | r24 在 services.c 的 fsuse/genfs scan 加 bounded progress/counter |
| `fsuse_end behavior=5`，之后正常进入 finish | 证实 bdev 无专用标签覆盖并走 USE_NONE；inode/xattr/genfs 可能性下降 | 聚焦 root/list/iput |
| `fsuse_end behavior!=5` | 与 CIL 预期不符；策略实际加载内容或内核映射有异常 | 抽取实际二进制 policy，核对 fsuse/genfs/mapping |
| 有 `finish_begin`，无 `finish_enter` | 两行紧邻，理论上极不可能；先怀疑 printk/日志通道丢失 | 与 kmsg 原始时间戳/其他日志交叉验证 |
| 有 `finish_enter`，无 `root_doinit_begin` | 停在 xattr 支持检查或 flags 处理；若 behavior=5 则几乎不可能 | 检查 behavior 字段和是否误入 XATTR |
| 有 `root_doinit_begin` / `doinit_entry`，无 `doinit_unlock` | 首次 `isec->lock` 内卡住或死锁；这会是强锁证据 | 查是否有同 inode 并发 revalidate/destroy |
| 有 `doinit_unlock behavior=5`，无 `doinit_out` | USE_NONE 快路径中异常硬卡；更像内存/链表/KASAN/日志假象 | 需要核心转储或更底层观察 |
| 有 `doinit_xattr_dentry` 后无 `doinit_xattr_end` | xattr get 或 dentry 使用卡住；bdev 预期不应出现 | 检查为什么 behavior 变成 XATTR |
| 有 `doinit_genfs_dentry` 后无 `doinit_genfs_sid` | genfs 查询卡住；bdev 预期不应出现 | 检查 genfs policy 与 dentry path |
| `list_begin empty=1` 后无 `list_end` | 空 list 仍无返回，指向 isec_lock/spinlock 或日志丢失 | 加 lockdep/atomic sleep 证据 |
| `iter_pop` 后无 `iter_doinit_begin` | `igrab()` 或紧邻打印路径异常；`igrab` 理论不睡眠，指向硬 spin/内存损坏 | 核对 `i_state/count` 与 isec list 完整性 |
| `iter_doinit_begin` 后无 `iter_iput_begin` | 卡在具体 inode 的 `inode_doinit_with_dentry()`；用 ino/rdev/sclass/behavior 定位 | 对对应 major:minor 做 r24 定向实验 |
| `iter_iput_begin` 后无 `iter_iput_end` | 卡在 `iput()`；强烈指向 eviction/writeback/page truncate/UFS I/O 交互，logger 间接相关性上升 | r24 可做 logger-side 或 iput/evict 专项 trace |
| 大量递增 `iter_*` 但无 `list_end` | deferred list 很长、持续补充或循环；iteration count/major:minor 给直接证据 | 限制遍历或打印 list 成员关系 |
| 完成 `finish_end` 与 r22 `sb_end bdev` | bdev 本身已可返回；新增 printk 改变时序或原问题是竞态 | 做重复运行/减少 printk/因果门控实验 |
| 进一步出现 `iterate_supers_end`、`synchronize_rcu_begin/end`、audit 1403/1404 | policy commit 通过，首阶段可继续 | 记录 boot 是否进入 second stage；这是 Heisenbug 证据而非根治 |

## 6. 离线验证结果

已在 exact controlled 树上完成：

1. `git apply --check`：通过。证据：[apply-check.txt](/home/bruce/kernel_build/fx3_device_analysis/review-selinux-bdev-devin-20261201/apply-check.txt)
2. 临时应用补丁并用 pinned 环境增量构建：`rc=0`。证据：[build-r23-check.log](/home/bruce/kernel_build/fx3_device_analysis/review-selinux-bdev-devin-20261201/build-r23-check.log)
3. r23 验证 Image SHA256：`d9cd59f9675ab77059ab52cb60703e6503102e5bc887af3b8d1351b3570dea3d`，记录：[build-r23-Image.sha256](/home/bruce/kernel_build/fx3_device_analysis/review-selinux-bdev-devin-20261201/build-r23-Image.sha256)
4. 验证后已把补丁从 exact 树反向应用，恢复 r22 Image 字节：`0f5d33d7394f440993d76e42342471b7e1450ad255074b48858d26335db0e97d`；`.config`/`Module.symvers` 仍分别为 pinned hash，记录：[tree-restore-hashes.txt](/home/bruce/kernel_build/fx3_device_analysis/review-selinux-bdev-devin-20261201/tree-restore-hashes.txt)

注意：验证构建证明补丁可编译；**不要直接把这个验证 Image 当作最终 r23 唯一证据**，正式运行前应按下节命令重新构建并记录同一输出 hash。

## 7. 精确构建与打包命令

以下命令只构建和打包，不访问设备。

```bash
set -euo pipefail

ROOT=/home/bruce/kernel_build
K="$ROOT/fx3_device_analysis/e4f-r22-selinux-trace-20261201/kernel"
OUTDIR="$ROOT/fx3_device_analysis/review-selinux-bdev-devin-20261201"
PATCH="$OUTDIR/r23-selinux-bdev-trace.patch"

cd "$K"

# 1) 确认 pinned 输入仍是 r22 exact controlled 状态。
test "$(sha256sum .config | awk '{print $1}')" = \
  2fd02f997518680e6bb585bb2f04d22d438e38e14a8dda4abfac7b2225d01a1a
test "$(sha256sum Module.symvers | awk '{print $1}')" = \
  b728e000817dc26692a2a6f2dd69fbd8104a47e83cbbcd764f29a23dd79ea90f

# 2) 应用 r23 patch。
git apply --check "$PATCH"
git apply "$PATCH"

# 3) 固定版本输入，复现 r22 的 #4 命名方式。
printf '3\n' > .version
printf '%s\n' '-o-g5f6c469e916c-dirty' > .scmversion

# 4) 使用 pinned clang/LLVM 环境增量构建。
export PATH="$ROOT/oneplus11_a16/kernel_platform/prebuilts/clang/host/linux-x86/clang-r450784e/bin:$PATH"
export ARCH=arm64
export LLVM=1
export LLVM_IAS=1
export CROSS_COMPILE=aarch64-linux-gnu-
export KBUILD_BUILD_TIMESTAMP='Sat Nov 28 11:19:39 CST 2026'

make -j12 Image modules 2>&1 | tee "$OUTDIR/build-r23.log"

sha256sum arch/arm64/boot/Image | tee "$OUTDIR/r23-Image.sha256"

# 5) 用 r17 CPIO、r17 cmdline、QOS DTB 打 boot image v2。
python3 "$ROOT/fx3_device_analysis/phase2-ufs-e4f-reserve5-20261130/tools/pack_boot.py" \
  "$OUTDIR/phase2-ufs-e4f-r23.img" \
  "$K/arch/arm64/boot/Image" \
  "$ROOT/fx3_device_analysis/e4f-r17-no-opreserve2-20261201/candidate/initramfs-stock-e4f-r17.cpio.gz" \
  "$ROOT/fx3_device_analysis/phase2-ufs-qos-20261130/candidate/dtb-v3e-qos.dtb" \
  "$(cat "$ROOT/fx3_device_analysis/e4f-r17-no-opreserve2-20261201/candidate/cmdline.txt")"

sha256sum "$OUTDIR/phase2-ufs-e4f-r23.img" | tee "$OUTDIR/phase2-ufs-e4f-r23.img.sha256"
```

 pinned 输入的当前校验值：

```text
initramfs gzip 5720a106b47821531888a058d7c62d905eafc36c086a4f1be902f18bc2e37558
dtb-v3e-qos   f7686af17a972b6d91ce7e6ef84457fe879d3985b72184067c2c1f7e4ef05786
cmdline       32913372bf3567edb628f07c451a6420b507a2c88e4e58f5df0a862644212d94
```

如构建后希望把 exact 树恢复为 r22 source 状态，可在复制/记录 `arch/arm64/boot/Image` 后执行：

```bash
cd /home/bruce/kernel_build/fx3_device_analysis/e4f-r22-selinux-trace-20261201/kernel
git apply -R /home/bruce/kernel_build/fx3_device_analysis/review-selinux-bdev-devin-20261201/r23-selinux-bdev-trace.patch
printf '3\n' > .version
```

## 8. 设备风险与回滚

### 风险

1. 本 r23 不降低 SELinux 安全性，不启用 permissive，不跳过 bdev 补标签；风险主要来自原有实验环境和新增 printk 时序。
2. 设备仍可能像 r22 一样硬挂，需要人工 PS_HOLD 恢复。
3. 每个 deferred inode 会产生少量日志；若链表异常变长，printk 数量可能显著增加，进一步改变时序或挤占 kmsg ring。
4. 若卡在 `iput()`，说明该运行可能触及 writeback/eviction；这不直接写除 logger 正常 reserve5 以外的数据，但仍处于非 stock 内核和首阶段 permissive/初始化过渡期，不能视为可日常使用状态。
5. 若 commit 意外完成并进入 second stage，unlabeled/relabel 状态仍应由 Android 正常 second-stage restorecon 流程处理；本补丁本身不制造额外 unlabeled bdev 状态。

### 回滚

- 运行仍是临时 `fastboot boot` 模型；本报告不执行也不建议自动 flash/erase/format/EDL。
- 若设备挂死，沿用 r22 的人工 PS_HOLD 回 stock 4.19.325 `#155` 流程。
- stock 恢复后再恢复 `STOP_ALL_TESTS`。
- 内核源码侧回滚：`git apply -R r23-selinux-bdev-trace.patch`；该补丁不依赖新配置、不生成持久策略状态。
- 镜像侧不写入设备，因此没有分区级回滚；只要未 flash，设备 persistent partition 状态不应因镜像打包改变。

## 9. 建议的 r24 分支（只在 r23 结果后择一）

- 若最后 marker 是 `iter_iput_begin`：做 logger-side pause/close 或 iput/evict/writeback trace，验证 logger-UFS 写回交互。
- 若最后 marker 是 `fsuse_begin`：做 `security_fs_use()` 内部扫描计数/策略二进制结构审计。
- 若 bdev 完整通过且 commit 完成：做减少 printk 的重复运行，判断是否为竞态/Heisenbug，然后再考虑 gated skip 作为因果确认。
- 若卡在固定 major:minor：只针对该 block device 做 open/writeback/owner 反查，而不是泛化到所有 bdev。

## 10. 交付物清单

- 本报告：[BDEV-HANG-DEVIN.md](/home/bruce/kernel_build/fx3_device_analysis/review-selinux-bdev-devin-20261201/BDEV-HANG-DEVIN.md)
- r23 patch：[r23-selinux-bdev-trace.patch](/home/bruce/kernel_build/fx3_device_analysis/review-selinux-bdev-devin-20261201/r23-selinux-bdev-trace.patch)
- patch/build hashes：[deliverable-hashes.txt](/home/bruce/kernel_build/fx3_device_analysis/review-selinux-bdev-devin-20261201/deliverable-hashes.txt)
- apply check：[apply-check.txt](/home/bruce/kernel_build/fx3_device_analysis/review-selinux-bdev-devin-20261201/apply-check.txt)
- compile log：[build-r23-check.log](/home/bruce/kernel_build/fx3_device_analysis/review-selinux-bdev-devin-20261201/build-r23-check.log)
