#!/usr/bin/env python3
"""Rebuild a chronological kernel-log timeline from one PHOENIX2.0 slot.

The slot is a 2 MiB ring buffer whose write cursor is unknown, so a raw read
is out of order. This sorts every log line by its [uptime] field.

Usage: fx3_slot_timeline.py <slot.bin> [out.txt]
"""
import re
import sys

LINE = re.compile(rb'<(\d+)>\[\s*(\d+)\.(\d+)\]\[\s*([^\]]*)\]\s*(.*)')
RAW = re.compile(rb'\[\s*(\d+)\.(\d+)\][^\n]*')


def main():
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    data = open(sys.argv[1], 'rb').read()
    rows = []
    for m in LINE.finditer(data):
        # The kernel prints microsecond precision (6 decimals); scale by the
        # actual digit count instead of a hard-coded /1000.
        frac = m.group(3)
        up = int(m.group(2)) + int(frac) / (10.0 ** len(frac))
        tsk = m.group(4).decode('latin1').strip()
        txt = m.group(5).decode('latin1').rstrip('\x00').strip()
        rows.append((up, m.group(1).decode(), tsk, txt))
    rows.sort(key=lambda r: r[0])
    out = sys.argv[2] if len(sys.argv) > 2 else sys.argv[1] + '.txt'
    with open(out, 'w') as fh:
        for up, pri, tsk, txt in rows:
            fh.write('%9.3f p%-2s %-10s %s\n' % (up, pri, tsk, txt))
    print('lines=%d first=%.3fs last=%.3fs -> %s' % (
        len(rows), rows[0][0] if rows else 0,
        rows[-1][0] if rows else 0, out))


if __name__ == '__main__':
    main()
