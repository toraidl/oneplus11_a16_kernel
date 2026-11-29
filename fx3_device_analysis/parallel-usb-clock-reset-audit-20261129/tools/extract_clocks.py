#!/usr/bin/env python3
"""Extract QCOM clock/reset provider tables from C source (read-only).

No compiler is used: this is a textual extractor for the well-known
qcom clk driver idiom.  Every value in the generated JSON keeps the
source path and line number so it can be re-checked by hand.
"""
import json
import re
import sys

TYPE_RE = re.compile(r'^static\s+struct\s+(clk_[A-Za-z0-9_]+)\s+([A-Za-z0-9_]+)\s*=\s*\{', re.M)


def line_of(text, pos):
    return text.count('\n', 0, pos) + 1


def brace_block(text, start):
    """Return (body, endpos) for the brace that opens at/after start."""
    i = text.index('{', start)
    depth = 0
    for j in range(i, len(text)):
        if text[j] == '{':
            depth += 1
        elif text[j] == '}':
            depth -= 1
            if depth == 0:
                return text[i:j + 1], j + 1
    raise ValueError('unbalanced braces')


def strip_comments(s):
    s = re.sub(r'/\*.*?\*/', '', s, flags=re.S)
    s = re.sub(r'//[^\n]*', '', s)
    return s


def extract(path):
    text = open(path, encoding='utf-8', errors='replace').read()
    clean = strip_comments(text)
    out = {'source': path, 'clocks': {}, 'clk_table': {}, 'resets': {}, 'hwclks': {}}
    for m in TYPE_RE.finditer(clean):
        typ, sym = m.group(1), m.group(2)
        body, _ = brace_block(clean, m.start())
        name = re.search(r'\.name\s*=\s*"([^"]+)"', body)
        rec = {
            'symbol': sym,
            'type': typ,
            'line': line_of(clean, m.start()),
            'name': name.group(1) if name else None,
        }
        for field in ('enable_reg', 'halt_reg', 'enable_mask', 'reg', 'shift',
                      'width', 'halt_check', 'halt_bit', 'hwcg_reg', 'hwcg_bit',
                      'crm_reg', 'cmd_rcgr', 'offset'):
            mm = re.search(r'\.%s\s*=\s*([^,\n]+)' % field, body)
            if mm:
                rec[field] = mm.group(1).strip()
        fl = re.search(r'\.flags\s*=\s*([^,\n]+)', body)
        if fl:
            rec['flags'] = fl.group(1).strip()
        ops = re.search(r'\.ops\s*=\s*&([A-Za-z0-9_]+)', body)
        if ops:
            rec['ops'] = ops.group(1)
        parents = re.findall(r'&([A-Za-z0-9_]+)\.(?:clkr\.)?hw', body)
        if parents:
            rec['parent_symbols'] = parents
        pnames = re.findall(r'\.name\s*=\s*"([^"]+)"', body)
        # first .name is the clock name; parent_data names come after
        if len(pnames) > 1:
            rec['parent_names'] = pnames[1:]
        out['clocks'][sym] = rec

    # clock registration table: [MACRO] = &symbol.clkr, / = &symbol.hw,
    for m in re.finditer(r'^\s*\[([A-Z0-9_]+)\]\s*=\s*&([A-Za-z0-9_]+)\.(clkr|hw)\s*,',
                         clean, re.M):
        macro, sym, kind = m.groups()
        out['clk_table'][macro] = {'symbol': sym, 'kind': kind,
                                   'line': line_of(clean, m.start())}

    # reset map
    rm = re.search(r'static\s+const\s+struct\s+qcom_reset_map\s+([A-Za-z0-9_]+)\[\]\s*=\s*\{', clean)
    if rm:
        body, _ = brace_block(clean, rm.start())
        for m in re.finditer(r'\[([A-Z0-9_]+)\]\s*=\s*\{\s*([^}]+)\}', body):
            macro, val = m.groups()
            cells = [c.strip() for c in val.split(',') if c.strip()]
            out['resets'][macro] = {
                'offset': cells[0],
                'bit': cells[1] if len(cells) > 1 else '0',
                'map': rm.group(1),
                'line': line_of(clean, m.start()),
            }
    # hwclks table (4.19 uses .hwclks)
    hm = re.search(r'static\s+struct\s+clk_hw\s+\*([A-Za-z0-9_]+)\[\]\s*=\s*\{', clean)
    if hm:
        body, _ = brace_block(clean, hm.end())
        for m in re.finditer(r'\[([A-Z0-9_]+)\]\s*=\s*&([A-Za-z0-9_]+)\.(?:hw)', body):
            macro, sym = m.groups()
            out['hwclks'][macro] = {'symbol': sym,
                                    'line': line_of(clean, m.start())}
    return out


def header(path):
    """Return {'clock': {...}, 'reset': {...}, 'gdsc': {...}}.

    The binding headers put clocks, resets and GDSCs in the same file with
    overlapping numeric values; they are separate namespaces and must never
    be merged into one id->name map.
    """
    out = {'clock': {}, 'reset': {}, 'gdsc': {}}
    section = 'clock'
    for line in open(path, encoding='utf-8', errors='replace'):
        low = line.lower()
        if 'resets' in low and line.lstrip().startswith('/*'):
            section = 'reset'
        elif ('power domains' in low or 'gdsc' in low) and line.lstrip().startswith('/*'):
            section = 'gdsc'
        m = re.match(r'^#define\s+([A-Z0-9_]+)\s+([0-9]+)\s*$', line)
        if m:
            out[section][m.group(1)] = int(m.group(2))
    return out


if __name__ == '__main__':
    result = {'providers': [], 'headers': {}}
    args = sys.argv[1:]
    for a in args:
        if a.endswith('.c'):
            result['providers'].append(extract(a))
        else:
            result['headers'][a] = header(a)
    json.dump(result, sys.stdout, indent=1, sort_keys=True)
