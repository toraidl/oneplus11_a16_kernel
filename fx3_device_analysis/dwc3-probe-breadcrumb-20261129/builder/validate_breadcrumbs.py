#!/usr/bin/env python3
from pathlib import Path
import json
import re
import subprocess

TASK = Path('/home/bruce/kernel_build/fx3_device_analysis/dwc3-probe-breadcrumb-20261129')
SRC = TASK / 'modules/dwc3-msm-core.c'
MODULE = TASK / 'out/dwc3-msm.ko'
OUT = TASK / 'evidence/breadcrumb-coverage.json'

required_steps = [
    'get_clk_gdsc', 'irq_loop_required', 'irq_loop_request',
    'core_base_resource', 'core_base_ioremap', 'tcsr_ioremap',
    'ahb2phy', 'dbm', 'pwr_event', 'parse_params', 'dma_mask',
    'dwc3_child', 'parse_core_params', 'role_switch', 'extcon',
]

lines = SRC.read_text(encoding='utf-8').splitlines()
start = next(i for i, line in enumerate(lines) if line.startswith('static int dwc3_msm_probe'))
end = next(i for i in range(start + 1, len(lines)) if lines[i].startswith('static int dwc3_msm_remove'))
probe = lines[start:end]

crumb_re = re.compile(r'DWC3-PROBE-BREADCRUMB step=([A-Za-z0-9_]+)')
steps_in_source = sorted(set(crumb_re.findall('\n'.join(probe))))

goto_rows = []
for idx, line in enumerate(probe):
    if 'goto err;' not in line and 'goto put_dwc3;' not in line:
        continue
    target = 'err' if 'goto err;' in line else 'put_dwc3'
    found = None
    distance = None
    for back in range(idx - 1, max(-1, idx - 12), -1):
        match = crumb_re.search(probe[back])
        if match:
            found = match.group(1)
            distance = idx - back
            break
    goto_rows.append({
        'line': start + idx + 1,
        'target': target,
        'breadcrumb_step': found,
        'breadcrumb_distance_lines': distance,
        'covered': found is not None,
    })

strings_out = subprocess.check_output(['strings', str(MODULE)], text=True, errors='replace')
steps_in_module = sorted(set(crumb_re.findall(strings_out)))
missing_source = [step for step in required_steps if step not in steps_in_source]
missing_module = [step for step in required_steps if step not in steps_in_module]

result = {
    'source': str(SRC),
    'module': str(MODULE),
    'probe_start_line': start + 1,
    'probe_end_line': end,
    'goto_err_count': sum(1 for row in goto_rows if row['target'] == 'err'),
    'goto_put_dwc3_count': sum(1 for row in goto_rows if row['target'] == 'put_dwc3'),
    'goto_rows': goto_rows,
    'all_goto_error_paths_covered': all(row['covered'] for row in goto_rows),
    'required_steps': required_steps,
    'steps_in_source': steps_in_source,
    'steps_in_module': steps_in_module,
    'missing_required_steps_in_source': missing_source,
    'missing_required_steps_in_module': missing_module,
    'breadcrumb_format_strings_in_module': len(steps_in_module),
}
result['pass'] = (
    result['all_goto_error_paths_covered']
    and not missing_source
    and not missing_module
    and result['goto_err_count'] == 12
    and result['goto_put_dwc3_count'] == 2
)
OUT.write_text(json.dumps(result, indent=2, sort_keys=True) + '\n', encoding='utf-8')
print(json.dumps(result, indent=2, sort_keys=True))
if not result['pass']:
    raise SystemExit(1)
