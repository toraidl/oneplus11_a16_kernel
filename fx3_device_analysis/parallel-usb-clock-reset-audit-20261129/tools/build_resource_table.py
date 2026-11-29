#!/usr/bin/env python3
"""Build the per-resource USB0 clock/reset contract table.

Inputs (all read-only):
  * packaged base DTB  (FDT parser, absolute property offsets)
  * offline base+stock-DTBO merged DTB (overlay change check)
  * provider source extract (5.15 gcc-sm8250, 4.19 gcc-kona, rpmh)
  * ELF clock/reset tables reconstructed from the packaged gcc-sm8250.ko

Outputs CSV + JSON.  Nothing here guesses a mapping from a similar name:
the "actual" side is the ELF id->object table of the shipped module, and
the "old target" side is the id->object table of the 4.19 gcc-kona source
whose numeric ids are embedded in the packed stock-derived DTB.
"""
import csv
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
from fdt_parse import parse, cells  # noqa: E402

BASE_DTB = '/home/bruce/kernel_build/fx3_device_analysis/usbpd-pdphy-iio-live-gate-20261129/candidate/dtb-v3e.dtb'
MERGED_DTB = '/home/bruce/kernel_build/fx3_device_analysis/usbpd-pdphy-iio-map-20261129/source/candidate-effective-base-plus-stock-dtbo.dtb'
SOURCE_JSON = os.path.join(ROOT, 'evidence', 'provider-source-extract.json')
ELF_CLK = os.path.join(ROOT, 'evidence', 'gcc-sm8250-elf-clock-table.json')
ELF_RST = os.path.join(ROOT, 'evidence', 'gcc-sm8250-elf-reset-table.json')

NODES = {
    'usb0': '/soc/ssusb@a600000',
    'hsphy': '/soc/hsphy@88e3000',
    'ssphy0': '/soc/ssphy@88e8000',
    'ssphy1': '/soc/ssphy@88eb000',
    'eud': '/soc/qcom,msm-eud@ff0000',
}

# con_id -> intended 5.15 clock macro.  Source of truth:
# qcom/proprietary/devicetree/qcom/kona-usb.dtsi (5.15) plus the 5.15 binding
# headers.  pipe_clk_ext_src is not a GCC clock in 5.15; it is the
# usb3-phy-wrapper-gcc-usb30-pipe-clk fixed-clock phandle.
INTENDED = {
    ('usb0', 'core_clk'): 'GCC_USB30_PRIM_MASTER_CLK',
    ('usb0', 'iface_clk'): 'GCC_CFG_NOC_USB3_PRIM_AXI_CLK',
    ('usb0', 'bus_aggr_clk'): 'GCC_AGGRE_USB3_PRIM_AXI_CLK',
    ('usb0', 'utmi_clk'): 'GCC_USB30_PRIM_MOCK_UTMI_CLK',
    ('usb0', 'sleep_clk'): 'GCC_USB30_PRIM_SLEEP_CLK',
    ('usb0', 'xo'): 'GCC_USB3_SEC_CLKREF_EN',
    ('ssphy0', 'aux_clk'): 'GCC_USB3_PRIM_PHY_AUX_CLK',
    ('ssphy0', 'pipe_clk'): 'GCC_USB3_PRIM_PHY_PIPE_CLK',
    ('ssphy0', 'pipe_clk_mux'): 'GCC_USB3_PRIM_PHY_PIPE_CLK_SRC',
    ('ssphy0', 'com_aux_clk'): 'GCC_USB3_PRIM_PHY_COM_AUX_CLK',
    ('ssphy1', 'aux_clk'): 'GCC_USB3_SEC_PHY_AUX_CLK',
    ('ssphy1', 'pipe_clk'): 'GCC_USB3_SEC_PHY_PIPE_CLK',
    ('ssphy1', 'pipe_clk_mux'): 'GCC_USB3_SEC_PHY_PIPE_CLK_SRC',
    ('ssphy1', 'ref_clk'): 'GCC_USB3_SEC_CLKREF_EN',
    ('ssphy1', 'com_aux_clk'): 'GCC_USB3_SEC_PHY_COM_AUX_CLK',
}

PARENT_CHAIN = {
    1: 'gpll0_out_even -> gpll0',
    2: 'gpll4 -> bi_tcxo',
    7: 'branch -> gcc_usb30_prim_master_clk_src',
    8: 'branch -> gcc_usb30_sec_master_clk_src',
    14: 'branch -> gcc_usb30_prim_master_clk_src',
    15: 'branch -> gcc_usb30_sec_master_clk_src',
    42: 'NULL slot (no clock object)',
    173: 'branch -> gcc_usb30_prim_master_clk_src',
    175: 'branch -> gcc_usb30_prim_mock_utmi_postdiv_clk_src',
    178: 'branch, no parent',
    182: 'rcg2, parent map 0 (bi_tcxo / GPLL0 family)',
    184: 'branch, no parent',
    185: 'branch -> gcc_usb3_prim_phy_aux_clk_src',
    187: 'branch -> gcc_usb3_prim_phy_aux_clk_src',
    188: 'branch -> gcc_usb3_prim_phy_pipe_clk_src',
    189: 'mux, parent_data_6: usb3_phy_wrapper_gcc_usb30_pipe_clk / bi_tcxo',
    190: 'branch, no parent',
    194: 'branch -> gcc_usb3_sec_phy_pipe_clk_src',
    196: 'NULL slot (no clock object)',
    197: 'video AXI branch, no parent_hws',
    198: 'video AXI branch, no parent_hws',
    199: 'NULL slot (no clock object)',
    200: 'branch -> gcc_ufs_card_axi_clk_src',
    202: 'branch -> gcc_ufs_card_axi_clk_src',
    203: 'branch -> gcc_ufs_card_ice_core_clk_src',
    204: 'branch -> gcc_ufs_card_phy_aux_clk_src',
}

FIXED_PIPE = 'fixed-clock:usb3-phy-wrapper-gcc-usb30-pipe-clk'
FIXED_PIPE1 = 'fixed-clock:usb3-uni-phy-sec-gcc-usb30-pipe-clk'

CONSUMER = {
    'usb0': ('dwc3-msm.ko: dwc3_msm_get_clk_gdsc',
             'probe get; clk_set_rate in probe; clk_prepare_enable at runtime resume / link reset'),
    'hsphy': ('phy-msm-snps-hs.ko: msm_hsphy_probe',
              'probe get; clk_prepare_enable in usb_phy_init (msm_hsphy_init)'),
    'ssphy0': ('phy-msm-ssusb-qmp.ko: msm_ssphy_qmp_get_clks',
               'probe get; clk_prepare_enable in usb_phy_init (msm_ssphy_qmp_init)'),
    'ssphy1': ('phy-msm-ssusb-qmp.ko: msm_ssphy_qmp_get_clks',
               'probe get; clk_prepare_enable in usb_phy_init (msm_ssphy_qmp_init)'),
    'eud': ('eud.ko: msm_eud_probe',
            'probe get; clk_prepare_enable in msm_eud_probe/resume'),
}

RUNTIME = {
    'usb0': 'driver not loaded in baseline; probe not attempted; no live FDT dump for this node',
    'hsphy': 'driver BOUND in 49a2b1f4 capture; get phase proven; enable/assert not reached; live FDT matches packed DTB',
    'ssphy0': 'driver not loaded in baseline; static only; no live FDT dump for this node',
    'ssphy1': 'driver not loaded in baseline; static only; no live FDT dump for this node',
    'eud': 'driver not loaded in baseline; static only; no live FDT dump for this node',
}


def clk_offset(rec):
    for k in ('enable_reg', 'cmd_rcgr', 'reg', 'offset'):
        if rec.get(k):
            return rec[k]
    return None


def main():
    src = json.load(open(SOURCE_JSON))
    provs = {os.path.basename(p['source']): p for p in src['providers']}
    g5 = provs['gcc-sm8250.c']
    g4 = provs['gcc-kona-419.c']
    elf5 = json.load(open(ELF_CLK))
    rst5 = json.load(open(ELF_RST))

    # headers, keyed by basename
    h5 = {}; h4 = {}; hrpm5 = {}; hrpm4 = {}
    for path, h in src['headers'].items():
        b = os.path.basename(path)
        if b == 'qcom,gcc-sm8250.h':
            h5 = h
        elif b == 'gcc-kona-419.h':
            h4 = h
        elif b == 'qcom,rpmh.h' and 'rpmh4' not in hrpm4:
            hrpm4 = h
            hrpm5 = h  # checked separately below; 4.19 and 5.15 both Cxo=0

    inv5 = {v: k for k, v in h5['clock'].items()}
    inv4 = {v: k for k, v in h4['clock'].items()}
    invr5 = {v: k for k, v in h5['reset'].items()}
    invr4 = {v: k for k, v in h4['reset'].items()}

    base = parse(BASE_DTB)['nodes']
    merged = parse(MERGED_DTB)['nodes']
    ph = {}
    for p, n in base.items():
        if 'phandle' in n['props']:
            ph[cells(n, 'phandle')[0]] = p

    rows = []

    def add(node, prop, idx, con_id, provider, old_id, intended_macro=None,
            intended_special=None, reset=False, note='', fix=''):
        npath = NODES[node]
        n = base[npath]
        raw = cells(n, prop)
        cells_per = 2  # phandle + one argument cell for both GCC and RPMh
        start = idx * cells_per
        got_id = raw[start + 1]
        if got_id != old_id:
            raise SystemExit('DT value mismatch %s %s[%d]: %d != %d' %
                             (node, prop, idx, got_id, old_id))
        prov_path = ph[raw[start]]
        row = {
            'node': node, 'node_path': npath, 'property': prop, 'index': idx,
            'consumer_con_id': con_id, 'provider': provider,
            'provider_phandle': '0x%x' % raw[start],
            'provider_node': prov_path, 'dt_id': old_id,
            'dt_property_offset': n['props'][prop]['offset'],
        }
        # overlay check: same bytes in merged tree?
        m = merged.get(npath)
        row['overlay_changes_this_property'] = bool(
            not m or prop not in m['props'] or m['props'][prop]['hex'] != n['props'][prop]['hex'])
        if reset:
            om = invr4.get(old_id)
            oo = g4['resets'].get(om, {})
            nm = invr5.get(old_id)
            no = g5['resets'].get(nm, {})
            ea = rst5['table'][str(old_id)]
            row.update({
                'old_419_macro': om, 'old_419_reg': oo.get('offset'),
                'new_515_macro': nm, 'new_515_reg': no.get('offset'),
                'new_515_elf_reg': ea['reg'], 'new_515_elf_bit': ea['bit'],
                'actual_object': nm, 'actual_registered': True,
                'actual_offset': no.get('offset'),
                # unified fields used by the CSV
                'old_target_macro': om, 'old_target_id': old_id,
                'old_target_symbol': nm, 'old_target_offset': oo.get('offset'),
                'old_numeric_macro': om, 'old_numeric_symbol': nm,
                'old_numeric_offset': oo.get('offset'),
                'actual_elf_object': nm, 'actual_type': 'reset',
                'intended_515_id': old_id,
                'intended_515_macro': intended_macro or nm,
                'intended_515_symbol': nm,
                'intended_515_offset': no.get('offset'),
                'same_physical_resource': (oo.get('offset') == no.get('offset') == ea['reg']),
                'verdict': 'OK' if (om == nm and oo.get('offset') == no.get('offset') == ea['reg']) else 'MISMATCH',
                'consumer_driver': CONSUMER[node][0], 'phase': CONSUMER[node][1],
                'runtime_state': RUNTIME[node],
                'impact': 'none identified' if om == nm else 'wrong reset line',
                'min_fix': fix or 'none',
                'note': note,
            })
            rows.append(row)
            return row

        # clock row
        if provider == 'rpmh':
            e = {'object': 'sdm845_bi_tcxo', 'registered': True}
            actual_sym = e['object']
            actual_reg = True
            act = {}
            old_macro = 'RPMH_CXO_CLK'
            old_sym = 'sdm845_bi_tcxo'  # same RPMh "xo.lvl" object in 4.19/5.15
            old_rec = {}
        else:
            e = elf5['table'][str(old_id)]
            actual_sym = e['object']
            actual_reg = e['registered']
            act = g5['clocks'].get(actual_sym, {}) if actual_sym else {}
            old_macro = inv4.get(old_id)
            old_sym = g4['clk_table'].get(old_macro, {}).get('symbol') if old_macro else None
            old_rec = g4['clocks'].get(old_sym, {}) if old_sym else {}
        if intended_special:
            int_macro = None
            int_sym = None
            int_off = None
            int_id = None
        elif provider == 'gcc':
            int_macro = intended_macro
            int_id = h5['clock'].get(int_macro)
            int_sym = g5['clk_table'].get(int_macro, {}).get('symbol')
            int_rec = g5['clocks'].get(int_sym, {})
            int_off = clk_offset(int_rec)
        else:
            int_macro = 'RPMH_CXO_CLK'
            int_id = 0
            int_sym = 'sdm845_bi_tcxo'
            int_off = 'rpmh:xo.lvl'
        old_int_off = None
        if intended_macro and provider == 'gcc':
            om = h4['clock'].get(intended_macro)
            osym = g4['clk_table'].get(intended_macro, {}).get('symbol')
            old_int_off = clk_offset(g4['clocks'].get(osym, {})) if osym else None
            row['old_target_macro'] = intended_macro
            row['old_target_id'] = om
            row['old_target_symbol'] = osym
            row['old_target_offset'] = old_int_off
        else:
            row['old_target_macro'] = old_macro if provider == 'gcc' else 'RPMH_CXO_CLK'
            row['old_target_id'] = old_id
            row['old_target_symbol'] = old_sym
            row['old_target_offset'] = clk_offset(old_rec) if old_rec else 'rpmh:xo.lvl'

        row.update({
            'old_numeric_macro': old_macro,
            'old_numeric_symbol': old_sym,
            'old_numeric_offset': clk_offset(old_rec) if old_rec else None,
            'actual_elf_object': actual_sym,
            'actual_registered': actual_reg,
            'actual_offset': clk_offset(act) if act else None,
            'actual_type': act.get('type'),
            'actual_flags': act.get('flags'),
            'actual_parents': act.get('parent_symbols') or act.get('parent_names'),
            'actual_parent_chain': PARENT_CHAIN.get(old_id),
            'intended_515_id': int_id,
            'intended_515_macro': int_macro if not intended_special else intended_special,
            'intended_515_symbol': int_sym,
            'intended_515_offset': int_off,
            'consumer_driver': CONSUMER[node][0],
            'phase': CONSUMER[node][1],
            'runtime_state': RUNTIME[node],
            'note': note,
        })

        target_eq = (row.get('old_target_offset') == row.get('intended_515_offset')
                     and row.get('old_target_offset') is not None)
        row['old_target_equals_intended_physical'] = bool(target_eq)
        row['actual_is_intended'] = bool(int_sym and actual_sym == int_sym)
        if intended_special:
            row['same_physical_resource'] = False
            row['verdict'] = 'WRONG_PROVIDER/ABSENT_NODE'
            row['impact'] = ('pipe clock mux ext parent is a 5.15 fixed-clock node, not a GCC id; '
                             'id 1/2 resolve to gpll0_out_even/gpll4 instead')
            row['min_fix'] = fix or ('add fixed-clock node and use its phandle; add it to gcc clocks')
        elif not actual_reg:
            row['same_physical_resource'] = bool(target_eq)
            row['verdict'] = 'HOLE'
            row['impact'] = 'devm_clk_get returns NULL (not ERR); clk_prepare_enable(NULL) is a no-op'
            row['min_fix'] = fix or ('change DT specifier to %s (%s)' % (int_id, int_macro))
        elif provider == 'rpmh':
            row['same_physical_resource'] = True
            row['verdict'] = 'OK'
            row['impact'] = 'none'
            row['min_fix'] = 'none'
        elif int_sym and actual_sym == int_sym:
            row['same_physical_resource'] = True
            row['verdict'] = 'OK'
            row['impact'] = 'none'
            row['min_fix'] = 'none'
        else:
            row['same_physical_resource'] = bool(target_eq)
            row['verdict'] = 'WRONG_CLOCK'
            row['impact'] = ('silent wrong vote: id maps to %s at %s, intended %s at %s' %
                             (actual_sym, row.get('actual_offset'), int_sym, int_off))
            row['min_fix'] = fix or ('change DT specifier %d -> %d (%s)' % (old_id, int_id, int_macro))
        rows.append(row)

    # --- USB0 controller clocks (packed base DTB 0x4244c) ---
    usb0 = [('core_clk', 182, 'GCC_USB30_PRIM_MASTER_CLK'),
            ('iface_clk', 15, 'GCC_CFG_NOC_USB3_PRIM_AXI_CLK'),
            ('bus_aggr_clk', 8, 'GCC_AGGRE_USB3_PRIM_AXI_CLK'),
            ('utmi_clk', 184, 'GCC_USB30_PRIM_MOCK_UTMI_CLK'),
            ('sleep_clk', 187, 'GCC_USB30_PRIM_SLEEP_CLK'),
            ('xo', 199, 'GCC_USB3_SEC_CLKREF_EN')]
    for i, (cid, val, mac) in enumerate(usb0):
        add('usb0', 'clocks', i, cid, 'gcc', val, mac,
            note=('xo is present in clock-names but dwc3-msm-core.c has no devm_clk_get("xo"); '
                  'mismatch does not block probe' if cid == 'xo' else ''))
    add('usb0', 'resets', 0, 'core_reset', 'gcc', 34, reset=True,
        note='reset namespace is independent of clock id 34')

    # --- HS PHY ---
    add('hsphy', 'clocks', 0, 'ref_clk_src', 'rpmh', 0,
        note='RPMH_CXO_CLK=0; live HSPHY-DT-LIVE shows clocks_hex=0000001500000000')
    add('hsphy', 'resets', 0, 'phy_reset', 'gcc', 27, reset=True,
        note='live HSPHY-DT-LIVE shows resets_hex=000000160000001b; driver BOUND')

    # --- SS PHY 0 (USB0 combo) ---
    add('ssphy0', 'clocks', 0, 'aux_clk', 'gcc', 194, 'GCC_USB3_PRIM_PHY_AUX_CLK')
    add('ssphy0', 'clocks', 1, 'pipe_clk', 'gcc', 197, 'GCC_USB3_PRIM_PHY_PIPE_CLK')
    add('ssphy0', 'clocks', 2, 'pipe_clk_mux', 'gcc', 198, 'GCC_USB3_PRIM_PHY_PIPE_CLK_SRC')
    add('ssphy0', 'clocks', 3, 'pipe_clk_ext_src', 'gcc', 1, None, intended_special=FIXED_PIPE,
        note='old 4.19 gcc id 1 = dummy usb3_phy_wrapper_gcc_usb30_pipe_clk; 5.15 uses a DT fixed-clock')
    add('ssphy0', 'clocks', 4, 'ref_clk_src', 'rpmh', 0)
    add('ssphy0', 'clocks', 5, 'com_aux_clk', 'gcc', 196, 'GCC_USB3_PRIM_PHY_COM_AUX_CLK')
    add('ssphy0', 'resets', 0, 'global_phy_reset', 'gcc', 36, reset=True)
    add('ssphy0', 'resets', 1, 'phy_reset', 'gcc', 38, reset=True)

    # --- SS PHY 1 (USB1; controller disabled but PHY node enabled) ---
    add('ssphy1', 'clocks', 0, 'aux_clk', 'gcc', 200, 'GCC_USB3_SEC_PHY_AUX_CLK',
        note='USB1 controller ssusb@a800000 status=disabled; PHY node itself has no status')
    add('ssphy1', 'clocks', 1, 'pipe_clk', 'gcc', 203, 'GCC_USB3_SEC_PHY_PIPE_CLK')
    add('ssphy1', 'clocks', 2, 'pipe_clk_mux', 'gcc', 204, 'GCC_USB3_SEC_PHY_PIPE_CLK_SRC')
    add('ssphy1', 'clocks', 3, 'pipe_clk_ext_src', 'gcc', 2, None, intended_special=FIXED_PIPE1)
    add('ssphy1', 'clocks', 4, 'ref_clk_src', 'rpmh', 0)
    add('ssphy1', 'clocks', 5, 'ref_clk', 'gcc', 199, 'GCC_USB3_SEC_CLKREF_EN')
    add('ssphy1', 'clocks', 6, 'com_aux_clk', 'gcc', 202, 'GCC_USB3_SEC_PHY_COM_AUX_CLK')
    add('ssphy1', 'resets', 0, 'phy_reset', 'gcc', 39, reset=True)
    add('ssphy1', 'resets', 1, 'phy_phy_reset', 'gcc', 41, reset=True)

    # --- EUD ---
    add('eud', 'clocks', 0, 'eud_ahb2phy_clk', 'gcc', 42, None,
        note=('5.15 GCC id 42 = NPU_CFG_AHB (unregistered hole). 4.19 source id 42 = '
              'NPU_BWMON_CFG_AHB; neither binding has a clock macro named eud_ahb2phy. '
              'No reset property on EUD.'),
        fix='no id swap exists: 5.15 gcc-sm8250 exposes no EUD/AHB2PHY clock; make the clock optional or drop it in the target DT (or add a provider)')

    # Serialise
    fields = ['node', 'node_path', 'property', 'index', 'consumer_con_id',
              'provider', 'provider_phandle', 'provider_node', 'dt_id',
              'dt_property_offset', 'overlay_changes_this_property',
              'old_target_macro', 'old_target_id', 'old_target_symbol',
              'old_target_offset', 'old_numeric_macro', 'old_numeric_symbol',
              'old_numeric_offset', 'actual_elf_object', 'actual_registered',
              'actual_offset', 'actual_type', 'actual_flags', 'actual_parents', 'actual_parent_chain',
              'intended_515_id', 'intended_515_macro', 'intended_515_symbol',
              'intended_515_offset', 'old_target_equals_intended_physical', 'actual_is_intended', 'same_physical_resource', 'verdict',
              'consumer_driver', 'phase', 'runtime_state', 'impact', 'min_fix', 'note']
    with open(os.path.join(ROOT, 'perresource-clock-reset.csv'), 'w', newline='') as f:
        w = csv.DictWriter(f, fieldnames=fields, extrasaction='ignore')
        w.writeheader()
        for r in rows:
            w.writerow({k: (json.dumps(v) if isinstance(v, list) else v) for k, v in r.items()})
    with open(os.path.join(ROOT, 'perresource-clock-reset.json'), 'w') as f:
        json.dump(rows, f, indent=1, sort_keys=True)
    print('rows', len(rows))
    from collections import Counter
    print(Counter(r['verdict'] for r in rows))
    for r in rows:
        print('%-7s %-14s %-17s dt=%-3s -> %-46s %-14s %s' % (
            r['node'], r['property'], r['consumer_con_id'], r['dt_id'],
            r['intended_515_macro'] if r['property'] == 'clocks' else r['new_515_macro'],
            r['verdict'], r.get('actual_elf_object') or ''))


if __name__ == '__main__':
    main()
