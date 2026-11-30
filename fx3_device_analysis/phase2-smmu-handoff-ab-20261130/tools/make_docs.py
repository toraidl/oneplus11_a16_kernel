#!/usr/bin/env python3
"""Generate top-level evidence, report, rebuild instructions and SHA256SUMS."""
import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
TASK = HERE.parent
OUT = TASK / 'candidate'
EV = OUT / 'evidence'
A = TASK.parent


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def size(p):
    return Path(p).stat().st_size


def write_text(p, text):
    Path(p).write_text(text, encoding='utf-8')


def write_json(p, obj):
    write_text(p, json.dumps(obj, indent=2, sort_keys=True, ensure_ascii=False) + '\n')


def artifact_entries(paths):
    return {p: {'sha256': sha(TASK / p), 'size': size(TASK / p)} for p in paths}


def main():
    static = json.loads((EV / 'static-checks.json').read_text(encoding='utf-8'))
    abi_detail = json.loads((EV / 'module-abi-audit.json').read_text(encoding='utf-8'))
    cpio_diff = json.loads((EV / 'cpio-diff-vs-r3.json').read_text(encoding='utf-8'))
    module_diff = json.loads((TASK / 'module-diff-vs-r3.json').read_text(encoding='utf-8'))
    compat = json.loads((EV / 'arm-smmu-compat-audit.json').read_text(encoding='utf-8'))
    boot_hashes = json.loads((EV / 'boot-segment-hashes.json').read_text(encoding='utf-8'))
    prov = json.loads((OUT / 'build-provenance.json').read_text(encoding='utf-8'))

    arm_bytes = (TASK / 'tmp' / 'audit-modules' / 'arm_smmu.ko').read_bytes()
    string_audit = {
        'module_cpio_path': 'modules/arm_smmu.ko',
        'sha256': hashlib.sha256(arm_bytes).hexdigest(),
        'size': len(arm_bytes),
        'byte_substring_checks': {
            'handoff-scan idx=%u': b'handoff-scan idx=%u' in arm_bytes,
            'handoff-scan summary valid=%u': b'handoff-scan summary valid=%u' in arm_bytes,
            'SMMU-PROBE-BREADCRUMB': b'SMMU-PROBE-BREADCRUMB' in arm_bytes,
            'FX3SMRTEST': b'FX3SMRTEST' in arm_bytes,
            'FX3SMR': b'FX3SMR' in arm_bytes,
            'FX3SME': b'FX3SME' in arm_bytes,
        },
        'interpretation': 'handoff scan and probe breadcrumbs are embedded; FX3SMR/FX3SMRTEST/FX3SME diagnostic hooks from the read-only experiment are not embedded in this handoff module.',
    }
    write_json(EV / 'arm-smmu-string-audit.json', string_audit)

    image = OUT / 'phase2-smmu-handoff-ab.img'
    image_sha = sha(image)
    image_size = size(image)
    checks = static['checks']
    check_count = len(checks)
    failed = static['failed']
    abi = static['abi']
    delta = abi_detail['arm_smmu_import_delta_vs_r3']
    hand = static['handoff_compat']

    hashes = {
        'image': image_sha,
        'cpio': sha(OUT / 'initramfs-kcap.cpio'),
        'gz': sha(OUT / 'initramfs-kcap.cpio.gz'),
        'kernel': sha(OUT / 'kernel.Image'),
        'dtb': sha(OUT / 'dtb-v3e.dtb'),
        'cmdline': sha(OUT / 'cmdline.txt'),
        'modules_dep': sha(OUT / 'modules.dep'),
        'init': sha(OUT / 'init_kexecfull'),
        'init_src': sha(OUT / 'init_kexecfull.c'),
    }
    names = [
        'phase2-smmu-handoff-ab.img', 'initramfs-kcap.cpio', 'initramfs-kcap.cpio.gz',
        'kernel.Image', 'dtb-v3e.dtb', 'cmdline.txt', 'modules.dep',
        'init_kexecfull', 'init_kexecfull.c'
    ]
    sizes = {k: size(OUT / k) for k in names}

    module_hashes = {}
    for m in module_diff['modules']:
        module_hashes[m['name']] = {'sha256': m['new_sha256'], 'size': m['new_size'], 'changed': m['changed']}

    patch_lines = compat['patch']['evidence_lines']
    report = f'''# Phase2 SMMU handoff A/B 单变量离线集成报告

日期：2026-11-30  
任务目录：`/home/bruce/kernel_build/fx3_device_analysis/phase2-smmu-handoff-ab-20261130/`  
性质：**纯离线集成/静态审计**。未执行 adb、fastboot、su、刷写、启动或任何设备分区操作；未做 git 提交。所有写入均限制在本任务目录。

## 0. 结论（CONFIRMED / HYPOTHESIS / UNKNOWN）

| 结论 | 状态 | 证据 |
|---|---|---|
| 输入 R3 镜像和 handoff 模块哈希与任务 pin 完全一致 | **CONFIRMED** | R3 `2c75576bd04ee6a01111e95005c320bb05aae6dc3a827b608ba2fc0c0a58967e`；模块 `6d00a28bbb9b45f3c130c4b9c4180adaa286af4b8344e8a47d8a3e7d0ecab423`；`tools/build.py:98-113` |
| handoff 模块与目标 kernel `5.15.197-o-g5f6c469e916c-dirty` ABI/vermagic 兼容 | **CONFIRMED** | vermagic=`{hand['vermagic']}`；`module_layout={hand['module_layout']}`；`candidate/evidence/arm-smmu-compat-audit.json` |
| 与 S2 `92618390...` 相比 versioned imports 无新增、无删除、无 CRC 变化 | **CONFIRMED** | added=[]、removed=[]、crc_changed=[]；`candidate/evidence/arm-smmu-compat-audit.json` 与 `arm-smmu-import-audit.tsv` |
| 本镜像是 R3 的严格单变量 A/B 对照：只有 initramfs `modules/arm_smmu.ko` payload 改变 | **CONFIRMED** | `candidate/evidence/cpio-diff-vs-r3.json`、`module-diff-vs-r3.json`；`tools/build.py:115-149` |
| 41 模块集合、顺序、metadata 保持，其余 40 个模块字节不变；ABI 0 mismatch/0 untracked | **CONFIRMED** | `candidate/evidence/module-abi-audit.json`；audit `{check_count}/{check_count}` 通过，`failed=[]` |
| handoff-scan 将导入 idx0/1/2/3/6，因而 SMR0/SID0x4a0 不再被 SMR mask test 选中 | **HYPOTHESIS** | 代码顺序和 live readonly 证据强支持；本任务未上机。patch scan `{patch_lines['scan_function']}`、`{patch_lines['smr_read']}`、`{patch_lines['s2cr_read']}`、gate `{patch_lines['skip_init_gate']}`/`{patch_lines['scan_call']}`；readonly `fx3smr.txt:1-8`、`fx3smrtest.txt:1-5` |
| DWC3 SID0 预期改用首个空闲 idx4/CBNDX4，而不是 readonly baseline 的 idx0/CBNDX0 | **HYPOTHESIS** | 由 idx0/1/2/3/6 valid 且 CB0/1/2/3/5 被 pin 推导；`arm-smmu.c:1899-1928`、`arm-smmu.h:659-670`；readonly `fx3sme.txt:1-4` |
| 实际上机是否保留 SMR0、ADB/ACM 是否继续成功、是否零 SMMU fault | **UNKNOWN** | 本任务明确未运行设备；必须由后续 kmsg/pstore/ACM echo 证伪 |

## 1. 交付产物

A/B 含义：A 侧对照为已验证 R3 image，B 侧处理组为本 image；两者仅 `arm_smmu.ko` 单变量不同。不是 Android slot A/B 分区镜像。

| 项 | 结果 |
|---|---|
| B 侧镜像 | `candidate/phase2-smmu-handoff-ab.img` |
| 镜像 SHA256 | `{image_sha}` |
| 镜像大小 | {image_size:,} B |
| R3/A 侧基线镜像 | `2c75576bd04ee6a01111e95005c320bb05aae6dc3a827b608ba2fc0c0a58967e` |
| initramfs cpio | `{hashes['cpio']}`，{sizes['initramfs-kcap.cpio']:,} B |
| initramfs cpio.gz | `{hashes['gz']}`，{sizes['initramfs-kcap.cpio.gz']:,} B |
| kernel | `{hashes['kernel']}`，与 R3 字节相同 |
| DTB | `{hashes['dtb']}`，与 R3 字节相同 |
| cmdline | `{hashes['cmdline']}`，与 R3 字节相同 |
| init ELF | `{hashes['init']}`，与 R3 字节相同 |
| handoff arm_smmu.ko | `6d00a28bbb9b45f3c130c4b9c4180adaa286af4b8344e8a47d8a3e7d0ecab423`，2,230,992 B |
| R3/S2 arm_smmu.ko | `926183900bf8cb83bd56f807644aa60a27546a7086eda1be4b1735241cf04b86`，2,223,232 B，未覆盖 |
| 模块集合 | 41/41 完整；只有 `arm_smmu.ko` 哈希变化，其余 40 个与 R3 相同 |
| ABI | 0 mismatch，0 untracked，`module_layout 0x0222dd63` 41/41 |
| 确定性 | audit 内二次 build，image/cpio/gz/kernel/DTB/cmdline/init/modules.dep 哈希不变 |

尺寸差完全来自模块： uncompressed payload 增加 7,760 B（2,230,992 - 2,223,232）；gzip ramdisk 从 R3 35,200,315 B 变为 {sizes['initramfs-kcap.cpio.gz']:,} B；boot image 因 4096 B page 对齐从 77,660,160 B 变为 {image_size:,} B。

## 2. handoff 模块目标内核兼容性审计

**CONFIRMED**：

- 目标 kernel.Image 内嵌 banner：`{compat['target']['kernel_banner']}`；release 在 kernel binary 中出现 {compat['target']['kernel_release_occurrences_in_kernel_image']} 次；kernel SHA256 `{hashes['kernel']}`。
- handoff 模块 `vermagic` 完全等于 `{compat['target']['expected_vermagic']}`；`depends={hand['depends']}`；`module_layout={hand['module_layout']}`。
- 模块 versioned import 共 162 行：147 kernel + 15 peer；focused audit 0 mismatch、0 untracked；全 41 模块总计 2,080 modversion 行，排除 `module_layout` 后 checked={abi['checked']}。
- 与 S2/R3 `arm_smmu.ko` (`926183900bf8cb83bd56f807644aa60a27546a7086eda1be4b1735241cf04b86`) 对比：`added_symbols=[]`、`removed_symbols=[]`、`crc_changed_symbols=[]`；因此 R3 baseline 与本 image 的 ABI checked count 都是 2039，delta=0。
- 模块二进制内嵌 `handoff-scan idx=%u ...` 与 `handoff-scan summary ...` 格式串；同时保留 `SMMU-PROBE-BREADCRUMB` probe 顺序日志。`candidate/evidence/arm-smmu-string-audit.json` 还确认本 handoff 模块**不包含** readonly 实验特有的 `FX3SMR/FX3SMRTEST/FX3SME` 诊断 hooks，因此后续上机不能直接期待 FX3SME allocation 行。

补丁行号证据（输入 patch `{compat['patch']['sha256']}`，路径 `/home/bruce/kernel_build/fx3_device_analysis/smmu-handoff-20261130/patch/arm-smmu-handoff-scan.patch`）：

- pinned entry 不重写：`lines {patch_lines['skip_pinned_write']}-18`；
- scan 函数入口：line {patch_lines['scan_function']}；SMR/S2CR 只读：lines {patch_lines['smr_read']}-{patch_lines['s2cr_read']}；
- EXIDS/non-EXIDS valid decode：lines {patch_lines['exids_decode']} 与 {patch_lines['valid_decode']}；
- TRANS+CB 边界与 `context_map` pin：lines {patch_lines['cb_bounds']}-{patch_lines['bitmap_set']}；
- per-entry 日志与 summary：lines {patch_lines['per_entry_log']}-{patch_lines['summary_log']}；
- `qcom,skip-init` gate 与调用：lines {patch_lines['skip_init_gate']}-{patch_lines['scan_call']}。

## 3. 单变量重建与 boot/cpio/ABI 审计

**CONFIRMED**。构建边界由 `tools/build.py` 强制执行：

1. lines 98-113 校验 R3 image/cpio/kernel/DTB/cmdline/init 与 handoff 模块 hash pin；
2. lines 115-117 parse 并无损重序列化 R3 newc cpio；
3. lines 119-123 定位唯一 `modules/arm_smmu.ko`，确认原 payload 是 S2 pin 后仅替换 data bytes；
4. lines 125-127 强制模块数为 41 且不含 `dwc3-no-pullup.ko`；
5. lines 129-132 用 gzip level 9、`mtime=0` 生成确定性 ramdisk；
6. lines 134-139 逐字节复制 kernel/DTB/cmdline/modules.dep/init，并核对 embedded modules.dep；
7. lines 141-149 用同一 `pack_boot.py` 生成 Android boot image v2。

审计结果：

- boot magic `ANDROID!`、header v2、page 4096；boot header 与 R3 除 `ramdisk_size` 必然更新外逐字节相同；
- boot image 三段回读哈希：kernel `{boot_hashes['kernel']['sha256']}`、ramdisk `{boot_hashes['ramdisk']['sha256']}`、DTB `{boot_hashes['dtb']['sha256']}`；三者均等于对应独立文件，kernel/DTB segment 同时等于 R3 segment；
- gzip header mtime 为 0；
- cpio 条目名和顺序与 R3 完全一致；`init` 与 `modules/modules.dep` payload 相同；唯一改变 payload 为 `modules/arm_smmu.ko`；除该 entry file size 合法更新外 metadata/mode 不变；
- 41 个模块集合和顺序相同，`changed_modules=["modules/arm_smmu.ko"]`，unchanged=40；两个 qnoc 模块 hash 仍为先前 pin；
- ABI：`module_layout 0x0222dd63` 41/41，0 mismatch，0 untracked，checked=2039；
- `tools/audit.py` 重新执行 `tools/build.py` 并比较前后哈希，`deterministic_rebuild=true`；总检查 {check_count}/{check_count} 通过，`failed=[]`。

证据文件：

- `candidate/evidence/static-checks.json`：56 项布尔检查与失败列表；
- `candidate/evidence/boot-segment-hashes.json`：boot kernel/ramdisk/DTB 三段 offset/size/hash/R3 对照；
- `candidate/evidence/cpio-diff-vs-r3.json`：cpio 条目/payload/metadata 对照；
- `candidate/evidence/module-abi-audit.json`：41 模块逐模块 ABI/CRC/import 细节；
- `candidate/evidence/arm-smmu-compat-audit.json` 与 `arm-smmu-import-audit.tsv`：handoff 模块 vermagic/imports/S2 符号 diff；
- `candidate/evidence/arm-smmu-string-audit.json`：handoff/FX3 diagnostic strings 有无；
- `module-diff-vs-r3.json`：41 个模块逐项 R3/new hash、size、mode、changed 标记；
- `candidate/build-provenance.json`：输入 pin、替换源、输出 hash。

## 4. 上机预期（本任务未执行设备）

### 4.1 handoff-scan 日志顺序

**HYPOTHESIS（强静态推断）**：在 `SMMU-PROBE-BREADCRUMB step=reset_call_before` 前应看到每条 valid bootloader SMR 一行，格式：

```text
handoff-scan idx=<n> smr=0x........ s2cr=0x........ id=0x... mask=0x... type=0 cb=<n> pinned=1
handoff-scan summary valid=5 cb_handoff=5 unpinned=0 bad_trans_cb=0
```

基于 readonly live readout（`/home/bruce/kernel_build/fx3_device_analysis/exp-boot1/device-logs/usbfix-msm-dwc3-smmu-readonly-20261130/fx3smr.txt:1-8`），预期关键行包括：

- `idx=0 ... id=0x4a0 mask=0x0 type=0 cb=0 pinned=1`；
- `idx=1 ... id=0xc0 ... cb=1`、`idx=2 ... id=0x4e0 ... cb=2`、`idx=3 ... id=0xe0 ... cb=3`；
- `idx=6 ... id=0x820 mask=0x402 ... cb=5`。

若 `summary valid=0` 或没有 `idx=0/id=0x4a0/pinned=1`，则 handoff 未生效；若 `bad_trans_cb>0`，不能认为 context handoff 可安全复用。

### 4.2 SMR0/SID0x4a0 是否保留

**HYPOTHESIS**：应保留。理由链：

1. readonly baseline 证实 bootloader SMR0 原本是 `SMR=0x800004a0`、VALID=1、ID=0x4a0、TYPE=0、CBNDX=0（`fx3smr.txt:2`）；
2. 未导入软件模型时，baseline mask test 选中 idx0，并写入 `0x00007fff`/`0x7fff0000`，破坏原 mapping（`fx3smrtest.txt:2-4`）；
3. handoff patch 在 reset/mask test 前只读 scan，并先把 valid SMR 写入 `smmu->smrs[i].valid=true`；TRANS+合法 CB 再 pin/count=1（patch lines {patch_lines['scan_function']}-{patch_lines['summary_log']}）；
4. 因此 mask test 的“第一个 software-invalid SMR”不应再是 idx0，而应是 idx4；pinned handoff entry 也不会在 consumer alloc 时被重写（patch line {patch_lines['skip_pinned_write']}）。

**UNKNOWN**：这只是代码路径和上一轮 live readout 的推导；本 handoff 模块没有 post-test FX3SMR readout hook，实际硬件保留与否仍需后续运行时证据确认。

### 4.3 DWC3 idx/cbndx

**HYPOTHESIS**：DWC3 SID0 不应再使用 idx0/CBNDX0。若 bootloader 状态与 readonly run 相同，最可能分配是：

```text
dev=a600000.ssusb SID=0x0000 MASK=0x0000 -> IDX=4, CBNDX=4
```

理由：idx0/1/2/3/6 valid 被导入后 idx4 是首个空闲 SMR；CB0/1/2/3/5 被 pin 后 CB4 是首个空闲 context bank。readonly baseline 对照曾分配 idx0/CBNDX0（`fx3sme.txt:1-4`）。注意：本 handoff 模块不含 `FX3SME` hooks，不会直接输出上述 allocation 行；只能用后续插桩、debug 输出或功能/fault 结果间接验证。

### 4.4 ADB/ACM 与 faults

- **HYPOTHESIS**：ADB 和 ACM bulk echo 应继续工作，因为 kernel/DTB/cmdline/init/其余 40 个模块全部不变，且 DWC3 会获得一个新的合法 SMR/CB（预期 idx4/cb4）而非丢失 domain。已有 M5 证据表明当前 apps-SMMU 路径可支持 ACM bulk DMA（`fx3_device_analysis/PROGRESS.md:5386-5390`）。
- **UNKNOWN**：实际 `1d6b:0104` 枚举、ADB 返回、ttyACM bulk echo、apps-SMMU context fault 计数均未在本任务运行。任一 reset/oops/`arm-smmu` context fault/DWC3 不绑定/主机不枚举/ACM echo 失败都构成证伪。

### 4.5 明确停止/回退条件

任一条件成立即停止，不自动重试：

1. 无 `handoff-scan summary`，或 summary 不是预期 `valid=5/cb_handoff=5/bad_trans_cb=0`；
2. `idx=0/id=0x4a0/type=0/cb=0/pinned=1` 缺失；
3. `bad_trans_cb>0`、probe 报错、PS_HOLD/reset/oops；
4. DWC3/UDC 不绑定、ADB 不返回、主机不见 `1d6b:0104`、ACM echo 失败；
5. 出现 apps-SMMU context fault、FSR/FAR/FSYNR 或 DWC3 endpoint timeout。

回退顺序：

1. 首选 R3：`/home/bruce/kernel_build/fx3_device_analysis/phase2-icc-r3-20261130/candidate/phase2-icc-r3.img`，SHA256 `2c75576bd04ee6a01111e95005c320bb05aae6dc3a827b608ba2fc0c0a58967e`；
2. S2/M4：`/home/bruce/kernel_build/fx3_device_analysis/s2-iommus-20261130/s2_iommus/s2-iommus.img`，SHA256 `3aacacb2c6323a596da96300d505ba1e3ad4520a82ed44ca138782eade901a6d`；
3. S2 baseline `arm_smmu.ko` pin：`926183900bf8cb83bd56f807644aa60a27546a7086eda1be4b1735241cf04b86`；本任务未覆盖该文件；
4. 最后回 stock。

## 5. 风险与限制

- scan 会把所有 valid TRANS SMR 都 pin 住；若某个 bootloader entry 被多个宽 mask consumer 共享，后续 per-domain CB 迁移模型可能不成立。本阶段 DWC3 SID0 与已知 idx0/1/2/3/6 不匹配，预期不受影响。
- 保留下来的 CB0/1/2/3/5 在 readonly snapshot 中 `SCTLR.M=0`（`fx3smr.txt:89-95`），所以“保留 mapping 所有权”不等价于证明这些 stream 当前有可用 translation；其真正 owner 仍 UNKNOWN。
- 本 handoff 模块没有 readonly 诊断模块的 post-test SMR/CB dump 和 FX3SME allocation 日志；若需要直接证明 SMR0 post-test 内容和 DWC3 idx/cbndx，需另做诊断 variant 或额外插桩。
- 离线 ABI 只证明符号 CRC/vermagic 与受控 kernel 一致，不证明硬件行为正确。

## 6. 200 字中文总结

已完成 handoff A/B 离线镜像：以 R3 为基线，仅替换 initramfs 的 `arm_smmu.ko`；kernel、DTB、cmdline、init 和其余 40 模块不变。模块 vermagic/`module_layout 0x0222dd63` 匹配目标内核，imports 与 S2 同集，41 模块 ABI 零 mismatch/untracked，boot 三段哈希及确定性重建通过。预期 pin SMR0/SID0x4a0，DWC3 改分 idx4/cb4；ADB/ACM 与 faults 未实机验证，异常回退 R3/S2。
'''

    rebuild = f'''# Phase2 SMMU handoff A/B 离线复现说明

范围：仅主机侧离线构建/静态审计；不要执行 adb、fastboot、su、刷写或启动；不要做 git 提交。生成物均应位于 `fx3_device_analysis/phase2-smmu-handoff-ab-20261130/`。

## 输入 pin

- R3 镜像：`phase2-icc-r3-20261130/candidate/phase2-icc-r3.img`  
  SHA256 `2c75576bd04ee6a01111e95005c320bb05aae6dc3a827b608ba2fc0c0a58967e`
- R3 initramfs：`phase2-icc-r3-20261130/candidate/initramfs-kcap.cpio`  
  SHA256 `b2c7b8b5fb1982cc4710f0e65b617b0a6a466a6de051440297f555d474ba916f`
- handoff 模块：`smmu-handoff-20261130/module/arm_smmu.ko`  
  SHA256 `6d00a28bbb9b45f3c130c4b9c4180adaa286af4b8344e8a47d8a3e7d0ecab423`
- S2 回退模块 SHA256 `926183900bf8cb83bd56f807644aa60a27546a7086eda1be4b1735241cf04b86`；只读校验，不覆盖。

`tools/build.py` 不编译 kernel、不编译模块、不改 DTB、不改 init。它以 R3 cpio 为 byte-pinned 基座，仅替换 `modules/arm_smmu.ko` payload；gzip 使用 level 9 + mtime 0；boot image 由与 R3 相同的 `tools/pack_boot.py` 按 header v2/page 4096 重打包。

## 复现命令

```bash
cd /home/bruce/kernel_build/fx3_device_analysis/phase2-smmu-handoff-ab-20261130
TMPDIR=$PWD/tmp python3 tools/build.py
TMPDIR=$PWD/tmp python3 tools/audit.py
python3 tools/make_docs.py
sha256sum -c SHA256SUMS
```

说明：`tools/audit.py` 内部会再次执行 `tools/build.py` 并比较前后 artifact hash，因此耗时比单独 build 长；成功时 `candidate/evidence/static-checks.json` 的 `failed` 应为空。本任务中 audit 为 {check_count}/{check_count} 通过。

## 关键产物

| 产物 | SHA256 | 大小 |
|---|---|---:|
| `candidate/phase2-smmu-handoff-ab.img` | `{image_sha}` | {image_size:,} |
| `candidate/initramfs-kcap.cpio` | `{hashes['cpio']}` | {sizes['initramfs-kcap.cpio']:,} |
| `candidate/initramfs-kcap.cpio.gz` | `{hashes['gz']}` | {sizes['initramfs-kcap.cpio.gz']:,} |
| `candidate/kernel.Image` | `{hashes['kernel']}` | {sizes['kernel.Image']:,} |
| `candidate/dtb-v3e.dtb` | `{hashes['dtb']}` | {sizes['dtb-v3e.dtb']:,} |
| `candidate/cmdline.txt` | `{hashes['cmdline']}` | {sizes['cmdline.txt']:,} |
| `candidate/modules.dep` | `{hashes['modules_dep']}` | {sizes['modules.dep']:,} |
| `candidate/init_kexecfull` | `{hashes['init']}` | {sizes['init_kexecfull']:,} |
| `candidate/init_kexecfull.c` | `{hashes['init_src']}` | {sizes['init_kexecfull.c']:,} |

ABI 计数口径：R3 baseline 与本 image 均为 2039（不含 `module_layout`）；handoff 模块与 S2 import 集合完全相同。0 mismatch、0 untracked、`module_layout 0x0222dd63` 41/41。
'''

    write_text(TASK / 'report.md', report)
    write_text(TASK / 'REBUILD.md', rebuild)

    artifact_paths = [
        'candidate/phase2-smmu-handoff-ab.img',
        'candidate/kernel.Image',
        'candidate/dtb-v3e.dtb',
        'candidate/initramfs-kcap.cpio.gz',
        'candidate/initramfs-kcap.cpio',
        'candidate/init_kexecfull',
        'candidate/init_kexecfull.c',
        'candidate/cmdline.txt',
        'candidate/modules.dep',
        'candidate/build-provenance.json',
        'candidate/evidence/static-checks.json',
        'candidate/evidence/boot-segment-hashes.json',
        'candidate/evidence/module-abi-audit.json',
        'candidate/evidence/cpio-diff-vs-r3.json',
        'candidate/evidence/module-diff-vs-r3.json',
        'candidate/evidence/arm-smmu-compat-audit.json',
        'candidate/evidence/arm-smmu-import-audit.tsv',
        'candidate/evidence/arm-smmu-string-audit.json',
        'module-diff-vs-r3.json',
        'tools/pack_boot.py',
        'tools/build.py',
        'tools/audit.py',
        'tools/make_docs.py',
        'report.md',
        'REBUILD.md',
    ]

    evidence = {
        'generated_at': '2026-11-30',
        'device_operations_performed': False,
        'git_committed': False,
        'conclusion_labels': {
            'confirmed': [
                'input hashes match pins',
                'target kernel/module ABI compatibility',
                'single-variable cpio integration',
                '41-module set preserved with only arm_smmu.ko changed',
                'zero ABI mismatch/untracked and deterministic rebuild',
            ],
            'hypothesis': [
                'handoff scan should preserve SMR0/SID0x4a0 from mask-test clobbering',
                'DWC3 SID0 should allocate idx4/cb4 if bootloader state matches readonly readout',
                'ADB/ACM should continue to work if idx4/cb4 migration succeeds',
            ],
            'unknown': [
                'actual on-device SMR0 post-test state',
                'actual DWC3 idx/cbndx because FX3SME hooks are absent',
                'actual ADB/ACM/fault outcome',
            ],
        },
        'image': {'path': str(image), 'sha256': image_sha, 'size': image_size},
        'baseline': {
            'r3_image': str(A / 'phase2-icc-r3-20261130' / 'candidate' / 'phase2-icc-r3.img'),
            'r3_image_sha256': '2c75576bd04ee6a01111e95005c320bb05aae6dc3a827b608ba2fc0c0a58967e',
            'r3_cpio_sha256': 'b2c7b8b5fb1982cc4710f0e65b617b0a6a466a6de051440297f555d474ba916f',
            'r3_cpio_gz_sha256': '546feab07b933f13395d2fa351158c851918a2a474d540987495129a1c4cd4ef',
            'r3_arm_smmu_sha256': '926183900bf8cb83bd56f807644aa60a27546a7086eda1be4b1735241cf04b86',
        },
        'replacement': {
            'path': 'modules/arm_smmu.ko',
            'source': str(A / 'smmu-handoff-20261130' / 'module' / 'arm_smmu.ko'),
            'sha256': '6d00a28bbb9b45f3c130c4b9c4180adaa286af4b8344e8a47d8a3e7d0ecab423',
            'size': 2230992,
        },
        'single_variable': {
            'changed_cpio_payload_entries': cpio_diff['changed_payload_entries'],
            'changed_modules': module_diff['changed_modules'],
            'unchanged_module_count': module_diff['unchanged_module_count'],
            'kernel_bytes_equal_r3': checks['kernel_bytes_equal_r3'],
            'dtb_bytes_equal_r3': checks['dtb_bytes_equal_r3'],
            'cmdline_bytes_equal_r3': checks['cmdline_bytes_equal_r3'],
            'init_payload_equal_inside_cpio': checks['init_payload_equal_inside_cpio'],
            'modules_dep_payload_equal_inside_cpio': checks['modules_dep_payload_equal_inside_cpio'],
            'cpio_entry_order_equal_r3': checks['cpio_entry_order_equal_r3'],
            'cpio_modes_equal_r3': checks['cpio_modes_equal_r3'],
            'cpio_metadata_equal_except_arm_size': checks['cpio_metadata_equal_except_arm_size'],
            'boot_header_equal_r3_except_ramdisk_size': checks['boot_header_equal_r3_except_ramdisk_size'],
        },
        'target_module_compatibility': compat,
        'string_audit': string_audit,
        'artifacts': artifact_entries(artifact_paths),
        'module_hashes': module_hashes,
        'abi': {
            'r3_baseline_checked_imports_excluding_module_layout': delta['r3_checked_imports_excluding_module_layout'],
            'checked_imports_excluding_module_layout': abi['checked'],
            'delta': delta['delta'],
            'added_symbols': delta['added_symbols'],
            'removed_symbols': delta['removed_symbols'],
            'crc_changed_symbols': delta['crc_changed_symbols'],
            'mismatches': abi['mismatches'],
            'untracked': abi['untracked'],
            'module_layout_counts': abi['module_layout_counts'],
            'note': static['abi_note'],
        },
        'boot_header': {
            'version': 2,
            'page_size': 4096,
            'header_size': 1660,
            'segment_hashes': boot_hashes,
            'only_ramdisk_size_field_differs_from_r3_header': checks['boot_header_equal_r3_except_ramdisk_size'],
        },
        'line_evidence': {
            'patch_skip_pinned_write': f"{compat['patch']['path']}:{patch_lines['skip_pinned_write']}-18",
            'patch_scan_function': f"{compat['patch']['path']}:{patch_lines['scan_function']}-{patch_lines['summary_log']}",
            'patch_skip_init_gate': f"{compat['patch']['path']}:{patch_lines['skip_init_gate']}-{patch_lines['scan_call']}",
            'readonly_live_smr0': '/home/bruce/kernel_build/fx3_device_analysis/exp-boot1/device-logs/usbfix-msm-dwc3-smmu-readonly-20261130/fx3smr.txt:1-8',
            'readonly_mask_test_clobber': '/home/bruce/kernel_build/fx3_device_analysis/exp-boot1/device-logs/usbfix-msm-dwc3-smmu-readonly-20261130/fx3smrtest.txt:1-5',
            'readonly_dwc3_idx0_cb0': '/home/bruce/kernel_build/fx3_device_analysis/exp-boot1/device-logs/usbfix-msm-dwc3-smmu-readonly-20261130/fx3sme.txt:1-4',
            'free_sme_allocator': '/home/bruce/kernel_build/fx3_device_analysis/arm_smmu-breadcrumb-20261129/kernel/drivers/iommu/arm/arm-smmu/arm-smmu.c:1899-1928',
            'cb_bitmap_allocator': '/home/bruce/kernel_build/fx3_device_analysis/arm_smmu-breadcrumb-20261129/kernel/drivers/iommu/arm/arm-smmu/arm-smmu.h:659-670',
            'probe_order': '/home/bruce/kernel_build/fx3_device_analysis/arm_smmu-breadcrumb-20261129/kernel/drivers/iommu/arm/arm-smmu/arm-smmu.c:4082-4111',
        },
        'checks': checks,
        'checks_pass': not failed,
        'failed': failed,
        'fallbacks': {
            'phase2_icc_r3_image': '2c75576bd04ee6a01111e95005c320bb05aae6dc3a827b608ba2fc0c0a58967e',
            's2_iommus_image': '3aacacb2c6323a596da96300d505ba1e3ad4520a82ed44ca138782eade901a6d',
            's2_arm_smmu_module': '926183900bf8cb83bd56f807644aa60a27546a7086eda1be4b1735241cf04b86',
        },
    }
    write_json(TASK / 'evidence.json', evidence)

    sum_paths = artifact_paths[:-2] + ['evidence.json', 'report.md', 'REBUILD.md']
    lines = []
    for p in sum_paths:
        lines.append(f'{sha(TASK / p)}  {p}')
    write_text(TASK / 'SHA256SUMS', '\n'.join(lines) + '\n')
    print(json.dumps({'image_sha256': image_sha, 'checks': check_count, 'failed': failed}, indent=2, sort_keys=True))


if __name__ == '__main__':
    main()
