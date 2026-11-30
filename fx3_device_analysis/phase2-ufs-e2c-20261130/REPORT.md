# Phase2 UFS E2/E3 只读分区头探测镜像离线构建报告

日期：2026-11-30  
任务目录：`/home/bruce/kernel_build/fx3_device_analysis/phase2-ufs-e2-20261130/`  
性质：**纯主机侧离线集成、构建和静态审计**。未执行 adb/fastboot/su/刷写/启动，未操作设备，未挂载任何分区，未做 git 提交；所有写入均限制在上述任务目录。

## 0. 结论

以已经实机枚举 UFS 的 clockfix 配置为存储/DTB基线、以 UFS firststage initramfs 和 init 为软件基线，已生成：

| 项 | 结果 |
|---|---|
| 测试镜像 | `candidate/phase2-ufs-e2.img` |
| SHA256 | `234625dbbc76b49329ff7694c5b0a33ff22e22f44b82894f59b61c8e98ebf134` |
| 大小 | 79,388,672 B |
| 静态审计 | **63/63 通过，failed=[]** |
| boot header | v2，page 4096，header_size 1660 |
| kernel | 与 clockfix 提取段字节一致，SHA256 `5e97d120678e6f38fb65c334d1e3a7866d92d9263ad7c48401ad4b8c763aebf4` |
| DTB | 与 clockfix 提取段字节一致，SHA256 `76686b73d53d0820764db9fabea657c5cf82be22fa9be2ab33d65176d200a07b` |
| cmdline | 与 clockfix 完全一致，SHA256 `91fce6a370f0f8d4cba3a7685c3db05a90fae7554498a9d4e19c3024914b1e27` |
| 模块 | 50/50 与 firststage cpio 逐字节一致 |
| ABI | 2559 个非-layout imports：0 mismatch / 0 untracked |
| init diff | 2 个插入 hunk、206 行新增、0 行删除 |
| 确定性 | audit 内二次完整 rebuild，image/cpio/gz/init/source/provenance 哈希完全一致 |

关键产物哈希：

```text
234625dbbc76b49329ff7694c5b0a33ff22e22f44b82894f59b61c8e98ebf134  candidate/phase2-ufs-e2.img
5e97d120678e6f38fb65c334d1e3a7866d92d9263ad7c48401ad4b8c763aebf4  candidate/kernel.Image
76686b73d53d0820764db9fabea657c5cf82be22fa9be2ab33d65176d200a07b  candidate/dtb-v3e-clockfix.dtb
91fce6a370f0f8d4cba3a7685c3db05a90fae7554498a9d4e19c3024914b1e27  candidate/cmdline.txt
150f2d8c06671053ab0df3224b60ab7d223b9b7c973869219c1638085ed6ef13  candidate/initramfs-kcap.cpio
0ec1934c42ed4d401a1a9181bfe93eae4b10650afbf2a9154d14db37aaa386eb  candidate/initramfs-kcap.cpio.gz
0daa27e4d0bb1ab65c7f0508de068c1eb8e9ca1b3893f6967f25582a6d9a6ef9  candidate/init_kexecfull
93ed58b6675b25811b998bdfba18dd1e8496d9b7163a8758068b90ba47ac7c89  candidate/init_kexecfull.c
```

## 1. 输入基线与单变量边界

固定输入：

- firststage 镜像 `b05aa1fd15c1e8040c946533dae900a10b178aecfde8ee346ac644d54ab89859`；
- firststage initramfs `a284878885f08ebb25ec2997c021adfa84f0011c5a7fb17baff526eb60f8a7b7`；
- firststage init 源码 `e0665c5607a7617e3df50ecc77adc4c7dbc29a1b583437ef6ac2ddc161ff07f6`；
- clockfix 镜像 `c501ac046fc191f35dcc15865d1530641ce478cf20bbbf62e3c14e34a9c9cd25`；
- clockfix DTB `76686b73d53d0820764db9fabea657c5cf82be22fa9be2ab33d65176d200a07b`。

clockfix 提取审计固定在 `candidate/evidence/clockfix-image-extract.json`：其 kernel/ramdisk 与 firststage 对应段一致，DTB 为 clockfix DTB；`candidate/evidence/clockfix-dtb-diff.json` 保留了 clockfix 相对 firststage DTB 只改两组 clocks 属性的证据。

本镜像的**唯一功能变量**是 init 中新增只读 E2/E3 分区头探测。kernel、clockfix DTB、cmdline、9 个 UFS 模块在内的 50 个模块、modules.dep、ADB/ACM、DWC3、SMMU、qnoc、kexec/stock handoff 均不改动。

## 2. 只读 E2/E3 探测实现

`candidate/init-diff-vs-firststage.patch` 只有插入、没有删除：

1. 在 `_start` 前加入 `ufs_e2_probe_one()` / `phase2_ufs_e2_probe()` helper；
2. 在既有 `phase2_ufs_probe_wait();` 后调用一次，随后仍进入原来的 `FX3UFS: end`、socinfo/icc/qnoc/DWC3/ADB/ACM 流程。

运行时行为设计：

1. 最多 10 秒轮询 `/sys/class/block/sda10/dev`；无论 OBSERVED 还是 TIMEOUT 都打印 `FX3UFS-E2: sda10_wait ... nonfatal=1`，然后继续，不阻止 ADB；
2. 对七个目标分区读取 `/sys/class/block/<name>/dev` 的 `major:minor`；
3. 用 `mknodat` 只在 initramfs `/dev` 下创建 `/dev/fx3e2-<name>` 临时块节点；
4. 以 `O_RDONLY` 打开块节点，最多读取前 8192 字节；
5. close 后用 `unlinkat` 删除临时节点；
6. 每个目标只输出一行紧凑 `FX3UFS-E2:` 摘要，包括 first16 hex、offset0 magic hex/ascii、目标 magic 期望值/实际值和 PASS/MISMATCH/UNREAD，不输出大段二进制。

该 helper 不包含 `SYS_mount`、`SYS_write`、`O_WRONLY`、`O_RDWR` 或模块加载调用。审计项 `e2_added_lines_no_block_write_or_mount` 已验证新增行不含块写/挂载原语。这里的“写”只发生在内存型 initramfs `/dev` 的目录项创建/删除；目标块设备本身仅以只读方式打开。

## 3. 目标分区、预期 magic 与判读

E1 已解析的映射为：`sda7=metadata`、`sda10=super`、`sde11=boot`、`sde16=vbmeta_system`、`sde17=vbmeta_vendor`、`sde18=vbmeta`、`sde19=dtbo`。本镜像预期如下：

| 分区 | 角色 | 检查位置 | 预期 bytes | 含义 |
|---|---|---:|---|---|
| sda7 | metadata | 1080 = 1024+56 | `53ef` | ext4 superblock magic 0xef53 的 little-endian bytes |
| sda10 | super | 4096 | `67444c61` | LP geometry magic 0x616c4467，little-endian，ASCII `gDla` |
| sde11 | boot | 0 | `414e44524f494421` | ASCII `ANDROID!` |
| sde16 | vbmeta_system | 0 | `41564230` | ASCII `AVB0` |
| sde17 | vbmeta_vendor | 0 | `41564230` | ASCII `AVB0` |
| sde18 | vbmeta | 0 | `41564230` | ASCII `AVB0` |
| sde19 | dtbo | 0 | `d7b7ab1e` | DT table magic 0xd7b7ab1e 的 on-disk byte order |

预期日志形状（数值仅示例，major/minor 以实机 sysfs 为准）：

```text
FX3UFS-E2: sda10_wait result=OBSERVED wait_limit_s=10 elapsed_max_s=<n> nonfatal=1
FX3UFS-E2: name=sda7 role=metadata major_minor=<maj>:<min> ... first16=<32hex> magic0_hex=<...> ext4_magic@1080=OK expect_hex=53ef actual_hex=53ef result=PASS readonly=1 mount=0 format=0
FX3UFS-E2: name=sda10 role=super ... lp_geometry_magic@4096=OK expect_hex=67444c61 actual_hex=67444c61 result=PASS readonly=1 mount=0 format=0
FX3UFS-E2: name=sde11 role=boot ... android_boot_magic@0=OK expect_hex=414e44524f494421 actual_hex=414e44524f494421 result=PASS readonly=1 mount=0 format=0
FX3UFS-E2: name=sde16 role=vbmeta_system ... avb_magic@0=OK expect_hex=41564230 actual_hex=41564230 result=PASS readonly=1 mount=0 format=0
```

## 4. 证伪条件

上机后应按以下规则判读，不能把 UNREAD 与内容错误混同：

1. **内容自洽 positive**：目标 magic 字段为 `OK` 且 `result=PASS`。七个目标分别 PASS 才能说明 E1 名字映射与分区头内容自洽。
2. **证伪内容映射**：节点成功打开并读足字节，但目标字段为 `MISMATCH` / `result=MISMATCH`。例如 sda10 offset4096 不是 `67444c61`，或 sde18 offset0 不是 `AVB0`。
3. **不能判定内容**：`sysfs_dev_rc<0`、`mknod_rc<0`、`open_fd<0`、`read_bytes` 过短、`SHORT_READ` 或 `UNREAD`。这表示探测通道失败或 SCSI scan 未完成，不是分区内容错误的证明。
4. **sda10 超时**：`sda10_wait result=TIMEOUT` 说明 10 秒窗口内 `/sys/class/block/sda10/dev` 尚未出现。它是非致命观测，后续 ADB 必须仍继续；不能单独断言 UFS 枚举失败，因为 clockfix 上机已证明 SCSI scan 可晚于早先 3 秒窗口。
5. **集成回归**：任何 reset/oops/panic、DWC3 不绑定、ADB/ACM 不可用、kexec/stock handoff 行为消失，均应视为本镜像集成风险并停止实验；这些行为在静态上已保留，但尚未由本任务实机验证。
6. **非目标解释**：UFSPHY/bus vote/QoS `-22` 是 clockfix 阶段已知非致命项，不应被解释为本 E2 只读探测导致。

## 5. 静态审计细节

`candidate/evidence/static-checks.json` 中 63/63 通过，重点包括：

- boot magic/header v2/page 4096/size/segment hash 全部正确；
- kernel、DTB、cmdline 与 clockfix image 提取段逐字节一致；
- clockfix ramdisk 与 firststage 输入 ramdisk 一致，确认 clockfix 的存储软件基线未变；
- 新 cpio 条目列表与 firststage 完全相同，无新增/删除/重排；
- 唯一 payload 变化是 `init`；init metadata 除文件大小字段外不变；
- 50 个模块集合与 firststage 完全一致且逐字节一致；`boot_mode.ko` 和 `dwc3-no-pullup.ko` 均不存在；
- 两份 modules.dep 完全未变；
- init diff 为 insertion-only、两个 hunk、0 删除；
- E2 helper/调用、10 秒 bounded wait、七个目标和五类 magic 字段均在源码与编译后 init binary 中存在；
- UFS 模块链仍位于 GCC 后、socinfo/icc/qnoc/DWC3 前；ADB/ACM、`ffs.adb`、ACM fallback、real pullup、60 秒窗口、SMMU 顺序和 kexec/stock tokens 均保留；
- pinned controlled/peer/UFS extra symvers 输入哈希全部匹配；50 个模块 ABI 检查 2559 个非-layout imports，0 mismatch、0 untracked，`module_layout=0x222dd63` 覆盖 50/50；
- audit 内自动执行第二次完整 build，确定性重建哈希完全一致。

ABI 明细在 `candidate/evidence/module-abi-audit.json`；50 个模块哈希在 `candidate/evidence/module-hashes.json`；cpio 单变量证据在 `candidate/evidence/cpio-diff-vs-firststage.json`；探测契约和证伪条件机读版在 `candidate/evidence/e2-probe-design.json`。

## 6. 复现

```bash
cd /home/bruce/kernel_build/fx3_device_analysis/phase2-ufs-e2-20261130
TMPDIR=$PWD/tmp python3 tools/build.py
TMPDIR=$PWD/tmp python3 tools/audit.py
sha256sum -c SHA256SUMS
```

`tools/audit.py` 会再次调用 `tools/build.py` 做确定性 rebuild 并比较关键产物哈希；成功时 `failed` 为空。

## 7. 200 字中文总结

本次仅离线构建审计，未操作设备。E2 镜像保持 clockfix 的内核、DTB、命令行、50 模块、ADB/ACM 和 kexec/stock 流程，在 init 加入只读分区头探测。运行时最多等 sda10 十秒，为七目标在 initramfs /dev 建节点，读取前 8192 字节并删除，只输出 magic 摘要。63/63 审计通过，ABI 零 mismatch，重建确定。自洽仍待验证。
