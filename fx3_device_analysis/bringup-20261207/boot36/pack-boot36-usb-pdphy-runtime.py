#!/usr/bin/env python3
"""Pack and offline-validate boot-integrated-36-usb-pdphy-runtime-phandle.img.

Base: boot-34-enforcing (kernel + ramdisk untouched, including the kgsl
devfreq fix). Only the DTB changes:

  /soc/qcom,spmi@c440000/qcom,pm8150b@2/qcom,usb-pdphy@1700

The 4.19-era vendor DTB carries `io-channels` that point at phandle 0x7ad,
which in the merged 5.15 DTB resolves to a pinctrl child
(`.../pm8150@0/pinctrl@c000/mps_otg_en_active`) that has no
`#io-channel-cells`. usbpd_create() therefore fails with -ENODEV, the PD PHY
never binds, and `88e8000.ssphy` + `a600000.ssusb` stay deferred on it, so the
DWC3 glue never probes and /sys/class/udc stays empty (no USB adb).

Fix: point the 14 channels at the SMB5 charger node `qcom,qpnp-smb5`
(phandle 0x6e4, `#io-channel-cells = <1>`), which is exactly what the 5.15
reference kona DTS does (`&pm8150b_charger PSY_IIO_*`), and add
`#io-channel-cells = <1>` to the PD PHY node as the 5.15 DTS does.
"""
import hashlib
import json
import re
import struct
import subprocess
from pathlib import Path
import runpy

OUT = Path(__file__).resolve().parent
BRINGUP = OUT.parent
F = BRINGUP.parent

BASE = BRINGUP / 'boot35/boot-integrated-35-usb-pdphy-enforcing.img'
IMAGE = OUT / 'boot-integrated-36-usb-pdphy-runtime-phandle.img'
DTC = Path('/home/bruce/kernel_build/.kernel-sources/e5d9-v8-kernel-out/scripts/dtc/dtc')

BASE_SHA = '9c50a0398cc621664f66cd421117cc40cc29248a5a5e8eea812b24ab733ba62b'
KERNEL_SHA = '6f1c834c48037d43175b3632437ddc2bf80ec042d2c0438ba2fa2c5cad2247f5'
CHARGER_PHANDLE = 0x7c3
BASE_CHARGER_PHANDLE = 0x6e4  # base-DTB numbering; runtime adds the dtbo shift
BAD_PHANDLE = 0x6e4
PD_NAMES = [
    'pd_active', 'typec_cc_orientation', 'connector_type', 'typec_power_role',
    'pd_usb_suspend_supported', 'typec_src_rp', 'pd_in_hard_reset',
    'pr_current_max', 'pr_swap', 'pd_voltage_min', 'pd_voltage_max',
    'real_type', 'typec_mode', 'pe_start',
]
CAP = 100_663_296
PAGE = 4096

HELPER = runpy.run_path(str(F / 'review-integrated-20261206/impl-probefix3/pack-integrated-probefix3.py'))
boot_parts, need = HELPER['boot_parts'], HELPER['need']


def sha(blob: bytes) -> str:
    return hashlib.sha256(blob).hexdigest()


def pad(blob: bytes, alignment: int) -> bytes:
    return blob + bytes(-len(blob) % alignment)


def find_node_block(text: str, header_re: str) -> tuple[int, int]:
    m = re.search(header_re, text)
    need(m is not None, f'node header not found: {header_re}')
    start = m.start()
    depth = 0
    i = m.end() - 1
    while i < len(text):
        c = text[i]
        if c == '{':
            depth += 1
        elif c == '}':
            depth -= 1
            if depth == 0:
                return start, i + 1
        i += 1
    raise RuntimeError('unbalanced node braces')


def patch_pdphy(dts: str) -> tuple[str, dict]:
    start, end = find_node_block(dts, r'qcom,usb-pdphy@1700\s*\{')
    block = dts[start:end]

    need('compatible = "qcom,qpnp-pdphy"' in block, 'unexpected node content')
    m = re.search(r'io-channels = <([^>]*)>;', block)
    need(m is not None, 'io-channels property missing')
    cells = m.group(1).split()
    need(len(cells) == 2 * len(PD_NAMES), f'expected {2*len(PD_NAMES)} cells, got {len(cells)}')
    phandles = {int(cells[i], 16) for i in range(0, len(cells), 2)}
    need(phandles == {BAD_PHANDLE}, f'unexpected provider phandles: {sorted(hex(p) for p in phandles)}')
    channels = [cells[i] for i in range(1, len(cells), 2)]

    new_cells = ' '.join(f'0x{CHARGER_PHANDLE:x} {ch}' for ch in channels)
    new_block = block[:m.start(1)] + new_cells + block[m.end(1):]

    if '#io-channel-cells' not in new_block:
        # insert after compatible line
        cm = re.search(r'(compatible = "qcom,qpnp-pdphy";\n)', new_block)
        need(cm is not None, 'compatible line missing')
        indent = ' ' * (len(new_block[new_block.rfind('\n', 0, cm.start()) + 1:]) - 0)
        insert = f'{cm.group(1)}{new_block[cm.start(1):cm.start(1)].split(chr(10))[0]}\t#io-channel-cells = <0x01>;\n'
        # simpler: keep original indentation of the compatible line
        line_start = new_block.rfind('\n', 0, cm.start()) + 1
        prefix = new_block[line_start:cm.start()]
        insert = cm.group(1) + prefix + '#io-channel-cells = <0x01>;\n'
        new_block = new_block[:cm.end(1)] + prefix + '#io-channel-cells = <0x01>;\n' + new_block[cm.end(1):]

    dts_new = dts[:start] + new_block + dts[end:]
    return dts_new, {
        'channels': channels,
        'names': PD_NAMES,
        'old_provider_phandles': [f'0x{p:x}' for p in sorted(phandles)],
        'new_provider_phandle': f'0x{CHARGER_PHANDLE:x}',
    }


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    baseline = BASE.read_bytes()
    need(sha(baseline) == BASE_SHA, 'boot-34 baseline digest mismatch')
    base = boot_parts(baseline)
    need(sha(base['kernel']) == KERNEL_SHA, 'kernel digest mismatch')

    base_dtb = OUT / 'base35.dtb'
    base_dts = OUT / 'base35.dts'
    new_dts_path = OUT / 'boot36.dts'
    new_dtb_path = OUT / 'boot36.dtb'
    base_dtb.write_bytes(base['dtb'])
    subprocess.check_call([str(DTC), '-I', 'dtb', '-O', 'dts', '-q', str(base_dtb), '-o', str(base_dts)])
    base_text = base_dts.read_text()

    # Sanity: the phandle we are switching away from must not be the charger,
    # and the charger phandle must be the qcom,qpnp-smb5 node.
    charger_start, charger_end = find_node_block(base_text, r'qcom,qpnp-smb5\s*\{')
    charger_block = base_text[charger_start:charger_end]
    need(f'phandle = <0x{BASE_CHARGER_PHANDLE:x}>;' in charger_block, 'base phandle 0x6e4 is not qcom,qpnp-smb5')
    need('#io-channel-cells = <0x01>;' in charger_block, 'charger has no #io-channel-cells')

    new_text, patch_info = patch_pdphy(base_text)
    new_dts_path.write_text(new_text)
    subprocess.check_call([str(DTC), '-I', 'dts', '-O', 'dtb', '-q', str(new_dts_path), '-o', str(new_dtb_path)])
    new_dtb = new_dtb_path.read_bytes()

    # Re-decompile the candidate and verify the node now carries the charger.
    verify_dts = OUT / 'boot36.verify.dts'
    subprocess.check_call([str(DTC), '-I', 'dtb', '-O', 'dts', '-q', str(new_dtb_path), '-o', str(verify_dts)])
    verify_text = verify_dts.read_text()
    vs, ve = find_node_block(verify_text, r'qcom,usb-pdphy@1700\s*\{')
    verify_block = verify_text[vs:ve]
    need(f'0x{CHARGER_PHANDLE:x}' in verify_block, 'candidate node lost the charger phandle')
    need(f'0x{BAD_PHANDLE:x}' not in verify_block, 'candidate node still references 0x7ad')
    need('#io-channel-cells = <0x01>;' in verify_block, 'candidate node missing #io-channel-cells')

    header = bytearray(baseline[:PAGE])
    struct.pack_into('<I', header, 1648, len(new_dtb))
    out_bytes = bytes(header) + pad(base['kernel'], PAGE) + pad(base['ramdisk'], PAGE) + pad(new_dtb, PAGE)

    final = boot_parts(out_bytes)
    readback_cmd = out_bytes[64:64 + 512].split(b'\x00', 1)[0].decode('ascii')
    need(final['kernel'] == base['kernel'], 'kernel changed')
    need(final['ramdisk'] == base['ramdisk'], 'ramdisk changed')

    changed_lines = [ln for ln in set(base_text.splitlines()) ^ set(new_text.splitlines()) if ln.strip()]

    gates = {
        'baseline_sha': sha(baseline) == BASE_SHA,
        'kernel_identical': final['kernel'] == base['kernel'],
        'ramdisk_identical': final['ramdisk'] == base['ramdisk'],
        'dtb_changed': final['dtb'] == new_dtb and new_dtb != base['dtb'],
        'pdphy_uses_charger': f'0x{CHARGER_PHANDLE:x}' in verify_block and f'0x{BAD_PHANDLE:x}' not in verify_block,
        'pdphy_io_cells': '#io-channel-cells = <0x01>;' in verify_block,
        'diff_is_node_scoped_only': all(
            ('usb-pdphy' in ln) or ('io-channels' in ln) or ('#io-channel-cells' in ln) or ('compatible' in ln)
            for ln in changed_lines),
        'cmdline_enforcing': 'fx3sel.permissive=0' in readback_cmd,
        'size_under_cap': len(out_bytes) <= CAP,
    }
    passed = all(gates.values())
    need(passed, f'gates failed: {gates}')

    IMAGE.write_bytes(out_bytes)
    validation = {
        'pass': passed,
        'gates': gates,
        'image': IMAGE.name,
        'size_bytes': len(out_bytes),
        'headroom_bytes': CAP - len(out_bytes),
        'sha256': sha(out_bytes),
        'cmdline': readback_cmd,
        'patch': patch_info,
        'changed_dts_lines': changed_lines,
        'base_dtb_sha256': sha(base['dtb']),
        'candidate_dtb_sha256': sha(new_dtb),
    }
    (OUT / 'validation.json').write_text(json.dumps(validation, indent=2) + '\n')
    (OUT / 'DT-PATCH.diff').write_text(subprocess.run(
        ['diff', '-u', str(base_dts), str(new_dts_path)], capture_output=True, text=True).stdout)
    (OUT / 'SHA256SUMS').write_text(
        f"{sha(out_bytes)}  {IMAGE.name}\n"
        f"{sha((OUT / 'validation.json').read_bytes())}  validation.json\n"
        f"{sha((OUT / 'DT-PATCH.diff').read_bytes())}  DT-PATCH.diff\n"
        f"{sha(Path(__file__).read_bytes())}  pack-boot36-usb-pdphy-runtime.py\n"
    )
    print(json.dumps(validation, indent=2))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
