#!/usr/bin/env python3
"""Read-only proof: what does <&gcc 42> mean for the 5.15 gcc-sm8250 provider?

Parses the 5.15 clock binding + driver registration table and the closest
available 4.19 kona table. Writes only inside this directory.
"""
import re
from pathlib import Path

S15 = Path('/home/bruce/kernel_build/oneplus11_a16/kernel_platform/msm-kernel')
S419 = Path('/home/bruce/oplus_kernel_sm8250/'
            'android_kernel_oppo_sm8250-oppo-sm8250_u_14.0.0_oppo_find_x3')
OUT = Path(__file__).resolve().parent


def parse_header(p):
    clocks, resets, sect = {}, {}, 'clocks'
    for line in Path(p).read_text(errors='replace').splitlines():
        if 'GCC resets' in line:
            sect = 'resets'
            continue
        if 'GCC power domains' in line:
            sect = 'pd'
            continue
        m = re.match(r'#define\s+(\w+)\s+(\d+)', line.strip())
        if m:
            (clocks if sect == 'clocks' else resets if sect == 'resets' else {}).__setitem__(
                m.group(1), int(m.group(2)))
    return clocks, resets


def parse_table(p, array_name):
    src = Path(p).read_text(errors='replace')
    i = src.find(array_name + '[] = {')
    j = src.find('\n};', i)
    out = []
    for m in re.finditer(r'\[(\w+)\]\s*=\s*', src[i:j]):
        out.append(m.group(1))
    return out, src[:i].count('\n') + 1


def report(tag, header, driver, array, ids):
    c, r = parse_header(header)
    names, start_line = parse_table(driver, array)
    registered = set(names)
    lines = ['## %s' % tag, 'header: %s' % header, 'driver: %s (table `%s` starts line %d)'
             % (driver, array, start_line), '']
    for i in ids:
        by_val = [k for k, v in c.items() if v == i]
        reset_by_val = [k for k, v in r.items() if v == i]
        lines.append('clock id %-3d name=%-32s registered=%s reset_id_name=%s'
                     % (i, ','.join(by_val) or '<none>',
                        (by_val[0] in registered) if by_val else False,
                        ','.join(reset_by_val) or '<none>'))
    lines.append('')
    return '\n'.join(lines)


out = ['# <&gcc 42> resolution in the 5.15 gcc-sm8250 provider vs the closest 4.19 kona provider',
       '# generated read-only by check_gcc_clock_42.py', '']
out.append(report('5.15.197 gcc-sm8250 (the provider bound at runtime per the SMB5 capture)',
                  S15 / 'include/dt-bindings/clock/qcom,gcc-sm8250.h',
                  S15 / 'drivers/clk/qcom/gcc-sm8250.c',
                  'gcc_sm8250_clocks', [40, 41, 42, 43]))
out.append(report('4.19.157 gcc-kona (closest available tree; NOT the exact 4.19.325 stock source)',
                  S419 / 'include/dt-bindings/clock/qcom,gcc-kona.h',
                  S419 / 'drivers/clk/qcom/gcc-kona.c',
                  'gcc_kona_clocks', [41, 42, 43]))
out.append('Conclusion (static): the stock DT cell 42 does not name an AHB2PHY clock in either '
           'binding. In 5.15 it resolves to GCC_NPU_CFG_AHB_CLK, which has no entry in '
           'gcc_sm8250_clocks[], so the provider returns NULL:')
out.append('  gcc-sm8250 provider: qcom_cc_really_probe() -> devm_of_clk_add_hw_provider(qcom_cc_clk_hw_get) '
           '(drivers/clk/qcom/common.c:283-298,393)')
out.append('  qcom_cc_clk_hw_get(): cc->rclks[42] is NULL -> returns NULL (common.c:283-298)')
out.append('  of_clk_get_hw_from_clkspec(): NULL breaks the provider loop and returns NULL (clk.c:5052-5075)')
out.append('  clk_get(): !IS_ERR(NULL) -> clk_hw_create_clk(dev,NULL,...) -> NULL (clkdev.c:100-109; clk.c:3898-3906)')
out.append('  devm_clk_get(): NULL is not IS_ERR -> returns NULL (clk-devres.c:22-62)')
out.append('  clk_prepare_enable(NULL): clk_prepare(NULL)=0, clk_enable(NULL)=0 (clk.c:1057-1064,1279-1286)')
out.append('  eud.c:699-708 checks ONLY IS_ERR -> probe continues without a vote.')
out.append('It is not a probe blocker.')
out.append('')

(OUT / 'gcc-clock-42.txt').write_text('\n'.join(out) + '\n')
print('\n'.join(out))
