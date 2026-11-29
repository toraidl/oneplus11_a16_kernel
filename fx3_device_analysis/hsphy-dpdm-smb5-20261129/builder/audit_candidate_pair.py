#!/usr/bin/env python3
"""Strict offline audit for the frozen HS-PHY/SMB5 candidate pair."""
from __future__ import annotations
import hashlib, importlib.util, json, subprocess, sys
from pathlib import Path

TASK=Path(__file__).resolve().parents[1]
ROOT=TASK.parents[1]
sys.path.insert(0,str(TASK/'builder'))
import build_candidate_pair as build

def sha(p:Path)->str:return hashlib.sha256(p.read_bytes()).hexdigest()
def entry_map(p:Path):return {r['name']:r for r in build.parse_newc(p.read_bytes())}
def differences(a,b):
    am=entry_map(a);bm=entry_map(b);rows=[]
    for n in sorted(set(am)|set(bm)):
        x=am.get(n);y=bm.get(n)
        if x is None or y is None or x['payload']!=y['payload'] or x['fields']!=y['fields']:
            rows.append({'path':n,'status':'ADDED' if x is None else 'REMOVED' if y is None else 'CHANGED',
                         'from_sha256':hashlib.sha256(x['payload']).hexdigest() if x else None,
                         'to_sha256':hashlib.sha256(y['payload']).hexdigest() if y else None,
                         'from_newc_fields':x['fields'] if x else None,'to_newc_fields':y['fields'] if y else None})
    return rows

def main():
    arms={'arm-a-hsphy-provider-only':False,'arm-b-hsphy-then-smb5':True}
    result={'strict_abi':'PASS','arms':{},'previous_candidate_delta':{},'paired_delta':None}
    base=TASK/'source/input/mask-baseline'
    expected={'kernel.Image':'0ff4cfba48ec933b9aa5683a3ccd0240e0f1640ea1cd1c544fc261e29448de0d',
              'dtb-v3e.dtb':'0839955a245bb45e3210814833c818c230b1c372bea2daf37c0fccdd075b40db',
              'cmdline.txt':'91fce6a370f0f8d4cba3a7685c3db05a90fae7554498a9d4e19c3024914b1e27',
              'kernel-Module.symvers':'b728e000817dc26692a2a6f2dd69fbd8104a47e83cbbcd764f29a23dd79ea90f',
              'peer-Module.symvers':'925ddca2c4bde9d8c9b1e902e74e3119194cc33036a1dfe2164204394b1512ae'}
    for name,want in expected.items():
        p=(TASK/'source/input/abi'/name) if name.endswith('Module.symvers') else base/name
        if sha(p)!=want:raise SystemExit(f'frozen input hash mismatch: {p}')
    previous={'arm-a-hsphy-provider-only':'arm-b-provider-only',
              'arm-b-hsphy-then-smb5':'arm-a-smb5-consumer'}
    for name,smb5 in arms.items():
        d=TASK/'candidates'/name
        if sha(d/'kernel.Image')!=expected['kernel.Image'] or sha(d/'dtb-v3e.dtb')!=expected['dtb-v3e.dtb'] or sha(d/'cmdline.txt')!=expected['cmdline.txt']:
            raise SystemExit(f'{name}: boot component differs from tested mask input')
        if json.loads((d/'bootv2-readback.json').read_text()).get('component_readback')!='PASS':raise SystemExit(f'{name}: boot-v2 readback failed')
        cpio=entry_map(d/'initramfs-kcap.cpio')
        mods={n:r['payload'] for n,r in cpio.items() if n.startswith('modules/') and n.endswith('.ko')}
        if len(mods)!=29:raise SystemExit(f'{name}: expected 29 modules, found {len(mods)}')
        phy=[Path(n).name for n in mods if 'phy' in Path(n).name.lower()]
        if phy!=['phy-msm-snps-hs.ko']:raise SystemExit(f'{name}: PHY allowlist failed: {phy}')
        for forbidden in ('phy-msm-ssusb-qmp.ko','phy-generic.ko','qpnp-eud.ko','dwc3.ko','qcom-pdphy.ko'):
            if any(Path(n).name==forbidden for n in mods):raise SystemExit(f'{name}: forbidden module {forbidden}')
        hs=mods.get('modules/phy-msm-snps-hs.ko')
        if hashlib.sha256(hs).hexdigest()!='401aed3c370f99ec8d59a1ae5a02b2cbf11a21ba4e09a77fdd5cbca3fe7c1031':raise SystemExit('HS-PHY payload hash changed')
        tmp=TASK/'builder'/'.audit-hsphy.ko';tmp.write_bytes(hs)
        dep=subprocess.run(['modinfo','-F','depends',str(tmp)],capture_output=True,text=True,check=True).stdout.strip().split(',')
        tmp.unlink()
        if dep!=['qcom-scm']:raise SystemExit(f'HS-PHY dependency closure changed: {dep}')
        abi=json.loads((d/'module-abi-audit.json').read_text())
        row=next((x for x in abi['modules'] if x['module']=='modules/phy-msm-snps-hs.ko'),None)
        if not abi['all_import_crcs_match'] or abi['mismatches'] or abi['untracked_imports'] or not row or row['imports']!=53 or row['mismatches'] or row['untracked']:
            raise SystemExit(f'{name}: exact-Image ABI audit did not pass')
        src=(d/'init_kexecfull.c').read_text()
        if src.count('loadrep("/modules/phy-msm-snps-hs.ko");')!=1:raise SystemExit(f'{name}: expected one HS-PHY load')
        hpos=src.index('loadrep("/modules/phy-msm-snps-hs.ko");')
        if 'FX3DIAG: HSPHY-WAIT result=BOUND' not in src or 'FX3DIAG: HSPHY-WAIT result=TIMEOUT' not in src:raise SystemExit(f'{name}: bounded HS-PHY wait result markers missing')
        for branch in ('deferred-list status=DATA','deferred-list status=EMPTY','deferred-list status=READFAIL','deferred-list status=OPENFAIL'):
            if branch not in src:raise SystemExit(f'{name}: deferred-list branch marker missing: {branch}')
        for inherited in ('/sys/bus/iio/devices','/of_node/compatible','/of_node/../compatible','/of_node/../reg','/../driver','/../uevent',
                          'append_adc_channel_attrs','required_channels_reference=mid_voltage,usb_in_current,sbux_res,vph_voltage,chg_temp',
                          'FX3DIAG: RTC-LIVE','gpio-reserved-ranges'):
            if inherited not in src:raise SystemExit(f'{name}: inherited provider diagnostic missing: {inherited}')
        if any(x in src for x in ('readl(','readl_relaxed(','/dev/mem','mmap(')):
            raise SystemExit(f'{name}: init instrumentation contains direct MMIO access')
        if smb5:
            if src.count('loadrep("/modules/qpnp-smb5-main.ko");')!=1 or src.index('loadrep("/modules/qpnp-smb5-main.ko");')<hpos:raise SystemExit(f'{name}: SMB5 ordering/load count failed')
        elif 'loadrep("/modules/qpnp-smb5-main.ko");' in src or src.count('PROVIDER_ONLY smb5_load=0')!=1:
            raise SystemExit(f'{name}: provider-only arm contains an SMB5 load or lacks marker')
        result['arms'][name]={'image_sha256':sha(d/'usb-cascade-repair.img'),'cpio_sha256':sha(d/'initramfs-kcap.cpio'),
            'module_count':len(mods),'total_imports':abi['total_imports'],'hs_phy_imports':row['imports'],
            'hs_phy_depends':dep,'component_readback':'PASS','load_gate':'HS-PHY then one SMB5 load' if smb5 else 'HS-PHY only; SMB5 load absent'}
        old=TASK/'source/input/previous-pair'/previous[name]/'initramfs-kcap.cpio'
        delta=differences(old,d/'initramfs-kcap.cpio')
        states=sorted((r['status'],r['path']) for r in delta)
        want=[('ADDED','modules/phy-msm-snps-hs.ko'),('CHANGED','init'),('CHANGED','modules/modules.dep')]
        if states!=want:raise SystemExit(f'{name}: unexpected diff from prior paired candidate: {states}')
        result['previous_candidate_delta'][name]=delta
    a=entry_map(TASK/'candidates/arm-a-hsphy-provider-only/initramfs-kcap.cpio')
    b=entry_map(TASK/'candidates/arm-b-hsphy-then-smb5/initramfs-kcap.cpio')
    pair=[n for n in sorted(a) if a[n]['payload']!=b[n]['payload'] or a[n]['fields']!=b[n]['fields']]
    if pair!=['init']:raise SystemExit(f'paired arms differ outside init: {pair}')
    result['paired_delta']={'status':'PASS','changed_entries':pair,'newc_metadata':'identical outside changed init payload'}
    (TASK/'report/strict-offline-audit.json').write_text(json.dumps(result,indent=2,sort_keys=True)+'\n')
    print(json.dumps(result,indent=2,sort_keys=True))

if __name__=='__main__':main()
