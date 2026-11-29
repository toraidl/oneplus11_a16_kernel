#!/usr/bin/env python3
"""Reusable private offline DT transform/validator for the SM8250 IOMMU provider contract.

Host-only: decompile patched base DTB, apply a narrow DTS transform, compile it,
merge the pinned stock DTBO, and validate both base and effective trees.
"""
from __future__ import annotations
import json, re, shutil, struct, subprocess, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from fdtlib import FDT, diff_trees, sha256_file, cells, one, strings

TASK=Path(__file__).resolve().parents[1]
ROOT=Path('/home/bruce/kernel_build')
SSPHY=ROOT/'fx3_device_analysis/ssphy-reg-contract-repair-20261129'
BASE_IN=SSPHY/'candidate/dtb-v3e.dtb'
DTBO=SSPHY/'source/dt/stock-dtbo-entry-0'
DTC=ROOT/'oneplus11_a16/kernel_platform/out/kona-thinlto/host/bin/dtc'
UFDT=ROOT/'oneplus11_a16/kernel_platform/out/kona-thinlto/host/bin/ufdt_apply_overlay'
OUT=TASK/'out'; EV=TASK/'evidence'; LOG=TASK/'logs'; FIX=TASK/'fixtures'
for d in (OUT,EV,LOG,FIX): d.mkdir(parents=True,exist_ok=True)

EXPECTED_BASE='2800295f7065db99cca0e1f5daa044bdaab60b0fc126105b3987c6040111381f'
EXPECTED_DTBO='568bfdda1182c544dff3c6b3d5f1aeed0c75210b4c59b5435527c967792c1cf6'
APPS='/soc/apps-smmu@15000000'
GCC='/soc/qcom,gcc@100000'
PDPHY='/soc/qcom,spmi@c440000/qcom,pm8150b@2/qcom,usb-pdphy@1700'
SMB5='/soc/qcom,spmi@c440000/qcom,pm8150b@2/qcom,qpnp-smb5'
CMA='/reserved-memory/linux,cma'
DMADEV='/soc/dma_dev'
SSPHY0='/soc/ssphy@88e8000'
SSPHY1='/soc/ssphy@88eb000'
TLMM='/soc/pinctrl@f000000'
PCIE_TBU='anoc_1_pcie_tbu@151a1000'
IIO_IDS=[4,3,13,2,31,29,30,0,32,12,11,10,1,7]
IIO_NAMES=['pd_active','typec_cc_orientation','connector_type','typec_power_role','pd_usb_suspend_supported','typec_src_rp','pd_in_hard_reset','pr_current_max','pr_swap','pd_voltage_min','pd_voltage_max','real_type','typec_mode','pe_start']
TBUS={
 'anoc_1_tbu@15185000':(0x0000,36),
 'anoc_2_tbu@15189000':(0x0400,36),
 'mnoc_hf_0_tbu@1518d000':(0x0800,32),
 'mnoc_hf_1_tbu@15191000':(0x0c00,32),
 'compute_dsp_1_tbu@15195000':(0x1000,32),
 'compute_dsp_0_tbu@15199000':(0x1400,32),
 'adsp_tbu@1519d000':(0x1800,32),
 'anoc_1_pcie_tbu@151a1000':(0x1c00,36),
 'mnoc_sf_0_tbu@151a5000':(0x2000,32),
 'mnoc_sf_1_tbu@151a9000':(0x2400,32),
}
QMP_REG_SHA='8682efd0251750e8cdf2b35ffa59d96bb77cb4ef2573ac34fb7236f7dc5c7bc6'
QMP_INIT_SHA='bffa50c4ee7f9c74a0234fcbf65a805d6eefb90170af9e529588d2d1ef9564cd'

def sha_bytes(b):
    import hashlib
    return hashlib.sha256(b).hexdigest()

def run(cmd,log):
    r=subprocess.run([str(x) for x in cmd],text=True,capture_output=True)
    Path(log).write_text('$ '+' '.join(map(str,cmd))+'\n'+r.stdout+r.stderr)
    if r.returncode:
        raise RuntimeError(f'command failed rc={r.returncode}: {cmd}; see {log}')
    return r

def decompile(dtb,dts,log): run([DTC,'-I','dtb','-O','dts','-o',dts,dtb],log)
def compile_dts(dts,dtb,log): run([DTC,'-I','dts','-O','dtb','-o',dtb,dts],log)
def merge(base,out,log): run([UFDT,base,DTBO,out],log)

def replace_once(text,old,new,label):
    n=text.count(old)
    if n != 1: raise ValueError(f'{label}: anchor count {n}')
    return text.replace(old,new,1)

def patch_tbu_block(text,node,width):
    anchor='\t\t\t'+node+' {'
    start=text.find(anchor)
    if start < 0: raise ValueError('missing TBU node '+node)
    end=text.find('\n\t\t\t};',start)
    if end < 0: raise ValueError('unterminated TBU node '+node)
    block=text[start:end]
    if 'qcom,iova-width' in block: raise ValueError('iova-width already present in '+node)
    pat=r'(\t\t\t\tqcom,stream-id-range = <0x0*%x 0x400>;\n)' % TBUS[node][0]
    m=re.search(pat,block)
    if not m: raise ValueError('missing exact stream-id anchor in '+node)
    block2=block[:m.end(1)]+f'\t\t\t\tqcom,iova-width = <0x{width:x}>;\n'+block[m.end(1):]
    return text[:start]+block2+text[end:]

def patch_pcie_clock(text):
    anchor='\t\t\t'+PCIE_TBU+' {'
    start=text.find(anchor)
    if start < 0: raise ValueError('missing PCIe TBU node')
    end=text.find('\n\t\t\t};',start)
    block=text[start:end]
    old='\t\t\t\tclocks = <0x16 0x03>;'
    new='\t\t\t\tclocks = <0x16 0x04>;'
    if block.count(old) != 1: raise ValueError('PCIe TBU old clock anchor count '+str(block.count(old)))
    block=block.replace(old,new,1)
    return text[:start]+block+text[end:]

def transform_text(src,cma_phandle,iio_phandle):
    text=src
    for node,(sid,width) in TBUS.items():
        text=patch_tbu_block(text,node,width)
    text=patch_pcie_clock(text)
    # Add exactly one dynamically chosen phandle to the existing linux,cma node.
    cma_pat=re.compile(r'(\t\tlinux,cma \{\n(?:\t\t\t[^\n]*\n)+?)(\t\t\};)')
    ms=list(cma_pat.finditer(text))
    if len(ms)!=1: raise ValueError('linux,cma block count '+str(len(ms)))
    block=ms[0].group(0)
    if 'phandle' in block: raise ValueError('linux,cma already has a phandle')
    insert=f'\t\t\tphandle = <0x{cma_phandle:x}>;\n'
    block2=block.replace('\t\t\tlinux,cma-default;\n','\t\t\tlinux,cma-default;\n'+insert,1)
    if block2==block: raise ValueError('linux,cma-default insertion anchor missing')
    text=text[:ms[0].start()]+block2+text[ms[0].end():]
    # Add the qcom,iommu-dma provider node without dma-coherent.
    anchor='\n\t\tkgsl_iommu_test_device {'
    dma=(f'\n\t\tdma_dev {{\n'
         f'\t\t\tcompatible = "qcom,iommu-dma";\n'
         f'\t\t\tmemory-region = <0x{cma_phandle:x}>;\n'
         f'\t\t}};\n')
    text=replace_once(text,anchor,dma+anchor,'dma_dev insertion')
    # Rewrite all 14 USBPD IIO forward references to the converged post-merge SMB5 phandle.
    names='pd_active\\0typec_cc_orientation\\0connector_type\\0typec_power_role\\0pd_usb_suspend_supported\\0typec_src_rp\\0pd_in_hard_reset\\0pr_current_max\\0pr_swap\\0pd_voltage_min\\0pd_voltage_max\\0real_type\\0typec_mode\\0pe_start'
    rx=re.compile(r'io-channels = <(?:0x[0-9a-f]+ 0x[0-9a-f]+(?: )?){14}>;\n(\t\t\t\t\tio-channel-names = "'+re.escape(names)+'";)')
    pairs=' '.join(f'0x{iio_phandle:x} 0x{x:x}' for x in IIO_IDS)
    text,n=rx.subn('io-channels = <'+pairs+'>;\n'+r'\1',text,count=1)
    if n!=1: raise ValueError('PDPHY io-channels replacement count '+str(n))
    return text

def validate_tree(tr,effective,errors):
    N=tr.nodes
    def err(x): errors.append(x)
    for p in [APPS,GCC,PDPHY,SMB5,CMA,DMADEV,SSPHY0,SSPHY1,TLMM]:
        if p not in N: err('missing required node '+p)
    if errors: return
    if tr.phandles and any(len(v)>1 for v in tr.phandles.values()):
        err('duplicate phandles '+repr([hex(h) for h,v in tr.phandles.items() if len(v)>1][:8]))
    for node,(sid,width) in TBUS.items():
        p=APPS+'/'+node
        if p not in N: err('missing TBU '+p); continue
        pr=N[p]['props']
        if one(pr.get('qcom,iova-width',b'')) != width: err(node+' qcom,iova-width mismatch')
        if cells(pr['qcom,stream-id-range']) != [sid,0x400]: err(node+' stream-id-range mismatch')
    pcie=N[APPS+'/'+PCIE_TBU]['props']
    pcie_specs=tr.parse_specifiers(APPS+'/'+PCIE_TBU,'clocks','#clock-cells')
    if len(pcie_specs)!=1 or pcie_specs[0]['provider']!=GCC or pcie_specs[0]['args']!=[4]:
        err('PCIe TBU clock is not exactly gcc index 4: '+repr(pcie_specs))
    if 'qcom,iommu-dma' not in strings(N[DMADEV]['props'].get('compatible',b'')): err('dma_dev compatible mismatch')
    if 'dma-coherent' in N[DMADEV]['props']: err('dma_dev incorrectly has dma-coherent')
    mr=N[DMADEV]['props'].get('memory-region')
    if not mr or len(mr)!=4: err('dma_dev memory-region missing/not scalar')
    elif tr.phandle_path(one(mr)) != CMA: err('dma_dev memory-region does not resolve to linux,cma')
    cpr=N[CMA]['props']
    if cells(cpr['size'])!=[0,0x2000000] or cells(cpr['alignment'])!=[0,0x400000] or 'reusable' not in cpr or 'linux,cma-default' not in cpr or 'no-map' in cpr:
        err('linux,cma shape changed')
    # Preserve the measured 7216 SSPHY register-contract repair exactly.
    if sha_bytes(N[SSPHY0]['props']['qcom,qmp-phy-reg-offset']) != QMP_REG_SHA: err('SSPHY0 13-entry reg table hash mismatch')
    if len(N[SSPHY0]['props']['qcom,qmp-phy-reg-offset']) != 13*4: err('SSPHY0 reg table is not 13 entries')
    init=N[SSPHY0]['props']['qcom,qmp-phy-init-seq']
    if len(init)!=144*8 or sha_bytes(init)!=QMP_INIT_SHA: err('SSPHY0 144-pair init sequence hash mismatch')
    if b'\xff\xff\xff\xff' in init: err('SSPHY0 init sequence still contains ffffffff')
    if N[SSPHY1]['props'].get('status') != b'disabled\0': err('SSPHY1 is not disabled')
    if cells(N[TLMM]['props']['gpio-reserved-ranges']) != [28,4,40,4]: err('TLMM reserved ranges changed')
    # Actual IIO provider and order after merge. In base this is a deliberate forward reference;
    # validate exact channel order numerically there and provider resolution in effective trees.
    raw=cells(N[PDPHY]['props']['io-channels'])
    if len(raw)!=28: err('PDPHY io-channels is not 14 pairs')
    elif strings(N[PDPHY]['props']['io-channel-names']) != IIO_NAMES: err('PDPHY io-channel-names order mismatch')
    else:
        for i,w in enumerate(IIO_IDS):
            if raw[2*i+1] != w: err(f'PDPHY IIO channel {i} id mismatch')
            if effective:
                try:
                    provider=tr.phandle_path(raw[2*i])
                except Exception as e:
                    err(f'PDPHY IIO phandle {raw[2*i]:x} unresolved'); break
                if provider != SMB5: err(f'PDPHY IIO channel {i} resolves to {provider}, not SMB5')
    if effective:
        smb=one(N[SMB5]['props']['phandle'])
        for i in range(14):
            if raw[2*i] != smb: err('PDPHY IIO phandle fixed point mismatch')

def make_negative_fixture(final_dts_text,cma_phandle,iio_phandle):
    old=transform_text(final_dts_text,0,0) if False else None
    # Revert only the PCIe specifier in an otherwise correct final base DTS.
    start=final_dts_text.find('\t\t\t'+PCIE_TBU+' {')
    end=final_dts_text.find('\n\t\t\t};',start)
    block=final_dts_text[start:end]
    block=block.replace('\t\t\t\tclocks = <0x16 0x04>;','\t\t\t\tclocks = <0x16 0x03>;',1)
    neg_text=final_dts_text[:start]+block+final_dts_text[end:]
    ndts=FIX/'negative-old-clock3-base.dts'; ndtb=FIX/'negative-old-clock3-base.dtb'; neff=FIX/'negative-old-clock3-effective.dtb'
    ndts.write_text(neg_text)
    compile_dts(ndts,ndtb,LOG/'dtc-negative-old-clock3.log')
    merge(ndtb,neff,LOG/'ufdt-negative-old-clock3.log')
    return {'old_clock3_effective':str(neff),'old_clock3_base':str(ndtb),'dts':str(ndts)}

def main():
    for p,expect,label in [(BASE_IN,EXPECTED_BASE,'baseline dtb-v3e'),(DTBO,EXPECTED_DTBO,'stock DTBO entry0')]:
        got=sha256_file(p)
        if got != expect: raise RuntimeError(f'{label} pin mismatch: {got}')
    for p in [DTC,UFDT]:
        if not p.exists(): raise RuntimeError('missing host tool '+str(p))
    shutil.copyfile(BASE_IN,OUT/'before-base.dtb')
    decompile(OUT/'before-base.dtb',OUT/'before-base.dts',LOG/'dtc-before-base-decompile.log')
    compile_dts(OUT/'before-base.dts',OUT/'before-base-roundtrip.dtb',LOG/'dtc-before-base-roundtrip.log')
    if diff_trees(FDT(OUT/'before-base.dtb'),FDT(OUT/'before-base-roundtrip.dtb')):
        raise RuntimeError('baseline decompile/recompile is not semantically identical')
    merge(OUT/'before-base.dtb',OUT/'before-effective.dtb',LOG/'ufdt-before-effective.log')
    decompile(OUT/'before-effective.dtb',OUT/'before-effective.dts',LOG/'dtc-before-effective-decompile.log')
    src=(OUT/'before-base.dts').read_text()
    base=FDT(OUT/'before-base.dtb')
    maxph=max(base.phandles)
    cma_ph=maxph+1
    if cma_ph in base.phandles: raise RuntimeError('chosen CMA phandle collides')
    before_eff=FDT(OUT/'before-effective.dtb')
    chosen=one(before_eff.props(SMB5)['phandle'])
    rounds=[]
    final_text=None
    for attempt in range(4):
        txt=transform_text(src,cma_ph,chosen)
        tdts=OUT/f'after-base-attempt{attempt}.dts'; tdtb=OUT/f'after-base-attempt{attempt}.dtb'; teff=OUT/f'after-effective-attempt{attempt}.dtb'
        tdts.write_text(txt)
        compile_dts(tdts,tdtb,LOG/f'dtc-after-attempt{attempt}.log')
        merge(tdtb,teff,LOG/f'ufdt-after-attempt{attempt}.log')
        eff=FDT(teff)
        smb=one(eff.props(SMB5)['phandle'])
        errors=[]
        validate_tree(eff,True,errors)
        rounds.append({'attempt':attempt,'input_iio_phandle':chosen,'effective_smb5_phandle':smb,'validation_errors':errors})
        final_text=txt
        if smb==chosen and not errors: break
        chosen=smb
    else: raise RuntimeError('IIO phandle fixed point did not converge')
    if rounds[-1]['validation_errors']: raise RuntimeError('effective validation failed '+repr(rounds[-1]['validation_errors']))
    # Freeze the converged attempt under stable names.
    (OUT/'after-base.dts').write_text(final_text)
    shutil.copyfile(OUT/f"after-base-attempt{rounds[-1]['attempt']}.dtb",OUT/'after-base.dtb')
    shutil.copyfile(OUT/f"after-effective-attempt{rounds[-1]['attempt']}.dtb",OUT/'after-effective.dtb')
    decompile(OUT/'after-base.dtb',OUT/'after-base-roundtrip.dts',LOG/'dtc-after-base-decompile.log')
    decompile(OUT/'after-effective.dtb',OUT/'after-effective.dts',LOG/'dtc-after-effective-decompile.log')
    before=FDT(OUT/'before-base.dtb'); after=FDT(OUT/'after-base.dtb')
    beff=FDT(OUT/'before-effective.dtb'); aeff=FDT(OUT/'after-effective.dtb')
    base_diff=diff_trees(before,after)
    effective_diff=diff_trees(beff,aeff)
    # Logical base diff allowlist. Effective diff additionally records mechanical overlay phandle rebasing separately.
    expected={APPS+'/'+n:{'qcom,iova-width'} for n in TBUS}
    expected[APPS+'/'+PCIE_TBU]={'qcom,iova-width','clocks'}
    expected[CMA]={'phandle'}
    expected[PDPHY]={'io-channels'}
    got={d['path']:set(d['properties']) for d in base_diff if d['change']=='properties_changed'}
    added={d['path'] for d in base_diff if d['change']=='node_added'}
    removed={d['path'] for d in base_diff if d['change']=='node_removed'}
    logical_ok=(got==expected and added=={DMADEV} and not removed)
    # Validate final base separately.
    base_errors=[]; validate_tree(after,False,base_errors)
    if base_errors: raise RuntimeError('final base validation failed '+repr(base_errors))
    if not logical_ok: raise RuntimeError('base semantic diff outside allowlist: '+json.dumps(base_diff,indent=2))
    # Classify effective diffs: logical contract changes vs phandle/relocation-only overlay consequences.
    logical_paths=set(expected)|{DMADEV}
    overlay_rebase=[]
    unexpected=[]
    for d in effective_diff:
        if d['path'] in logical_paths:
            continue
        # ufdt shifts stock-DTBO phandles and all phandle-sized references uniformly by one
        # because linux,cma consumed one additional base phandle.  Classify that mechanical
        # rebase only when every changed u32 in every changed property is exactly +1.
        mechanical = d['change'] == 'properties_changed'
        if mechanical:
            for pr in d.get('properties',[]):
                vb=beff.nodes[d['path']]['props'].get(pr,b''); va=aeff.nodes[d['path']]['props'].get(pr,b'')
                if len(vb)!=len(va) or len(vb)%4:
                    mechanical=False; break
                wb=cells(vb); wa=cells(va)
                diffs=[wa[i]-wb[i] for i in range(len(wb)) if wa[i]!=wb[i]]
                if not diffs or any(v != 1 for v in diffs):
                    mechanical=False; break
        if mechanical:
            overlay_rebase.append(d)
        else:
            unexpected.append(d)
    if unexpected:
        raise RuntimeError('effective semantic diff has unexpected entries: '+json.dumps(unexpected[:20],indent=2))
    # Explicitly reject guessed power/reset/TCSR changes anywhere in the logical diff.
    forbidden=[]
    for d in base_diff+effective_diff:
        for pr in d.get('properties',[]):
            if pr in ('power-domains','power-domain-names','resets','reset-names') or 'tcsr' in d['path'].lower():
                forbidden.append({'path':d['path'],'property':pr})
    if forbidden: raise RuntimeError('forbidden power/reset/TCSR mutation '+repr(forbidden))
    neg=make_negative_fixture(final_text,cma_ph,chosen)
    report={
      'result':'PASS','input_pins':{'baseline_dtb':EXPECTED_BASE,'stock_dtbo_entry0':EXPECTED_DTBO},
      'phandles':{'base_max_before':maxph,'chosen_linux_cma':cma_ph,'before_effective_smb5':one(beff.props(SMB5)['phandle']),'after_effective_smb5':chosen,'rounds':rounds},
      'artifacts':{p.name:sha256_file(p) for p in [OUT/'before-base.dtb',OUT/'before-effective.dtb',OUT/'after-base.dtb',OUT/'after-effective.dtb',OUT/'after-base.dts',OUT/'after-effective.dts']},
      'base_semantic_diff':base_diff,'effective_semantic_diff':effective_diff,'effective_overlay_rebase_entries':overlay_rebase,
      'logical_diff_allowlist':{k:sorted(v) for k,v in expected.items()},
      'preservation':{'ssphy0_reg_entries':13,'ssphy0_init_pairs':144,'ssphy1_disabled':True,'tlmm_reserved_ranges':[28,4,40,4],'iio_channels':14,'iio_provider':SMB5,'pcie_tbu_clock_gcc_index':4,'no_power_reset_tcsr_mutation':True},
      'negative_fixtures':neg,
      'method':'dtb-v3e decompile -> narrow DTS transform -> dtc compile -> pinned stock-DTBO ufdt merge -> binary FDT semantic validation; no boot image packaging, no kernel/module build, no device operation'
    }
    (EV/'dt-transform-validation.json').write_text(json.dumps(report,indent=2,sort_keys=True)+'\n')
    print(json.dumps({'result':'PASS','after_base':report['artifacts']['after-base.dtb'],'after_effective':report['artifacts']['after-effective.dtb'],'smb5_phandle':hex(chosen),'rounds':len(rounds)},indent=2))
if __name__=='__main__': main()
