# Find X3 / SM8250 Linux 5.15 first-stage：SELinux policy commit 卡死离线分析与 r22 建议

日期：2026-12-01  
作者：Devin / SWE-2.1（离线研究）  
约束：未访问设备、未 adb/fastboot/EDL、未 boot/flash、未 git commit。

## 0. 结论摘要

1. r21 已经把卡点收敛到 **kernel SELinux policy commit 路径内部**：内核已打印 policy capability（含 unknown 9/12），并已经出现一条 policy 生效后的 AVC 审计，但从未出现 stock 对照里的 `audit type=1403/1404 ... enforcing=1`、`SELinux: Loaded file_contexts`、`init second stage started`。
2. 5.15 首次加载不会走 `sidtab_convert()`；该函数只在 reload 已初始化 policy 时使用。因此本次 hang 不应优先归因于 sidtab 转换死循环。
3. capability 打印后剩余关键窄窗口是：
   `selinux_mark_initialized()` → `selinux_complete_init()/iterate_supers()` → vendor trace hook → `synchronize_rcu()` → `selinux_notify_policy_change()`（`avc_ss_reset`、netlink/status/netlabel/xfrm/IMA）→ `sel_write_load()` 末尾 audit/unlock。
4. 本地 5.15 SELinux 主体与 upstream 5.15.197 几乎一致；主要 Android/Qualcomm 差异是：
   - `services.c`：Android netlink capability 同步 + `trace_android_rvh_selinux_is_initialized()`；
   - `avc.c`：vendor trace hooks；
   - `hooks.c`：`securityfs`、Android 修改后的 `functionfs` genfs 标记逻辑。
   未发现 Qualcomm/OPPO 对 `security_load_policy()`/`sidtab_convert()` 的实质重写。
5. **推荐 r22：只做“非功能性 commit breadcrumb 内核插桩”**，沿用 r17 CPIO + QOS DTB，不改 cmdline、不改 wrapper、不改 SELinux 语义。目标是用已被 r21 证明仍能写入 reserve5 的 kmsg 通道，定位最后执行到哪个 commit 子步骤。补丁已写好并通过 `git apply --check`：
   `/home/bruce/kernel_build/fx3_device_analysis/review-selinux-hang-devin-20261201/r22-selinux-commit-trace.patch`
6. 不推荐把 `selinux=0`/permissive 作为 r22 主实验：r21 已证明当前内核 `CONFIG_SECURITY_SELINUX_BOOTPARAM` 为 off，`selinux=0` 不生效；`androidboot.selinux=permissive` 也只会影响 load 之后的 enforcement，不会跳过 policy commit。

## 1. 证据时间线

### r17

路径：
- `/home/bruce/kernel_build/fx3_device_analysis/e4f-r17-no-opreserve2-20261201/FINDING.md`
- `/home/bruce/kernel_build/fx3_device_analysis/e4f-r17-no-opreserve2-20261201/run-20261201T035926Z/tail-parse/reserve5-log.txt`

事实：
- 移除 `oplusreserve2` 后 first-stage 成功挂载 system/vendor/product/system_ext/odm/my_* 并 switch root。
- 1.699 s `Opening SELinux policy`；1.707 s `Loading SELinux policy`。
- 1.764 s 打印 SELinux policy capability；随后日志完全停止。
- r17 中仍有 UFS `-22 failed to get ib/ab`，所以不能排除 UFS ICC。

### r18

路径：
- `/home/bruce/kernel_build/fx3_device_analysis/e4f-r18-qos-dtb-20261201/FINDING.md`
- `/home/bruce/kernel_build/fx3_device_analysis/e4f-r18-qos-dtb-20261201/run-20261201T041155Z/tail-parse/reserve5-log.txt`

事实：
- 只换成 `dtb-v3e-qos.dtb` 后 UFS `-22` 为 0。
- 仍在 `init: Loading SELinux policy`（1.912 s）后静默。
- 因此 UFS ICC/bus vote 缺陷不是 SELinux hang 的根因。

### r19/r20

路径：
- `/home/bruce/kernel_build/fx3_device_analysis/e4f-r19-panic-capture-20261201/FINDING.md`
- `/home/bruce/kernel_build/fx3_device_analysis/e4f-r19-panic-capture-20261201/run-b-20261201T042544Z/`
- `/home/bruce/kernel_build/fx3_device_analysis/e4f-r20-watchdog-20261201/FINDING.md`
- `/home/bruce/kernel_build/fx3_device_analysis/e4f-r20-watchdog-20261201/run-20261201T043630Z/`
- wrapper 源码：`/home/bruce/kernel_build/fx3_device_analysis/e4f-r20-watchdog-20261201/source/init_e4f.c`

事实：
- r19b/r20 设置 hung/softlockup panic 后约 22 s 复位，pstore 为空，watchdog 页全零。
- reserve5 只含 18/35 条 timestamp 0 的早期记录。
- 这说明 panic/ramoops 通道目前没有提供可用栈；但不能单独证明“logger/watchdog 被 SELinux deny 阻断”。尤其 r21 已证明至少一条 AVC 之后仍能进 reserve5。

### r21

路径：
- `/home/bruce/kernel_build/fx3_device_analysis/e4f-r21-selinux-off-20261201/FINDING.md`
- `/home/bruce/kernel_build/fx3_device_analysis/e4f-r21-selinux-off-20261201/run-20261201T044228Z/tail-parse/reserve5-log.txt`
- `/home/bruce/kernel_build/fx3_device_analysis/e4f-r21-selinux-off-20261201/MANIFEST.json`

关键日志：
- cmdline 中前置 `selinux=0` 被 kernel 列为 unknown parameter；`CONFIG_SECURITY_SELINUX_BOOTPARAM` 未启用。
- 1.840 s `init: Loading SELinux policy`。
- 1.898 s capability 行，随后：
  - `SELinux:  unknown policy capability 9`
  - `SELinux:  unknown policy capability 12`
- 1.927 s 有一条 `avc: denied { read } ... permissive=1`，pid=122 读已删除 `/dev/kmsg`。
- 没有后续 `audit type=1403/1404` policy-load 完成记录。

推论：
- AVC 只能说明 `selinux_mark_initialized()` 已经执行，因为 hooks 开始生效；不能证明 `selinux_complete_init()`、`synchronize_rcu()` 或 notify 已完成。
- 这正好把未知区间收窄到 capability 打印之后的 commit 后半段。

## 2. 5.15 policy load/commit 源码审查

### 2.1 写入口

文件：`/home/bruce/kernel_build/oneplus11_a16/kernel_platform/msm-kernel/security/selinux/selinuxfs.c`

`sel_write_load()`（约 613-669 行）流程：

1. `mutex_lock(&state->policy_mutex)`；
2. `avc_has_perm(... SECURITY__LOAD_POLICY ...)`；
3. `vmalloc(count)` + `copy_from_user()`；
4. `security_load_policy()` 解析/验证；
5. `sel_make_policy_nodes()`；
6. `selinux_policy_commit()`；
7. `audit_log(... AUDIT_MAC_POLICY_LOAD ...)`；
8. unlock + vfree。

r21 缺少第 7 步对应的 `type=1403/1404`，所以大概率死在第 6 步或其返回前后的极窄区域。

### 2.2 解析阶段

文件：`/home/bruce/kernel_build/oneplus11_a16/kernel_platform/msm-kernel/security/selinux/ss/services.c`

`security_load_policy()`（约 2294-2373 行）：

- `policydb_read()` 解析二进制 policy；
- `selinux_set_mapping()` 校验 kernel class/permission 映射；
- `policydb_load_isids()` 装载 initial SID；
- **首次 load**直接 `return 0`，不会调用 `sidtab_convert()`；
- 只有 `selinux_initialized(state)` 已为 true 的 reload 才 preserve booleans 并 `sidtab_convert()`。

因此当前首次 first-stage policy load 的主要嫌疑不在 `sidtab_convert()`。

### 2.3 commit 阶段

同文件 `selinux_policy_commit()`（约 2226-2280 行）：

1. install new policy：`rcu_assign_pointer(state->policy, newpolicy)`；
2. `security_load_policycaps()`：打印 capability；
3. 如果首次初始化：
   - `selinux_mark_initialized()`；
   - `selinux_complete_init()`；
   - `trace_android_rvh_selinux_is_initialized(state)`；
4. `synchronize_rcu()`；
5. free old policy（首 load 为 NULL）；
6. `selinux_notify_policy_change()`。

capability 打印发生在第 2 步。r21 的 AVC 证明第 3 步的 `selinux_mark_initialized()` 已执行。未知点在其后。

### 2.4 `selinux_complete_init()`

文件：`/home/bruce/kernel_build/oneplus11_a16/kernel_platform/msm-kernel/security/selinux/hooks.c`

`selinux_complete_init()`（约 7499-7505 行）调用 `iterate_supers(delayed_superblock_init, NULL)`；每个已存在 superblock 会走 `selinux_set_mnt_opts()`，随后 `sb_finish_set_opts()` 给 root inode 和 policy load 前创建的 deferred inode 补标签。

这是最可疑的位置，理由：

- first-stage 在 policy load 前已经创建/挂载大量对象：rootfs、devtmpfs、proc/sysfs/securityfs、dm/erofs mount、tmpfs 等；
- 5.15 这里要遍历全部 superblock 并补做 inode label；
- Android patch 把 `securityfs` 也纳入 genfs，且 functionfs 逻辑有 Android 特化；4.19-era vendor policy 对这些新 genfs 对象覆盖可能不完整；
- 该路径仍持有外层 `policy_mutex`，任何异常睡眠、递归锁、I/O 等待都会表现为整个 commit 不返回；
- 该路径发生在 `selinux_mark_initialized()` 之后，刚好符合“已有 AVC，但没有 load 完成 audit”。

### 2.5 `synchronize_rcu()`

第二嫌疑是 `synchronize_rcu()`：

- kernel cmdline 有 `rcupdate.rcu_expedited=1`；
- config 为 `CONFIG_PREEMPT_RCU=y`、`CONFIG_RCU_EXP_KTHREAD=y`、`CONFIG_RCU_CPU_STALL_TIMEOUT=21`；
- r19/r20 约 22 s 复位与 21 s RCU stall 时间尺度相近，但目前没有直接 RCU stall 文本证据；
- 如果某 CPU/线程在 RCU read-side critical section 中因 SELinux/audit/块 I/O 路径长期阻塞，`synchronize_rcu()` 可以卡住；
- KASAN/HW_TAGS 会放大锁与 RCU 临界区时间，但目前没有证据说明它是根因。

### 2.6 notify 阶段

`selinux_notify_policy_change()` 调：

- `avc_ss_reset()`：flush 512 个 AVC bucket，并跑 callbacks；
- `selnl_notify_policyload()`：netlink broadcast，`GFP_USER` 分配 skb；
- `selinux_status_update_policyload()`：`status_lock` mutex；
- netlabel/xfrm 通知；
- `selinux_ima_measure_state_locked()`：本配置 `CONFIG_IMA` 为 off，实际不编译该对象/为空路径。

这些位置也可能睡眠或等锁，但相比 complete_init/RCU，证据优先级略低。

## 3. 对既有假设的修正

### 3.1 “unknown policy capability 9/12 导致 hang” — 不太可能

`security_load_policycaps()` 只是打印未知 bit；未知 capability 不会自动 reject，也不会进入额外逻辑。它们说明 stock policy 比 5.15.197 upstream capability 集合更新/带 Android bit，但本身不是死锁机制。

风险在于：某些新语义 5.15 不理解，可能影响 load 后的访问控制行为；却不能解释 commit 内部不返回。

### 3.2 “4.19-era policy 不兼容导致解析死循环” — 不太可能

`policydb_read()` 已经成功到 capability 打印，说明版本、表大小、符号和 policycaps 都通过了解析。若版本/表结构不兼容，通常会在 capability 打印前失败并触发 `SELinux: failed to load policy` + init `FATAL`。

仍可能存在 class/permission 映射不完整导致的 runtime denial，但这属于 commit 完成后的行为问题，不是当前第一卡点的直接解释。

### 3.3 “logger/watchdog 被 SELinux deny 所以无证据” — 需要弱化

当前 kernel 未传 `enforcing=1`，`CONFIG_SECURITY_SELINUX_DEVELOP=y` 下默认 permissive；r21 AVC 也显示 `permissive=1`。因此 SELinux 通常不会以 denial 方式硬阻断 logger。更合理的解释是：

- commit 本身在 sleep/deadlock/RCU 等待；
- logger 没有新的 kmsg 可写，或其块 I/O/audit 路径被同一内核锁/RCU 卡住；
- 若发生硬锁/中断关闭级死锁，用户态 logger/watchdog 根本不会运行。

r21 的 AVC 能进 reserve5 很重要：它证明 post-initialize 的 kmsg→reserve5 通道并非完全失效，因此 r22 可先用 printk breadcrumb，而不必第一跳就上高风险块层 panic dumper。

## 4. 候选实验排序

### 排名 1（推荐）：r22 commit breadcrumb 内核插桩

证据价值：最高。直接回答“capability 后到底停在哪一步”。  
可行性：高。只改 `services.c`/`hooks.c` 加 `pr_info`，无行为变化。  
设备风险：低。仍是 fastboot boot 临时镜像；不改变分区、不 flash、不触碰 vbmeta/verity。  
成本：一次内核增量/全量 rebuild + 一次 boot。

为什么优先于 `selinux=0`：r21 已经把“是否 SELinux commit”基本证实；现在最缺的是 commit 内部精确位置。

### 排名 2：重建内核启用 `CONFIG_SECURITY_SELINUX_BOOTPARAM=y` 后真正 `selinux=0`

证据价值：中高。若 boot 继续，强确认 SELinux commit 是必要阻塞；若仍 hang，则推翻当前主线。  
缺点：即便成功也只给 yes/no，不给位置；并且禁用 SELinux 会改变后续 init/restorecon/enforcement 行为，可能引入第二变量。

注意：`androidboot.selinux=permissive` **不是等效替代品**。Android init 源码中该参数只决定 `SelinuxSetEnforcement()` 的最终 enforcing 状态；`LoadSelinuxPolicyAndroid()` 仍会先执行 `security_load_policy()`，失败则 `PLOG(FATAL)`。所以它不能避开 commit。

### 排名 3：加载最小/alternate policy

证据价值：中。可区分“stock policy 内容触发”与“任何 policy commit 都触发”。  
缺点：Android split policy 生成/预编译链复杂；最小 policy 会让后续系统行为完全不同，且若 hang 消失仍不知道是 capability、genfs、class mapping 还是 policy 大小因素。适合作为 r23 分流实验。

### 排名 4：`CONFIG_PSTORE_BLK` 或其他持久 panic 通道

证据价值：中。若能拿到 panic/hung stack，价值很高。  
问题：当前 `CONFIG_PSTORE_BLK` 为 off；需要重建和正确指定后端块设备/分区。它仍主要捕获 panic/oops，不保证捕获“纯睡眠死锁”。与 r19/r20 的 22 s 复位机制也未完全对应。

### 排名 5：kernel module 直接写 sdf17 的 kmsg/panic dumper

证据价值：潜在最高，但实现风险最高。  
可行性问题：

- 必须在 first-stage 早期加载并预先完成所有危险资源初始化；
- panic/hung/softlockup 上下文不能安全调用普通块层写路径；UFS/block submit 可能睡眠、分配内存、依赖中断/workqueue；
- 若死锁正发生在 block/UFS/LSM 相关锁上，dumper 可能二次死锁；
- 直接操作 `sdf17` 若偏移、flush、队列状态错误，有破坏 reserve5 证据区或设备存储栈的风险。

若以后必须做，最小安全设计应是：

1. 模块加载时按名解析并打开 `sdf17`，校验 64 MiB geometry，预分配对齐 bio/page buffer；
2. 运行期只把 kmsg/栈快照复制进内存 ring；
3. panic notifier 或 watchdog 触发时，只写 reserve5 末尾专用 1-2 个 4K页，优先使用预先构造的同步 bio，并设置严格 timeout/polling，不递归依赖 systemd/udev/userspace；
4. 不截获/修改正常 SELinux 或 block 行为；
5. 先用非 panic 的 manual trigger 在测试 boot 中验证写页，再允许 panic 路径启用。

但这不应是 r22。

### 排名 6：关闭/修改 KASAN

证据价值：低到中。KASAN 可能放大时序，但没有证据指向它。关闭它会改变大量性能/内存行为，证据解释力弱。只有当 breadcrumb 显示 RCU/锁竞争且怀疑 debug overhead 时才考虑。

## 5. 推荐 r22 精确规格

### 5.1 变更

文件补丁：

`/home/bruce/kernel_build/fx3_device_analysis/review-selinux-hang-devin-20261201/r22-selinux-commit-trace.patch`

补丁内容：

- 在 `selinux_policy_commit()` 的关键边界打印 `FX3SEL commit ...`；
- 在 `selinux_notify_policy_change()` 的每个子步骤前后打印 `FX3SEL notify ...`；
- 在 `selinux_complete_init()` 和每个 superblock 补标签前后打印 `FX3SEL complete_init ...`。

补丁已验证：

```bash
cd /home/bruce/kernel_build/oneplus11_a16/kernel_platform/msm-kernel
git apply --check /home/bruce/kernel_build/fx3_device_analysis/review-selinux-hang-devin-20261201/r22-selinux-commit-trace.patch
# 已返回 PATCH_CHECK_OK（本次离线检查）
```

### 5.2 构建/打包命令（建议）

不修改 r17 CPIO，保持 initramfs 完全同字节，保证单变量只在内核 Image：

```bash
cd /home/bruce/kernel_build/oneplus11_a16/kernel_platform/msm-kernel
git apply /home/bruce/kernel_build/fx3_device_analysis/review-selinux-hang-devin-20261201/r22-selinux-commit-trace.patch

cd /home/bruce/kernel_build/oneplus11_a16/kernel_platform
BUILD_CONFIG=msm-kernel/build.config.msm.kona ./build/build.sh -j12 2>&1 | tee /tmp/fx3-r22-kernel-build.log
```

若构建系统仍按原项目惯例需要显式输出目录，使用 PROGRESS 中已记录的等价形式：

```bash
cd /home/bruce/kernel_build/oneplus11_a16/kernel_platform
OUT_DIR=out/kona DIST_DIR=out/kona/dist \
BUILD_CONFIG=msm-kernel/build.config.msm.kona \
VARIANT=gki ./build/build.sh -j12 2>&1 | tee /tmp/fx3-r22-kernel-build.log
```

打包（路径按现有 r17/QOS 输入）：

```bash
mkdir -p /home/bruce/kernel_build/fx3_device_analysis/e4f-r22-selinux-trace-20261201/candidate
python3 /home/bruce/kernel_build/fx3_device_analysis/phase2-ufs-e4f-reserve5-20261130/tools/pack_boot.py \
  /home/bruce/kernel_build/fx3_device_analysis/e4f-r22-selinux-trace-20261201/candidate/phase2-ufs-e4f-r22.img \
  /home/bruce/kernel_build/oneplus11_a16/kernel_platform/out/kona/dist/Image \
  /home/bruce/kernel_build/fx3_device_analysis/e4f-r17-no-opreserve2-20261201/candidate/initramfs-stock-e4f-r17.cpio.gz \
  /home/bruce/kernel_build/fx3_device_analysis/phase2-ufs-qos-20261130/candidate/dtb-v3e-qos.dtb \
  "$(cat /home/bruce/kernel_build/fx3_device_analysis/e4f-r17-no-opreserve2-20261201/candidate/cmdline.txt)"
```

说明：这里故意不使用 `build_initramfs.py` 重建 CPIO，因为 r22 不应改变 wrapper/initramfs；`build_initramfs.py` 已经在 r17 CPIO 形成过程中验证过。若必须重建，也应先 byte-compare 输出与 r17 CPIO 完全一致，否则就不是单变量实验。

### 5.3 预期判别日志

#### 情形 A：停在 complete_init

最后看到类似：

```text
FX3SEL commit mark_initialized_end
FX3SEL commit complete_init_begin
FX3SEL complete_init iterate_supers_begin
FX3SEL complete_init sb_begin type=<type> id=<id>
```

但没有对应 `sb_end` / `iterate_supers_end`。

解释：某个 superblock 的 `selinux_set_mnt_opts()`/`sb_finish_set_opts()`/inode 补标签卡住。`<type>` 直接给出文件系统方向。若总是 `securityfs`/`proc`/`sysfs`/erofs 之一，可进一步做该 FS 单变量绕过或更细 inode 插桩。

#### 情形 B：停在 RCU

最后看到：

```text
FX3SEL commit complete_init_end
FX3SEL commit vendor_hook_end
FX3SEL commit synchronize_rcu_begin
```

没有 `synchronize_rcu_end`。

解释：确认 RCU grace-period 等待。下一步应启用/捕获 RCU stall 或做 CPU/task stack dump，而不是继续改 policy。

#### 情形 C：停在 notify

看到 `notify_begin` 后，最后停在这些 marker 之一：

- `notify avc_ss_reset_begin`
- `notify selnl_begin`
- `notify status_update_begin`
- `notify netlbl_begin`
- `notify xfrm_begin`
- `notify ima_begin`

解释：分别是 AVC flush/callback、netlink、status mutex、netlabel、xfrm 或 IMA 子路径。由于 `CONFIG_IMA` off，若停在 `ima_begin` 反而说明编译/配置理解有误，需要重新核对。

#### 情形 D：commit exit 但仍无 audit

看到：

```text
FX3SEL commit exit
```

但没有 `type=1403/1404` 或 second stage。

解释：问题在 `sel_write_load()` 尾部 `audit_log()`、mutex unlock/vfree、或 init 用户态紧随其后的 enforcement/restorecon；此时下一步应插桩 `sel_write_load()` 与 Android init 的 `SelinuxSetEnforcement()`。

#### 情形 E：没有任何 FX3SEL marker

解释：capability 行属于 ring 中旧记录但新 kernel 未真正替换、patch 未进 Image，或 logger/channel 在 capability 后立即失效。先核对 booted kernel version string/Image SHA，不应急于解释 SELinux。

## 6. 回退方案

1. r22 仍是 `fastboot boot` 临时镜像；不 flash boot/vendor_boot/vbmeta/userdata。
2. 保留 r18/r21 已知镜像与 reserve5 pre/post image；不要覆盖既有 capture。
3. 源码回退：

```bash
cd /home/bruce/kernel_build/oneplus11_a16/kernel_platform/msm-kernel
git apply -R /home/bruce/kernel_build/fx3_device_analysis/review-selinux-hang-devin-20261201/r22-selinux-commit-trace.patch
```

4. 若设备挂住，沿用现有流程物理 PS_HOLD 回 stock；不要做 bootloader relock、userdata wipe、slot/vbmeta/verity 修改。
5. 若 r22 输出污染 reserve5，仅在完成 pre-image 备份后按既有 reserve5 清理流程处理；不得覆盖首跑证据。

## 7. 置信度与可证伪条件

### 置信度

- “hang 在 SELinux policy commit 后半段，而不是 UFS ICC” — **高（约 0.85）**。依据：r18 清零 UFS -22 后同点复现；r21 有 capability+AVC 但无完成 audit。
- “complete_init/deferred superblock labeling 是第一嫌疑” — **中（约 0.45）**。它符合锁、对象数量和时点，但尚无直接栈。
- “synchronize_rcu 是第二嫌疑” — **中低（约 0.30）**。22 s 复位与 RCU stall 尺度相似，但缺少 RCU stall 文本。
- “unknown capability 9/12 是直接原因” — **低（约 0.10）**。源码中这些 bit 只打印，不执行额外逻辑。

### 可证伪当前主假设的证据

任一出现即应改方向：

1. r22 显示 `FX3SEL commit exit`，且 `type=1403/1404` 仍缺失但用户态继续执行到 enforcement/restorecon：说明 commit 并未卡死，问题在 audit/init 后续。
2. r22 显示完整 policy commit 和 second stage，但之后仍无 ADB：说明 SELinux 卡点已解决/只是表现之一，下一问题在 second-stage 或 USB gadget。
3. 真正启用 `selinux=0` 后仍在同一时间附近静默：说明 SELinux commit 不是必要根因，需回到内核调度/存储/内存破坏方向。
4. r22 最后 marker 在 capability 前或完全无 marker：说明镜像/patch/日志通道假设错误，先修正实验链。

## 8. 附：本次核实的配置事实

来自 `/home/bruce/kernel_build/fx3_device_analysis/dist-kernel.config`：

- `CONFIG_SECURITY_SELINUX=y`
- `# CONFIG_SECURITY_SELINUX_BOOTPARAM is not set`
- `# CONFIG_SECURITY_SELINUX_DISABLE is not set`
- `CONFIG_SECURITY_SELINUX_DEVELOP=y`
- `# CONFIG_IMA is not set`
- `CONFIG_PREEMPT=y`、`CONFIG_PREEMPT_RCU=y`
- `CONFIG_RCU_EXP_KTHREAD=y`、`CONFIG_RCU_CPU_STALL_TIMEOUT=21`
- `CONFIG_KASAN=y`、`CONFIG_KASAN_HW_TAGS=y`（不是 generic/outline；报告请求中的“generic/outline/stack”表述应以实际 config 为准）
- `CONFIG_PSTORE_RAM=y`、`CONFIG_PSTORE_CONSOLE=y`、`CONFIG_PSTORE_PMSG=y`
- `# CONFIG_PSTORE_BLK is not set`

## 9. 交付文件

- 本报告：`/home/bruce/kernel_build/fx3_device_analysis/review-selinux-hang-devin-20261201/SELINUX-HANG-DEVIN.md`
- r22 补丁：`/home/bruce/kernel_build/fx3_device_analysis/review-selinux-hang-devin-20261201/r22-selinux-commit-trace.patch`
- upstream 对照缓存：`/home/bruce/kernel_build/fx3_device_analysis/review-selinux-hang-devin-20261201/upstream/`
