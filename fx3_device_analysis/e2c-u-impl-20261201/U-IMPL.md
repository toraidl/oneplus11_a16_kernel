# E2c rung-U 离线实现记录

日期：2026-12-01。范围：`e2c-u-impl-20261201/` 独占新增区。没有访问手机，没有运行 adb/fastboot/EDL，没有启动或写入设备，没有修改原 E2c 候选，也没有提交 Git。

## 判定

**U 仍为 NO-GO；本目录不是可上机的 U 候选。** 已实现并运行的是主机端身份/传输/写入状态机参考模型及 fake-sysfs/fake-transport/fake-block 故障注入。设备端 GPT 扇区解析、ADB 二进制双向分帧与 ACK 回压、真正的 block fd 写入尚未集成进 E2c init/ADB，也没有被编译进镜像。为避免把接口草案冒充可执行设备路径，`device/INTEGRATION_SKELETON.c` 明确以 `#error` 阻止误编译。

本目录的 `.img` 是**E2c 基线重打包结果**，与 E2c 原镜像逐字节同 hash，不含 U 的任何新增行为。它用于证明离线打包输入和工具链可复现；不得按 U 候选启动。

## 实现内容与边界

### 已观察（输入源码与文档）

- E2c 自制 ADB 只接受现有 shell/exec 小命令，单条返回受 3,000 B 缓冲限制；没有 `push` / `sync`，不能传完整 64 MiB pre/post，也不能上传 4 KiB 页。历史 `echo` 仅证明命令通路。
- E2c 源码中的 UFS 探针只读最多 8,192 B；没有 reserve5 写入路径。
- 目标分区身份仍需同一次启动内从 `PARTNAME`、sysfs 几何和 GPT 证明；不能沿用 `sdf17` 字面名称。

### 已证明（仅限本地主机模型）

- [host/u_probe.py](host/u_probe.py) 枚举 sysfs fake tree，要求唯一 `DEVTYPE=partition`，接受 stock 的 `PARTNAME=oplusreserve5` 或 5.15 的 `PARTNAME=opporeserve5`，检查 `PARTN`、canonical parent path、父子 major:minor、512-byte `start/size`、parent logical block size、parent diskseq（若有）、boot ID、分区边界和 512-sector 总长恰为 67,108,864 B。节点 stat 的 `st_rdev` 通过注入接口与 sysfs major:minor 比对。
- GPT 是强制 gate 输入：缺失、primary/backup CRC 失败、两份 entry 不一致、UTF-16 名称不符、GUID 缺失/无效、GPT/sysfs 起点或长度不一致时都 fail-closed。真实 OPPO GPT 名称是 `opporeserve5`；stock 4.19 uevent 暴露 `PARTNAME=oplusreserve5`，而 5.15 custom kernel 暴露 `PARTNAME=opporeserve5`（2026-12-01 实测）。host gate 接受两种 PARTNAME 与 GPT 别名，但仍按 PARTN、几何和 GUID 绑定，不按名称单独放行。**目前只校验传入的 GPT evidence，不读取 GPT 原始扇区、不计算其 CRC；生产 GPT reader 未实现。**冻结 E2c 输入和日志没有目标 parent 的 GPT 扇区，现有 3,000 B ADB 命令也无法收取它；因此这里不给出虚构的 GPT 字节或 GUID。
- `FX3USTR1` 参考帧把 ADB 单帧 payload 限制在 4,096 B 内（80 B 头、最多 4,016 B 数据），声明 stream ID、offset、总长度；逐帧校验 CRC32 和 SHA-256，要求连续偏移、恰好 EOF，并在 BEGIN/结束处校验整流 SHA-256。不得落设备临时文件、不得用 adb push/sync。
- 写入模型在整份 live 64 MiB preimage hash 正确、identity/boot ID 未变、page 长度与 SHA-256 正确后才接受单次 `pwrite(offset=0x03fff000,len=4096)`；短写/EIO 不重试，fsync 错误、只读重开或 readback 不符均 latch STOP。通过案例验证差异在该页内、页内容完全等于期望值。此为 fake block 调用模型，**不等同于目标内核系统调用证据**。

### 假设（设备端尚待实现与验证）

- 设备端能够在当前 E2c USB/FunctionFS 时序下，对每条 ADB `WRTE` 做 ACK 驱动回压并保持 64 MiB 连续流；能安全接收完整 4 KiB 页面到固定 RAM buffer。
- GPT reader 可从实际 parent block fd 解析 protective MBR、primary/backup GPT header 与 entry array，验证 CRC、名称和两份 GUID/几何一致性。现有源码/保存证据没有提供 reserve5 的预期 GUID，正式上机前必须保存并核对真实值。
- Android host `adb exec-out` 或 custom service 对二进制 `WRTE` 的行为、USB 吞吐、超时和时序都未验证。分帧规范通过本地主机测试不证明目标 ADB 互操作性。

## 2026-12-01 实测补充

- stock 4.19 同 boot：`sdf17` 259:30，PARTN 17，`PARTNAME=oplusreserve5`，
  start 586248 / size 131072，GPT entry 17 原始名称 `opporeserve5`。
- 5.15 E2c custom kernel：`sdf17` 259:30，PARTN 17，
  `PARTNAME=opporeserve5`，DISKSEQ 38，start/size 相同。
- 因此 host gate 接受 `oplusreserve5` 或 `opporeserve5` 两种 PARTNAME，
  但仍按 PARTN/几何/GUID 绑定；23/23 tests。
- `phase2-exit` 在该次 5.15 运行中挂起，需物理重启；后续不能用它作为
  可靠回 stock 路径。

## 测试结果

命令：

```sh
python3 -m unittest discover -s fx3_device_analysis/e2c-u-impl-20261201/tests -v
```

**23 项通过**，结果保存在 [results/host-tests.txt](results/host-tests.txt)。覆盖：唯一匹配；0/2 个匹配；错误 PARTNAME；32,768/65,536 个 512-byte sector 拒绝、131,072 sectors（精确 64 MiB）接受；节点 major:minor 错误；start/parent 变化；boot ID 变化且零写；GPT 缺失、CRC 错、两份 entry 不一致、名称错；完整 64 MiB 分帧回环、4 KiB 上传回环、offset/EOF/hash/CRC 负例；preimage 不符、短写、EIO、fsync/close/readback 错误、torn readback、no-write STOP。

正确写入案例断言只有一个 `(offset=0x03fff000, length=4096)` 写调用、一次 fsync、一次只读重开，且只有目标 4 KiB 页内容改变并与预期逐字节一致。假对象测试不能证明设备上的原子性、持久性或 GPT 内容。

## 构建产物与 SHA-256

构建脚本：[build/build_baseline.py](build/build_baseline.py)。它从固定 E2c 输入重打包，没有将 host 模型或设备骨架塞进 initramfs。一次重打包和复核输出相同：

- `candidate/e2c-u-baseline-repacked.img` — **SHA-256** `48ea0ccb5564e572c5438b8dbcd11c3ef3d248a416c5e0a3c2e5f3c1d5be156f`，79,388,672 B。它与原 E2c 镜像相同 hash，因此不是 U 候选。
- kernel — `5e97d120678e6f38fb65c334d1e3a7866d92d9263ad7c48401ad4b8c763aebf4`
- DTB — `76686b73d53d0820764db9fabea657c5cf82be22fa9be2ab33d65176d200a07b`
- cmdline — `91fce6a370f0f8d4cba3a7685c3db05a90fae7554498a9d4e19c3024914b1e27`
- 原样 E2c `init_kexecfull.c` — `76127265c348bc4e4094a38de253aa33fbe8a3f8b5db1f2cee233130718ca84e`
- 原样 E2c `init_kexecfull` — `76c19664c7c2fc494dfc0f0fd3a5edb04a3a0a152151d6e5e031999e3ed52cdb`
- E2c CPIO — `abe3d71bee486eb89f44a09c694616d96755bf251923e0806ad14fb4d41f41c8`
- E2c CPIO gzip — `7923a75ebcb7042b05b265765c857ccdb6df19531e2bf14f70ce7038363b2d75`
- 主机参考模型 — `4f9ee328edc9b1fe4658aaad4eeb2fc6f3bb9f17e536db96cb81aaa45c9a8e44`
- fake 测试 — `14acca8b9516437df4266fb880a06ae0218bdd4b4ef61301d664730a51405062`
- 设备集成阻断骨架 — `19923379d89f3ee243328f770a011bfb307da5b6abebd5488aae0091f9fe0d1f`
- 传输协议 — `4bb719e24c823434f203b8620282ad16e415d6c5832b6afb3ce5ad09a6384cdf`
- 测试输出 — `3164b3a30df081b931142b4efa1869b887a80281ce58c1c5ba466992cb5d9338`

构建输入与完整镜像 provenance 在 [build/rebuild-provenance.json](build/rebuild-provenance.json)。[SHA256SUMS](SHA256SUMS) 列出本目录交付文件（除该校验文件本身）的完整哈希。

## 上机前尚缺的门

1. 在用户明确授权前不接设备；由授权人处理已有 STOP，按指定 hash、一次启动、一次 4 KiB 写的范围另行批准。此交付没有清 STOP，也没有生成该授权。
2. 完成并审查设备端代码：真实 GPT primary/backup CRC reader、唯一 PARTNAME gate、open/fstat identity 复核、boot ID 二次确认、单次 pwrite/fsync/close/read-only reopen/readback；所有失败 latch STOP，无 retry。
3. 将双向 binary ADB stream 接入 E2c ADB 核心和 host 接收器，完成 ACK/backpressure、断流/超时/截断/损坏测试；不使用设备临时文件、push 或 sync。对最终 ELF/CPIO/镜像重新构建、回读、核 hash 和测试。
4. 通过经授权的一次同 boot **只读** identity run，保存原始 uevent、canonical path、parent/child major:minor、DISKSEQ（如有）、512-sector start/size、logical block size、boot ID、primary/backup GPT 原文和 CRC、GPT GUID/name、节点 `st_rdev`。当前历史 E2c 的 `sdf17`/64 MiB 旁证不是此结果。
5. H4 的现场人员/恢复条件、型号/build/slot/serial 核验和完整 pre-image hash 必须按 PLAN 重新门控。**H5 仍未解决/未实测**：U 路径设计不挂载/不格式化，但 stock handoff 后的 stock fstab/metadata 写边界没有本交付的隔离验证；H5 不能据此标为通过，也不能清除现有 STOP。

上述事项完成前，本目录所有成功结论仅是主机模拟；任何设备写入与启动继续 NO-GO。
