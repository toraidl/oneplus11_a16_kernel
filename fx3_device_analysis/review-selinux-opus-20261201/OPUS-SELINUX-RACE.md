# Find X3 5.15 首阶段 SELinux 首次策略提交“挂死”：根因复核与 r28 方案（Opus 5.5）

日期：2026-12-01　　工作方式：纯离线（未访问设备，未 boot/flash，未 git commit）
写入范围：`fx3_device_analysis/review-selinux-opus-20261201/`（独占）

## 0. 结论摘要

1. **“卡点随时序移动”的大部分现象是日志通道的假象，不是 SELinux 内部位置真的在动。**
   - r17–r24 用的块缓冲 logger：每个 4 KB 块在 payload 超过 1984 B 时立即落盘
     （`payload + 16 + MEM_REC_CAP(2032) > 4032`）。r22/r23 最后一个块 payload
     分别为 2063 B / 1987 B，都是“块满”触发的 flush，不是空闲 flush。所以
     `bdev sb_begin`（r22）、`aio sb_begin`（r23）只说明“块边界正好落在这一行”，
     **不能说明 T1 停在那里**。r17/r21“没有 1403/1404”的推论同样受这个影响。
   - r19/r20/r25/r26/r24b 用的 wrapper 丢了 r14 的 logger 修复：只要没有新的
     kmsg 就睡 150 ms，即使磁盘还有积压（对比 `e4f-r14-flush-20261201/source/init_r14.c`
     与 `e4f-r25-marker-20261201/source/init_e4f.c` 的 `logger_main`）。所以环形区
     只写出 1/2/6/6/6 块（header `blocks_written`）。r19/r20“logger 被 SELinux 挡住”
     的解释不成立，那只是吞吐回退。
   - 只有同步 marker（r25/r26/r24b）可信。三次都落在**耗时最长的两段补标签**里：
     tracefs（r23 实测 2.054→2.211 s）两次，sysfs（策略里有 508 条 genfscon，
     inode 数最多）一次。“随机时刻死亡、按阶段时长加权”的假说正好预测这种分布；
     “某个固定 sb 有锁问题”的假说预测不了。
2. **按精确源码审查，没找到 SELinux 内部的死锁或活锁。** 把
   `delayed_superblock_init → selinux_set_mnt_opts → sb_finish_set_opts →
   inode_doinit_with_dentry` 逐行与 5.15 上游对照：除 Android 的 functionfs
   改动和 r22/r23 printk 外完全一致。锁序是 `s_umount(r) → sbsec->lock(mutex)
   → isec_lock`，每个 inode 前都释放；`isec->lock → isec_lock` 嵌套只在
   `inode_doinit_with_dentry` 的 defer 分支出现，补标签循环不持 `isec_lock`
   去拿 `isec->lock`。整个循环可抢占（CONFIG_PREEMPT，PREEMPT_RCU），不会单独
   造成 softlockup。
3. **r19b 约 22 s 自复位（softlockup_panic=1，panic=10，hung_task=30 s）是最有分量的
   物理证据。** 它指向“某个 CPU 关抢占自旋 ≥20 s”（很可能在等一个被冻结 CPU
   或总线挂死持有的锁）。可抢占的补标签循环不会产生这种现象；在 mutex/rwsem
   上睡眠是 D 态，只会触发 30 s 的 hung_task，不是 22 s。r20 watchdog 页全零
   （需要 PID1 连续 3 s 处于 R/D 才写）也更符合“系统级（CPU/总线/UFS I/O）
   死亡”，而不是“只有 T1 卡住、其余进程正常”。
4. **根因判断与置信度：**

   | 假说 | 置信度 | 说明 |
   |---|---|---|
   | H1 系统级死亡与时间相关，SELinux 只是旁观者（CPU 冻结/总线挂死/UFS I/O 卡死；首阶段 mount 完成后的首个长 CPU 段与其重合） | **~60%** | 与块边界假象、marker 落点分布、22 s softlockup、watchdog 零页都一致 |
   | H3 补标签触发第三方故障（数百 ms 纯 CPU 段使 UFS 空闲 150 ms 进入 clk-gate/AH8，下一次 I/O 唤醒时挂死；或长时间 policy_mutex/s_umount 持有引发的连锁） | ~20% | 一部分可被 lazy 修复，一部分不能 |
   | H2 补标签内部存在真正的锁反转/活锁（vendor 回移或竞态） | ~20% | 源码中没找到机制；只能由运行反证 |

   诚实地说：**现有数据还不足以把根因确定在 SELinux 内**。所以 r28 同时做两件事：
   (a) 用严格的 cmdline 开关把首次提交里重的补标签循环换成上游已有的
   “LABEL_INVALID + 首次访问重标”语义，让 commit 能干净返回；(b) 在 commit 期间
   用**独立于 T1 的内核心跳**把“系统是否还活着、T1 在哪、谁在 D 态、哪个 CPU
   不再响应中断”写进同步 marker，一次运行就能区分 H1/H2/H3。

## 1. 证据与路径

| 证据 | 路径 | 本次复核得出的含义 |
|---|---|---|
| r22 最后一块 payload 2063 B，止于 `bdev sb_begin` | `e4f-r22-selinux-trace-20261201/run-20261201T051128Z/tail-parse/reserve5-records.jsonl` | 块满 flush，止点是块边界 |
| r23 最后一块 payload 1987 B，止于 `aio sb_begin`；header total_seq 1491 | `e4f-r23-bdev-trace-20261201/run-20261201T054431Z/tail-parse/` | 同上；debugfs 66 ms、tracefs 157 ms（2.054→2.211） |
| r25/r26/r24b header `blocks_written=6`，total_seq 1466/1468/1485 ≈ marker 序号 + logger 事件数 | 各 run 的 `tail-parse/reserve5-parse-report.json` | 第 6 块 flush 时 logger 已读到 marker 那一行且之后没有新行；第 7 块从未写出，说明 ≤0.45 s 后 logger 也停了 |
| r25/r24b 的 logger 回退了 r14 的 150 ms sleep 修复 | `e4f-r14-flush-20261201/source/init_r14.c` vs `e4f-r25-marker-20261201/source/init_e4f.c:1100-1133` | r19/r20 的 1/2 块也是这个原因 |
| marker：tracefs@1.9876 s、tracefs@2.0594 s、sysfs@2.1621 s | `e4f-r25…/raw/marker-page.bin`、`e4f-r26…/raw/marker-page.bin`、`e4f-r24b…/raw/marker-page.bin` | 都在最长的补标签阶段 |
| r19b 约 22 s 自复位（softlockup_panic=1），r17/r18 无此设置时挂几分钟 | `e4f-r19-panic-capture-20261201/FINDING.md`、`source/init_e4f.c:1220-1250` | 有 CPU 关抢占自旋 ≥20 s |
| 没有真实串口 console（`console [ramoops-1] enabled`；`earlycon=msm_geni_serial` 不是 5.15 的 earlycon 名，没有 ttyMSM 注册） | r23 log 第 227、599 行 | r24b 去掉串口参数实际只改了 cmdline 长度和时序 |
| ramoops 0xB0000000 与 stock DTB 完全一致 | `boot-dtb-split/dtb.*`、QOS DTB | 排除 ramoops 地址错配 |
| 策略工作量：genfscon sysfs 508、proc 253、tracefs 103、debugfs 27 | `android-firststage-inputs-20261130/{system,vendor}/etc/selinux/*.cil` | 每个 sysfs inode 做一次线性 genfs 匹配加 kernfs xattr；首阶段 uevent regen 遍历 /sys 后 sysfs inode 极多，所以 commit 是数百 ms 到秒级的纯 CPU 段 |

## 2. 提交路径逐段审查（精确源码）

源码为 `e4f-r22-selinux-trace-20261201/kernel/security/selinux/`（hooks.c `2cb11539…`，
services.c `4b9ff582…`）。

```
sel_write_load                       [持 fsi->state->policy_mutex]
 └ security_load_policy → selinux_policy_commit
    ├ rcu_assign_pointer(policy) / security_load_policycaps
    ├ selinux_mark_initialized       [从此所有 LSM hook 开始做真实 AVC]
    ├ selinux_complete_init
    │  └ iterate_supers              [sb_lock 自旋 → s_count++ → down_read(s_umount)]
    │     └ delayed_superblock_init(sb)
    │        └ selinux_set_mnt_opts  [mutex sbsec->lock]
    │           ├ security_fs_use    [rcu_read_lock，可抢占]
    │           └ sb_finish_set_opts
    │              ├ sb_check_xattr_support (xattr fs：__vfs_getxattr，可能有块 I/O)
    │              ├ inode_doinit_with_dentry(root)
    │              └ while(isec_head) { list_del_init; unlock(isec_lock);
    │                   igrab; inode_doinit_with_dentry(inode,NULL)
    │                     → d_find_alias(i_lock) / genfs: __get_free_page +
    │                       dentry_path_raw(rename_lock seq) + security_genfs_sid
    │                     → xattr: __vfs_getxattr（erofs/ext4 → dm → UFS）
    │                   iput; lock(isec_lock) }
    ├ trace_android_rvh_selinux_is_initialized
    ├ synchronize_rcu (rcu_expedited=1 → 跨 CPU IPI 等待)
    └ notify: avc_ss_reset / selnl / status / netlbl / xfrm / ima
```

逐点结论：

- **锁反转**：T1 持有 `policy_mutex → s_umount(r) → sbsec->lock`，循环里只短暂持
  `isec_lock`，从不嵌套 `i_lock`/`d_lock`。`inode_free_security()` 只拿
  `isec_lock`；`inode_doinit_with_dentry()` 的 defer 分支是 `isec->lock → isec_lock`，
  而 T1 在循环里从不在持 `isec_lock` 时去拿 `isec->lock`。**没有反向边。**
- **活锁**：`SE_SBINITIALIZED` 在循环前就设置了，循环期间不会有新 inode 被加入
  列表；`list_del_init` 每轮都让列表变短。CONFIG_DEBUG_LIST=y 时列表损坏会 BUG，
  再加 panic_on_oops → 立即重启，这与“挂几分钟”的现象不符。
- **iput/eviction**：pseudo fs 的 inode 至少被一个 dentry 引用，iput 不会降到 0
  （r23 bdev 日志 `count=2→iput` 印证）。
- **RCU**：首次加载时 oldpolicy 为 NULL，`synchronize_rcu` 只是一个宽限期；在 r22
  定位之前它是第二嫌疑，现在从未被 marker 证实到达过。
- **printk/console**：唯一的 console 是 ramoops（地址与 stock 一致）。没有串口
  console，console 自旋/串口 FIFO 死锁的模型没有基础。
- **Android/Qualcomm 回移**：hooks.c 补标签路径与上游相同，只有 `functionfs`
  一行改动；`trace_android_rvh_selinux_is_initialized` 在 complete_init 之后，
  从未到达。

所以从代码侧看，补标签本身没有可以解释“永不返回”的机制。最合理的统一解释是：
**commit 恰好是首阶段 mount 结束后第一个持续数百 ms 的长内核段；某个与
SELinux 无关的系统级故障（或由这段长 CPU/长 I/O 空闲触发的 UFS 唤醒问题）
在 ~2.0–2.6 s 发生，T1 正在哪个 sb，marker 就停在哪个 sb。**

## 3. r28：一次运行既解堵又判别

### 3.1 补丁

- 补丁：[r28-selinux-lazy-label-hb.patch](/home/bruce/kernel_build/fx3_device_analysis/review-selinux-opus-20261201/r28-selinux-lazy-label-hb.patch)
  （sha256 `8e9dc6c4…`，叠加在 r22+r23 树上，改动 `hooks.c`、`ss/services.c`、
  `include/security.h` 三个文件）
- 基准副本：`base/{hooks.c,services.c,security.h}.r23`

**开关 1：`fx3sel.lazy_label=1`（默认关闭）**
- 只在首次策略的 `selinux_complete_init()` 中、并且当前任务就是 T1 时生效
  （`fx3sel_ci_task == current`）。
- `sb_finish_set_opts()` 照常设置 `SE_SBINITIALIZED`/`SBLABEL_MNT`、初始化 root
  inode，然后**只把 deferred isec 列表摘空**（每 1024 个释放锁并 `cond_resched`），
  不做 igrab/doinit/iput。
- 被摘下的 inode 保持 `LABEL_INVALID`，任何 hook 首次使用时由
  `__inode_security_revalidate()` 用真实 dentry 重标。上游本来就会给找不到
  dentry 的 deferred inode 留下这个状态，所以**语义不变，只是把工作推迟到首次访问**。
  `restorecon /system/bin/init`（FATAL 检查）走 getxattr →
  `selinux_inode_getsecurity` → `inode_security()` → 重标，结果仍然正确。
- 每个 sb 打一行 `FX3SEL lazy sb=<type> id=<id> detached=<n> root_rc=<rc>`，最后打
  `FX3SEL lazy summary sbs=<n> inodes=<n>`。
- **刻意没有做成“跳过 iterate_supers”**：那样 sb 不会被 initialized，
  `selinux_inode_getsecurity` 会返回 unlabeled，`setxattr` 返回 EOPNOTSUPP，
  第一阶段 `restorecon /system/bin/init` 失败就是 `PLOG(FATAL)`。

**开关 2：`fx3sel.hb_ms=N`（100..5000，默认关闭），`fx3sel.hb_s=S`（默认 120）**
- late_initcall 创建两个绑核 kthread（`fx3sel_hb/1`、`fx3sel_hb/5`，分属小核和
  大核；CPU 不在线时退回 0/1），处于 S 态睡眠。首次 commit 开始时
  （`fx3sel_hb_start()`）唤醒，两个线程交替打印，合计每 N ms 一行：

  ```
  FX3SEL hb n= c=<打印CPU> dt=<距commit开始ms> ph=<阶段> sb=<当前fs> it=<sb内inode序号>
     pr=<进度计数> st=<进度不变的拍数> t1=<state>/<cpu>/<on_cpu> sw=<ctxsw> thr=<nr_threads>
     irq=<各CPU本拍中断增量[i=idle]> D0=pid:comm:wchan D1=… nD=<D态总数>
     [st>=2 时] t1stk=<T1栈10帧> dstk=<首个非T1 D态任务栈6帧>
  ```
- `ph` 覆盖 commit 各步（`c:*`/`n:*`）和每个 sb 内部
  （`sb:begin/mnt_lock/mnt_locked/fs_use/finish/root_doinit/lazy_detach/list/
  igrab/doinit/iput/relock/list_end/mnt_unlock/end/next`）。阶段只由 T1 写入，
  其他任务的 mount 不会覆盖。
- 每行都带 `FX3SEL` 前缀，所以 r25 wrapper 会把**最新一行同步写入 marker 页**。
  每 250 ms 都有新 kmsg，logger 不再进入 150 ms 睡眠，环形区吞吐也随之恢复。
- 两个开关都关闭时，与 r23 的差别只有几次对静态变量的普通存储，没有打印、
  线程或语义变化。

### 3.2 构建（已完成，验证通过）

在原 exact 树的 `cp -a` 副本中构建：`review-selinux-opus-20261201/kernel/`
（gitignored）。**原树未修改，哈希见 §6。**

```bash
ROOT=/home/bruce/kernel_build
K=$ROOT/fx3_device_analysis/review-selinux-opus-20261201/kernel
# 如需从原树重建：cp -a $ROOT/fx3_device_analysis/e4f-r22-selinux-trace-20261201/kernel $K
#                 (cd $K && patch -p1 < ../r28-selinux-lazy-label-hb.patch)
cd $K
printf '3\n' > .version
export PATH="$ROOT/oneplus11_a16/kernel_platform/prebuilts/clang/host/linux-x86/clang-r450784e/bin:$PATH"
export ARCH=arm64 LLVM=1 LLVM_IAS=1 CROSS_COMPILE=aarch64-linux-gnu-
export KBUILD_BUILD_TIMESTAMP='Sat Nov 28 11:19:39 CST 2026'
make -j12 Image modules          # 实测 1m53s，EXIT=0，无新 warning
```

结果：
- Image `efcc34d732c928693bad509cbe4a3571735914b2e1269780c965f91a2b230d56`
- 版本 `5.15.197-o-g5f6c469e916c-dirty #4 SMP PREEMPT Sat Nov 28 11:19:39 CST 2026`
- `.config` `2fd02f99…`、`Module.symvers` `b728e000…`，均未变，vendor_boot 中的模块
  ABI 不受影响
- Image 中可见 `fx3sel.lazy_label=`、`fx3sel.hb_ms=`、`fx3sel.hb_s=` 以及全部
  `FX3SEL r28/lazy/hb` 格式串；System.map 中有 `fx3sel_hb_init`（late_initcall）
  和三个 `__setup` 处理函数
- 日志：[build-r28.log](/home/bruce/kernel_build/fx3_device_analysis/review-selinux-opus-20261201/build-r28.log)

### 3.3 打包（已完成）

输入：r25 CPIO（marker wrapper，`47956aae…`）、QOS DTB（`f7686af1…`）、r25 原
cmdline（`b1986cc8…`，842 B）。**打包流程已用 r23 Image 复现出 r25 镜像
`45674772…`，字节一致。**

```bash
cd /home/bruce/kernel_build/fx3_device_analysis
R=review-selinux-opus-20261201
for v in r28a r28b r28c r28-off; do
  python3 phase2-ufs-e4f-reserve5-20261130/tools/pack_boot.py \
    $R/candidate/phase2-ufs-e4f-$v.img $R/kernel/arch/arm64/boot/Image \
    e4f-r25-marker-20261201/candidate/initramfs-stock-e4f-r25.cpio.gz \
    phase2-ufs-qos-20261130/candidate/dtb-v3e-qos.dtb "$(cat $R/candidate/cmdline-$v.txt)"
done
```

| 镜像 | cmdline 前缀 | sha256 | 用途 |
|---|---|---|---|
| **r28a** | `fx3sel.lazy_label=1 fx3sel.hb_ms=250 fx3sel.hb_s=120` | `9b9e55a6…d483` | **本轮唯一建议运行** |
| r28b | `fx3sel.hb_ms=250 fx3sel.hb_s=120` | `a83f90a4…9b89` | 对照：只有心跳，不做 lazy（仅在 r28a 能启动时用来证明因果） |
| r28c | `fx3sel.lazy_label=1` | `c2a9ffe3…cd4f` | 干净解堵镜像（无心跳扰动） |
| r28-off | （无，等同 r25 cmdline） | `a2754d32…88e7` | 开关全关对照（不建议花一次运行） |

选 250 ms 是有意为之：UFS clk-gating 和 auto-hibern8 的空闲阈值都是 150 ms
（`ufshcd.c:1989/9864`）。100 ms 一次 marker fsync 会让 UFS 一直保持唤醒，
把 H3 掩盖掉；250 ms 让 UFS 在两拍之间照常进入 gate。

### 3.4 单次运行流程（与 r25 相同；本报告没有执行）

1. 确认设备在 stock 4.19.325 #155、可用 adb，归档 `STOP_ALL_TESTS`。
2. 清空 reserve5 末尾 2 MiB（包括 marker 页 0x3FFF000），抓 pre image。
3. `fastboot boot review-selinux-opus-20261201/candidate/phase2-ufs-e4f-r28a.img`
4. 等待 150 s（比 hb_s=120 多出余量）。期间如果主机出现 5.15 adb，先抓
   `adb shell dmesg > dmesg-r28a.txt` 和 `getprop`，不要做其他操作。
5. 挂死时用物理 PS_HOLD 回到 stock，抓 post image，解析 ring 和
   `raw/marker-page.bin`（最后 4 KiB），然后恢复 STOP。
6. 一张镜像只跑一次，第一次的证据不覆盖。

## 4. 预期结果与判别矩阵（可证伪预测）

用 marker 页最后一行，加上 ring 中能看到的 hb 行来判断：

| 观测 | 结论 | 下一步 |
|---|---|---|
| A. 出现 `FX3SEL lazy summary`、`c:exit`，hb 一直走到 `FX3SEL hb done … n≈240`，`thr` 持续增长，主机出现 5.15 adb 或 ring 里有 `init second stage started` | 已解堵。必要因素是补标签工作（H2/H3）或它造成的长 CPU 窗口 | 用 r28c 再跑一次确认无心跳也能通过；按需用 r28b 做因果对照 |
| B. `c:exit` 已出现，但 hb 在 dt≈X 停止，最后一行 `ph=c:exit` 或 T1 已进入用户态（`t1stk` 为 syscall 路径），并且 X 落在 ~0.1–0.8 s（墙钟 ~2.0–2.6 s） | **H1 成立：与 SELinux 无关的系统级死亡**，SELinux 被排除 | 看最后一行：`irq=` 中某 CPU 增量为 0 且不带 `i`，说明该 CPU 冻结；`nD>0` 且 wchan/dstk 指向 `blk_mq`/`io_schedule`/`ufshcd`，说明 UFS I/O 卡死，下一轮转查 UFS gating/hibern8/ICC 或 dwc3 LPM |
| C. `c:exit` 已出现，hb 继续，但 `st` 增长、`t1=D`，`t1stk` 停在某个固定内核函数（如 erofs/ext4 getxattr、`blk_*`、`mutex_lock`） | T1 卡在 commit 之后的某个操作上（第二阶段 restorecon/exec），系统仍活着 | 按 `t1stk` 定位；lazy 已证明不是补标签问题 |
| D. 仍然停在某个 `sb_begin`，hb 继续，`ph=sb:mnt_lock`/`sb:root_doinit`/`sb:fs_use`、`st≥2`、`t1=D` 或 `R` | H2 的变体：卡点不在 inode 循环，而在 mutex/root getxattr/fs_use | `t1stk` 直接给出函数；若是 `sb:root_doinit` 落在 xattr fs 上，转查 UFS |
| E. 在 `c:complete_init_begin` 之前就没有 hb 行 | 心跳没有启动或 marker 通道失效 | 检查 ring 中有无 `FX3SEL r28 hb armed`、`FX3SEL r28 gates`；若有 `create_fail` 就改用不绑核方案 |
| F. hb 与 commit 同时、同一拍消失（`st=0`，`ph=sb:*`） | 系统在补标签中途死亡（H1 或 H3）；lazy 没有生效或不相关 | 比较 X 与 r25/r26/r24b 的墙钟时间；时间相近则 H1 几乎确定 |

r28a 中 lazy 生效时，iterate_supers 预计在几 ms 内完成（每 sb 一次 root doinit
加摘链）。tracefs/sysfs 的 `detached` 应为数千到数万。如果仍有 sb 耗时超过
50 ms，看对应的 `ph` 即可定位。

## 5. 风险

- **permissive 与延迟标签**：deferred inode 首次访问时才重标，访问前
  `getsecid`/audit 可能显示 unlabeled（只影响审计文字）。permissive 下不会因此
  拒绝访问；若之后切换到 enforcing，同样会先重标再检查，因为
  `inode_security()`/`backing_inode_security()` 都先 revalidate。
- **RCU walk**：大量 `LABEL_INVALID` inode 会让部分路径查找返回 -ECHILD 后改走
  ref-walk，开机初期略慢，功能不受影响。
- **second-stage restorecon**：由于 `SBLABEL_MNT` 照常设置，`setxattr` 和
  restorecon 行为与 stock 一致；这与“完全跳过 iterate_supers”的方案不同，
  后者会让 `/system/bin/init` 的 restorecon 致命失败，所以没有采用。
- **心跳本身的扰动**：每 250 ms 一次 printk 加一次 marker fsync，外加遍历任务表
  （RCU）和对最多 2 个 D 态任务调用 `get_wchan`（会短暂获取该任务的 `pi_lock`）。
  如果冻结的 CPU 恰好持有这个 `pi_lock`，心跳线程会提前失明；这时最后一行的
  D 任务本身就是线索。栈采样对运行中的 T1 是尽力而为，`on_cpu=1` 时栈可能过时。
- **marker 只保留最后一行**：系统存活到 120 s 时，marker 会被
  `hb done` 覆盖，详细信息要从 ring 读（心跳让 ring 吞吐恢复，120 s 内能追平）。
- **UFS 写**：与 r25 相同，只写 reserve5 末尾 2 MiB 和 marker 页，不改动其他分区。
- 设备层面：仍是临时 `fastboot boot`，挂死要 PS_HOLD；不涉及 bootloader、
  vbmeta、slot 或 userdata。

## 6. 回滚与可复现性

- 原 exact 树**从未修改**（工作后复核）：Image `e0562f93…`、`.config` `2fd02f99…`、
  `Module.symvers` `b728e000…`、hooks.c `2cb11539…`、services.c `4b9ff582…`、
  security.h `653944ed…`、`.version` 仍为构建后的 `4`（与工作前一致）。原树上做的
  `patch --dry-run` 三个文件都能干净应用。
- r28 树就是副本 `review-selinux-opus-20261201/kernel/`；要回到 r23 语义，把
  `base/*.r23` 拷回或 `patch -R -p1 < r28-selinux-lazy-label-hb.patch`。
  不加 cmdline 开关时，r28 Image 本身也等价于 r23。
- 所有哈希：[deliverable-hashes.txt](/home/bruce/kernel_build/fx3_device_analysis/review-selinux-opus-20261201/deliverable-hashes.txt)
- 镜像（`*.img`）、内核树（`*/kernel/`）都被 `.gitignore` 排除；可以提交的文本是
  本报告、补丁、cmdline-*.txt、build-r28.log、deliverable-hashes.txt、base/*.r23。

## 7. 额外建议（不影响 r28）

1. **wrapper logger 回归**：r19 之后的 wrapper 丢了 r14 的 “process_disk 有进展就
   不睡” 修复。下一次需要改 CPIO 时，把 `init_r14.c` 的 `progressed` 逻辑合回
   marker 版本；ring 的尾部就能贴近死亡时刻（≤250 ms）。r28 暂时靠心跳规避了
   这个问题，不需要重打 CPIO。
2. 修正 PROGRESS 中已不成立的推论：r19/r20 “logger 被 SELinux 挡住”、r21 “没有
   1403/1404，所以卡在提交阶段”、r22/r23 “卡点在 bdev/aio”。这些都受块缓冲或
   睡眠回退影响。
3. 如果 r28 落在矩阵 B，优先离线审查：(a) ufs-qcom clk-gating/hibern8 退出时的
   ICC 和 PHY 投票（QOS DTB 只修了 probe 阶段的 bus-bw）；(b) dwc3-msm 进入 LPM 的
   autosuspend 路径（r23 中 1.737 s “exited from low power mode” 之后约 0.3–0.8 s
   正是死亡窗口）；(c) qnoc-kona 的 sync_state 释放初始投票的时间点。
