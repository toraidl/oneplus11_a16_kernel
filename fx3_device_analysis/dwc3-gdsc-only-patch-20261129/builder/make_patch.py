#!/usr/bin/env python3
"""Create the gdsc-only dwc3-msm patch using exact single-anchor replacements."""
from pathlib import Path
import difflib
import hashlib
import json

TASK = Path('/home/bruce/kernel_build/fx3_device_analysis/dwc3-gdsc-only-patch-20261129')
SRC = Path('/home/bruce/kernel_build/oneplus11_a16/kernel_platform/msm-kernel/drivers/usb/dwc3/dwc3-msm-core.c')
OUT = TASK / 'patch' / 'dwc3-msm-gdsc-only.patch'
WORK = TASK / 'patch' / 'work'
REL = 'drivers/usb/dwc3/dwc3-msm-core.c'

def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()

def replace_once(text: str, old: str, new: str, label: str) -> str:
    count = text.count(old)
    if count != 1:
        raise SystemExit(f'{label}: expected one anchor, found {count}')
    return text.replace(old, new, 1)

original_bytes = SRC.read_bytes()
original = original_bytes.decode()
patched = original

patched = replace_once(
    patched,
    '/* unfortunately, dwc3 core doesn\'t manage multiple dwc3 instances for trace */\nvoid *dwc_trace_ipc_log_ctxt;\n\nstatic void dwc3_pwr_event_handler(struct dwc3_msm *mdwc);\n',
    '/* unfortunately, dwc3 core doesn\'t manage multiple dwc3 instances for trace */\nvoid *dwc_trace_ipc_log_ctxt;\n\nstatic bool gdsc_only;\nmodule_param(gdsc_only, bool, 0444);\nMODULE_PARM_DESC(gdsc_only,\n\t\t "Hold USB3 GDSC and controller clocks without PHY init, core populate, gadget or UDC");\n\nstatic void dwc3_pwr_event_handler(struct dwc3_msm *mdwc);\n',
    'module parameter insertion',
)

patched = replace_once(
    patched,
    '\tres = platform_get_resource_byname(pdev, IORESOURCE_MEM,\n\t\t\t\t\t\t\t"ahb2phy_base");\n\tif (res) {\n',
    '\tres = platform_get_resource_byname(pdev, IORESOURCE_MEM,\n\t\t\t\t\t\t\t"ahb2phy_base");\n\tif (res && !gdsc_only) {\n',
    'probe ahb2phy gate',
)

patched = replace_once(
    patched,
    '\tdwc3_set_phy_speed_flags(mdwc);\n\t/* Suspend HS PHY */\n\tusb_phy_set_suspend(mdwc->hs_phy, 1);\n',
    '\tif (!gdsc_only) {\n\t\tdwc3_set_phy_speed_flags(mdwc);\n\t\t/* Suspend HS PHY */\n\t\tusb_phy_set_suspend(mdwc->hs_phy, 1);\n\t}\n',
    'suspend hs phy gate',
)

patched = replace_once(
    patched,
    '\tif (can_suspend_ssphy) {\n',
    '\tif (!gdsc_only && can_suspend_ssphy) {\n',
    'suspend ss phy gate',
)

patched = replace_once(
    patched,
    '\tif (dwc3_msm_get_max_speed(mdwc) >= USB_SPEED_SUPER &&\n\t\t\tmdwc->lpm_flags & MDWC3_SS_PHY_SUSPEND) {\n',
    '\tif (!gdsc_only &&\n\t    dwc3_msm_get_max_speed(mdwc) >= USB_SPEED_SUPER &&\n\t\t\tmdwc->lpm_flags & MDWC3_SS_PHY_SUSPEND) {\n',
    'resume ss phy gate',
)

patched = replace_once(
    patched,
    '\tmdwc->hs_phy->flags &= ~(PHY_HSFS_MODE | PHY_LS_MODE);\n\t/* Resume HS PHY */\n\tusb_phy_set_suspend(mdwc->hs_phy, 0);\n',
    '\tif (!gdsc_only) {\n\t\tmdwc->hs_phy->flags &= ~(PHY_HSFS_MODE | PHY_LS_MODE);\n\t\t/* Resume HS PHY */\n\t\tusb_phy_set_suspend(mdwc->hs_phy, 0);\n\t}\n',
    'resume hs phy gate',
)

patched = replace_once(
    patched,
    '\tif (!mdwc->vbus_active &&\n\t\t\t(mdwc->hs_phy->flags & EUD_SPOOF_DISCONNECT)) {\n',
    '\tif (!gdsc_only && !mdwc->vbus_active &&\n\t\t\t(mdwc->hs_phy->flags & EUD_SPOOF_DISCONNECT)) {\n',
    'eud disconnect phy gate',
)

patched = replace_once(
    patched,
    '\tif (mdwc->dwc3)\n\t\treturn 0;\n\n\tret = usb_phy_init(mdwc->hs_phy);\n',
    '\tif (mdwc->dwc3)\n\t\treturn 0;\n\n\tif (gdsc_only) {\n\t\tdev_info(mdwc->dev,\n\t\t\t"DWC3-GDSC-ONLY active=1 gdsc=%d phy_init=0 core_populate=0 phy_runtime_ops=0 gadget=0 udc=0\\n",\n\t\t\t!IS_ERR_OR_NULL(mdwc->dwc3_gdsc) &&\n\t\t\tregulator_is_enabled(mdwc->dwc3_gdsc) > 0);\n\t\treturn 0;\n\t}\n\n\tret = usb_phy_init(mdwc->hs_phy);\n',
    'core init gdsc-only gate',
)

patched = replace_once(
    patched,
    '\t\tret = dwc3_msm_core_init(mdwc);\n\t\tif (ret) {\n\t\t\tdbg_event(0xFF, "core_init failed", ret);\n\t\t\tpm_runtime_put_sync_suspend(mdwc->dev);\n\t\t\tpm_runtime_disable(mdwc->dev);\n\t\t\twork = true;\n\t\t\tbreak;\n\t\t}\n\n\t\tmdwc->drd_state = DRD_STATE_IDLE;\n',
    '\t\tret = dwc3_msm_core_init(mdwc);\n\t\tif (ret) {\n\t\t\tdbg_event(0xFF, "core_init failed", ret);\n\t\t\tpm_runtime_put_sync_suspend(mdwc->dev);\n\t\t\tpm_runtime_disable(mdwc->dev);\n\t\t\twork = true;\n\t\t\tbreak;\n\t\t}\n\n\t\tif (gdsc_only) {\n\t\t\tmdwc->drd_state = DRD_STATE_IDLE;\n\t\t\tbreak;\n\t\t}\n\n\t\tmdwc->drd_state = DRD_STATE_IDLE;\n',
    'undefined state gdsc-only hold',
)

patched = replace_once(
    patched,
    '\tcase DRD_STATE_IDLE:\n\t\tif (test_bit(WAIT_FOR_LPM, &mdwc->inputs)) {\n',
    '\tcase DRD_STATE_IDLE:\n\t\tif (gdsc_only)\n\t\t\tbreak;\n\n\t\tif (test_bit(WAIT_FOR_LPM, &mdwc->inputs)) {\n',
    'idle state peripheral/host suppression',
)

patched = replace_once(
    patched,
    'static int dwc3_msm_remove(struct platform_device *pdev)\n{\n\tstruct dwc3_msm\t*mdwc = platform_get_drvdata(pdev);\n\tstruct dwc3 *dwc = platform_get_drvdata(mdwc->dwc3);\n\tint i, ret_pm;\n\n',
    'static int dwc3_msm_remove(struct platform_device *pdev)\n{\n\tstruct dwc3_msm\t*mdwc = platform_get_drvdata(pdev);\n\tstruct dwc3 *dwc = NULL;\n\tint i, ret_pm;\n\n\tif (mdwc->dwc3)\n\t\tdwc = platform_get_drvdata(mdwc->dwc3);\n\n',
    'remove null-safe dwc lookup',
)

patched = replace_once(
    patched,
    '\tdwc3_msm_notify_event(dwc, DWC3_GSI_EVT_BUF_FREE, 0);\n\tplatform_device_put(mdwc->dwc3);\n\tof_platform_depopulate(&pdev->dev);\n',
    '\tif (mdwc->dwc3) {\n\t\tif (dwc)\n\t\t\tdwc3_msm_notify_event(dwc, DWC3_GSI_EVT_BUF_FREE, 0);\n\t\tplatform_device_put(mdwc->dwc3);\n\t\tof_platform_depopulate(&pdev->dev);\n\t}\n',
    'remove null-safe depopulate',
)

patched_bytes = patched.encode()
if patched_bytes == original_bytes:
    raise SystemExit('patch generation produced a no-op')

a_rel = 'a/' + REL
b_rel = 'b/' + REL
diff = ''.join(difflib.unified_diff(
    original.splitlines(keepends=True),
    patched.splitlines(keepends=True),
    fromfile=a_rel,
    tofile=b_rel,
    n=3,
))
OUT.write_text(diff)

orig_copy = WORK / 'original-dwc3-msm-core.c'
patched_copy = WORK / 'patched-dwc3-msm-core.c'
orig_copy.write_bytes(original_bytes)
patched_copy.write_bytes(patched_bytes)
metadata = {
    'source': str(SRC),
    'original_sha256': sha256(original_bytes),
    'patched_sha256': sha256(patched_bytes),
    'patch_sha256': sha256(diff.encode()),
    'patch': str(OUT),
    'replacement_count': 11,
    'original_size': len(original_bytes),
    'patched_size': len(patched_bytes),
}
(TASK / 'evidence' / 'patch-generation.json').write_text(json.dumps(metadata, indent=2, sort_keys=True) + '\n')
print(json.dumps(metadata, indent=2, sort_keys=True))
