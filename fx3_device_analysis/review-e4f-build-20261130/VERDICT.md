# E4f reserve5 预启动日志器：独立实现审查裁决

日期：2026-11-30  
审查目录：`/home/bruce/kernel_build/fx3_device_analysis/review-e4f-build-20261130/`  
审查性质：**只读实现审查 + 本机离线复验**。未运行 adb/fastboot，未启动或刷写设备，未修改被审目录，未执行 Git 操作。只有本审查目录内的独立验证脚本/结果和本文件是新写入物。

## 最终裁决

**NO-GO：当前包不应进行那一次 E4f `fastboot boot` + postimage harvest 实验。**

这不是因为 boot image/CPIO 构建损坏；相反，第 1 项的镜像与内容保留验证全部通过。阻断原因是：

1. **直接块设备写入前的身份核验不足**：`/dev/sdf17` 若已存在，代码接受 `EEXIST` 后直接 open，没有用 `fstat`/`stat` 验证它是 `/proc/partitions` 中解析出的同一 major/minor 块设备。对一个会 `pwrite` 块设备的实验，这是必须先修的安全门槛。
2. **`/proc/partitions` 读取没有短读/EOF 循环**：单次最多读 4095 字节；若目标表变长或 read 提前返回，`sdf17` 可被永久漏扫。任务明确要求 short-read handling，目前未达标。
3. **没有可验收的 postimage harvest 路径**：strict pre/post diff 要求只有 `[62,64) MiB` 改变，但 stock Android/recovery 的 OPLUS reserve5 writer 会在 `0x400000` header 和一个 2 MiB slot 写尾区外数据。若实验后只能通过 stock/recovery 取盘，strict 验收在设计上不可满足；包内没有给出经审查的 no-OPLUS-writer harvest 镜像/环境及精确命令。
4. **logger 无生命周期边界**：成功启动后它仍以约 200 Hz 醒转、持续读 kmsg 并写 reserve5，没有停止条件；这会扰动被测系统、消耗 CPU/电源，并让后续写入边界归因更复杂。

在上述 1/2/3 修复并重新静态审查前，不授权设备运行。第 4 项至少要有明确运行时长/退出策略或书面接受其扰动。

## 结论表

| 审查项 | 判定 | 摘要 |
|---|---|---|
| 1. 镜像 hash/header/size、cpio payload 保留 | **PASS** | 镜像 hash/size/header、嵌入 kernel/ramdisk/DTB/cmdline、`/init.stock`、wrapper、fstab、4 个 AVB 条目、50 个模块均独立复核一致。 |
| 2. wrapper/PID1/exec/syscall 合同 | **PASS（核心合同）/ 有非阻断缺陷** | 不预载模块、不 mount `/proc`/`/sys`、创建节点、单 logger、argv0/env/exec/PID1 不返回均符合；raw syscall 号正确。缺点：parent 对同步 pipe read 和 marker write 的 EINTR/短写处理不完整；pipe 失败时不保证 reader 先开；fd0/1/2 低位分配需在 runbook 中知晓。 |
| 3. logger/kmsg/sdf17/落盘格式 | **FAIL** | 核心格式和大部分 kmsg 错误处理存在，但有块设备身份未核验、`/proc/partitions` 短读缺失、无限生命周期、loss 记账边界等实质问题。 |
| 4. host parser 与 diff 工具 | **PASS（有解析器局限）** | 两项 self-test 通过；独立边界测试证明尾区外变化被拒绝、尾区内含旧 63 MiB 文本变化被接受。parser 能处理 ring wrap/seq gap/CRC/commit，但不校验 header head/blocks_written 一致性，顶层 CLI 不直接显示 lost。 |
| 5. 运行验收规程 | **FAIL** | 被审包只有工具用法，没有完整、精确、可执行的 pre/post/harvest/PASS-PARTIAL-FAIL 规程；尤其缺少 no-writer harvest provenance。本文第 5 节给出最低要求，但它不是对已交付规程的通过证明。 |
| 6. 残余风险与 GO/NO-GO | **FAIL / NO-GO** | userspace logger 不 panic/hang/watchdog-safe、pre-UFS 无持久通道、尾区所有权未完全证明、stock `/dev` 重建与 switch_root 生命周期均有残余风险；加上上述 must-fix，当前不得启动。 |

---

## 1. 镜像、boot header 与 CPIO 独立复核：**PASS**

独立脚本：`/home/bruce/kernel_build/fx3_device_analysis/review-e4f-build-20261130/independent_verify.py`  
机器可读结果：`/home/bruce/kernel_build/fx3_device_analysis/review-e4f-build-20261130/artifact-verify.json`

### 1.1 镜像与 boot header

复核值：

- image：`candidate/phase2-ufs-e4f.img`
- size：**53,628,928 bytes**
- SHA256：**`3b5fb7e411eed88cf745ef7df557896476424443a1973e7d5f3b511a8e7b44f8`**
- magic：`ANDROID!`
- header_version：2
- header_size：1660
- page_size：4096
- kernel_addr：`0x8000`
- ramdisk_addr：`0x01000000`
- tags_addr：`0x100`
- dtb_addr：`0x1f00000`
- os_version raw：`0x180001a7`
- recovery_dtbo_size：0；second_size：0
- computed payload end：53,628,928，和文件 size 完全一致；header padding 无非零字节。

嵌入组件：

| 组件 | offset/end | size | SHA256 / 比对 |
|---|---:|---:|---|
| kernel | 4096–41880064 | 41,875,968 | `5e97d120678e6f38fb65c334d1e3a7866d92d9263ad7c48401ad4b8c763aebf4`，与 E4 input 完全一致 |
| ramdisk gzip | 41881600–53049705 | 11,168,105 | `6b347e84d58a8fa3ebee5dea2e0f74447ea275073e46c5b5f8c9021886efbafa`，与候选 `.cpio.gz` 完全一致 |
| dtb | 53051392–53624975 | 573,583 | `76686b73d53d0820764db9fabea657c5cf82be22fa9be2ab33d65176d200a07b`，与 E4 input 完全一致 |

cmdline 逻辑字节长度 824，SHA256 `638796b8b985e0ca3b4104c1fbf7384ce730899159dfa42f90f2019ad6cfc4a5`，与 E4 `cmdline.txt` 一致。gzip mtime 为 0；解压后 CPIO size 38,691,012，SHA256 `5e7d544330ab38c348e1ec39e7d63032e767791babcc46a177e941e045347050`。

### 1.2 CPIO 保留性

独立 newc 解析结果：

- `/init.stock` 恰好 1 项；payload size 2,263,824，SHA256 **`8773fd85c7cabc2172622a4afb8b4a7bc99da604c7338abf75bd33ce54b51285`**，等于任务给定值。
- 新 `/init` 恰好 1 项；payload size 18,216，SHA256 `cef4efb2437b4a15f6c564e524759ab0c6d4ec6a1949e03e5964f3b6d95bdde8`，与 `candidate/init` 文件 byte-identical。
- stock archive 经“`init` 改名 `init.stock`、追加新 `init`”变换后的名称/payload/mode/ino 列表与新 archive 删除 wrapper 后的列表完全一致。
- `fstab.qcom` SHA256 `00fd600f86112220346fbb3b68002143aba752e24f60c2abf0e987337fb395d6`；`oplus.fstab` SHA256 `e971c3c2ca930d39398b3caf3748720451e81af8666458360878a0964d3c9c57`；二者 payload 和 metadata 均未变。
- 4 个 AVB 条目均不变：`avb`（目录）、`avb/q-gsi.avbpubkey`、`avb/r-gsi.avbpubkey`、`avb/s-gsi.avbpubkey`。
- `.ko` 模块数 **50**；50/50 payload 一致，50/50 metadata 一致。模块名+哈希聚合值 `96ab5239d52e935dd0a4998c9c7652494b99e112fcec2667a481518d95ce9fc7`（聚合仅作本审查 fingerprint）。

### 1.3 preimage 事实修正

preimage SHA256/size 复核正确：`2f07fb4ead8ca0cddac32462885844c3a4815465c9ae1cdc8003502a6f5a4449`，67,108,864 bytes。

但“62 MiB zero”的表述必须精确化：**不是 `[0,62 MiB)` 全零**。前 62 MiB 内有 stock reserve5 slot 数据。准确事实是：

- `[62 MiB,63 MiB)` 全零，SHA256 `30e14955ebf1352266dc2ff8067e68104607e750abb9d3b36582b8af909fcb58`；
- `[63 MiB,64 MiB)` 只有 394 个非零字节，位于绝对 offset `0x03f00000` 起始的同一个 4 KiB block；
- 文本为旧 `FX3_515_RESERVE5_PROBE ... PWRITE_RET 4096`，首个 NUL 前长度 394，其后全零；
- 该旧文本位于 E4f 允许写区 `[62,64) MiB` 内，可在新实验中被覆盖；不能作为新 run 成功证据。

## 2. wrapper / PID1 / syscall 审查：**核心合同 PASS，错误处理有缺陷**

源码：`/home/bruce/kernel_build/fx3_device_analysis/phase2-ufs-e4f-reserve5-20261130/source/init_e4f.c`  
二进制：`candidate/init`，SHA256 `cef4efb2437b4a15f6c564e524759ab0c6d4ec6a1949e03e5964f3b6d95bdde8`。

我使用同一 clang r450784e、同一 flags 在本审查目录重编译，输出 SHA256 与候选二进制完全相同（`cmp` 也为 0）。因此对 C 源码的逐行结论可传递到该 ELF。ELF 为 AArch64 static executable，无 `PT_INTERP`，entry `0x2018c0`。

### 2.1 符合项

- 无 `finit_module`/`init_module`/module preload 字符串或 syscall 定义；无 mount/umount syscall；无 `/proc/sys` 使用。
- `_start` 创建 `/dev/kmsg`(1:11)、`/dev/console`(5:1)、`/dev/null`(1:3)：source lines 868–874、928–930。
- 只用一次 `clone(SIGCHLD,0,0,0,0)` 创建 logger：line 939；`pid<0` 时仍继续写 marker 并 exec：lines 968–978。
- child 在 parent exec 前以 `O_RDONLY|O_NONBLOCK` open `/dev/kmsg`，正常路径通过 pipe 同步：lines 851–863、948–957。
- parent 写入 `FX3E4: LOGGER_ARMED\n` 与 `FX3E4: EXEC_STOCK_INIT\n`：lines 970–971。
- exec 参数准确：`execve("/init.stock", argv={"/init",NULL}, envp={"PATH=/sbin:/system/bin",NULL})`：lines 974–978。
- exec 失败后 reopen `/dev/kmsg` 记录 `EXEC_FAIL`，随后永久循环；没有普通 return 路径，因此 wrapper 不会以 PID1 返回：lines 980–986。
- 源码没有读写 fd 0/1/2 的 stdout/stderr 语义使用。

raw syscall 号与 asm-generic/AArch64 对照全部正确：

| syscall | 号 | 源码用途/签名核对 |
|---|---:|---|
| ioctl | 29 | `fd, BLKGETSIZE64, &bytes` |
| mknodat | 33 | `AT_FDCWD,path,mode,dev` |
| openat | 56 | `AT_FDCWD,path,flags,mode` |
| close | 57 | `fd` |
| pipe2 | 59 | `pipefd,flags`；额外寄存器为零无害 |
| read/write | 63/64 | `fd,buf,len` |
| pwrite64 | 68 | `fd,buf,4096,off`，AArch64 为 4 参 64-bit pos |
| fsync | 82 | `fd` |
| nanosleep | 101 | `req,rem` |
| clock_gettime | 113 | `CLOCK_MONOTONIC,&ts` |
| getpid | 172 | 多传 x0=0 无害 |
| clone | 220 | flags=SIGCHLD，其余参数全 0，因此 arm64 参数顺序差异无影响 |
| execve | 221 | `path,argv,envp` |

### 2.2 缺陷/注意事项

1. parent 对同步 pipe 只做一次 `read(...,1)`，不处理 `EINTR`；pipe 创建失败时没有同步保证。正常小概率路径外，“reader 在 exec 前打开”不是无条件硬保证（lines 934、948–957）。
2. `LOGGER_ARMED`/`EXEC_STOCK_INIT` 的 `write()` 返回值被忽略，未处理 EINTR/短写（lines 876–881、970–971）。`/dev/kmsg` 写入通常全量或失败，但合同没有证明。
3. stock archive 原本没有 `/dev/console` 节点；kernel `console_on_rootfs()` 可能无法给 PID1 fd0/1/2。wrapper 首个 open 因此可能占用 fd0、pipe 占用 fd1/2。代码没有把它们当 stdio 写，并在 parent 中关闭，但这属于必须在 runbook 中明确的低位 fd 生命周期事实。
4. fork 失败仍 exec 符合要求，但此时没有持久 `FORK_FAIL` 通道，只能写 volatile kmsg；这必须在验收分类中视为无持久证据，而不是“logger 正常”。

上述缺陷本身不是本次 NO-GO 的第一阻断，但应一并修复或书面接受。

## 3. logger / reserve5 写入审查：**FAIL**

### 3.1 符合项

- RAM ring 为 `2048 * 2048 = 4 MiB`，满足 >=2 MiB：lines 41–45。
- 记录保存 seq/flags/len/data；内存槽为 seq+len+flags+payload：lines 66–71、327–344。
- `/dev/kmsg` reader 使用 `O_RDONLY|O_NONBLOCK`；EAGAIN 退出本轮、EINTR 继续、EPIPE 记录并重置 seq 跟踪、seq gap 记录 gap：lines 454–507。
- raw `/dev/kmsg` header 被原样保存，因此 continuation flag 不丢；大于内存槽的记录截断并置 `RECF_TRUNCATED`。
- `BLKGETSIZE64 >= 64 MiB` 才打开持久通道：lines 798–813。
- 写 offset 仅为 header `62 MiB` 和数据块 `62 MiB + 4096 + index*4096`，`index=0..510`；最大 end 恰好 64 MiB：lines 46–52、659–697。
- 每次块/header 都以 4096 字节对齐 pwrite，随后 fsync；短写/EINTR 有重试和事件：lines 605–626、659–697。
- header magic `FX3E4LG1`、block magic `FX3BLK01`、CRC、commit、write seq、boot_magic 字段与 host parser struct 一致：lines 590–603、628–646。
- 首次 open 后 `disk_next_seq=oldest_valid_seq()`，会先写 RAM backlog，再持续写 live records：lines 740–773、810–813。
- pre-UFS 失败没有持久通道是架构事实，报告没有隐瞒。

### 3.2 必须修复的问题

1. **MUST-FIX：块设备身份核验不足。** line 790 对 `mknodat("/dev/sdf17", ..., dev)` 的 `EEXIST` 直接接受，line 793 立即 open。没有 `fstat`/`statx` 验证 existing node 的 mode、rdev major/minor 是否等于 `/proc/partitions` 解析值，也没有校验它是 block device。若节点被 stock/ueventd 正确创建则通常安全，但当前代码没有证明；对直接写块设备的实验这不能接受。
2. **MUST-FIX：`/proc/partitions` 单次短读。** `scan_sdf17()` 只调用一次 `read(fd,buf,4095)`，随后 NUL 终止并解析；没有循环到 EOF、没有扩容、没有区分完整表和截断表：lines 547–568。即使当前设备早期表可能小于 4 KiB，任务明确要求 short-read handling，且一旦遗漏 `sdf17` 就完全没有持久通道。
3. **MUST-FIX/至少需书面风险接受：logger 永不退出。** 主循环 lines 823–848 无停止条件；无日志时 `nsleep_ms(5)`，约 200 Hz 醒转。成功进入 Android 后仍持续读 kmsg、写/覆盖 tail、消耗 CPU/电源并影响后续归因。
4. **应修：child 的 root/cwd 与 stock switch_root 后环境分叉。** clone 未带 `CLONE_FS`，stock first-stage `SwitchRoot/chroot` 后 child 不跟随新 root；若此时尚未发现/open sdf17，后续 `/proc/partitions` 路径解析可能失效。正常预期是 UFS/分区在 switch_root 前出现，但“晚出现”路径没有保证。
5. **应修：loss 记账边界。** memring 覆写时用 `disk_next_seq` 判断是否已持久化，但 `disk_next_seq` 在记录进入尚未 fsync 的当前 block 时就前进；覆写这类“已装块未落盘”记录可能不计 lost。重启窗口内会低估丢失。
6. **应修：无限 busy-poll。** 即使保留 long-running logger，也应使用 `poll`/更大 backoff，并在 backlog 落盘或 boot milestone 后降频/退出。

### 3.3 非实现 bug 的架构边界

userspace logger 依赖调度、文件系统/块层和 fsync；panic、hard hang、watchdog、UFS bus hang、硬复位前最后一段日志均无法保证落盘。该边界不能通过本 wrapper 修复，只能影响验收解释：无 tail 数据永远不等于 stock init 无错误。

## 4. host parser / diff 工具复核：**PASS，有局限**

### 4.1 parser

工具：`/home/bruce/kernel_build/fx3_device_analysis/phase2-ufs-e4f-reserve5-20261130/tools/parse_reserve5_log.py`

本审查运行 `--self-test`，rc=0，6/6 通过：`synthetic_valid`、`synthetic_crc_commit`、`seq_gap_detected`、`corrupt_payload_detected`、`corrupt_header_crc_detected`、`bad_commit_detected`。输出保存于 `parser-selftest.out`。

对实际 preimage 运行 parser，rc=1，正确判定无有效 `FX3E4LG1`：错误包括 bad header magic、unsupported version 0、bad block_size 0、bad block_count 0、header crc mismatch。输出在 `preimage-parse.stdout`。

额外独立合成测试（`parser-extra-results.json`）：

- wrap 后 slot 顺序可重建：seq 4–514 连续，valid=true；
- block 内 non-monotonic seq 被报告；
- 局限：篡改 header head 为不一致值并重算 CRC 后仍 valid=true，即 parser 不校验 head/blocks_written/slot 一致性；
- lost 只在 report 的 `header.lost` 嵌套字段中，顶层 CLI 摘要不直接显示。验收脚本必须读取完整 JSON，而不能只看 CLI 摘要。

### 4.2 diff 工具

工具：`/home/bruce/kernel_build/fx3_device_analysis/phase2-ufs-e4f-reserve5-20261130/tools/check_reserve5_diff.py`

`--self-test` rc=0；两项均通过。独立边界测试（`diff-boundary-results.json`）：

| 测试 | rc | valid | 结论 |
|---|---:|---|---|
| 复制实际 preimage，仅 tail 内覆盖旧 63 MiB 文本并写测试字节 | 0 | true | tail-only 变化被允许；tail_change_bytes=406 |
| 改动 offset `62 MiB - 1` | 1 | false | 尾区外变化被拒绝 |
| 改动 offset 0 | 1 | false | 尾区外变化被拒绝 |
| 改动 offset `64 MiB - 1` | 0 | true | 尾区最后一个 byte 仍属允许范围 |

因此“旧 63 MiB 实验文本在允许区间内、可被覆盖”这一点成立；同时 out-of-range rejection 已验证。

## 5. 最低运行验收规程：**当前交付 FAIL；以下为必须补齐的规程**

被审包没有完整设备运行验收规程。以下命令只是审查建议的最低形式，**本审查没有执行其中任何 adb/fastboot 命令**。`SER` 必须由运行者现场确认；取 pre/post 的环境必须证明不含 OPLUS reserve5 writer。

### 5.1 只读 pre/post capture 命令形态

preimage：

```bash
SER=<confirmed-serial>
adb -s "$SER" exec-out su -c 'dd if=/dev/block/sdf17 bs=4096 count=16384 iflag=fullblock 2>/dev/null' \
  > oplusreserve5-pre.img
stat -c '%s' oplusreserve5-pre.img   # 必须精确为 67108864
sha256sum oplusreserve5-pre.img
```

postimage（必须来自同一几何/同一身份验证后的 no-writer harvest 环境）：

```bash
adb -s "$SER" exec-out su -c 'dd if=/dev/block/sdf17 bs=4096 count=16384 iflag=fullblock 2>/dev/null' \
  > oplusreserve5-post.img
stat -c '%s' oplusreserve5-post.img  # 必须精确为 67108864
sha256sum oplusreserve5-post.img
```

64 MiB = 67,108,864 bytes = `16384 * 4096`。若 harvest 环境 shell 不支持上述 `dd` 参数，必须记录实际命令并证明输出仍精确 67,108,864 bytes；不得用设备端临时文件替代 host 直读，除非单独审查。

离线校验：

```bash
python3 tools/check_reserve5_diff.py oplusreserve5-pre.img oplusreserve5-post.img \
  -o reserve5-diff.json
python3 tools/parse_reserve5_log.py oplusreserve5-post.img \
  -o reserve5-post-parse
sha256sum oplusreserve5-pre.img oplusreserve5-post.img > reserve5-sha256sums.txt
```

还必须保存：capture 命令、stdout/stderr/exit status、serial/model/build/boot_id/时间、harvest 镜像或环境 hash/provenance、tail 2 MiB 副本及其 SHA256、parser stdout、`reserve5-parse-report.json`、`reserve5-records.jsonl`、`reserve5-log.txt`。

**关键限制：**若 postimage 是在 stock Android/recovery 中取得，stock boot 的 OPLUS writer 预期已写 `0x400000` header 和一个 2 MiB slot；strict“只有 `[62,64)` 改变”必然失败。因此必须有 E4f 内捕获或经审查 no-OPLUS-writer read-only harvest 环境，否则不得启动实验。

### 5.2 PASS / PARTIAL / FAIL 分类

| 场景 | 判定 |
|---|---|
| pre/post size/hash/命令/环境证据缺失，size 不是 67,108,864 | **FAIL / 证据无效** |
| `check_reserve5_diff.py` rc!=0 或 `valid=false` 或 `outside_tail_identical=false` | **FAIL / 安全验收失败**。即便是已知 stock writer 造成，也不满足本实验 strict 验收。 |
| 区外一致、tail 完全未变 | 安全边界 **PASS**，诊断为 **PARTIAL/INCONCLUSIVE：无持久通道**。不得推断 stock init 无错误。 |
| 区外一致、tail 改变但无 valid `FX3E4LG1`/CRC/commit | 安全边界 **PASS**，诊断 **FAIL**（logger/format/harvest 或污染失败）。 |
| 区外一致、parser valid、boot_magic 一致、含 `LOGGER_READY`+`RESV5_OPEN_OK` 且可用 records | 安全边界 **PASS**，持久通道 **PASS**；stock init 诊断再按 log matrix 判读。 |
| parser valid 但存在 seq gap/lost/truncated | **PARTIAL**：可解读已保存区间，缺失区间不得补推断。 |
| 无 reserve5 data | **PARTIAL/INCONCLUSIVE**，不是 stock PASS，也不是 stock FAIL。 |
| `SDF17_TIMEOUT` | 若被持久化，说明 logger 至少活到 timeout 且 sdf17 通道未建立；诊断为 **PARTIAL/INCONCLUSIVE** 的观测失败，不是被测 stock stage 的直接 FAIL。短 ~28 s reset 中根本不期待出现 120 s timeout。 |
| logger open/pwrite/fsync/geometry error | 若错误本身被持久化，logger 通道为 **FAIL/PARTIAL**（按是否还有有效日志）；不能把被测 stock init 因此判 PASS/FAIL。 |
| stock init 在 UFS/sdf17 出现前 reset | **PARTIAL/INCONCLUSIVE：pre-UFS failure 无持久通道**；这是该方案的架构盲区。 |
| 只见到 pre 中已有且 byte-identical 的 `FX3_515_RESERVE5_PROBE` | **非本 run 证据**；若被覆盖且 diff 仅限 tail，则说明写区覆盖发生，但必须由 `FX3E4LG1`/CRC/boot_magic 证明新记录。 |

## 6. 残余风险、must-fix 与最终许可

### 6.1 残余风险

1. userspace logger 不是 panic/hang/watchdog/硬复位安全 writer；最后 tail 可能永远在 RAM ring 或未 fsync block 中。
2. `[62,64) MiB` 与已知 OPLUS UEFI/kernel_log 区不重叠，且 preimage 提供强负证据；但完整专有 UEFI/userspace 所有权仍未证明。
3. stock init 会重建 `/dev`、移动/切换 mount root；logger 的已 open `/dev/kmsg` fd 可存活，但 late `/proc` 路径发现和 child root 生命周期仍有边界。
4. fork 失败、pipe 失败、早期 exec 失败均没有可靠持久通道。
5. pre-UFS failure 是结构性盲区。
6. 旧 63 MiB 文本在允许写区内；任何 naive strings 搜索都可能误归因。
7. logger long-running、非独占 open 与潜在其他 writer 的并发所有权没有形式化保证。

### 6.2 Must-fix（重审前必须完成）

1. 对 existing `/dev/sdf17` 做 `fstat`/`statx` 核验：block type、major/minor 与 `/proc/partitions` 完全一致；不一致则禁止 open/write。
2. `/proc/partitions` 循环 read 到 EOF 或使用足够动态缓冲，显式处理短读/EINTR/解析截断。
3. 交付精确 runbook + no-OPLUS-writer harvest provenance；否则 strict postimage diff 无可行路径。
4. 为 logger 增加生命周期边界（例如启动里程碑后退出、最长运行时间、落盘 backlog 后低功耗 poll）或把无限运行作为显式实验变量重新审查。

### 6.3 Should-fix（强烈建议）

- parent sync pipe read 处理 EINTR；marker write 检查短写/错误。
- 用 `poll` 替代固定 5 ms busy loop；至少在无数据时 backoff。
- 修正 memring/disk lost 记账边界。
- parser 校验 header head/blocks_written/write_seq 一致性，并在顶层摘要显示 `lost`、error event counts。
- boot_magic 之外加入 image hash/build id 字段或 header extension，强化跨 boot 归因。

### 6.4 最终许可

**NO-GO。** 在上述 must-fix 完成、离线重建哈希变化重新记录、独立复审通过、且运行者证明 postimage harvest 不引入 stock/OPLUS writer 的尾区外写入之前，不得进行一次 E4f `fastboot boot` + postimage harvest。当前镜像只能视为静态构建合格、设备运行未批准的候选物。
