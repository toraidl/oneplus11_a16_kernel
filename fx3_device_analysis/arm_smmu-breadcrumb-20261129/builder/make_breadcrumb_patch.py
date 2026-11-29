#!/usr/bin/env python3
"""Generate the arm_smmu probe-breadcrumb source overlay and unified patch.

The transformation is diagnostic-only: every inserted runtime statement is a
dev_info() breadcrumb.  Where single-statement error returns need an exit
breadcrumb, braces are added without changing the predicate, return value, or
any other control-flow semantics.
"""
from __future__ import annotations

import difflib
import hashlib
import json
import shutil
from pathlib import Path

ROOT = Path('/home/bruce/kernel_build/fx3_device_analysis/arm_smmu-breadcrumb-20261129')
BASE = ROOT / 'source' / 'baseline'
PATCHED = ROOT / 'source' / 'patched'
PATCH = ROOT / 'patch' / 'arm-smmu-probe-breadcrumb.patch'
GEN_EVIDENCE = ROOT / 'evidence' / 'patch-generation.json'

TAG = 'SMMU-PROBE-BREADCRUMB'


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open('rb') as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b''):
            h.update(chunk)
    return h.hexdigest()


def bc(dev: str, step: str, retexpr: str = '0', indent: str = '\t') -> list[str]:
    """Return a two-line kernel-style dev_info breadcrumb."""
    if retexpr == '0':
        return [
            f'{indent}dev_info({dev},\n',
            f'{indent}\t\t"{TAG} step={step} ret=0\\n");\n',
        ]
    return [
        f'{indent}dev_info({dev},\n',
        f'{indent}\t\t"{TAG} step={step} ret=%d\\n", {retexpr});\n',
    ]


class FuncEditor:
    """Line editor constrained to one C function body."""

    def __init__(self, lines: list[str], start_marker: str, end_marker: str):
        self.lines = lines
        self.start_marker = start_marker
        self.end_marker = end_marker

    def bounds(self) -> tuple[int, int]:
        try:
            start = next(i for i, line in enumerate(self.lines) if self.start_marker in line)
        except StopIteration as exc:
            raise RuntimeError(f'function start not found: {self.start_marker}') from exc
        try:
            end = next(i for i in range(start + 1, len(self.lines)) if self.end_marker in self.lines[i])
        except StopIteration as exc:
            raise RuntimeError(f'function end not found after {self.start_marker}: {self.end_marker}') from exc
        return start, end

    def find(self, target: str, occurrence: int = 1) -> int:
        start, end = self.bounds()
        seen = 0
        for i in range(start, end):
            if target in self.lines[i]:
                seen += 1
                if seen == occurrence:
                    return i
        raise RuntimeError(f'target not found in {self.start_marker}: {target!r} occurrence {occurrence}')

    def insert_before(self, target: str, insertion: list[str], occurrence: int = 1) -> None:
        idx = self.find(target, occurrence)
        self.lines[idx:idx] = insertion

    def insert_after(self, target: str, insertion: list[str], occurrence: int = 1) -> None:
        idx = self.find(target, occurrence)
        self.lines[idx + 1:idx + 1] = insertion

    def brace_if_return(self, if_target: str, step: str, retexpr: str) -> None:
        """Add an exit breadcrumb to a single-statement if-return.

        This adds braces around the existing return.  The predicate, ordering,
        and return value are unchanged; the only runtime addition is dev_info().
        """
        start, end = self.bounds()
        for idx in range(start, end):
            if if_target not in self.lines[idx]:
                continue
            stripped = self.lines[idx].rstrip('\n')
            if stripped.endswith('{'):
                continue
            ret_idx = idx + 1
            while ret_idx < end and not self.lines[ret_idx].strip():
                ret_idx += 1
            if ret_idx >= end or 'return' not in self.lines[ret_idx]:
                continue
            if_indent = self.lines[idx][:len(self.lines[idx]) - len(self.lines[idx].lstrip())]
            ret_indent = self.lines[ret_idx][:len(self.lines[ret_idx]) - len(self.lines[ret_idx].lstrip())]
            self.lines[idx] = stripped + ' {\n'
            insertion = bc('dev', step, retexpr, ret_indent)
            self.lines[ret_idx:ret_idx] = insertion
            close_idx = ret_idx + len(insertion) + 1
            self.lines.insert(close_idx, if_indent + '}\n')
            return
        raise RuntimeError(f'unbraced if-return not found for {if_target!r} in {self.start_marker}')


def transform_arm_smmu(lines: list[str]) -> None:
    reset = FuncEditor(lines, 'static void arm_smmu_device_reset', 'static int arm_smmu_id_size_to_bits')
    reset.insert_after('\tu32 reg;', bc('smmu->dev', 'reset_entry'))
    reset.insert_after('arm_smmu_gr0_write(smmu, ARM_SMMU_GR0_sGFSR, reg);',
                       bc('smmu->dev', 'reset_sgfsr_after'))
    reset.insert_after('#endif', bc('smmu->dev', 'reset_s2cr_loop_after'))
    reset.insert_after('arm_smmu_gr0_write(smmu, ARM_SMMU_GR0_TLBIALLNSNH, QCOM_DUMMY_VAL);',
                       bc('smmu->dev', 'reset_tlbi_after'))
    reset.insert_before('reg = arm_smmu_gr0_read(smmu, ARM_SMMU_GR0_sCR0);',
                        bc('smmu->dev', 'reset_scr0_read_before'))
    reset.insert_after('reg = arm_smmu_gr0_read(smmu, ARM_SMMU_GR0_sCR0);',
                       bc('smmu->dev', 'reset_scr0_read_after'))
    reset.insert_before('arm_smmu_tlb_sync_global(smmu);',
                        bc('smmu->dev', 'reset_tlb_sync_before'))
    reset.insert_after('arm_smmu_tlb_sync_global(smmu);',
                       bc('smmu->dev', 'reset_tlb_sync_after'))
    reset.insert_before('arm_smmu_gr0_write(smmu, ARM_SMMU_GR0_sCR0, reg);',
                        bc('smmu->dev', 'reset_scr0_write_before'))
    reset.insert_after('arm_smmu_gr0_write(smmu, ARM_SMMU_GR0_sCR0, reg);',
                       bc('smmu->dev', 'reset_scr0_write_after') +
                       bc('smmu->dev', 'reset_exit'))

    cfg = FuncEditor(lines, 'static int arm_smmu_device_cfg_probe', 'struct arm_smmu_match_data')
    cfg.insert_after('unsigned int num_context_banks_override = 0;',
                     bc('smmu->dev', 'cfg_probe_entry'))
    cfg.insert_before('if (arm_smmu_restore_sec_cfg(smmu, 0))',
                      bc('smmu->dev', 'cfg_sec_cfg_before'))
    cfg.insert_after('return -ENODEV;',
                     bc('smmu->dev', 'cfg_sec_cfg_after'), occurrence=1)
    cfg.insert_before('id = arm_smmu_gr0_read(smmu, ARM_SMMU_GR0_ID0);',
                      bc('smmu->dev', 'cfg_id0_before'))
    cfg.insert_after('id = arm_smmu_gr0_read(smmu, ARM_SMMU_GR0_ID0);',
                     bc('smmu->dev', 'cfg_id0_after'))
    cfg.insert_after('id = arm_smmu_gr0_read(smmu, ARM_SMMU_GR0_ID1);',
                     bc('smmu->dev', 'cfg_id1_after'))
    cfg.insert_after('id = arm_smmu_gr0_read(smmu, ARM_SMMU_GR0_ID2);',
                     bc('smmu->dev', 'cfg_id2_after'))
    cfg.insert_before('if (smmu->impl && smmu->impl->cfg_probe) {',
                      bc('smmu->dev', 'cfg_impl_before'))
    cfg.insert_after('ret = smmu->impl->cfg_probe(smmu);',
                     bc('smmu->dev', 'cfg_impl_after', 'ret', '\t\t'))
    cfg.insert_before('\treturn 0;',
                      bc('smmu->dev', 'cfg_probe_success_exit'))

    probe = FuncEditor(lines, 'static int arm_smmu_device_probe', 'static int arm_smmu_device_remove')
    probe.insert_after('irqreturn_t (*global_fault)(int irq, void *dev);',
                       bc('dev', 'probe_entry'))

    probe.brace_if_return('if (!qcom_dma_iommu_is_ready())',
                          'probe_exit_fastmap_defer', '-EPROBE_DEFER')
    probe.insert_before('\t\treturn -ENOMEM;',
                        bc('dev', 'probe_exit_alloc_device', '-ENOMEM', '\t\t'), occurrence=1)
    probe.brace_if_return('if (err)', 'probe_exit_fw_probe', 'err')
    probe.brace_if_return('if (IS_ERR(smmu->base))',
                          'probe_exit_ioremap', '(int)PTR_ERR(smmu->base)')
    probe.brace_if_return('if (IS_ERR(smmu))',
                          'probe_exit_impl_init', '(int)PTR_ERR(smmu)')
    probe.insert_before('\tnum_irqs = 0;', bc('dev', 'impl_init_after'))
    probe.insert_before('\t\treturn -ENODEV;',
                        bc('dev', 'probe_exit_missing_context_irq', '-ENODEV', '\t\t'), occurrence=1)
    probe.insert_before('\t\treturn -ENOMEM;',
                        bc('dev', 'probe_exit_alloc_irqs', '-ENOMEM', '\t\t'), occurrence=2)
    probe.insert_before('\t\t\treturn -ENODEV;',
                        bc('dev', 'probe_exit_get_irq', '-ENODEV', '\t\t\t'), occurrence=1)
    probe.brace_if_return('if (IS_ERR(smmu->pwr))',
                          'probe_exit_power_resources', '(int)PTR_ERR(smmu->pwr)')

    probe.insert_before('err = arm_smmu_power_on(smmu->pwr);',
                        bc('dev', 'power_on_before'))
    probe.insert_after('err = arm_smmu_power_on(smmu->pwr);',
                       bc('dev', 'power_on_after', 'err'))
    probe.brace_if_return('if (err)', 'probe_exit_power_on', 'err')

    probe.insert_before('err = arm_smmu_device_cfg_probe(smmu);',
                        bc('dev', 'cfg_probe_call_before'))
    probe.insert_after('err = arm_smmu_device_cfg_probe(smmu);',
                       bc('dev', 'cfg_probe_call_after', 'err'))

    probe.insert_before('err = devm_request_threaded_irq(smmu->dev, smmu->irqs[i],',
                        bc('dev', 'irq_request_before', '0', '\t\t'))
    probe.insert_before('\t/* QCOM Additions */',
                        bc('dev', 'irq_requests_done'))

    probe.insert_before('err = iommu_device_register(&smmu->iommu, &arm_smmu_ops.iommu_ops, dev);',
                        bc('dev', 'iommu_device_register_before'))
    probe.insert_after('err = iommu_device_register(&smmu->iommu, &arm_smmu_ops.iommu_ops, dev);',
                       bc('dev', 'iommu_device_register_after', 'err'))

    probe.insert_before('arm_smmu_device_reset(smmu);',
                        bc('dev', 'reset_call_before'))
    probe.insert_after('arm_smmu_device_reset(smmu);',
                       bc('dev', 'reset_call_after'))
    probe.insert_before('arm_smmu_test_smr_masks(smmu);',
                        bc('dev', 'smr_mask_test_before'))
    probe.insert_after('arm_smmu_test_smr_masks(smmu);',
                       bc('dev', 'smr_mask_test_after'))
    probe.insert_before('arm_smmu_interrupt_selftest(smmu);',
                        bc('dev', 'interrupt_selftest_before'))
    probe.insert_after('arm_smmu_interrupt_selftest(smmu);',
                       bc('dev', 'interrupt_selftest_after'))

    probe.insert_before('\treturn 0;', bc('dev', 'probe_success_exit'))
    probe.insert_before('arm_smmu_power_off(smmu, smmu->pwr);',
                        bc('dev', 'probe_failure_exit', 'err'))
    probe.insert_after('arm_smmu_power_off(smmu, smmu->pwr);',
                       bc('dev', 'probe_failure_power_off_after', 'err'))


def transform_impl(lines: list[str]) -> None:
    fn = FuncEditor(lines, 'int arm_mmu500_reset', 'static const struct arm_smmu_impl arm_mmu500_impl')
    fn.insert_after('\tint i;', bc('smmu->dev', 'arm_mmu500_reset_entry'))
    fn.insert_before('reg = arm_smmu_gr0_read(smmu, ARM_SMMU_GR0_sACR);',
                     bc('smmu->dev', 'arm_mmu500_sacr_read_before'))
    fn.insert_after('reg = arm_smmu_gr0_read(smmu, ARM_SMMU_GR0_sACR);',
                    bc('smmu->dev', 'arm_mmu500_sacr_read_after'))
    fn.insert_after('arm_smmu_gr0_write(smmu, ARM_SMMU_GR0_sACR, reg);',
                    bc('smmu->dev', 'arm_mmu500_sacr_write_after'))
    fn.insert_before('\treturn 0;',
                     bc('smmu->dev', 'arm_mmu500_actlr_loop_after') +
                     bc('smmu->dev', 'arm_mmu500_reset_exit'))


def transform_qcom(lines: list[str]) -> None:
    cfg = FuncEditor(lines, 'static int qsmmuv500_cfg_probe', 'static int qsmmuv500_def_domain_type')
    cfg.insert_after('\tu32 val;',
                     bc('smmu->dev', 'sacr_cfg_entry') +
                     bc('smmu->dev', 'sacr_read_before'))
    cfg.insert_after('val = arm_smmu_gr0_read(smmu, ARM_SMMU_GR0_sACR);',
                     bc('smmu->dev', 'sacr_read_after'), occurrence=1)
    cfg.insert_after('arm_smmu_gr0_write(smmu, ARM_SMMU_GR0_sACR, val);',
                     bc('smmu->dev', 'sacr_write_after'))
    cfg.insert_after('val = arm_smmu_gr0_read(smmu, ARM_SMMU_GR0_sACR);',
                     bc('smmu->dev', 'sacr_readback_after'), occurrence=2)
    cfg.insert_before('\treturn 0;', bc('smmu->dev', 'sacr_cfg_exit'))

    create = FuncEditor(lines, 'struct arm_smmu_device *qsmmuv500_create',
                        'static struct arm_smmu_device *qsmmuv500_virt_create')
    create.insert_after('#endif', bc('dev', 'tbu_create_entry'))
    create.insert_before('ret = of_platform_populate(dev->of_node, NULL, NULL, dev);',
                         bc('dev', 'tbu_populate_before'))
    create.insert_after('ret = of_platform_populate(dev->of_node, NULL, NULL, dev);',
                        bc('dev', 'tbu_populate_after', 'ret'))
    create.insert_before('ret = device_for_each_child(dev, data, qsmmuv500_tbu_register);',
                         bc('dev', 'tbu_register_before'))
    create.insert_after('ret = device_for_each_child(dev, data, qsmmuv500_tbu_register);',
                        bc('dev', 'tbu_register_after', 'ret'))
    create.insert_before('\treturn &data->smmu;', bc('dev', 'tbu_create_exit'))


def transform(path: Path) -> None:
    text = path.read_text()
    lines = text.splitlines(keepends=True)
    if path.name == 'arm-smmu.c':
        transform_arm_smmu(lines)
    elif path.name == 'arm-smmu-impl.c':
        transform_impl(lines)
    elif path.name == 'arm-smmu-qcom.c':
        transform_qcom(lines)
    else:
        return
    path.write_text(''.join(lines))


def main() -> None:
    if PATCHED.exists():
        shutil.rmtree(PATCHED)
    shutil.copytree(BASE, PATCHED)

    for name in ['arm-smmu.c', 'arm-smmu-impl.c', 'arm-smmu-qcom.c']:
        transform(PATCHED / name)

    chunks: list[str] = []
    changed: list[dict[str, object]] = []
    for base_path in sorted(p for p in BASE.iterdir() if p.is_file()):
        patched_path = PATCHED / base_path.name
        before = base_path.read_text().splitlines(keepends=True)
        after = patched_path.read_text().splitlines(keepends=True)
        if before == after:
            continue
        diff = list(difflib.unified_diff(
            before,
            after,
            fromfile=f'a/{base_path.name}',
            tofile=f'b/{patched_path.name}',
            lineterm='',
        ))
        # difflib with lineterm='' retains input newlines on context lines but
        # produces header lines without them.  Normalize every record to LF.
        normalized = []
        for line in diff:
            normalized.append(line if line.endswith('\n') else line + '\n')
        chunks.extend(normalized)
        plus = sum(1 for line in normalized if line.startswith('+') and not line.startswith('+++'))
        minus = sum(1 for line in normalized if line.startswith('-') and not line.startswith('---'))
        changed.append({
            'file': base_path.name,
            'baseline_sha256': sha256(base_path),
            'patched_sha256': sha256(patched_path),
            'added_lines': plus,
            'removed_lines': minus,
            'breadcrumb_count': patched_path.read_text().count(TAG),
        })

    PATCH.parent.mkdir(parents=True, exist_ok=True)
    PATCH.write_text(''.join(chunks))

    required_steps = [
        'probe_entry', 'impl_init_after', 'tbu_populate_before', 'tbu_populate_after',
        'power_on_before', 'power_on_after', 'cfg_probe_entry', 'cfg_id0_before',
        'cfg_id0_after', 'cfg_id1_after', 'cfg_id2_after', 'sacr_read_before',
        'sacr_read_after', 'sacr_write_after', 'irq_requests_done',
        'iommu_device_register_after', 'reset_entry', 'reset_sgfsr_after',
        'reset_s2cr_loop_after', 'reset_tlbi_after', 'reset_tlb_sync_after',
        'reset_scr0_write_before', 'reset_scr0_write_after', 'probe_success_exit',
        'probe_failure_exit',
    ]
    patched_text = ''.join((PATCHED / name).read_text() for name in ['arm-smmu.c', 'arm-smmu-impl.c', 'arm-smmu-qcom.c'])
    missing = [step for step in required_steps if f'step={step} ' not in patched_text]

    record = {
        'baseline_dir': str(BASE),
        'patched_dir': str(PATCHED),
        'patch': str(PATCH),
        'patch_sha256': sha256(PATCH),
        'patch_bytes': PATCH.stat().st_size,
        'changed_files': changed,
        'breadcrumb_count_total': patched_text.count(TAG),
        'required_steps': required_steps,
        'missing_required_steps': missing,
        'control_flow_note': 'Only dev_info() statements are inserted. Braces added around pre-existing single-statement error returns do not change predicates, ordering, return values, or goto targets.',
    }
    GEN_EVIDENCE.parent.mkdir(parents=True, exist_ok=True)
    GEN_EVIDENCE.write_text(json.dumps(record, indent=2, ensure_ascii=False) + '\n')

    if missing:
        raise SystemExit(f'missing required breadcrumb steps: {missing}')
    print(json.dumps({
        'patch': str(PATCH),
        'patch_sha256': record['patch_sha256'],
        'changed_files': changed,
        'breadcrumb_count_total': record['breadcrumb_count_total'],
        'missing_required_steps': missing,
    }, indent=2, ensure_ascii=False))


if __name__ == '__main__':
    main()
