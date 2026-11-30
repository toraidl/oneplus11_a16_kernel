# M7 构建硬门与完整 ramoops fault 扫描工具报告

任务目录：`/home/bruce/kernel_build/fx3_device_analysis/m7-build-gates-20261130/`  
工具目录：`/home/bruce/kernel_build/fx3_device_analysis/tools/`  
边界：未做设备操作、未做 git 提交、未修改已有 run-safe 脚本或已有报告；只新增两个可复用工具和本任务目录。

## 1. 交付物

| 交付物 | 路径 | 作用 |
|---|---|---|
| 构建硬门 | `/home/bruce/kernel_build/fx3_device_analysis/tools/build_gate.py` | 对比 candidate/baseline，强制 kernel、DTB、cmdline、41 个模块逐字节一致；直接解析 cpio，证明只有 `init` payload 变化；检查 static audit、boot header v2、DTB max phandle |
| fault 扫描器 | `/home/bruce/kernel_build/fx3_device_analysis/tools/scan_ramoops_faults.py` | 对完整 `ffs-capture.bin` 或文本流扫描 SMMU context/global fault、SMCF/USF、Unhandled、Oops、panic、RPMh send/probe fault、`Unable to handle` 等 |
| 汇总证据 | `/home/bruce/kernel_build/fx3_device_analysis/m7-build-gates-20261130/evidence.json` | 本任务 fixture、哈希、通过/失败、兼容限制的机器可读证据 |
| fixture 输出 | `/home/bruce/kernel_build/fx3_device_analysis/m7-build-gates-20261130/results/` | R2/R3/R4 build-gate 与 R3/R4 ramoops 扫描 JSON/human 输出 |

## 2. `build_gate.py` 用法

### 2.1 包目录对包目录

```bash
/home/bruce/kernel_build/fx3_device_analysis/tools/build_gate.py \
  /home/bruce/kernel_build/fx3_device_analysis/phase2-icc-r4-20261130 \
  /home/bruce/kernel_build/fx3_device_analysis/phase2-icc-r3-20261130 \
  --format human \
  --json-output /path/to/build-gate.json
```

candidate/baseline 既可以传任务包根目录（内含 `candidate/`），也可以直接传 `candidate/` 目录。默认 `--format both`：机器可读 JSON 到 stdout，人类可读摘要到 stderr；示例使用 `--format human`，同时用 `--json-output` 固化 JSON。

退出码：

- `0`：PASS；
- `1`：任一硬门 FAIL；
- `2`：输入/布局错误或未处理异常。

### 2.2 显式 baseline evidence.json

```bash
/home/bruce/kernel_build/fx3_device_analysis/tools/build_gate.py \
  --candidate /home/bruce/kernel_build/fx3_device_analysis/phase2-icc-r3-20261130 \
  --baseline-evidence /home/bruce/kernel_build/fx3_device_analysis/phase2-icc-r2-20261130/evidence.json \
  --json-output /path/to/build-gate.json
```

如果 evidence 旁边仍能解析出 baseline `candidate/` 实物，工具仍优先做直接字节/cpio 对比。若实物不可用，kernel/DTB/cmdline 只能对照 evidence 哈希；initramfs 只能依赖 candidate static cpio audit；缺 baseline `module_hashes` 时会失败关闭，因为无法证明 41 个模块一致。

### 2.3 重要参数

| 参数 | 默认值 | 含义 |
|---|---:|---|
| `--expected-max-phandle` | `0x704` | candidate DTB 最大 phandle 硬门 |
| `--expected-module-count` | `41` | 模块数量硬门 |
| `--expected-page-size 4096` | 不强制 | 可选 boot page size 硬门 |
| `--allow-identical-init` | 关闭 | 默认要求单变量 `init` payload 确实变化；打开后允许 candidate 与 baseline 完全同 init |
| `--skip-boot-segment-check` | 关闭 | 默认除 header v2 外还校验 boot image 中 kernel/ramdisk/DTB 段哈希与输入文件一致 |

### 2.4 实际检查内容

1. `evidence.json` 与 `candidate/build-provenance.json` 存在；kernel、DTB、cmdline 记录哈希与实物一致。
2. kernel、DTB、cmdline 与 baseline 直接逐字节一致；baseline 缺实物时按 evidence 哈希降级。
3. 完整解析未压缩或 gzip 压缩 newc/crc cpio：entry 名称顺序完全一致；非 `init` entry payload 与 metadata 全部一致；`init` 除 filesize 字段外 metadata 一致；默认必须只有 `init` payload 变化。
4. 从 cpio 直接提取 `modules/*.ko` 并计算 SHA256：数量必须为 41，名称集合与每个哈希必须同 baseline 完全一致。若 evidence 有 `module_hashes`，还必须与 cpio 实物一致。
5. candidate 的 `static_checks.failed` 必须为空；同时读取 `candidate/evidence/static-checks.json`。
6. boot image 必须有 `ANDROID!` magic、header version 2；默认校验 kernel/ramdisk/DTB segment 哈希绑定到输入文件。
7. 直接解析 candidate DTB，要求 max phandle 为 `0x704`（可参数化），并报告 `1..max` 中未使用空号数量和列表；重复 phandle 也失败。

## 3. build-gate fixture 结果

### 3.1 PASS：R3 vs R2

命令和完整输出见：

- JSON：`results/build-gate-r3-vs-r2.json`
- human：`results/build-gate-r3-vs-r2.human.txt`

结果：`PASS 30/30`，退出码 0。关键事实：

- kernel/DTB/cmdline 与 R2 完全一致；
- 41/41 模块哈希一致；
- cpio entry order 一致，`changed_payload_entries=["init"]`；
- DTB max phandle `0x704`，剩余空号 95 个；
- R2 是旧 evidence 格式，没有顶层 `module_hashes`；工具从 R2 initramfs cpio 直接重建 41 个模块哈希，并在 JSON `warnings` 中显式记录该兼容路径。

### 3.2 PASS：R4 vs R3

- JSON：`results/build-gate-r4-vs-r3.json`
- human：`results/build-gate-r4-vs-r3.human.txt`

结果：`PASS 31/31`，退出码 0。R4 相对 R3 仍只有 `init` payload 变化，kernel/DTB/cmdline/41 模块逐字节一致，boot header v2，max phandle `0x704`，剩余空号 95 个。

### 3.3 PASS：显式 R2 evidence 兼容模式

- JSON：`results/build-gate-r3-vs-r2-evidence.json`
- human：`results/build-gate-r3-vs-r2-evidence.human.txt`

结果：`PASS 27/27`，退出码 0。因为 R2 evidence 所在包内的 `candidate/` 实物仍可解析，实际仍走 `direct-cpio-entry-compare`；warning 明确说明 R2 `module_hashes` 是从 cpio 重建。

### 3.4 FAIL 示例：错误 phandle 期望

为不修改任何输入，negative fixture 使用同一对 R4/R3，但故意传 `--expected-max-phandle 0x705`：

- JSON：`results/build-gate-negative-phandle.json`
- human：`results/build-gate-negative-phandle.human.txt`

结果：`FAIL 30/31`，退出码 1，唯一失败为 `dtb_max_phandle_expected`，human 输出显示 `actual=0x704 expected=0x705`。这证明 phandle 门会阻断不合规候选。

## 4. `scan_ramoops_faults.py` 用法

```bash
/home/bruce/kernel_build/fx3_device_analysis/tools/scan_ramoops_faults.py \
  /home/bruce/kernel_build/fx3_device_analysis/exp-boot1/device-logs/usbfix-msm-dwc3-phase2-icc-r4-20261130/ffs-capture.bin \
  --format human \
  --json-output /path/to/ramoops-faults.json
```

也支持 stdin：

```bash
cat capture.txt | /home/bruce/kernel_build/fx3_device_analysis/tools/scan_ramoops_faults.py - --format json
```

退出码同样是 `0=没有 true fatal fault`、`1=发现 fatal fault`、`2=输入错误`。`--max-hits` 只限制 JSON 中保留的命中明细条数，不影响计数；计数始终覆盖完整输入。

### 4.1 分类原则

fatal（退出码 1）包括：

- `Unhandled arm-smmu context fault`、`arm-smmu ... context fault`；
- `Unexpected global fault`、`Blocked unknown Stream ID`；
- SMMU/fault 上下文中的 `SMCF`/`USF`；
- arm-smmu `GFSR/FSR/FAR/FSYNR` fault 寄存器行；
- `Error sending AMC/WAKE/SLEEP RPMH requests`；
- `Error(<ret>) sending RPMH message`、`RPMH TX fail`、`Incomplete request ... addr=`；
- 非已知形态的 `rpmh: probe of ... failed with error ...`；
- `Unable to handle`、`Oops`、真实 `Kernel panic`、非配置语境的 panic token、非 SMMU 特例的 `Unhandled`。

明确不计为 true RPMh fault 的已知噪声：

```text
rpmh: probe of af20000.rsc failed with error -22
```

该节点是 display RSC；既有审计确认它缺 `qcom,drv-count`，与 USB 使用的 apps RSC `18200000.rsc` 无关。工具将其归为 `known_display_rsc_probe_minus22`，severity 为 `known`，不使退出码失败。相反，`18200000.rsc` probe 失败、`af20000.rsc` 的非 -22 错误、或任何 RPMh send/TX/incomplete 错误仍是 fatal。

`USF`/`SMCF` 若脱离 SMMU/fault 上下文，分别/可能归为 review token，避免把非 SMMU 时钟名误判为 fault；review 默认不导致非零退出，但会保留在 JSON 中。

### 4.2 R3/R4 完整捕获 fixture

| capture | 结果 | fatal | SMMU fault lines/events | true RPMh fault lines/events | 已知噪声 |
|---|---|---:|---:|---:|---|
| R3 `ffs-capture.bin` | `KNOWN_OR_REVIEW_ONLY`，退出码 0 | 0 | 0/0 | 0/0 | `known_display_rsc_probe_minus22: 1` |
| R4 `ffs-capture.bin` | `KNOWN_OR_REVIEW_ONLY`，退出码 0 | 0 | 0/0 | 0/0 | `known_display_rsc_probe_minus22: 1` |

输出：

- `results/ramoops-faults-r3.json` / `.human.txt`
- `results/ramoops-faults-r4.json` / `.human.txt`

两个输入均为完整 4,194,304 字节捕获；JSON 中 `scan_covers_full_input=true`。R4 输入 SHA256 为 `e390e315d1bf6ec28f43be7ef0ab9a0910dbbf6f7d9b586494057fc8bb3a3e00`，与 Opus 补记一致。

### 4.3 合成正负例自检

已在 stdin 合成流上验证：display RSC/-22 退出 0；apps RSC/-22 fatal；context/global SMMU fault fatal；AMC send error fatal；Oops/panic fatal；boot cmdline 中的 `panic` 配置 token 不误报；无上下文 USF 为 review；SMMU/GFSR 上下文 USF 为 fatal，且同一物理行不会被 SMMU family line count 重复计数。结果汇总在 `evidence.json`。

## 5. 已知限制

1. **cpio 格式**：当前只支持 newc/crc ASCII cpio；gzip 会自动解压。不支持 bin/odc 或压缩在额外容器中的嵌套 initramfs。
2. **严格 metadata 门**：entry 顺序、非 init metadata 必须一致。非确定性 repack 即使 payload 相同也会失败；这是单变量硬门的刻意设计，不是误报。
3. **evidence-only 降级的证明力**：若 baseline 实物不可用，kernel/DTB/cmdline 只能对照记录哈希，cpio 只能信 candidate static audit。若 baseline evidence 同时缺 `module_hashes`，模块相等无法证明，工具失败关闭。
4. **boot image 范围**：按 Android boot header v2 解析；不适用于 boot v3/v4 或 vendor_boot 分区布局。
5. **DTB 空号语义**：空号数定义为 `1..max_phandle` 中未作为 `phandle/linux,phandle` 出现的正整数数量；它不判断某个空洞是否被供应商保留语义占用。
6. **扫描器不是 ramoops ring 重建器**：它扫描完整二进制输入中的 printable log 行并保留 byte offset，但不解析 ramoops ring slot、不重建多 boot 时间线；需要 ring 语义时应先使用专门提取工具。
7. **正则分类边界**： fault 家族覆盖本项目已见 Qualcomm 5.15 字符串；全新驱动字符串可能需要补充规则。review token 不是 fatal，runner 应保留 JSON 供审计。
8. **内存占用**：两个 100 MiB 级 cpio 会直接读入内存做 entry-level 对比；在当前主机可接受，但低内存 runner 需要预留数百 MiB。

## 6. 接入 runner 的建议

1. **构建后立即执行，失败禁止打包/上机**：在生成 `candidate/` 和 static audit 后、任何 fastboot/flash 操作前运行 `build_gate.py candidate baseline --json-output <candidate>/evidence/build-gate.json`；非零退出立即停止。
2. **按实验链选择 baseline**：R4′ 类 ICC trace 镜像应以 R3 为 baseline；无 ICC 对照应以 ADB R2/S2 为 baseline。不要跨多变量链直接比较，否则硬门会正确失败。
3. **保留 JSON 而不是只保留 human**：runner 应把 build-gate JSON 纳入包 evidence，并在顶层 evidence 中记录 `build_gate.verdict/checks/failed_checks`。
4. **运行后完整扫描 ramoops**：拉取 `ffs-capture.bin` 后立刻运行 `scan_ramoops_faults.py`；非零退出应把本次运行判为 fault，不论 ADB/ACM 是否表面成功。
5. **不要把 display RSC -22 当 USB/RPMh fault**：`af20000.rsc -22` 只作为 known noise 记录；真正停止条件是 `18200000.rsc` probe fault、AMC/WAKE/SLEEP send error、SMMU context/global fault、Oops/panic 或 `Unable to handle`。
6. **未来可扩展构建语义门**：Opus 已指出 R4 trace 窗口过晚。建议后续在 `build-provenance.json` 固化“预期事件时间点”和“trace_start 时间点”，再让 build_gate 增加 source-level ordering 检查；本次工具先完成单变量/哈希/phandle/audit/boot 硬门，不越权解释 trace 语义。
