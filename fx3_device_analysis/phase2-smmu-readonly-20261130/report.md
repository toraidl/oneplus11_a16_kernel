# Phase2 SMMU readonly 单变量离线集成报告

日期：2026-11-30  
任务目录：`/home/bruce/kernel_build/fx3_device_analysis/phase2-smmu-readonly-20261130/`  
性质：**纯离线集成/静态审计**。未执行 adb、fastboot、su、刷写、启动或任何设备分区操作；未做 git 提交。所有写入均限制在本任务目录。

## 0. 结论

集成完成，`tools/audit.py` **45/45** 项检查通过，`failed=[]`。本镜像是在已验证的 Phase2 ICC R3 boot image 上做出的**单变量 SMMU 读出镜像**：initramfs 内只有 `modules/arm_smmu.ko` payload 从 S2 baseline 模块替换为 pinned 只读日志模块；kernel、DTB、cmdline、init、modules.dep、其余 40 个模块、cpio 路径/权限/顺序和模块加载顺序均未改变。

| 项 | 结果 |
|---|---|
| 镜像 | `candidate/phase2-smmu-readonly.img` |
| 镜像 SHA256 | `b9a60d25a3d8c45124410aee2c62dc33f9cc41f1ea6055a62892a13065b7ae75` |
| 镜像大小 | 77,672,448 B |
| R3 基线镜像 | `2c75576bd04ee6a01111e95005c320bb05aae6dc3a827b608ba2fc0c0a58967e` |
| initramfs cpio | `13fd9a92c648bd14d4b02322e00591d7722c5cded217d3cccc231d413923ccda`，101,820,172 B |
| initramfs cpio.gz | `080006ff02c71eac221f2a27886bd2a5481f0724cd13e9fc0c0af1f2e27fe8a9`，35,210,648 B |
| kernel | `5e97d120678e6f38fb65c334d1e3a7866d92d9263ad7c48401ad4b8c763aebf4`，与 R3 字节相同 |
| DTB | `49a1b51a2cb2b21579fb9fc1d310aef8ec51d82a7b36d77c04d8e60344dc2fef`，与 R3 字节相同 |
| cmdline | `91fce6a370f0f8d4cba3a7685c3db05a90fae7554498a9d4e19c3024914b1e27`，与 R3 字节相同 |
| init ELF | `5963ee877c7ea7f50241af452b1ca24313eaac2b466a0e237e18e9f7217ba411`，与 R3 字节相同 |
| 新 arm_smmu.ko | `f601511ce615908bcf8138fc01fb80ca37c07e4537207074116ac57ab9745548`，2,257,792 B |
| 原 R3/S2 arm_smmu.ko | `926183900bf8cb83bd56f807644aa60a27546a7086eda1be4b1735241cf04b86`，2,223,232 B，未覆盖 |
| 模块集合 | 41/41 完整；只有 `arm_smmu.ko` 哈希变化，其余 40 个与 R3 相同 |
| ABI | 0 mismatch，0 untracked，`module_layout 0x0222dd63` 41/41 |
| 确定性 | audit 内二次 build，image/cpio/gz/kernel/DTB/cmdline/init/modules.dep 哈希不变 |

### ABI 2039/2040 说明

R3 基线的 ABI 计数口径（不含 `module_layout`）确实是 **2039**。但 pinned 输入 `arm_smmu.readonly-log.ko` 相对 S2 模块唯一新增一个 versioned import：`vscnprintf 0xaa0c318b`；该 CRC 与 controlled kernel 完全匹配。因此本镜像的物理计数必然是 **2040**，不是 2039。若把“镜像仍必须为 2039”解释为硬要求，则它与 pinned 模块哈希 `f601...` 自相矛盾。本报告不掩盖该差异：`module-abi-audit.json` 同时记录 R3 baseline 2039、新镜像 2040、delta=+1、added_symbols=`["vscnprintf"]`，且 mismatch/untracked 均为 0。

## 1. 构建方法和单变量边界

1. 校验 R3 image/cpio/cpio.gz/kernel/DTB/cmdline/init 和只读模块全部 pin hash；
2. 用 newc cpio parser 读取 R3 `initramfs-kcap.cpio`，先验证 parse/re-serialize 对 R3 原文无损；
3. 仅定位并替换唯一条目 `modules/arm_smmu.ko` 的 payload；
4. 重新序列化 cpio。除该条目的 file size 字段随 payload 长度合法更新外，所有条目名、顺序、mode、uid/gid、nlink、mtime、inode 等 metadata 保持不变；
5. `gzip.compress(..., compresslevel=9, mtime=0)` 生成确定性 gzip；
6. kernel、DTB、cmdline、modules.dep、init binary/source 均从 R3 candidate 逐字节复制；
7. 使用与 R3 相同的 `tools/pack_boot.py` 生成 Android boot image v2：page=4096、header_size=1660、kernel_addr=`0x8000`、ramdisk_addr=`0x01000000`、tags=`0x100`、dtb_addr=`0x1f00000`、os/patch 字段不变。boot header 与 R3 除 `ramdisk_size` 必然更新外逐字节相同。

大小变化完全来自单变量模块： uncompressed cpio 增加 34,560 B（2,257,792 - 2,223,232），gzip 后 ramdisk 为 35,210,648 B，boot image 因页对齐为 77,672,448 B。

## 2. 审计证据

关键静态结果：

- boot magic `ANDROID!`、header v2、page 4096 正确；boot image 内 kernel/ramdisk/DTB 三段回读哈希分别等于独立文件；
- `kernel.Image`、`dtb-v3e.dtb`、`cmdline.txt` 与 R3 逐字节相同；boot image 中 kernel/DTB segment 也与 R3 image 对应 segment 相同；
- cpio 条目名和顺序与 R3 完全一致；`init`、`modules/modules.dep` payload 相同；唯一改变的 payload 是 `modules/arm_smmu.ko`；
- 41 个模块集合和 cpio 出现顺序相同；`changed_modules=["modules/arm_smmu.ko"]`，其余 40 个 hash/size 与 R3 相同；无 `dwc3-no-pullup.ko`；两个 qnoc 模块仍为先前 pin；
- S2 reference module 文件仍保持 `926183900bf8cb83bd56f807644aa60a27546a7086eda1be4b1735241cf04b86`，没有被覆盖；新模块 alias `arm_smmu.ko` 与 `arm_smmu.readonly-log.ko` 同 hash；
- ABI：`module_layout 0x0222dd63` 41/41，0 mismatch，0 untracked；新增 import 只有 `vscnprintf`，无 removed symbol、无既有 symbol CRC 变化；
- audit 重新执行一次 `tools/build.py` 并比较前后哈希，`deterministic_rebuild=true`。

证据文件：

- `candidate/evidence/static-checks.json`：45 项布尔检查和失败列表；
- `candidate/evidence/cpio-diff-vs-r3.json`：cpio 条目/payload/metadata 对照；
- `candidate/evidence/module-abi-audit.json`：逐模块 ABI/CRC/import 细节；
- `module-diff-vs-r3.json`：41 个模块逐项 R3/new hash、size、mode、changed 标记；
- `candidate/build-provenance.json`：输入 pin、替换源、输出 hash。

## 3. 上机预期锚点（本任务未执行设备）

按以下顺序读取 kmsg/pstore；任何 anchor 缺失都先按诊断处理，不进入 pin 版：

1. **apps-SMMU dump 起点**：应看到  
   `arm-smmu 15000000.apps-smmu: FX3SMR: dump_begin groups=87 ... skip_init=1`  
   若没有 `FX3SMR: dump_begin`，说明模块未加载、info 日志未采集，或 probe 未走到 reset 后。
2. **bootloader SID0 handoff 项**：在 `FX3SMR: idx=` 行中找 `ID=0x0000 MASK=0x0000 TYPE=0`。`TYPE=0` 是 TRANS。记录该行的 `idx`、`CBNDX`、`SHCFG`、raw `SMR/S2CR`。若只有宽 mask 项，应按实际 mask 判断是否覆盖 SID0。
3. **SMR test 是否覆盖同一 entry**：比较 handoff `idx` 与  
   `FX3SMRTEST: event=select idx=<test_idx> SMR_BEFORE=...`。核心问题是 `test_idx == handoff idx` 是否成立；若成立，继续读 `id_probe/mask_probe` 的 `WRITE/SMR_AFTER`，判断 baseline 既有两次 SMR 写是否破坏该 entry。
4. **DWC3 实际分配/attach**：在 `FX3SME` 中定位 `dev=a600000.ssusb`、`SID=0x0000` 的：  
   - `ev=alloc_match ... IDX=<idx> RET=<idx>`  
   - `ev=alloc_write ... IDX=<idx> CBNDX=-1 S2CR_PRE=... S2CR_POST=...`  
   - `ev=cb_alloc ... CBNDX=<cb>`  
   - `ev=attach_write` 或 `ev=attach_reuse ... IDX=<idx> CBNDX=<cb> S2CR_PRE=... S2CR_POST=... TYPE=...`
5. **idx/CBNDX 对照**：判断 DWC3 的 `IDX` 是否等于 handoff idx，`CBNDX` 是否等于 handoff `S2CR.CBNDX`；重点看 `S2CR_PRE` 是否仍含 bootloader type/cbndx、`S2CR_POST` 是否被改成 HLOS 普通分配 CB。
6. **CB 状态**：用 handoff `CBNDX` 查 `FX3SMR: cb=<cbndx>` 的 `SCTLR.M`、`CBAR_TYPE`、`VMID`、`CFRE/CFIE`。`SCTLR.M=1` 且 type/VMID 合理是 bootloader translation handoff 的强证据；反之不能用 pin 复用。
7. **日志预算**：若 DWC3 前出现 `log truncated at 32KiB budget`，说明证据不完整，应先调整预算/范围，不做功能修复。

## 4. 回退

任何 reset/oops/SMMU fault/DWC3 不绑定/主机不枚举即停止，不自动重试：

1. 首选回退已验证 R3 镜像：`phase2-icc-r3.img`  
   `2c75576bd04ee6a01111e95005c320bb05aae6dc3a827b608ba2fc0c0a58967e`；
2. S2/M4 镜像：`s2-iommus.img`  
   `3aacacb2c6323a596da96300d505ba1e3ad4520a82ed44ca138782eade901a6d`；
3. 若只需回退模块实验，S2 baseline `arm_smmu.ko` pin 为  
   `926183900bf8cb83bd56f807644aa60a27546a7086eda1be4b1735241cf04b86`；本任务未覆盖该文件；
4. 最后回 stock。

## 5. 最大风险

最大风险不是打包，而是诊断模块本身仍处于 SMMU probe/reset 关键路径：虽然新增逻辑只做寄存器读和日志输出，baseline 原有的两次 SMR mask test 写仍保留，任何时序/平台差异都可能在早期 SMMU 初始化放大为 DWC3 不绑定或设备 reset。次要风险是 32 KiB FX3 payload budget 在 apps-SMMU 全量 dump 后耗尽，导致 `a600000.ssusb` 的 `FX3SME` 关键行被截断；届时只能先调 budget/范围再复测。
