#!/usr/bin/env python3
"""Create the combined gdsc-only + skip-phy-runtime dwc3-msm patch.

The transformation starts from the reviewed gdsc-only patched source and adds
only the independent skip_phy_runtime gates.  The emitted patch is still a
self-contained diff against the canonical vendor source.
"""
from pathlib import Path
import difflib
import hashlib
import json

TASK = Path('/home/bruce/kernel_build/fx3_device_analysis/dwc3-skip-phy-runtime-20261129')
SRC = Path('/home/bruce/kernel_build/oneplus11_a16/kernel_platform/msm-kernel/drivers/usb/dwc3/dwc3-msm-core.c')
GDSC = Path('/home/bruce/kernel_build/fx3_device_analysis/dwc3-gdsc-only-patch-20261129/patch/work/patched-dwc3-msm-core.c')
GDSC_PATCH = Path('/home/bruce/kernel_build/fx3_device_analysis/dwc3-gdsc-only-patch-20261129/patch/dwc3-msm-gdsc-only.patch')
OUT = TASK / 'patch' / 'dwc3-msm-skip-phy-runtime.patch'
WORK = TASK / 'patch' / 'work'
REL = 'drivers/usb/dwc3/dwc3-msm-core.c'
EXPECTED_ORIGINAL = '841685c245331d53f7917bb4c137c1154c8e36e7c6c9ae4f9ddfd603821d48cb'
EXPECTED_GDSC_PATCHED = '1aa8c0cff678bcc12a03ec02fd6ff2d254add46e248f4f7514f330989c7b8d17'
EXPECTED_GDSC_PATCH = 'bf3fd2209c44bf8fdb36d86e7daf541856645ee619ca4863221f24abf22b096d'


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def replace_once(text: str, old: str, new: str, label: str) -> str:
    count = text.count(old)
    if count != 1:
        raise SystemExit(f'{label}: expected one anchor, found {count}')
    return text.replace(old, new, 1)


original_bytes = SRC.read_bytes()
gdsc_bytes = GDSC.read_bytes()
gdsc_patch_bytes = GDSC_PATCH.read_bytes()
if sha256(original_bytes) != EXPECTED_ORIGINAL:
    raise SystemExit('canonical dwc3-msm-core.c sha256 mismatch')
if sha256(gdsc_bytes) != EXPECTED_GDSC_PATCHED:
    raise SystemExit('gdsc-only patched source sha256 mismatch')
if sha256(gdsc_patch_bytes) != EXPECTED_GDSC_PATCH:
    raise SystemExit('gdsc-only patch sha256 mismatch')

original = original_bytes.decode()
patched = gdsc_bytes.decode()

patched = replace_once(
    patched,
    'MODULE_PARM_DESC(gdsc_only,\n\t\t "Hold USB3 GDSC and controller clocks without PHY init, core populate, gadget or UDC");\n\nstatic void dwc3_pwr_event_handler(struct dwc3_msm *mdwc);\n',
    'MODULE_PARM_DESC(gdsc_only,\n\t\t "Hold USB3 GDSC and controller clocks without PHY init, core populate, gadget or UDC");\n\nstatic bool skip_phy_runtime;\nmodule_param(skip_phy_runtime, bool, 0444);\nMODULE_PARM_DESC(skip_phy_runtime,\n\t\t "Skip HS/SS PHY runtime suspend/resume operations while preserving core init, gadget and UDC");\n\nstatic void dwc3_pwr_event_handler(struct dwc3_msm *mdwc);\n',
    'skip_phy_runtime module parameter insertion',
)

patched = replace_once(
    patched,
    '\tif (!gdsc_only) {\n\t\tdwc3_set_phy_speed_flags(mdwc);\n\t\t/* Suspend HS PHY */\n\t\tusb_phy_set_suspend(mdwc->hs_phy, 1);\n\t}\n',
    '\tif (!gdsc_only) {\n\t\tdwc3_set_phy_speed_flags(mdwc);\n\t\t/* Suspend HS PHY */\n\t\tif (!skip_phy_runtime)\n\t\t\tusb_phy_set_suspend(mdwc->hs_phy, 1);\n\t}\n',
    'suspend hs phy runtime gate',
)

patched = replace_once(
    patched,
    '\t\t/* indicate phy about SS mode */\n\t\tif (dwc3_msm_is_superspeed(mdwc))\n\t\t\tmdwc->ss_phy->flags |= DEVICE_IN_SS_MODE;\n\t\tusb_phy_set_suspend(mdwc->ss_phy, 1);\n\t\tmdwc->lpm_flags |= MDWC3_SS_PHY_SUSPEND;\n',
    '\t\t/* indicate phy about SS mode */\n\t\tif (dwc3_msm_is_superspeed(mdwc))\n\t\t\tmdwc->ss_phy->flags |= DEVICE_IN_SS_MODE;\n\t\tif (!skip_phy_runtime)\n\t\t\tusb_phy_set_suspend(mdwc->ss_phy, 1);\n\t\tmdwc->lpm_flags |= MDWC3_SS_PHY_SUSPEND;\n',
    'suspend ss phy runtime gate',
)

patched = replace_once(
    patched,
    '\t\tdwc3_set_ssphy_orientation_flag(mdwc);\n\t\tif (!mdwc->in_host_mode || mdwc->disable_host_ssphy_powerdown ||\n\t\t\t(mdwc->in_host_mode && mdwc->max_rh_port_speed != USB_SPEED_HIGH))\n\t\t\tusb_phy_set_suspend(mdwc->ss_phy, 0);\n',
    '\t\tdwc3_set_ssphy_orientation_flag(mdwc);\n\t\tif (!skip_phy_runtime &&\n\t\t    (!mdwc->in_host_mode || mdwc->disable_host_ssphy_powerdown ||\n\t\t     (mdwc->in_host_mode && mdwc->max_rh_port_speed != USB_SPEED_HIGH)))\n\t\t\tusb_phy_set_suspend(mdwc->ss_phy, 0);\n',
    'resume ss phy runtime gate',
)

patched = replace_once(
    patched,
    '\tif (!gdsc_only) {\n\t\tmdwc->hs_phy->flags &= ~(PHY_HSFS_MODE | PHY_LS_MODE);\n\t\t/* Resume HS PHY */\n\t\tusb_phy_set_suspend(mdwc->hs_phy, 0);\n\t}\n',
    '\tif (!gdsc_only) {\n\t\tmdwc->hs_phy->flags &= ~(PHY_HSFS_MODE | PHY_LS_MODE);\n\t\t/* Resume HS PHY */\n\t\tif (!skip_phy_runtime)\n\t\t\tusb_phy_set_suspend(mdwc->hs_phy, 0);\n\t}\n',
    'resume hs phy runtime gate',
)

patched = replace_once(
    patched,
    '\t\tmdwc->hs_phy->flags &= ~EUD_SPOOF_DISCONNECT;\n\t\tmdwc->hs_phy->flags |= PHY_SUS_OVERRIDE;\n\t\tusb_phy_set_suspend(mdwc->hs_phy, 1);\n\t\tmdwc->hs_phy->flags &= ~PHY_SUS_OVERRIDE;\n',
    '\t\tmdwc->hs_phy->flags &= ~EUD_SPOOF_DISCONNECT;\n\t\tmdwc->hs_phy->flags |= PHY_SUS_OVERRIDE;\n\t\tif (!skip_phy_runtime)\n\t\t\tusb_phy_set_suspend(mdwc->hs_phy, 1);\n\t\tmdwc->hs_phy->flags &= ~PHY_SUS_OVERRIDE;\n',
    'eud disconnect phy runtime gate',
)

patched = replace_once(
    patched,
    'static int dwc3_msm_init(void)\n{\n\tdwc3_msm_kretprobe_init();\n\treturn platform_driver_register(&dwc3_msm_driver);\n}\n',
    'static int dwc3_msm_init(void)\n{\n\tif (skip_phy_runtime)\n\t\tpr_info("DWC3-SKIP-PHY-RUNTIME active=1\\n");\n\n\tdwc3_msm_kretprobe_init();\n\treturn platform_driver_register(&dwc3_msm_driver);\n}\n',
    'skip_phy_runtime active log',
)

patched_bytes = patched.encode()
if patched_bytes == original_bytes:
    raise SystemExit('patch generation produced a no-op')
if patched_bytes == gdsc_bytes:
    raise SystemExit('patch generation produced no skip_phy_runtime delta')

diff = ''.join(difflib.unified_diff(
    original.splitlines(keepends=True),
    patched.splitlines(keepends=True),
    fromfile='a/' + REL,
    tofile='b/' + REL,
    n=3,
))
OUT.write_text(diff)

orig_copy = WORK / 'original-dwc3-msm-core.c'
gdsc_copy = WORK / 'gdsc-only-dwc3-msm-core.c'
patched_copy = WORK / 'patched-dwc3-msm-core.c'
orig_copy.write_bytes(original_bytes)
gdsc_copy.write_bytes(gdsc_bytes)
patched_copy.write_bytes(patched_bytes)
metadata = {
    'source': str(SRC),
    'base_gdsc_patch': str(GDSC_PATCH),
    'base_gdsc_patch_sha256': sha256(gdsc_patch_bytes),
    'base_gdsc_patched_sha256': sha256(gdsc_bytes),
    'original_sha256': sha256(original_bytes),
    'patched_sha256': sha256(patched_bytes),
    'patch_sha256': sha256(diff.encode()),
    'patch': str(OUT),
    'replacement_count': 7,
    'combined_logical_anchor_count': 18,
    'original_size': len(original_bytes),
    'patched_size': len(patched_bytes),
    'skip_phy_runtime_semantics': [
        'default false; skip_phy_runtime=0 leaves the reviewed gdsc-only control flow unchanged',
        'when true, dwc3_msm_suspend skips direct HS/SS usb_phy_set_suspend calls but keeps clock/GDSC, wakeup, register and lpm-flag sequencing',
        'when true, dwc3_msm_resume skips direct HS/SS usb_phy_set_suspend calls but keeps clock/GDSC, power-collapse recovery, orientation and lpm-flag sequencing',
        'the EUD spoof-disconnect gadget/UDC cleanup path also skips its direct HS usb_phy_set_suspend call',
        'usb_phy_init, of_platform_populate, gadget and UDC setup are not gated by skip_phy_runtime',
        'host-mode dwc3_msm_host_ss_powerup/powerdown helpers are outside the gadget pullup experiment and are not gated',
    ],
}
(TASK / 'evidence' / 'patch-generation.json').write_text(
    json.dumps(metadata, indent=2, sort_keys=True) + '\n')
print(json.dumps(metadata, indent=2, sort_keys=True))
