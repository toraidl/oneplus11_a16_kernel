#!/usr/bin/env python3
"""Pack and offline-validate boot-integrated-27-enforcing.img (100% KSU-free) on top of boot-25 Rev 2:
  1. cmdline: fx3sel.permissive=1 -> fx3sel.permissive=0 (SELinux Enforcing)
  2. Kernel-native audio DLKMs (adsp_loader_dlkm.ko, q6_dlkm.ko, bolero_cdc_dlkm.ko):
     - adsp_loader_dlkm calls rproc_boot(qcom,kona-adsp-pas) natively when vendor_init
       writes 1 to /sys/kernel/boot_adsp/boot (no u:r:kernel:s0 userspace trigger, no KSU)
     - q6_dlkm removes fx3_populate_gate; polls q6core_is_adsp_ready() natively
     - bolero_cdc_dlkm removes fx3_bolero_gate; schedules child work natively
  3. fx3_cdsp_boot.ko (added to lib/modules/5.15/ + modules.load + modules.dep):
     - Native kernel-side CDSP (8300000.qcom,turing) remoteproc loader + /sys/kernel/boot_cdsp/boot
       with bounded retries until /vendor/firmware_mnt/image/cdsp.mdt is mounted (no KSU)
  4. fx3-drm-test: replaced with no-op stub to retire the legacy u:r:kernel:s0 trigger
     poller and 900s observation watchdog (prevents false reboot under Enforcing).
"""
import gzip
import hashlib
import json
from pathlib import Path
import runpy
import struct
import subprocess

OUT = Path(__file__).resolve().parent
BRINGUP = OUT.parent
F = BRINGUP.parent
BASE = BRINGUP / 'boot25/boot-integrated-25-allinone.img'
IMAGE = OUT / 'boot-integrated-27-enforcing.img'

BASE_SHA = '12df6d2e9f385f1b321226993fb2db7e8e3d5089aa8592d97bf771e58ce98121'
KERNEL_SHA = '6f1c834c48037d43175b3632437ddc2bf80ec042d2c0438ba2fa2c5cad2247f5'
CAP = 100_663_296
PAGE = 4096

PRESERVED_MODULES = [
    b'lib/modules/5.15/msm_drm.ko',
    b'lib/modules/5.15/qcom_dma_heap_probe.ko',
    b'lib/modules/5.15/qseecom.ko',
    b'lib/modules/5.15/qcom_dma_heaps.ko',
    b'lib/modules/5.15/fx3_reboot_mode.ko',
]

REPLACEMENTS = {
    b'lib/modules/5.15/adsp_loader_dlkm.ko': OUT / 'native-audio-ko/adsp_loader_dlkm.ko',
    b'lib/modules/5.15/q6_dlkm.ko': OUT / 'native-audio-ko/q6_dlkm.ko',
    b'lib/modules/5.15/bolero_cdc_dlkm.ko': OUT / 'native-audio-ko/bolero_cdc_dlkm.ko',
    b'fx3-drm-test': OUT / 'fx3-drm-test',
}
ADD_MODULE_NAME = b'lib/modules/5.15/fx3_cdsp_boot.ko'
ADD_MODULE_PATH = OUT / 'cdsp-boot/out/fx3_cdsp_boot.ko'
MODULES_LOAD = b'lib/modules/5.15/modules.load'
MODULES_DEP = b'lib/modules/5.15/modules.dep'

HELPER = runpy.run_path(str(F / 'review-integrated-20261206/impl-probefix3/pack-integrated-probefix3.py'))
boot_parts, split_footer, parse_cpio, cpio_record, need = (
    HELPER[k] for k in ('boot_parts', 'split_footer', 'parse_cpio', 'cpio_record', 'need')
)


def sha(blob: bytes) -> str:
    return hashlib.sha256(blob).hexdigest()


def pad(blob: bytes, alignment: int) -> bytes:
    return blob + bytes(-len(blob) % alignment)


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    baseline = BASE.read_bytes()
    need(sha(baseline) == BASE_SHA, 'boot-25 Rev 2 baseline digest mismatch')
    base = boot_parts(baseline)
    need(sha(base['kernel']) == KERNEL_SHA, 'kernel digest mismatch')

    new_blobs = {k: p.read_bytes() for k, p in REPLACEMENTS.items()}
    add_blob = ADD_MODULE_PATH.read_bytes()

    gz_part, footer = split_footer(base['ramdisk'])
    entries = parse_cpio(gzip.decompress(gz_part))

    template_fields = None
    max_ino = 0
    for name, fields, data, record in entries:
        if fields[0] > max_ino:
            max_ino = fields[0]
        if name == b'lib/modules/5.15/fx3_reboot_mode.ko':
            template_fields = list(fields)
    need(template_fields is not None, 'missing template module entry')
    add_fields = list(template_fields)
    add_fields[0] = max_ino + 1

    replaced = set()
    added = False
    load_updated = False
    dep_updated = False
    out_cpio = bytearray()
    for name, fields, data, record in entries:
        if name == b'TRAILER!!!':
            if not added:
                out_cpio.extend(cpio_record(add_fields, ADD_MODULE_NAME, add_blob))
                added = True
            out_cpio.extend(record)
        elif name in new_blobs:
            out_cpio.extend(cpio_record(fields, name, new_blobs[name]))
            replaced.add(name)
        elif name == MODULES_LOAD:
            text = data.decode('utf-8')
            if 'fx3_cdsp_boot.ko' not in text.splitlines():
                if not text.endswith('\n'):
                    text += '\n'
                text += 'fx3_cdsp_boot.ko\n'
            out_cpio.extend(cpio_record(fields, name, text.encode('utf-8')))
            load_updated = True
        elif name == MODULES_DEP:
            text = data.decode('utf-8')
            if 'fx3_cdsp_boot.ko:' not in text.splitlines():
                if not text.endswith('\n'):
                    text += '\n'
                text += 'fx3_cdsp_boot.ko:\n'
            out_cpio.extend(cpio_record(fields, name, text.encode('utf-8')))
            dep_updated = True
        else:
            out_cpio.extend(record)

    need(replaced == set(new_blobs), f'expected {set(new_blobs)}, replaced {replaced}')
    need(added, 'failed to add fx3_cdsp_boot.ko')
    need(load_updated, 'failed to update modules.load')
    need(dep_updated, 'failed to update modules.dep')

    ramdisk = pad(subprocess.check_output(['gzip', '-9', '-n', '-c'], input=bytes(out_cpio)), 4) + footer
    header = bytearray(baseline[:PAGE])
    struct.pack_into('<I', header, 16, len(ramdisk))

    raw_cmd = bytes(header[64:64 + 512])
    need(b'fx3sel.permissive=1' in raw_cmd, 'fx3sel.permissive=1 not found in cmdline')
    new_raw = raw_cmd.replace(b'fx3sel.permissive=1', b'fx3sel.permissive=0', 1)
    need(len(new_raw) == 512, 'cmdline length changed')
    header[64:64 + 512] = new_raw

    out_bytes = bytes(header) + pad(base['kernel'], PAGE) + pad(ramdisk, PAGE) + pad(base['dtb'], PAGE)

    # Readback verification
    final = boot_parts(out_bytes)
    f_gz, f_footer = split_footer(final['ramdisk'])
    f_entries = parse_cpio(gzip.decompress(f_gz))
    f_map = {n: d for n, _, d, _ in f_entries}
    b_map = {n: d for n, _, d, _ in entries}
    readback_cmd = out_bytes[64:64 + 512].split(b'\x00', 1)[0].decode('ascii')

    expected_diff = sorted(list(REPLACEMENTS.keys()) + [ADD_MODULE_NAME, MODULES_LOAD, MODULES_DEP])
    diff_keys = sorted(k for k in set(f_map) | set(b_map) if f_map.get(k) != b_map.get(k))

    gates = {
        'baseline_sha': sha(baseline) == BASE_SHA,
        'kernel_identical': sha(final['kernel']) == KERNEL_SHA and final['kernel'] == base['kernel'],
        'dtb_identical': final['dtb'] == base['dtb'],
        'bootconfig_footer_identical': f_footer == footer,
        'permissive_disabled': 'fx3sel.permissive=0' in readback_cmd and 'fx3sel.permissive=1' not in readback_cmd,
        'lazy_label_preserved': 'fx3sel.lazy_label=1' in readback_cmd,
        'boot25_key_modules_untouched': all(f_map[m] == b_map[m] for m in PRESERVED_MODULES),
        'only_expected_entries_changed': diff_keys == expected_diff,
        'adsp_loader_native': b'FX3_NATIVE_AUDIO' in f_map[b'lib/modules/5.15/adsp_loader_dlkm.ko'],
        'q6_native_no_gate': (
            b'FX3_NATIVE_AUDIO' in f_map[b'lib/modules/5.15/q6_dlkm.ko']
            and b'fx3_populate_gate' not in f_map[b'lib/modules/5.15/q6_dlkm.ko']
        ),
        'bolero_native_no_gate': (
            b'FX3_NATIVE_AUDIO' in f_map[b'lib/modules/5.15/bolero_cdc_dlkm.ko']
            and b'fx3_bolero_gate' not in f_map[b'lib/modules/5.15/bolero_cdc_dlkm.ko']
        ),
        'cdsp_boot_module_added': sha(f_map[ADD_MODULE_NAME]) == sha(add_blob),
        'modules_load_has_cdsp_boot': b'fx3_cdsp_boot.ko' in f_map[MODULES_LOAD].splitlines(),
        'modules_dep_has_cdsp_boot': b'fx3_cdsp_boot.ko:' in f_map[MODULES_DEP].splitlines(),
        'ksu_free': b'KSU_INSTALL_MAGIC' not in f_map[b'fx3-stage4-probe'] and b'ksu' not in f_map[b'fx3-persist.sh'],
        'size_under_cap': len(out_bytes) <= CAP,
    }
    passed = all(gates.values())
    need(passed, f'gates failed: {gates}')

    IMAGE.write_bytes(out_bytes)
    validation = {
        'pass': passed,
        'ksu_free': True,
        'gates': gates,
        'image': IMAGE.name,
        'size_bytes': len(out_bytes),
        'headroom_bytes': CAP - len(out_bytes),
        'sha256': sha(out_bytes),
        'cmdline': readback_cmd,
        'preserved_modules_sha256': {m.decode(): sha(f_map[m]) for m in PRESERVED_MODULES},
        'changed_entries_sha256': {k.decode(): sha(f_map[k]) for k in expected_diff},
    }
    (OUT / 'validation.json').write_text(json.dumps(validation, indent=2) + '\n')
    (OUT / 'SHA256SUMS').write_text(
        f"{sha(out_bytes)}  {IMAGE.name}\n"
        f"{sha((OUT / 'validation.json').read_bytes())}  validation.json\n"
        f"{sha(Path(__file__).read_bytes())}  pack-boot27-enforcing.py\n"
        f"{sha(ADD_MODULE_PATH.read_bytes())}  cdsp-boot/out/fx3_cdsp_boot.ko\n"
        f"{sha((OUT / 'cdsp-boot/src/fx3_cdsp_boot.c').read_bytes())}  cdsp-boot/src/fx3_cdsp_boot.c\n"
        f"{sha((OUT / 'fx3-drm-test-noop.c').read_bytes())}  fx3-drm-test-noop.c\n"
        f"{sha((OUT / 'fx3-drm-test').read_bytes())}  fx3-drm-test\n"
    )
    print(json.dumps(validation, indent=2))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
