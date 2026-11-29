#!/usr/bin/env python3
"""Dump the USB0 clock/reset contract from the packed base DTB and the
offline merged base+stock-DTBO DTB, including absolute property offsets."""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from fdt_parse import parse, cells  # noqa: E402

BASE = '/home/bruce/kernel_build/fx3_device_analysis/usbpd-pdphy-iio-live-gate-20261129/candidate/dtb-v3e.dtb'
MERGED = '/home/bruce/kernel_build/fx3_device_analysis/usbpd-pdphy-iio-map-20261129/source/candidate-effective-base-plus-stock-dtbo.dtb'
NODES = ['/soc/qcom,gcc@100000',
         '/soc/rsc@18200000/drv@2/clock-controller',
         '/soc/ssusb@a600000', '/soc/ssusb@a600000/dwc3@a600000',
         '/soc/hsphy@88e3000', '/soc/ssphy@88e8000', '/soc/ssphy@88eb000',
         '/soc/ssusb@a800000', '/soc/qcom,msm-eud@ff0000']
PROPS = ('compatible', 'reg', 'reg-names', 'status', 'clocks', 'clock-names',
         'resets', 'reset-names', 'phandle', '#clock-cells', '#reset-cells',
         'extcon')


def dump(path):
    t = parse(path)
    nodes = t['nodes']
    ph = {}
    for p, n in nodes.items():
        if 'phandle' in n['props']:
            ph[cells(n, 'phandle')[0]] = p
    out = {'dtb': path, 'size': t['size'], 'nodes': {}}
    for p in NODES:
        n = nodes.get(p)
        if not n:
            out['nodes'][p] = None
            continue
        rec = {'props': {}, 'decoded': {}}
        for k, v in n['props'].items():
            if k in PROPS:
                rec['props'][k] = {'offset': v['offset'], 'len': v['len'],
                                   'hex': v['hex']}
        for k in ('clocks', 'resets'):
            if k in n['props']:
                raw = cells(n, k)
                rec['decoded'][k] = [
                    {'spec_index': i, 'phandle': '0x%x' % raw[2 * i],
                     'provider': ph.get(raw[2 * i]), 'arg': raw[2 * i + 1]}
                    for i in range(len(raw) // 2)]
        for k in ('phandle', '#clock-cells', '#reset-cells'):
            if k in n['props']:
                rec['decoded'][k] = cells(n, k)[0]
        out['nodes'][p] = rec
    return out


if __name__ == '__main__':
    d = {'base': dump(BASE), 'merged': dump(MERGED)}
    # added: compare each clocks/resets property
    d['overlay_property_change'] = {}
    for p in NODES:
        b = d['base']['nodes'].get(p); m = d['merged']['nodes'].get(p)
        if not b or not m:
            continue
        for k in ('clocks', 'resets', 'status'):
            bh = b['props'].get(k, {}).get('hex')
            mh = m['props'].get(k, {}).get('hex')
            if bh != mh:
                d['overlay_property_change']['%s:%s' % (p, k)] = [bh, mh]
    json.dump(d, sys.stdout, indent=1, sort_keys=True)
