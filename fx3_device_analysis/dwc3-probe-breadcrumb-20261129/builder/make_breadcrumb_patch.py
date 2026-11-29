#!/usr/bin/env python3
from pathlib import Path
import difflib
import hashlib
import json

TASK = Path('/home/bruce/kernel_build/fx3_device_analysis/dwc3-probe-breadcrumb-20261129')
BASE = Path('/home/bruce/kernel_build/fx3_device_analysis/dwc3-gdsc-only-patch-20261129/modules/dwc3-msm-core.c')
EXPECTED_BASE_SHA256 = '1aa8c0cff678bcc12a03ec02fd6ff2d254add46e248f4f7514f330989c7b8d17'
OUT_PATCH = TASK / 'patch/dwc3-msm-probe-breadcrumb.patch'
OUT_SOURCE = TASK / 'patch/work/dwc3-msm-core.breadcrumb.c'
OUT_JSON = TASK / 'evidence/patch-generation.json'

def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()

def replace_once(text: str, old: str, new: str, name: str) -> str:
    count = text.count(old)
    if count != 1:
        raise RuntimeError(f'{name}: expected exactly one anchor, found {count}')
    return text.replace(old, new, 1)

# All transformations are pure insertions. No existing source line is removed or rewritten.
base_bytes = BASE.read_bytes()
base_sha = sha256_bytes(base_bytes)
if base_sha != EXPECTED_BASE_SHA256:
    raise RuntimeError(f'base hash mismatch: {base_sha}')
text = base_bytes.decode('utf-8')
original_text = text
insertions = []

def add(name: str, old: str, insertion: str):
    global text
    insertions.append(name)
    text = replace_once(text, old, insertion + old, name)

# Probe entry checkpoint. ENOMEM allocation failures cannot return -22 and are not
# rewritten; keeping this patch pure-addition avoids any control-flow change.
add('probe_entry',
'''\tmdwc = devm_kzalloc(&pdev->dev, sizeof(*mdwc), GFP_KERNEL);
\tif (!mdwc)
\t\treturn -ENOMEM;
''',
'''\tdev_err(&pdev->dev,
\t\t"DWC3-PROBE-BREADCRUMB step=probe_entry ret=0\\n");
''')

text = replace_once(text,
'''\tif (!mdwc->dwc3_wq) {
\t\tpr_err("%s: Unable to create workqueue dwc3_wq\\n", __func__);
\t\treturn -ENOMEM;
\t}
''',
'''\tif (!mdwc->dwc3_wq) {
\t\tpr_err("%s: Unable to create workqueue dwc3_wq\\n", __func__);
\t\tdev_err(&pdev->dev,
\t\t\t"DWC3-PROBE-BREADCRUMB step=alloc_dwc3_wq ret=-12\\n");
\t\treturn -ENOMEM;
\t}
''', 'alloc_dwc3_wq_return')
insertions.append('alloc_dwc3_wq_return')

text = replace_once(text,
'''\tif (!mdwc->sm_usb_wq) {
\t\tdestroy_workqueue(mdwc->dwc3_wq);
\t\treturn -ENOMEM;
\t}
''',
'''\tif (!mdwc->sm_usb_wq) {
\t\tdev_err(&pdev->dev,
\t\t\t"DWC3-PROBE-BREADCRUMB step=alloc_sm_usb_wq ret=-12\\n");
\t\tdestroy_workqueue(mdwc->dwc3_wq);
\t\treturn -ENOMEM;
\t}
''', 'alloc_sm_usb_wq_return')
insertions.append('alloc_sm_usb_wq_return')

# Error exits in probe order.
text = replace_once(text,
'''\t\tmdwc->redriver = NULL;
\t\tgoto err;
''',
'''\t\tmdwc->redriver = NULL;
\t\tdev_err(&pdev->dev,
\t\t\t"DWC3-PROBE-BREADCRUMB step=redriver ret=%d\\n", ret);
\t\tgoto err;
''', 'redriver')
insertions.append('redriver')

text = replace_once(text,
'''\t\tdev_err(&pdev->dev, "error getting clock or gdsc.\\n");
\t\tgoto err;
''',
'''\t\tdev_err(&pdev->dev, "error getting clock or gdsc.\\n");
\t\tdev_err(&pdev->dev,
\t\t\t"DWC3-PROBE-BREADCRUMB step=get_clk_gdsc ret=%d\\n", ret);
\t\tgoto err;
''', 'get_clk_gdsc')
insertions.append('get_clk_gdsc')

text = replace_once(text,
'''\t\t\t\tdev_err(&pdev->dev, "get_irq for %s failed\\n\\n",
\t\t\t\t\t\tusb_irq_info[i].name);
\t\t\t\tret = -EINVAL;
\t\t\t\tgoto err;
''',
'''\t\t\t\tdev_err(&pdev->dev, "get_irq for %s failed\\n\\n",
\t\t\t\t\t\tusb_irq_info[i].name);
\t\t\t\tret = -EINVAL;
\t\t\t\tdev_err(&pdev->dev,
\t\t\t\t\t"DWC3-PROBE-BREADCRUMB step=irq_loop_required ret=%d irq=%s index=%d\\n",
\t\t\t\t\tret, usb_irq_info[i].name, i);
\t\t\t\tgoto err;
''', 'irq_loop_required')
insertions.append('irq_loop_required')

text = replace_once(text,
'''\t\t\t\tdev_err(&pdev->dev, "irq req %s failed: %d\\n\\n",
\t\t\t\t\t\tusb_irq_info[i].name, ret);
\t\t\t\tgoto err;
''',
'''\t\t\t\tdev_err(&pdev->dev, "irq req %s failed: %d\\n\\n",
\t\t\t\t\t\tusb_irq_info[i].name, ret);
\t\t\t\tdev_err(&pdev->dev,
\t\t\t\t\t"DWC3-PROBE-BREADCRUMB step=irq_loop_request ret=%d irq=%s index=%d\\n",
\t\t\t\t\tret, usb_irq_info[i].name, i);
\t\t\t\tgoto err;
''', 'irq_loop_request')
insertions.append('irq_loop_request')

text = replace_once(text,
'''\t\tdev_err(&pdev->dev, "missing memory base resource\\n");
\t\tret = -ENODEV;
\t\tgoto err;
''',
'''\t\tdev_err(&pdev->dev, "missing memory base resource\\n");
\t\tret = -ENODEV;
\t\tdev_err(&pdev->dev,
\t\t\t"DWC3-PROBE-BREADCRUMB step=core_base_resource ret=%d\\n", ret);
\t\tgoto err;
''', 'core_base_resource')
insertions.append('core_base_resource')

text = replace_once(text,
'''\t\tdev_err(&pdev->dev, "ioremap failed\\n");
\t\tret = -ENODEV;
\t\tgoto err;
''',
'''\t\tdev_err(&pdev->dev, "ioremap failed\\n");
\t\tret = -ENODEV;
\t\tdev_err(&pdev->dev,
\t\t\t"DWC3-PROBE-BREADCRUMB step=core_base_ioremap ret=%d\\n", ret);
\t\tgoto err;
''', 'core_base_ioremap')
insertions.append('core_base_ioremap')

text = replace_once(text,
'''\t\t\tdev_err(&pdev->dev, "ioremap for tcsr_dyn_en_dis failed\\n");
\t\t\tret = -ENODEV;
\t\t\tgoto err;
''',
'''\t\t\tdev_err(&pdev->dev, "ioremap for tcsr_dyn_en_dis failed\\n");
\t\t\tret = -ENODEV;
\t\t\tdev_err(&pdev->dev,
\t\t\t\t"DWC3-PROBE-BREADCRUMB step=tcsr_ioremap ret=%d\\n", ret);
\t\t\tgoto err;
''', 'tcsr_ioremap')
insertions.append('tcsr_ioremap')

# ahb2phy and dbm have no direct error goto; record their state as pure observability checkpoints.
text = replace_once(text,
'''\tres = platform_get_resource_byname(pdev, IORESOURCE_MEM,
\t\t\t\t\t\t\t"ahb2phy_base");
\tif (res && !gdsc_only) {
''',
'''\tres = platform_get_resource_byname(pdev, IORESOURCE_MEM,
\t\t\t\t\t\t\t"ahb2phy_base");
\tdev_err(&pdev->dev,
\t\t"DWC3-PROBE-BREADCRUMB step=ahb2phy ret=%d present=%d gdsc_only=%d\\n",
\t\tret, !!res, gdsc_only);
\tif (res && !gdsc_only) {
''', 'ahb2phy')
insertions.append('ahb2phy')

text = replace_once(text,
'''\tdwc3_init_dbm(mdwc);

\t/* Add power event if the dbm indicates coming out of L1 by interrupt */
''',
'''\tdwc3_init_dbm(mdwc);
\tdev_err(&pdev->dev,
\t\t"DWC3-PROBE-BREADCRUMB step=dbm ret=%d dbm_is_1p4=%d\\n",
\t\tret, mdwc->dbm_is_1p4);

\t/* Add power event if the dbm indicates coming out of L1 by interrupt */
''', 'dbm')
insertions.append('dbm')

text = replace_once(text,
'''\t\t\tdev_err(&pdev->dev,
\t\t\t\t"need pwr_event_irq exiting L1\\n");
\t\t\tret = -EINVAL;
\t\t\tgoto err;
''',
'''\t\t\tdev_err(&pdev->dev,
\t\t\t\t"need pwr_event_irq exiting L1\\n");
\t\t\tret = -EINVAL;
\t\t\tdev_err(&pdev->dev,
\t\t\t\t"DWC3-PROBE-BREADCRUMB step=pwr_event ret=%d irq=%d dbm_is_1p4=%d\\n",
\t\t\t\tret, mdwc->wakeup_irq[PWR_EVNT_IRQ].irq, mdwc->dbm_is_1p4);
\t\t\tgoto err;
''', 'pwr_event')
insertions.append('pwr_event')

text = replace_once(text,
'''\tret = dwc3_msm_parse_params(mdwc, node);
\tif (ret < 0)
\t\tgoto err;
''',
'''\tret = dwc3_msm_parse_params(mdwc, node);
\tdev_err(&pdev->dev,
\t\t"DWC3-PROBE-BREADCRUMB step=parse_params ret=%d\\n", ret);
\tif (ret < 0)
\t\tgoto err;
''', 'parse_params')
insertions.append('parse_params')

text = replace_once(text,
'''\t\t\tdev_err(&pdev->dev, "setting DMA mask to 32 failed.\\n");
\t\t\tret = -EOPNOTSUPP;
\t\t\tgoto err;
''',
'''\t\t\tdev_err(&pdev->dev, "setting DMA mask to 32 failed.\\n");
\t\t\tret = -EOPNOTSUPP;
\t\t\tdev_err(&pdev->dev,
\t\t\t\t"DWC3-PROBE-BREADCRUMB step=dma_mask ret=%d\\n", ret);
\t\t\tgoto err;
''', 'dma_mask')
insertions.append('dma_mask')

text = replace_once(text,
'''\t\tdev_err(&pdev->dev, "failed to find dwc3 child\\n");
\t\tret = -ENODEV;
\t\tgoto err;
''',
'''\t\tdev_err(&pdev->dev, "failed to find dwc3 child\\n");
\t\tret = -ENODEV;
\t\tdev_err(&pdev->dev,
\t\t\t"DWC3-PROBE-BREADCRUMB step=dwc3_child ret=%d\\n", ret);
\t\tgoto err;
''', 'dwc3_child')
insertions.append('dwc3_child')

text = replace_once(text,
'''\tret = dwc3_msm_parse_core_params(mdwc, dwc3_node);
\tof_node_put(dwc3_node);
\tif (ret < 0)
\t\tgoto err;
''',
'''\tret = dwc3_msm_parse_core_params(mdwc, dwc3_node);
\tof_node_put(dwc3_node);
\tdev_err(&pdev->dev,
\t\t"DWC3-PROBE-BREADCRUMB step=parse_core_params ret=%d\\n", ret);
\tif (ret < 0)
\t\tgoto err;
''', 'parse_core_params')
insertions.append('parse_core_params')

text = replace_once(text,
'''\t\tif (IS_ERR(mdwc->role_switch)) {
\t\t\tret = PTR_ERR(mdwc->role_switch);
\t\t\tgoto put_dwc3;
''',
'''\t\tif (IS_ERR(mdwc->role_switch)) {
\t\t\tret = PTR_ERR(mdwc->role_switch);
\t\t\tdev_err(&pdev->dev,
\t\t\t\t"DWC3-PROBE-BREADCRUMB step=role_switch ret=%d\\n", ret);
\t\t\tgoto put_dwc3;
''', 'role_switch')
insertions.append('role_switch')

text = replace_once(text,
'''\t\tret = dwc3_msm_extcon_register(mdwc);
\t\tif (ret)
\t\t\tgoto put_dwc3;
''',
'''\t\tret = dwc3_msm_extcon_register(mdwc);
\t\tdev_err(&pdev->dev,
\t\t\t"DWC3-PROBE-BREADCRUMB step=extcon ret=%d\\n", ret);
\t\tif (ret)
\t\t\tgoto put_dwc3;
''', 'extcon')
insertions.append('extcon')

# Successful return points and final error aggregation point.
text = replace_once(text,
'''\t\tdwc3_ext_event_notify(mdwc);
\t\treturn 0;
''',
'''\t\tdwc3_ext_event_notify(mdwc);
\t\tdev_err(&pdev->dev,
\t\t\t"DWC3-PROBE-BREADCRUMB step=probe_success_no_switch ret=0\\n");
\t\treturn 0;
''', 'probe_success_no_switch')
insertions.append('probe_success_no_switch')

text = replace_once(text,
'''\tmdwc->force_disconnect = false;
\treturn 0;
''',
'''\tmdwc->force_disconnect = false;
\tdev_err(&pdev->dev,
\t\t"DWC3-PROBE-BREADCRUMB step=probe_success ret=0\\n");
\treturn 0;
''', 'probe_success')
insertions.append('probe_success')

text = replace_once(text,
'''err:
\tdestroy_workqueue(mdwc->sm_usb_wq);
''',
'''err:
\tdev_err(&pdev->dev,
\t\t"DWC3-PROBE-BREADCRUMB step=probe_error_exit ret=%d\\n", ret);
\tdestroy_workqueue(mdwc->sm_usb_wq);
''', 'probe_error_exit')
insertions.append('probe_error_exit')

# Validate coverage and pure-addition shape.
required_steps = [
    'get_clk_gdsc', 'irq_loop_required', 'irq_loop_request',
    'core_base_resource', 'core_base_ioremap', 'tcsr_ioremap',
    'ahb2phy', 'dbm', 'pwr_event', 'parse_params', 'dma_mask',
    'dwc3_child', 'parse_core_params', 'role_switch', 'extcon',
    'probe_error_exit', 'probe_success', 'probe_success_no_switch',
]
missing = [s for s in required_steps if f'step={s} ' not in text]
if missing:
    raise RuntimeError(f'missing breadcrumb steps: {missing}')

old_lines = original_text.splitlines(keepends=True)
new_lines = text.splitlines(keepends=True)
diff_lines = list(difflib.unified_diff(
    old_lines, new_lines,
    fromfile='a/drivers/usb/dwc3/dwc3-msm-core.c',
    tofile='b/drivers/usb/dwc3/dwc3-msm-core.c',
    n=3,
))
if not diff_lines:
    raise RuntimeError('empty diff')
removed = [l for l in diff_lines if l.startswith('-') and not l.startswith('---')]
if removed:
    raise RuntimeError(f'patch is not pure-addition; removals: {len(removed)}')
added = [l for l in diff_lines if l.startswith('+') and not l.startswith('+++')]

OUT_PATCH.write_text(''.join(diff_lines), encoding='utf-8')
OUT_SOURCE.write_text(text, encoding='utf-8')
report = {
    'base': str(BASE),
    'base_sha256': base_sha,
    'output_patch': str(OUT_PATCH),
    'output_patch_sha256': sha256_bytes(OUT_PATCH.read_bytes()),
    'output_source': str(OUT_SOURCE),
    'output_source_sha256': sha256_bytes(OUT_SOURCE.read_bytes()),
    'insertion_count': len(insertions),
    'insertions': insertions,
    'required_steps': required_steps,
    'diff_added_lines': len(added),
    'diff_removed_lines': len(removed),
    'pure_addition': True,
}
OUT_JSON.write_text(json.dumps(report, indent=2, sort_keys=True) + '\n', encoding='utf-8')
print(json.dumps(report, indent=2, sort_keys=True))
