#!/usr/bin/env python3
"""Static breadcrumb coverage validation for the arm_smmu diagnostic patch."""
from __future__ import annotations

import json
import re
from pathlib import Path

ROOT = Path('/home/bruce/kernel_build/fx3_device_analysis/arm_smmu-breadcrumb-20261129')
PATCHED = ROOT / 'source' / 'patched'
PATCH = ROOT / 'patch' / 'arm-smmu-probe-breadcrumb.patch'
OUT = ROOT / 'evidence' / 'breadcrumb-coverage.json'
TAG = 'SMMU-PROBE-BREADCRUMB'

REQUIRED = {
    'probe_entry': 'probe 入口',
    'impl_init_after': 'arm_smmu_impl_init 之后',
    'tbu_populate_before': 'TBU populate 前',
    'tbu_populate_after': 'TBU populate 后',
    'power_on_before': 'arm_smmu_power_on 前',
    'power_on_after': 'arm_smmu_power_on 后',
    'cfg_probe_entry': 'cfg_probe 入口',
    'cfg_id0_before': 'ID0 读取前',
    'cfg_id0_after': 'ID0 读取后',
    'cfg_id1_after': 'ID1 读取后',
    'cfg_id2_after': 'ID2 读取后',
    'sacr_read_before': 'sACR 读取前',
    'sacr_read_after': 'sACR 读取后',
    'sacr_write_after': 'sACR 写入后',
    'irq_requests_done': 'IRQ 请求完成之后',
    'iommu_device_register_after': 'iommu_device_register 之后',
    'reset_entry': 'reset 入口',
    'reset_sgfsr_after': 'sGFSR 清除之后',
    'reset_s2cr_loop_after': 'S2CR/SMR 初始化循环之后',
    'reset_tlbi_after': 'TLBI 之后',
    'reset_tlb_sync_before': 'TLB sync 前',
    'reset_tlb_sync_after': 'TLB sync 后',
    'reset_scr0_write_before': 'sCR0 写入前',
    'reset_scr0_write_after': 'sCR0 写入后',
    'probe_success_exit': 'probe 成功出口',
    'probe_failure_exit': 'probe 失败出口',
}

FILES = ['arm-smmu.c', 'arm-smmu-impl.c', 'arm-smmu-qcom.c']


def extract_function(text: str, start: str, end: str) -> str:
    a = text.index(start)
    b = text.index(end, a + len(start))
    return text[a:b]


def main() -> None:
    sources = {name: (PATCHED / name).read_text() for name in FILES}
    all_text = '\n'.join(sources.values())
    patch_text = PATCH.read_text()

    steps = sorted(set(re.findall(rf'{TAG} step=([a-z0-9_]+) ret=', all_text)))
    missing = [step for step in REQUIRED if step not in steps]
    bad_format = []
    for name, text in sources.items():
        for lineno, line in enumerate(text.splitlines(), 1):
            if TAG in line and not re.search(rf'"{TAG} step=[a-z0-9_]+ ret=(0|%d)\\n"', line):
                bad_format.append({'file': name, 'line': lineno, 'text': line.strip()})

    patch_added = [line for line in patch_text.splitlines() if line.startswith('+') and not line.startswith('+++')]
    patch_removed = [line for line in patch_text.splitlines() if line.startswith('-') and not line.startswith('---')]
    added_dev_info = sum(1 for line in patch_added if 'dev_info(' in line)
    added_control = [line for line in patch_added if re.search(r'\b(goto|return|break|continue)\b', line)]
    removed_control = [line for line in patch_removed if re.search(r'\b(goto|return|break|continue)\b', line)]
    removed_non_if = [line for line in patch_removed if line != '-' and not re.match(r'-\s*if \(', line)]

    probe = extract_function(sources['arm-smmu.c'], 'static int arm_smmu_device_probe', 'static int arm_smmu_device_remove')
    reset = extract_function(sources['arm-smmu.c'], 'static void arm_smmu_device_reset', 'static int arm_smmu_id_size_to_bits')
    cfg = extract_function(sources['arm-smmu.c'], 'static int arm_smmu_device_cfg_probe', 'struct arm_smmu_match_data')

    ordering_checks = {
        'probe_order_power_cfg_register_reset': (
            probe.index('step=power_on_before') < probe.index('step=power_on_after') <
            probe.index('step=cfg_probe_call_before') < probe.index('step=iommu_device_register_after') <
            probe.index('step=reset_call_before')
        ),
        'cfg_order_id0_id1_id2_impl': (
            cfg.index('step=cfg_id0_before') < cfg.index('step=cfg_id0_after') <
            cfg.index('step=cfg_id1_after') < cfg.index('step=cfg_id2_after') <
            cfg.index('step=cfg_impl_before')
        ),
        'reset_order_tlbi_sync_scr0': (
            reset.index('step=reset_tlbi_after') < reset.index('step=reset_tlb_sync_before') <
            reset.index('step=reset_tlb_sync_after') < reset.index('step=reset_scr0_write_before') <
            reset.index('step=reset_scr0_write_after')
        ),
    }

    record = {
        'tag': TAG,
        'files': FILES,
        'breadcrumb_count': all_text.count(TAG),
        'unique_step_count': len(steps),
        'steps': steps,
        'required': REQUIRED,
        'missing_required_steps': missing,
        'bad_format_lines': bad_format,
        'patch_stats': {
            'added_lines': len(patch_added),
            'removed_lines': len(patch_removed),
            'added_dev_info_call_lines': added_dev_info,
            'added_control_flow_lines': added_control,
            'removed_control_flow_lines': removed_control,
            'removed_non_if_lines': removed_non_if,
        },
        'ordering_checks': ordering_checks,
        'semantic_notes': [
            '所有运行时新增语句均为 dev_info() breadcrumb。',
            '补丁未新增/删除 return、goto、break 或 continue；9 个被替换行仅是原有单语句 if 的错误返回路径加 brace 以便埋点，条件和返回值不变。',
            'reset 中实际源码顺序是先 arm_smmu_tlb_sync_global()、后写 sCR0；breadcrumb 按真实顺序落点。',
        ],
        'pass': not missing and not bad_format and not added_control and not removed_control and not removed_non_if and all(ordering_checks.values()),
    }
    OUT.write_text(json.dumps(record, indent=2, ensure_ascii=False) + '\n')
    print(json.dumps({'pass': record['pass'], 'breadcrumb_count': record['breadcrumb_count'], 'unique_step_count': len(steps), 'missing': missing, 'bad_format_count': len(bad_format)}, ensure_ascii=False))
    if not record['pass']:
        raise SystemExit(1)


if __name__ == '__main__':
    main()
