#!/usr/bin/env python3
"""Pack the first AW8697 runtime candidate into the pinned KGSL boot image.

Offline-only transformation: add haptic_feedback.ko and aw8697.ko, update the
flattened modules.load/modules.dep metadata, and prove that every unrelated
CPIO record plus kernel/DTB/bootconfig/msm_kgsl.ko remains byte-identical.
"""
import gzip
import hashlib
import json
import struct
import sys
from pathlib import Path

ROOT = Path('/home/bruce/kernel_build/fx3_device_analysis/review-aw8697-20261205')
BASE_IMG = Path('/home/bruce/kernel_build/fx3_device_analysis/review-launcher-20261205/kgsl-fix/boot-stage13-touch-neon4-ksu-v3.2.2-kgsl-abi-fix.img')
OUT_IMG = ROOT / 'boot-stage13-touch-neon4-ksu-v3.2.2-kgsl-abi-fix-aw8697.img'
VALIDATION = ROOT / 'runtime-candidate-validation.json'
REPORT = ROOT / 'AW8697-RUNTIME-CANDIDATE.md'
BUNDLE = ROOT / 'bundle'
FEEDBACK_MOD = BUNDLE / 'haptic_feedback.ko'
AW8697_MOD = BUNDLE / 'aw8697.ko'
HAPTIC_MOD = BUNDLE / 'haptic.ko'

BASE_SHA = '31bff422c55f3921ff2448d2560fef0159e3ad678aadc776780f53584d0318e2'
BASE_SIZE = 98844672
KERNEL_SHA = '6f1c834c48037d43175b3632437ddc2bf80ec042d2c0438ba2fa2c5cad2247f5'
DTB_SHA = '3157c2de649fd5fe1124e6203709c13b57244a2445235947d4e8803ca38160d2'
FOOTER_SHA = '87929f6a915f38953e0bccf23099acbce703c95e6d8981e7c6d7d7d2fa02a22c'
KGSL_SHA = 'a688a05500fd431da5f3591917ac2cdc2e6fcbb6166a3d37f716e1afc476bf1b'
FEEDBACK_SHA = 'f53e52a6c5dbf38f592dc83bd721cacbcd94e4eb12ac2b9a10589d7bcb3acf87'
AW8697_SHA = '20502cdf752879ab46e8647cb3c45fea2d0f8b7859c2610facc25a58ef8641c0'
PAGE = 4096
MAX_IMAGE_BYTES = 100663296

MODDIR = b'lib/modules/5.15/'
LOAD = MODDIR + b'modules.load'
DEP = MODDIR + b'modules.dep'
KGSL = MODDIR + b'msm_kgsl.ko'
FEEDBACK = MODDIR + b'haptic_feedback.ko'
AW8697 = MODDIR + b'aw8697.ko'
HAPTIC = MODDIR + b'haptic.ko'
TRAILER = b'TRAILER!!!'
FEEDBACK_ROW = b'haptic_feedback.ko'
AW8697_ROW = b'aw8697.ko'
HAPTIC_ROW = b'haptic.ko'


def sha(data):
    return hashlib.sha256(data).hexdigest()


def align4(n):
    return (n + 3) & ~3


def pad_page(data):
    return data + bytes(-len(data) % PAGE)


def entries(raw):
    pos = 0
    while True:
        if raw[pos:pos + 6] != b'070701':
            raise ValueError(f'bad newc magic at {pos}')
        fields = [int(raw[i:i + 8], 16) for i in range(pos + 6, pos + 110, 8)]
        name_end = pos + 110 + fields[11]
        name = raw[pos + 110:name_end - 1]
        if raw[name_end - 1:name_end] != b'\0' or not name:
            raise ValueError(f'bad newc name at {pos}')
        data_start = align4(name_end)
        end = align4(data_start + fields[6])
        if end > len(raw):
            raise ValueError(f'truncated newc entry at {pos}')
        yield name, fields, raw[data_start:data_start + fields[6]], raw[pos:end]
        pos = end
        if name == TRAILER:
            if any(raw[pos:]):
                raise ValueError('nonzero data after TRAILER!!!')
            return


def record(fields, name, data):
    f = fields.copy()
    terminated = name + b'\0'
    f[6] = len(data)
    f[11] = len(terminated)
    prefix = b'070701' + b''.join(f'{v:08x}'.encode() for v in f) + terminated
    prefix += bytes(align4(len(prefix)) - len(prefix))
    return prefix + data + bytes(align4(len(data)) - len(data))


def sections(image):
    if image[:8] != b'ANDROID!':
        raise ValueError('missing ANDROID! magic')
    page, version, header_size = struct.unpack_from('<I', image, 36)[0], struct.unpack_from('<I', image, 40)[0], struct.unpack_from('<I', image, 1644)[0]
    if (page, version, header_size) != (PAGE, 2, 1660):
        raise ValueError(f'unexpected boot header page={page} version={version} header={header_size}')
    offsets = {'kernel': 8, 'ramdisk': 16, 'second': 24, 'recovery_dtbo': 1632, 'dtb': 1648}
    sizes = {name: struct.unpack_from('<I', image, off)[0] for name, off in offsets.items()}
    result = {'_sizes': sizes}
    off = PAGE
    for name in ('kernel', 'ramdisk', 'second', 'recovery_dtbo', 'dtb'):
        size = sizes[name]
        result[name] = image[off:off + size]
        off += (size + PAGE - 1) // PAGE * PAGE
    result['_end'] = off
    return result


def split_footer(ramdisk):
    magic = b'#BOOTCONFIG\n'
    if not ramdisk.endswith(magic):
        raise ValueError('bootconfig trailer missing')
    footer_pos = len(ramdisk) - len(magic) - 8
    size, checksum = struct.unpack_from('<II', ramdisk, footer_pos)
    config = ramdisk[footer_pos - size:footer_pos]
    if sum(config) & 0xffffffff != checksum:
        raise ValueError('bootconfig checksum mismatch')
    return ramdisk[:footer_pos - size], ramdisk[footer_pos - size:], config


def need(condition, message):
    if not condition:
        raise ValueError(message)


def transform_load(old):
    need(old.endswith(b'\n'), 'modules.load must end in newline')
    need(FEEDBACK_ROW not in old.splitlines() and AW8697_ROW not in old.splitlines(), 'AW8697 rows already present in modules.load')
    need(HAPTIC_ROW not in old.splitlines(), 'haptic.ko unexpectedly already present in modules.load')
    return old + FEEDBACK_ROW + b'\n' + AW8697_ROW + b'\n'


def transform_dep(old):
    need(old.endswith(b'\n'), 'modules.dep must end in newline')
    rows = old.splitlines()
    need(FEEDBACK_ROW + b':' not in rows and AW8697_ROW + b':' not in rows, 'AW8697 rows already present in modules.dep')
    need(HAPTIC_ROW + b':' not in rows, 'haptic.ko unexpectedly already present in modules.dep')
    return old + FEEDBACK_ROW + b':\n' + AW8697_ROW + b':\n'


def entry_info(index, entry, base_by_name):
    name, fields, data, raw = entry
    if name not in base_by_name:
        status = 'added'
    elif base_by_name[name][1] != data or base_by_name[name][2] != raw:
        status = 'changed'
    else:
        status = 'unchanged'
    return {
        'index': index,
        'name': name.decode(),
        'status': status,
        'size': len(data),
        'sha256': sha(data),
        'mode': oct(fields[1]),
        'uid': fields[2],
        'gid': fields[3],
        'nlink': fields[4],
        'mtime': fields[5],
        'inode': fields[0],
    }


def main():
    for path in (BASE_IMG, FEEDBACK_MOD, AW8697_MOD, HAPTIC_MOD):
        need(path.is_file(), f'missing input {path}')
    base_bytes = BASE_IMG.read_bytes()
    need(len(base_bytes) == BASE_SIZE and sha(base_bytes) == BASE_SHA, 'base image identity mismatch')
    feedback_data = FEEDBACK_MOD.read_bytes()
    aw8697_data = AW8697_MOD.read_bytes()
    need(sha(feedback_data) == FEEDBACK_SHA, 'haptic_feedback.ko hash mismatch')
    need(sha(aw8697_data) == AW8697_SHA, 'aw8697.ko hash mismatch')

    base = sections(base_bytes)
    need(sha(base['kernel']) == KERNEL_SHA, 'kernel/Image hash mismatch')
    need(sha(base['dtb']) == DTB_SHA, 'DTB hash mismatch')
    need(base['_sizes']['second'] == 0 and base['_sizes']['recovery_dtbo'] == 0, 'unexpected second/recovery_dtbo sections')
    old_archive, old_footer, old_config = split_footer(base['ramdisk'])
    need(sha(old_footer) == FOOTER_SHA, 'bootconfig footer hash mismatch')
    old_entries = list(entries(gzip.decompress(old_archive)))
    old_by_name = {name: (fields, data, raw) for name, fields, data, raw in old_entries}
    need(len(old_by_name) == len(old_entries), 'duplicate CPIO names unsupported')
    for key in (LOAD, DEP, KGSL):
        need(key in old_by_name, f'missing required base member {key!r}')
    need(FEEDBACK not in old_by_name and AW8697 not in old_by_name and HAPTIC not in old_by_name, 'AW8697 members unexpectedly already present')
    need(sha(old_by_name[KGSL][1]) == KGSL_SHA, 'base msm_kgsl.ko hash mismatch')

    replacements = {
        LOAD: transform_load(old_by_name[LOAD][1]),
        DEP: transform_dep(old_by_name[DEP][1]),
    }
    template = old_by_name[KGSL][0]
    next_inode = max(fields[0] for _, fields, _, _ in old_entries) + 1
    additions = [(FEEDBACK, feedback_data), (AW8697, aw8697_data)]

    packed_records = []
    for name, fields, data, raw in old_entries:
        if name in replacements:
            raw = record(fields, name, replacements[name])
        elif name == TRAILER:
            for add_name, add_data in additions:
                f = template.copy()
                f[0] = next_inode
                next_inode += 1
                packed_records.append(record(f, add_name, add_data))
        packed_records.append(raw)

    cpio_raw = b''.join(packed_records)
    compressed = gzip.compress(cpio_raw, compresslevel=9, mtime=0)
    compressed += bytes(-len(compressed) % 4)
    new_ramdisk = compressed + old_footer
    header = bytearray(base_bytes[:PAGE])
    struct.pack_into('<I', header, 16, len(new_ramdisk))
    parts = (base['kernel'], new_ramdisk, base['second'], base['recovery_dtbo'], base['dtb'])
    packed = bytes(header) + b''.join(pad_page(part) for part in parts)
    need(len(packed) <= MAX_IMAGE_BYTES, f'image overflow: {len(packed)} > {MAX_IMAGE_BYTES}')
    OUT_IMG.write_bytes(packed)
    OUT_IMG.with_suffix('.img.sha256').write_text(f'{sha(packed)}  {OUT_IMG.name}\n')

    # Full independent readback and byte-level validation.
    rb_bytes = OUT_IMG.read_bytes()
    need(rb_bytes == packed, 'output full readback mismatch')
    rb = sections(rb_bytes)
    rb_archive, rb_footer, rb_config = split_footer(rb['ramdisk'])
    rb_entries = list(entries(gzip.decompress(rb_archive)))
    rb_by_name = {name: (fields, data, raw) for name, fields, data, raw in rb_entries}

    old_names = [name for name, *_ in old_entries]
    rb_names = [name for name, *_ in rb_entries]
    inserted = {FEEDBACK, AW8697}
    rb_without_additions = [name for name in rb_names if name not in inserted]
    order_exact = rb_without_additions == old_names
    addition_positions = [rb_names.index(FEEDBACK), rb_names.index(AW8697), rb_names.index(TRAILER)]
    additions_before_trailer_in_order = addition_positions[0] + 1 == addition_positions[1] and addition_positions[1] + 1 == addition_positions[2]

    unrelated_raw_equal = True
    unrelated_payload_equal = True
    unexpected_changed = []
    for old_entry in old_entries:
        name, of, od, oraw = old_entry
        nf, nd, nraw = rb_by_name[name]
        if name in replacements:
            if od == nd:
                unexpected_changed.append(name.decode() + ':unchanged-replacement')
        else:
            if oraw != nraw:
                unrelated_raw_equal = False
                unexpected_changed.append(name.decode())
            if od != nd:
                unrelated_payload_equal = False

    replacement_metadata_ok = True
    for name in replacements:
        of, _, _ = old_by_name[name]
        nf, _, _ = rb_by_name[name]
        # namesize is unchanged; filesize necessarily reflects the updated payload.
        if of[:6] != nf[:6] or of[7:] != nf[7:]:
            replacement_metadata_ok = False

    load_lines = rb_by_name[LOAD][1].splitlines()
    dep_lines = rb_by_name[DEP][1].splitlines()
    load_order_ok = (
        load_lines[-2:] == [FEEDBACK_ROW, AW8697_ROW]
        and load_lines.count(FEEDBACK_ROW) == 1
        and load_lines.count(AW8697_ROW) == 1
        and HAPTIC_ROW not in load_lines
    )
    dep_order_ok = (
        dep_lines[-2:] == [FEEDBACK_ROW + b':', AW8697_ROW + b':']
        and dep_lines.count(FEEDBACK_ROW + b':') == 1
        and dep_lines.count(AW8697_ROW + b':') == 1
        and not any(line.startswith(HAPTIC_ROW + b':') for line in dep_lines)
    )

    header_diff = sorted(i for i in range(PAGE) if base_bytes[i] != rb_bytes[i])
    record_list = [entry_info(i, entry, old_by_name) for i, entry in enumerate(rb_entries)]
    changed_records = sorted(x['name'] for x in record_list if x['status'] == 'changed')
    added_records = sorted(x['name'] for x in record_list if x['status'] == 'added')
    checks = {
        'base_image_identity_exact': len(base_bytes) == BASE_SIZE and sha(base_bytes) == BASE_SHA,
        'output_full_readback_exact': rb_bytes == packed,
        'android_magic': rb_bytes[:8] == b'ANDROID!',
        'header_diff_only_ramdisk_size_bytes_16_to_19': set(header_diff) <= set(range(16, 20)),
        'kernel_image_readback_exact': rb['kernel'] == base['kernel'] and sha(rb['kernel']) == KERNEL_SHA,
        'dtb_readback_exact': rb['dtb'] == base['dtb'] and sha(rb['dtb']) == DTB_SHA,
        'bootconfig_footer_readback_exact': rb_footer == old_footer and sha(rb_footer) == FOOTER_SHA,
        'bootconfig_payload_exact': rb_config == old_config,
        'kgsl_module_payload_readback_exact': rb_by_name[KGSL][1] == old_by_name[KGSL][1] and sha(rb_by_name[KGSL][1]) == KGSL_SHA,
        'kgsl_module_record_raw_exact': rb_by_name[KGSL][2] == old_by_name[KGSL][2],
        'cpio_existing_member_order_exact': order_exact,
        'cpio_unrelated_records_byte_identical': unrelated_raw_equal and unrelated_payload_equal and not unexpected_changed,
        'cpio_replacement_metadata_exact_except_filesize': replacement_metadata_ok,
        'aw8697_modules_added_before_trailer_in_validated_order': additions_before_trailer_in_order,
        'haptic_feedback_readback_exact': rb_by_name[FEEDBACK][1] == feedback_data and sha(rb_by_name[FEEDBACK][1]) == FEEDBACK_SHA,
        'aw8697_readback_exact': rb_by_name[AW8697][1] == aw8697_data and sha(rb_by_name[AW8697][1]) == AW8697_SHA,
        'haptic_ko_absent': HAPTIC not in rb_by_name,
        'only_expected_payloads_changed_or_added': changed_records == sorted([LOAD.decode(), DEP.decode()]) and added_records == sorted([FEEDBACK.decode(), AW8697.decode()]),
        'modules_load_order_feedback_then_aw8697': load_order_ok,
        'modules_dep_rows_feedback_then_aw8697_no_haptic': dep_order_ok,
        'second_recovery_empty': rb['_sizes']['second'] == 0 and rb['_sizes']['recovery_dtbo'] == 0,
        'section_extents_exact': rb['_end'] == len(packed),
        'under_size_cap': len(packed) <= MAX_IMAGE_BYTES,
    }
    result_status = 'PASS' if all(checks.values()) else 'FAIL'

    boot_command = f'fastboot boot {OUT_IMG}'
    validation = {
        'result': result_status,
        'candidate': {
            'path': str(OUT_IMG),
            'size': len(packed),
            'sha256': sha(packed),
            'size_cap': MAX_IMAGE_BYTES,
            'bytes_under_cap': MAX_IMAGE_BYTES - len(packed),
            'growth_vs_base': len(packed) - len(base_bytes),
        },
        'base_image': {'path': str(BASE_IMG), 'size': len(base_bytes), 'sha256': sha(base_bytes)},
        'components': {
            'kernel_image_sha256': sha(rb['kernel']),
            'ramdisk_sha256': sha(rb['ramdisk']),
            'dtb_sha256': sha(rb['dtb']),
            'bootconfig_footer_sha256': sha(rb_footer),
            'msm_kgsl_ko_sha256': sha(rb_by_name[KGSL][1]),
        },
        'modules': {
            'haptic_feedback.ko': {'size': len(feedback_data), 'sha256': FEEDBACK_SHA},
            'aw8697.ko': {'size': len(aw8697_data), 'sha256': AW8697_SHA},
            'haptic.ko': 'deliberately absent from first candidate',
        },
        'module_metadata': {
            'modules.load': {
                'sha256': sha(rb_by_name[LOAD][1]),
                'entries': len(load_lines),
                'haptic_feedback_line': load_lines.index(FEEDBACK_ROW) + 1,
                'aw8697_line': load_lines.index(AW8697_ROW) + 1,
            },
            'modules.dep': {
                'sha256': sha(rb_by_name[DEP][1]),
                'entries': len(dep_lines),
                'haptic_feedback_line': dep_lines.index(FEEDBACK_ROW + b':') + 1,
                'aw8697_line': dep_lines.index(AW8697_ROW + b':') + 1,
            },
        },
        'cpio_summary': {
            'base_member_count': len(old_entries),
            'candidate_member_count': len(rb_entries),
            'added': added_records,
            'changed': changed_records,
            'removed': sorted(name.decode() for name in old_by_name if name not in rb_by_name),
            'addition_order': [FEEDBACK.decode(), AW8697.decode()],
        },
        'cpio_records': record_list,
        'header_diff_offsets': header_diff,
        'unexpected_changed_unrelated_records': unexpected_changed,
        'checks': checks,
        'fastboot_boot_command_not_executed': boot_command,
        'constraints': {
            'device_access': False,
            'adb_fastboot_executed': False,
            'partition_write_or_flash': False,
            'kernel_tree_modified': False,
        },
    }
    VALIDATION.write_text(json.dumps(validation, indent=2, sort_keys=True) + '\n')

    report = f"""# AW8697 first runtime candidate

## Result

**{result_status}**. The candidate was packed offline only. It was not booted, flashed, pushed, or tested on a device.

- Candidate: `{OUT_IMG}`
- Size: `{len(packed)}` bytes (`{MAX_IMAGE_BYTES - len(packed)}` bytes below the `{MAX_IMAGE_BYTES}` cap)
- SHA-256: `{sha(packed)}`
- Base image SHA-256: `{BASE_SHA}`
- Exact validation JSON: `{VALIDATION}`

## Exact boot command for the coordinator

Do not execute it from this workspace without explicit authorization:

```sh
{boot_command}
```

## Payload delta

Only these payload records differ from the pinned KGSL base ramdisk:

1. `lib/modules/5.15/haptic_feedback.ko` — added, `{len(feedback_data)}` bytes, SHA-256 `{FEEDBACK_SHA}`
2. `lib/modules/5.15/aw8697.ko` — added, `{len(aw8697_data)}` bytes, SHA-256 `{AW8697_SHA}`
3. `lib/modules/5.15/modules.load` — appended exactly:
   ```text
   haptic_feedback.ko
   aw8697.ko
   ```
4. `lib/modules/5.15/modules.dep` — appended exactly:
   ```text
   haptic_feedback.ko:
   aw8697.ko:
   ```

`lib/modules/5.15/haptic.ko` is deliberately absent because it uses the same `awinic,aw8697_haptic` compatible and may win probe ordering against the primary stock driver.

## Byte-preservation evidence

Validation reads the candidate back and confirms:

- kernel/Image byte-identical, SHA-256 `{KERNEL_SHA}`
- DTB byte-identical, SHA-256 `{DTB_SHA}`
- bootconfig footer byte-identical, SHA-256 `{FOOTER_SHA}`
- bootconfig payload byte-identical
- `lib/modules/5.15/msm_kgsl.ko` byte-identical, SHA-256 `{KGSL_SHA}`
- all unrelated CPIO records byte-identical, including raw metadata/padding
- all pre-existing CPIO member order preserved
- the only boot-header byte differences are the ramdisk-size field bytes 16–19
- second and recovery_dtbo sections remain empty
- section extents exactly consume the output image
- `validation.json` lists every candidate CPIO record with its index, status, size, mode, inode, and payload SHA-256

## First authorized runtime checklist

The runtime tester must distinguish probe/bind from physical vibration and from the QTI fallback:

1. Boot only with `fastboot boot`; do not flash.
2. Confirm base platform health first: touch, KSU, UI, audio, and no new crash.
3. Confirm `i2c@a8c000` / GENI adapter exists and the AW8697 driver binds the client at address `0x5a`.
4. Look for stock-style probe evidence in `dmesg`: AW8697 probe enter, GPIO parsing, `device_id=833`, chip detection, probe completion, and firmware-load success or explicit firmware errors.
5. Confirm `/dev/awinic_haptic` exists.
6. Confirm `/sys/class/leds/vibrator` exists and inspect its sysfs attributes.
7. Confirm `/proc/vibrator/touch_style` exists if userspace uses it.
8. Use `cmd vibrator_manager synced` and `cmd vibrator_manager feedback` only after the AW8697 probe evidence is captured; record whether physical vibration occurs.
9. Do **not** treat an input force-feedback device as required: AW8697 stock code has no input-FF registration path. Input FF evidence such as `qti-haptics` is the separate QTI fallback.
10. Capture complete `dmesg`, focusing on AW8697 firmware, I2C, probe-order, and unresolved-symbol errors.
11. If AW8697 does not physically vibrate, keep the already validated QTI PM8150B module as the fallback rather than loading `haptic.ko` in the first proof.

## Unverified claims

Offline packing proves image structure and byte preservation only. It does not prove live `insmod` symbol resolution, runtime unsigned-module policy acceptance, firmware availability, I2C probe success, physical vibration, or absence of runtime regressions.
"""
    REPORT.write_text(report)

    print(json.dumps({
        'result': result_status,
        'output': str(OUT_IMG),
        'size': len(packed),
        'sha256': sha(packed),
        'bytes_under_cap': MAX_IMAGE_BYTES - len(packed),
        'validation': str(VALIDATION),
        'report': str(REPORT),
    }, indent=2))
    return 0 if result_status == 'PASS' else 1


if __name__ == '__main__':
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(f'ERROR: {exc}', file=sys.stderr)
        raise SystemExit(1)
