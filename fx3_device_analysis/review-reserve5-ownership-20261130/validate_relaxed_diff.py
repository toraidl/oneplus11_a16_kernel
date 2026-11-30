#!/usr/bin/env python3
"""Validate the narrow relaxed reserve5 acceptance for one auto-reset stock boot.

Read-only for both input images.  Allows changes only in:
  * the 40-byte PHOENIX kernel header at 0x400000..0x400027,
  * one expected next bootcount slot, only up to a reviewer-supplied writer end,
  * the E4f tail [62 MiB,64 MiB).
"""
import argparse
import json
import struct
import sys
from pathlib import Path

SIZE = 64 * 1024 * 1024
HEADER_OFF = 4 * 1024 * 1024
HEADER_STRUCT_LEN = 40
HEADER_BLOCK_END = HEADER_OFF + 4096
SLOT_BASE = HEADER_BLOCK_END
SLOT_LEN = 2 * 1024 * 1024
TAIL_OFF = 62 * 1024 * 1024


def ranges_outside_allowed(a, b, allowed):
    # Coalesce order is fixed/non-overlapping; simple exact byte scan is intentional.
    allowed = sorted(allowed)
    bad = []
    n = min(len(a), len(b))
    active = None
    def is_allowed(i):
        return any(lo <= i < hi for lo, hi in allowed)
    for i in range(n):
        if a[i] != b[i] and not is_allowed(i):
            if active is None:
                active = [i, i + 1]
            else:
                active[1] = i + 1
        elif active is not None:
            bad.append(tuple(active))
            active = None
    if active is not None:
        bad.append(tuple(active))
    return bad


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('pre')
    ap.add_argument('post')
    ap.add_argument('--slot-end', type=lambda x: int(x, 0), required=True,
                    help='exclusive active writer end in the expected slot, from same-boot /proc/boot_dmesg binding')
    ap.add_argument('-o', '--report')
    args = ap.parse_args()

    a = Path(args.pre).read_bytes()
    b = Path(args.post).read_bytes()
    errors = []
    if len(a) != SIZE or len(b) != SIZE:
        errors.append(f'size mismatch pre={len(a)} post={len(b)} expected={SIZE}')

    pre_boot = struct.unpack_from('<Q', a, HEADER_OFF)[0] if len(a) >= HEADER_OFF + 8 else 0
    post_boot = struct.unpack_from('<Q', b, HEADER_OFF)[0] if len(b) >= HEADER_OFF + 8 else 0
    pre_magic = a[HEADER_OFF + 8:HEADER_OFF + 18]
    post_magic = b[HEADER_OFF + 8:HEADER_OFF + 18]
    if pre_magic != b'PHOENIX2.0' or post_magic != b'PHOENIX2.0':
        errors.append('pre/post kernel header magic is not PHOENIX2.0')
    if post_boot != pre_boot + 1:
        errors.append(f'bootcount delta must be exactly 1 for this relaxed acceptance: pre={pre_boot} post={post_boot}')
    expected_slot = post_boot % 8
    slot_start = SLOT_BASE + expected_slot * SLOT_LEN
    slot_end_limit = slot_start + SLOT_LEN
    active_end = args.slot_end
    if not (slot_start < active_end <= slot_end_limit):
        errors.append(f'--slot-end {active_end:#x} outside expected slot {expected_slot} range [{slot_start:#x},{slot_end_limit:#x}]')
        active_end = slot_start  # do not accidentally allow anything

    slot = b[slot_start:slot_end_limit]
    text = slot[:min(len(slot), 1024 * 1024)]
    if b'Linux version 4.19.325-perf+' not in text[:8192]:
        errors.append('post expected slot does not start with target stock 4.19.325-perf+ Linux version evidence')
    marker = f'log number:[{expected_slot} / 8]'.encode()
    if marker not in text:
        errors.append(f'post expected slot lacks embedded {marker.decode()} evidence')

    allowed = [
        (HEADER_OFF, HEADER_OFF + HEADER_STRUCT_LEN),
        (slot_start, active_end),
        (TAIL_OFF, SIZE),
    ]
    bad = ranges_outside_allowed(a, b, allowed) if len(a) == len(b) else []
    if bad:
        errors.append('unexpected byte changes outside narrowed allowlist')

    result = {
        'valid': not errors,
        'errors': errors,
        'pre_bootcount': pre_boot,
        'post_bootcount': post_boot,
        'expected_slot': expected_slot,
        'allowed_ranges_hex': [[hex(x), hex(y)] for x, y in allowed],
        'unexpected_change_ranges_hex': [[hex(x), hex(y)] for x, y in bad[:128]],
        'unexpected_change_bytes': sum(y - x for x, y in bad),
        'policy': 'narrow_relaxed_one_stock_boot_uefi_unchanged',
    }
    out = json.dumps(result, indent=2, sort_keys=True) + '\n'
    if args.report:
        Path(args.report).write_text(out)
    sys.stdout.write(out)
    return 0 if result['valid'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
