# Find X3 E2c U-lite 单页写探针

日期：2026-12-01。范围仅为离线构建、静态审计和主机 fake 测试。本候选没有启动，也没有访问手机、ADB、fastboot 或 EDL；本交付不授权设备运行，不修改已有 E2c/E2c-U 候选，不提交 Git。

## 状态与哈希

| 项目 | SHA-256 / 值 | 证据状态 |
|---|---|---|
| U-lite 启动镜像 `candidate/phase2-ufs-u-lite.img` | `9714a9edb22e04f8946d10db90d8daa6318434eaeccb5756d9b9aabc482fb2ed` | **PROVEN**：本地构建产物哈希 |
| pinned E2c 输入镜像 | `48ea0ccb5564e572c5438b8dbcd11c3ef3d248a416c5e0a3c2e5f3c1d5be156f` | **PROVEN**：输入文件哈希与构建 pin 相符 |
| 当前 stock reserve5 preimage，67,108,864 B | `582c8d1121fb83de0c632619e6c13527214b579d7c20437ad66ea2a1151c66f8` | **OBSERVED**：保存的同 boot 捕获文件；本任务只读取了该文件 |
| 旧页 `0x03fff000`，4,096 B | `ad7facb2586fc6e966c004d7d1d16b024f5805ff7cb47c7a85dabd8b48892ca7` | **PROVEN**：等于上述捕获文件对应的 4,096 字节切片 |
| 新页，4,096 B | `c37a47aad11d241bee36438e9c56d8b39d09fa0b16d026dbe5771383b49b35b7` | **PROVEN**：按预注册 nonce、counter 1 和 preimage SHA-256 生成 |
| 预期合成 postimage | `d0f454954edabd4df59933df4fffacf8f0e5839228cfdc4a0eb7983cb1b38cf9` | **PROVEN**：主机按“preimage 仅替换目标页”计算；不是设备 post-capture |

写入边界固定为分区内 `[0x03fff000, 0x04000000)`，仅一个 4,096 字节页。运行时从 uevent/sysfs 动态读取 major/minor 并核验分区身份与容量、按该 dev_t 在 initramfs `/dev` 创建临时块节点、打开该节点 并用 `fstat` 比对 dev_t、读回旧页并逐字节匹配，然后仅调用一次 `pwrite64`；要求返回 4,096，随后 `fsync`、关闭、以只读方式重开，再读回并逐字节比较新页。成功和失败都经 `adb_run` 先发送一行结果，再直接调用 `reboot(LINUX_REBOOT_CMD_RESTART)`；不会继续到 kexec 或 `phase2-exit`。

构建树在 `build/e2c-reference/` 保存了原 E2c `REBUILD.md`、`tools/build.py`、`tools/audit.py`。`build/provenance.json` 还记录并验证 firststage/clockfix 上游 pins：firststage image `b05aa1fd…89859`、initramfs `a2848788…a7b7`、init 源码 `e0665c56…7f6`、clockfix image `c501ac04…9cd25`、clockfix DTB `76686b73…0a07b`。构建使用已 pin 的 E2c CPIO、kernel、DTB、cmdline 和 `48ea0c…e156f` 镜像作为输入。

## 已证实 / 未证实

- **OBSERVED**：输入记录给出的 5.15 E2c 身份为 `sdf17`、`PARTN=17`、`PARTNAME=opporeserve5`、dev `259:30`、父盘 `sdf` dev `8:80`、start `586248`、size `131072` 个 512-byte sectors、logical block size `4096`、DISKSEQ `38`。这些是既有记录，不是本候选启动时的实时观测。
- **PROVEN（静态）**：新 init 保留 E2c 的 kernel、DTB、cmdline 和 initramfs 条目顺序；CPIO 只改 `init` 内容。新增探针代码只有一个块设备写系统调用点，目标路径、长度和偏移固定。代码不含 mount、format 或第二写入路径。详情见 `results/static-audit.json`。
- **PROVEN（主机模型）**：10 个 fake/static 测试通过。身份字段错误、旧页过期、preimage pin 不符时零次 pwrite；短写、EIO、fsync 错误、readback 不匹配不重试。正确模型路径记录一次 4,096 字节 pwrite 和一次 reboot。
- **已观察（run2）**：设备实际启动、UFS 写入、fsync、只读回读和重启后页面持久性均通过；见下方运行结果。串口未捕获，ADB 输出与 stock 回读是证据。
- **明确不做**：探针运行时不计算完整 64 MiB preimage SHA-256；不读取/解析 GPT 扇区，不验证 GPT CRC/GUID。preimage SHA-256 仅在离线生成候选页时绑定，并写入页头；运行时只核对目标 4 KiB 旧页。候选也不是完整 U 实现。
- **未绑定字段**：代码不检查 boot_id 或 DISKSEQ，也不在 sysfs 检查后重新枚举磁盘。记录中的 DISKSEQ 38 不等于候选运行时证明。未来运行的操作者仍须独立确认本次启动与捕获的一致性。

## 一次性授权与运行单

本文件是预案，不是授权。未来授权须单独记录并逐项填写；缺一项就不执行：

```text
候选镜像 SHA-256: 9714a9edb22e04f8946d10db90d8daa6318434eaeccb5756d9b9aabc482fb2ed
设备 serial / 型号 / SoC / slot / build: ______________________________
本次启动 boot_id: __________________  操作者与现场恢复人: ______________
同 boot 只读 pre-capture 文件及 SHA-256: _______________________________
同 boot sdf17 identity/geometry 记录: _________________________________
授权范围: 最多一次启动、最多一次 4096-byte pwrite，offset=0x03fff000
授权人 / 时间 / STOP gate 复核: ______________________________________
```

**ASSUMED / 待未来操作者现场核验**：实际设备仍是 Find X3 / E2c 目标；本次 sysfs 值与保存的身份一致；精确候选 hash 已获批准；现场人员能在挂起时执行物理断电重启。现有工作未授权，也未解除任何既有 STOP 门。

### 运行前捕获

1. 经单独授权后，用 `adb devices -l` 识别唯一授权 serial，并核实型号、SoC、slot、build；多设备或身份不清时停止。保存原始输出。候选不应被当作身份探测镜像。
2. 在启动候选的同一 boot 中，通过**已单独审查且只读的 64 MiB 捕获通道**读取完整 `/dev/block/sdf17` 到主机文件。要求长度恰为 `67108864`，计算 SHA-256，并保存开始/结束时间、boot_id、设备 serial、完整 uevent、sysfs start/size、父子 dev_t、logical block size、节点 `st_rdev`。读取内容必须与被批准的 preimage 哈希相符。
3. 当前 E2c custom ADB 只有小型 shell builtins，没有 `push` / `sync` / 64 MiB binary stream；`cat` 响应也有长度上限。因此本目录没有提供上述完整捕获通道。若现场没有另一个已审查的只读通道，**不得运行 `uprobe`**。不能用旧 boot 的现有捕获冒充本次 same-boot pre-capture。
4. 保存候选镜像文件哈希、page descriptor、旧页哈希和新页哈希。确认主机页 descriptor 的 preimage SHA-256、nonce 注册及 counter 1 均匹配本授权单。检查设备上 `/sys/class/block/sdf17/uevent`、`dev`、`partition`、`start`、`size`、父盘 `dev` 和 `queue/logical_block_size`；运行时代码还会再次执行固定字段检查。

### 唯一写命令与运行后捕获

经授权后只执行一次：

```sh
adb -s '<已批准serial>' shell uprobe
```

保存未经编辑的 ADB stdout/stderr、候选启动串口/kmsg、退出状态和时间。有效结果仅有一行 `UPROBE_OK` 或 `UPROBE_FAIL reason=...`。不要重试命令；`UPROBE_OK` 表示本次进程内一次 pwrite 返回 4,096、fsync 成功、只读重开并读回的新页匹配，然后才发起直接重启。它不表示 full-image post-capture 或 U 接受。

探针在读回后立即重启，所以完整 post-capture 若发生在之后，属于**重启后的新 boot**。把它单独标为 post-reboot capture，记录新的 boot_id、长度、哈希，并与本次 preimage 比较；不得把不同 boot 的两次完整镜像声称为 same-boot 前后证据。same-boot 的页后读回证据来自 `UPROBE_OK` 对应的内核路径和日志。若需要外部同 boot 完整 post-capture，必须另行设计并审查一个能在该进程重启前导出数据的机制；本候选没有该机制。

## 零写中止条件

下列任一项不匹配或不可读取，目标页写入不得发生：`DEVTYPE`、PARTN、PARTNAME、MAJOR/MINOR、子节点 `dev` / `partition`、`start`、`size`、父盘路径/dev、logical block size、`fstat` 类型或 `st_rdev`、`BLKGETSIZE64`、旧页长度或旧页内容。代码在成功写入前的错误返回均不重试；`UPROBE_STALE` 表示旧页不等于嵌入页。

写调用发生后出现短写/EIO、fsync 失败、close/reopen/fstat/readback 失败或内容不符，均为失败并直接重启；不补写、不重试、不格式化、不挂载、不执行 phase2-exit。失败结果不能证明页面未被部分改变，必须保留原始记录并保持 STOP，之后先审查证据和恢复方案。

若串口/ADB 不返回、设备卡住或直接重启未完成：现场恢复人按已授权步骤**物理断电再上电**；不要再次启动本候选，不要重新发 `uprobe`。保留挂起前所有原始捕获、日志和屏幕/串口记录，先离线检查分区与 boot 状态，再申请新的明确授权。

## 复核命令（主机离线）

```sh
python3 fx3_device_analysis/u-lite-write-20261201/tools/audit_candidate.py
python3 -m unittest discover -s fx3_device_analysis/u-lite-write-20261201/tests -v
sha256sum fx3_device_analysis/u-lite-write-20261201/candidate/phase2-ufs-u-lite.img
```

这些命令检查文件与 fake/static 逻辑，不访问设备，也不能授权或替代真实设备验证。

## 2026-12-01 设备运行结果（两次尝试）

### run-20261201T020142Z（零写失败）

- 候选：`4f6269…`（动态 dev_t 之前的版本）。
- 自定义 ADB 返回 `UPROBE_FAIL reason=open_rw`；**没有执行 pwrite**。
- 原因：5.15 custom init 没有 `/dev/block/sdf17` 节点，直接 open 失败。
- 设备自动回到 stock；该失败证明 open 失败路径零写。

### run2-20261201T020435Z（成功）

修复：按 uevent/sysfs 动态 major/minor 在 initramfs `/dev` 创建临时块节点
`/dev/fx3uprobe`，fstat 校验 dev_t 后再单次 pwrite；镜像
`9714a9edb22e04f8946d10db90d8daa6318434eaeccb5756d9b9aabc482fb2ed`。

- 自定义 ADB 返回 **`UPROBE_OK`**；随后直接 reboot。
- stock 已恢复，新 boot_id `9d3ddea0-a069-4da3-a20b-faa2590017c9`。
- stock 回读目标页 `0x03fff000` = `c37a47aad11d241bee36438e9c56d8b39d09fa0b16d026dbe5771383b49b35b7`，
  与嵌入新页完全一致。
- post stock 全盘 SHA-256 `4239df67a33afbcd1caf3408f81f1b30073f76658a80009cb7255bdb11636efd`。
- `[62,64) MiB` tail：除目标末页外逐字节相同；tail 变化仅 50 字节（新页头/非零字段）。
- 页面头核对：magic `FX3UFSU1`、nonce `45df…c613`、preimage 前缀
  `582c8d1121fb83de0c632619e6c13527`、offset `0x3fff000`、CRC `5f31b2f2`。
- STOP 已恢复：`ff87b280de8f4a0aff4bf27927bdd5a6256923f884417898a379f239dc9894b4`，
  reason `u-lite-run2 UPROBE_OK ... STOP restored pending review`。

**结论：5.15 E2c 内核可以通过该 custom-init 路径对 reserve5 最后一页完成
单次 4 KiB 写入、fsync 和只读回读，且页面在 stock 重启后仍保持。**

仍未证明/未实现：完整 64 MiB preimage 运行时哈希、GPT 运行时解析、boot_id/
DISKSEQ 运行时绑定、同 boot 外部 post-capture、U 的正式 parser/验收。
因此这是 **U-lite 写路径证据**，不是完整 U 验收。
