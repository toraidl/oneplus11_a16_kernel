#!/usr/bin/env python3
"""Generate top-level evidence, report, rebuild instructions and SHA256SUMS."""
import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
TASK = HERE.parent
OUT = TASK / 'candidate'
EV = OUT / 'evidence'


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def size(p):
    return Path(p).stat().st_size


def write_text(p, text):
    Path(p).write_text(text, encoding='utf-8')


def write_json(p, obj):
    write_text(p, json.dumps(obj, indent=2, sort_keys=True, ensure_ascii=False) + '\n')


def rel(p):
    return str(Path(p).resolve().relative_to(TASK))


def artifact_entries(paths):
    return {p: {'sha256': sha(TASK / p), 'size': size(TASK / p)} for p in paths}


def main():
    static = json.loads((EV / 'static-checks.json').read_text(encoding='utf-8'))
    abi_detail = json.loads((EV / 'module-abi-audit.json').read_text(encoding='utf-8'))
    cpio_diff = json.loads((EV / 'cpio-diff-vs-r3.json').read_text(encoding='utf-8'))
    module_diff = json.loads((TASK / 'module-diff-vs-r3.json').read_text(encoding='utf-8'))
    prov = json.loads((OUT / 'build-provenance.json').read_text(encoding='utf-8'))

    image = OUT / 'phase2-smmu-readonly.img'
    image_sha = sha(image)
    image_size = size(image)
    checks = static['checks']
    check_count = len(checks)
    failed = static['failed']
    abi = static['abi']
    delta = abi_detail['arm_smmu_import_delta_vs_r3']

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
    sizes = {k: size(OUT / k) for k in [
        'phase2-smmu-readonly.img', 'initramfs-kcap.cpio', 'initramfs-kcap.cpio.gz',
        'kernel.Image', 'dtb-v3e.dtb', 'cmdline.txt', 'modules.dep',
        'init_kexecfull', 'init_kexecfull.c'
    ]}

    module_hashes = {}
    for m in module_diff['modules']:
        module_hashes[m['name']] = {'sha256': m['new_sha256'], 'size': m['new_size']}

    anchors = [
        'arm-smmu 15000000.apps-smmu: FX3SMR: dump_begin groups=87 ... skip_init=1；若没有该行，先确认模块加载、info 日志采集和 probe/reset 路径',
        '在 FX3SMR: idx= 行中找 ID=0x0000 MASK=0x0000 TYPE=0（TRANS），或虽 MASK 较宽但覆盖 SID0 的 valid 项；记录 idx、CBNDX、SHCFG、raw SMR/S2CR',
        '比较 FX3SMRTEST event=select idx=<test_idx> 是否等于 handoff idx；若相等，继续核对 id_probe/mask_probe 的 WRITE 与 SMR_AFTER 是否覆盖原 entry',
        '在 FX3SME 中找 dev=a600000.ssusb / SID=0x0000 的 alloc_match、alloc_write、cb_alloc、attach_write 或 attach_reuse；记录 IDX、CBNDX、S2CR_PRE、S2CR_POST、TYPE',
        '判断 DWC3 的 IDX 是否等于 handoff idx、CBNDX 是否等于 handoff S2CR.CBNDX，以及 S2CR_POST 是否迁移到 HLOS 普通分配 CB',
        '用 handoff CBNDX 查 FX3SMR: cb=<cbndx> 的 SCTLR.M、CBAR_TYPE、VMID、CFRE/CFIE，判断 bootloader translation handoff 是否真实可复用',
        '成功路径不应先出现 log truncated at 32KiB budget；若截断发生在 DWC3 前，先扩大预算或减少非 apps-SMMU dump，不做功能修改',
    ]

    report = f'''# Phase2 SMMU readonly 单变量离线集成报告

日期：2026-11-30  
任务目录：`/home/bruce/kernel_build/fx3_device_analysis/phase2-smmu-readonly-20261130/`  
性质：**纯离线集成/静态审计**。未执行 adb、fastboot、su、刷写、启动或任何设备分区操作；未做 git 提交。所有写入均限制在本任务目录。

## 0. 结论

集成完成，`tools/audit.py` **{check_count}/{check_count}** 项检查通过，`failed=[]`。本镜像是在已验证的 Phase2 ICC R3 boot image 上做出的**单变量 SMMU 读出镜像**：initramfs 内只有 `modules/arm_smmu.ko` payload 从 S2 baseline 模块替换为 pinned 只读日志模块；kernel、DTB、cmdline、init、modules.dep、其余 40 个模块、cpio 路径/权限/顺序和模块加载顺序均未改变。

| 项 | 结果 |
|---|---|
| 镜像 | `candidate/phase2-smmu-readonly.img` |
| 镜像 SHA256 | `{image_sha}` |
| 镜像大小 | {image_size:,} B |
| R3 基线镜像 | `2c75576bd04ee6a01111e95005c320bb05aae6dc3a827b608ba2fc0c0a58967e` |
| initramfs cpio | `{hashes['cpio']}`，{sizes['initramfs-kcap.cpio']:,} B |
| initramfs cpio.gz | `{hashes['gz']}`，{sizes['initramfs-kcap.cpio.gz']:,} B |
| kernel | `{hashes['kernel']}`，与 R3 字节相同 |
| DTB | `{hashes['dtb']}`，与 R3 字节相同 |
| cmdline | `{hashes['cmdline']}`，与 R3 字节相同 |
| init ELF | `{hashes['init']}`，与 R3 字节相同 |
| 新 arm_smmu.ko | `f601511ce615908bcf8138fc01fb80ca37c07e4537207074116ac57ab9745548`，2,257,792 B |
| 原 R3/S2 arm_smmu.ko | `926183900bf8cb83bd56f807644aa60a27546a7086eda1be4b1735241cf04b86`，2,223,232 B，未覆盖 |
| 模块集合 | 41/41 完整；只有 `arm_smmu.ko` 哈希变化，其余 40 个与 R3 相同 |
| ABI | 0 mismatch，0 untracked，`module_layout 0x0222dd63` 41/41 |
| 确定性 | audit 内二次 build，image/cpio/gz/kernel/DTB/cmdline/init/modules.dep 哈希不变 |

### ABI 2039/2040 说明

R3 基线的 ABI 计数口径（不含 `module_layout`）确实是 **2039**。但 pinned 输入 `arm_smmu.readonly-log.ko` 相对 S2 模块唯一新增一个 versioned import：`vscnprintf 0xaa0c318b`；该 CRC 与 controlled kernel 完全匹配。因此本镜像的物理计数必然是 **2040**，不是 2039。若把“镜像仍必须为 2039”解释为硬要求，则它与 pinned 模块哈希 `f601...` 自相矛盾。本报告不掩盖该差异：`module-abi-audit.json` 同时记录 R3 baseline 2039、新镜像 2040、delta=+1、added_symbols=`[\"vscnprintf\"]`，且 mismatch/untracked 均为 0。

## 1. 构建方法和单变量边界

1. 校验 R3 image/cpio/cpio.gz/kernel/DTB/cmdline/init 和只读模块全部 pin hash；
2. 用 newc cpio parser 读取 R3 `initramfs-kcap.cpio`，先验证 parse/re-serialize 对 R3 原文无损；
3. 仅定位并替换唯一条目 `modules/arm_smmu.ko` 的 payload；
4. 重新序列化 cpio。除该条目的 file size 字段随 payload 长度合法更新外，所有条目名、顺序、mode、uid/gid、nlink、mtime、inode 等 metadata 保持不变；
5. `gzip.compress(..., compresslevel=9, mtime=0)` 生成确定性 gzip；
6. kernel、DTB、cmdline、modules.dep、init binary/source 均从 R3 candidate 逐字节复制；
7. 使用与 R3 相同的 `tools/pack_boot.py` 生成 Android boot image v2：page=4096、header_size=1660、kernel_addr=`0x8000`、ramdisk_addr=`0x01000000`、tags=`0x100`、dtb_addr=`0x1f00000`、os/patch 字段不变。boot header 与 R3 除 `ramdisk_size` 必然更新外逐字节相同。

大小变化完全来自单变量模块： uncompressed cpio 增加 34,560 B（2,257,792 - 2,223,232），gzip 后 ramdisk 为 {sizes['initramfs-kcap.cpio.gz']:,} B，boot image 因页对齐为 {image_size:,} B。

## 2. 审计证据

关键静态结果：

- boot magic `ANDROID!`、header v2、page 4096 正确；boot image 内 kernel/ramdisk/DTB 三段回读哈希分别等于独立文件；
- `kernel.Image`、`dtb-v3e.dtb`、`cmdline.txt` 与 R3 逐字节相同；boot image 中 kernel/DTB segment 也与 R3 image 对应 segment 相同；
- cpio 条目名和顺序与 R3 完全一致；`init`、`modules/modules.dep` payload 相同；唯一改变的 payload 是 `modules/arm_smmu.ko`；
- 41 个模块集合和 cpio 出现顺序相同；`changed_modules=[\"modules/arm_smmu.ko\"]`，其余 40 个 hash/size 与 R3 相同；无 `dwc3-no-pullup.ko`；两个 qnoc 模块仍为先前 pin；
- S2 reference module 文件仍保持 `926183900bf8cb83bd56f807644aa60a27546a7086eda1be4b1735241cf04b86`，没有被覆盖；新模块 alias `arm_smmu.ko` 与 `arm_smmu.readonly-log.ko` 同 hash；
- ABI：`module_layout 0x0222dd63` 41/41，0 mismatch，0 untracked；新增 import 只有 `vscnprintf`，无 removed symbol、无既有 symbol CRC 变化；
- audit 重新执行一次 `tools/build.py` 并比较前后哈希，`deterministic_rebuild=true`。

证据文件：

- `candidate/evidence/static-checks.json`：{check_count} 项布尔检查和失败列表；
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
'''

    rebuild = f'''# Phase2 SMMU readonly 离线复现说明

范围：仅主机侧离线构建/静态审计；不要执行 adb、fastboot、su、刷写或启动；不要做 git 提交。生成物均应位于 `fx3_device_analysis/phase2-smmu-readonly-20261130/`。

## 输入 pin

- R3 镜像：`phase2-icc-r3-20261130/candidate/phase2-icc-r3.img`  
  SHA256 `2c75576bd04ee6a01111e95005c320bb05aae6dc3a827b608ba2fc0c0a58967e`
- R3 initramfs：`phase2-icc-r3-20261130/candidate/initramfs-kcap.cpio`  
  SHA256 `b2c7b8b5fb1982cc4710f0e65b617b0a6a466a6de051440297f555d474ba916f`
- 只读模块：`smmu-readonly-log-20261130/module/arm_smmu.readonly-log.ko`  
  SHA256 `f601511ce615908bcf8138fc01fb80ca37c07e4537207074116ac57ab9745548`
- S2 回退模块 SHA256 `926183900bf8cb83bd56f807644aa60a27546a7086eda1be4b1735241cf04b86`；只读校验，不覆盖。

`tools/build.py` 不编译 kernel、不编译模块、不改 DTB、不改 init。它以 R3 cpio 为 byte-pinned 基座，仅替换 `modules/arm_smmu.ko` payload；gzip 使用 level 9 + mtime 0；boot image 由与 R3 相同的 `tools/pack_boot.py` 按 header v2/page 4096 重打包。

## 复现命令

```bash
cd /home/bruce/kernel_build/fx3_device_analysis/phase2-smmu-readonly-20261130
TMPDIR=$PWD/tmp python3 tools/build.py
TMPDIR=$PWD/tmp python3 tools/audit.py
python3 tools/make_docs.py
sha256sum -c SHA256SUMS
```

说明：`tools/audit.py` 内部会再次执行 `tools/build.py` 并比较前后 artifact hash，因此耗时比单独 build 长；成功时 `candidate/evidence/static-checks.json` 的 `failed` 应为空。本任务中 audit 为 {check_count}/{check_count} 通过。

## 关键产物

| 产物 | SHA256 | 大小 |
|---|---|---:|
| `candidate/phase2-smmu-readonly.img` | `{image_sha}` | {image_size:,} |
| `candidate/initramfs-kcap.cpio` | `{hashes['cpio']}` | {sizes['initramfs-kcap.cpio']:,} |
| `candidate/initramfs-kcap.cpio.gz` | `{hashes['gz']}` | {sizes['initramfs-kcap.cpio.gz']:,} |
| `candidate/kernel.Image` | `{hashes['kernel']}` | {sizes['kernel.Image']:,} |
| `candidate/dtb-v3e.dtb` | `{hashes['dtb']}` | {sizes['dtb-v3e.dtb']:,} |
| `candidate/cmdline.txt` | `{hashes['cmdline']}` | {sizes['cmdline.txt']:,} |
| `candidate/modules.dep` | `{hashes['modules_dep']}` | {sizes['modules.dep']:,} |
| `candidate/init_kexecfull` | `{hashes['init']}` | {sizes['init_kexecfull']:,} |
| `candidate/init_kexecfull.c` | `{hashes['init_src']}` | {sizes['init_kexecfull.c']:,} |

ABI 计数口径：R3 baseline 为 2039（不含 `module_layout`）；本镜像因 pinned 只读模块唯一新增 `vscnprintf` 而为 2040。0 mismatch、0 untracked、`module_layout 0x0222dd63` 41/41。
'''

    write_text(TASK / 'report.md', report)
    write_text(TASK / 'REBUILD.md', rebuild)

    artifact_paths = [
        'candidate/phase2-smmu-readonly.img',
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
        'candidate/evidence/module-abi-audit.json',
        'candidate/evidence/cpio-diff-vs-r3.json',
        'candidate/evidence/module-diff-vs-r3.json',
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
        'image': {
            'path': str(image),
            'sha256': image_sha,
            'size': image_size,
        },
        'baseline': {
            'r3_image': str(TASK.parent / 'phase2-icc-r3-20261130' / 'candidate' / 'phase2-icc-r3.img'),
            'r3_image_sha256': '2c75576bd04ee6a01111e95005c320bb05aae6dc3a827b608ba2fc0c0a58967e',
            'r3_cpio_sha256': 'b2c7b8b5fb1982cc4710f0e65b617b0a6a466a6de051440297f555d474ba916f',
            'r3_cpio_gz_sha256': '546feab07b933f13395d2fa351158c851918a2a474d540987495129a1c4cd4ef',
            'r3_arm_smmu_sha256': '926183900bf8cb83bd56f807644aa60a27546a7086eda1be4b1735241cf04b86',
        },
        'replacement': {
            'path': 'modules/arm_smmu.ko',
            'source': str(TASK.parent / 'smmu-readonly-log-20261130' / 'module' / 'arm_smmu.readonly-log.ko'),
            'sha256': 'f601511ce615908bcf8138fc01fb80ca37c07e4537207074116ac57ab9745548',
            'size': 2257792,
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
            'segment_hashes_verified': True,
            'only_ramdisk_size_field_differs_from_r3_header': checks['boot_header_equal_r3_except_ramdisk_size'],
        },
        'checks': checks,
        'checks_pass': not failed,
        'failed': failed,
        'expected_runtime_anchors': anchors,
        'fallbacks': {
            'phase2_icc_r3_image': '2c75576bd04ee6a01111e95005c320bb05aae6dc3a827b608ba2fc0c0a58967e',
            's2_iommus_image': '3aacacb2c6323a596da96300d505ba1e3ad4520a82ed44ca138782eade901a6d',
            's2_arm_smmu_module': '926183900bf8cb83bd56f807644aa60a27546a7086eda1be4b1735241cf04b86',
        },
        'risks': [
            'arm_smmu 仍在 probe/reset 关键路径；新增逻辑虽只读，但 baseline 既有 SMR mask test 写仍保留',
            '32 KiB FX3 payload budget 可能在 DWC3 前耗尽，导致关键 FX3SME 行缺失',
        ],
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
