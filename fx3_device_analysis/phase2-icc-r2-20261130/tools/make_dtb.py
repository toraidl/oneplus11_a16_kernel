#!/usr/bin/env python3
"""Generate the R2 DT: S2 d1e + 5 qnoc providers + DWC3 ICC + apps-smmu ICC.

R2 correctness fix versus dafa7e69: all newly allocated phandles are holes
*below* d1e's maximum phandle 0x704, so the base DTB maximum does not move.
The stock DTBO overlay therefore keeps the same runtime phandle numbering as
S2; this is required because the first R1 candidate shifted smb5's merged
phandle 0x7ad -> 0x7b3 and the S2 pdphy IIO gate correctly rejected it.
"""
import json, struct, subprocess, sys
from pathlib import Path
HERE=Path(__file__).resolve().parent; TASK=HERE.parent
S2=TASK.parent/'s2-iommus-20261130'
sys.path.insert(0,str(HERE))
import fdt_probe
DTS_IN=S2/'dtb/decompiled/d1e.dts'; REF=S2/'s2_iommus/dtb-v3e.dtb'
DTC=Path('/home/bruce/kernel_build/fx3_device_analysis/arm_smmu-breadcrumb-20261129/kernel/scripts/dtc/dtc')
OUT=TASK/'dtb'
# Verified contiguous holes in d1e, all < max(0x704).  Do not change these
# without re-running the overlay-shift reasoning in report.md.
VOTER_PH=0x666
PH={'config_noc':0x667,'aggre1_noc':0x668,'system_noc':0x669,'gem_noc':0x66a,'mc_virt':0x66b}
GCC_PH=0x16
PROVIDERS=[
 ('config_noc','interconnect@1500000','qcom,kona-config_noc',(0x1500000,0x28000),None,['hlos']),
 ('aggre1_noc','interconnect@16e0000','qcom,kona-aggre1_noc',(0x16e0000,0x1f180),[6,7,8],['hlos']),
 ('system_noc','interconnect@1620000','qcom,kona-system_noc',(0x1620000,0x1c200),None,['hlos']),
 ('gem_noc','interconnect@9100000','qcom,kona-gem_noc',(0x9100000,0xae200),None,['hlos','disp']),
 ('mc_virt','interconnect@2','qcom,kona-mc_virt',None,None,['hlos','disp']),
]
MASTER_USB3_0=46; SLAVE_EBI1=512; SLAVE_IPA_CFG=529; SLAVE_USB3_0=547
MASTER_GEM_NOC_SNOC=53; SLAVE_IMEM_CFG=528

def must(c,m):
    if not c: raise SystemExit('FAIL: '+m)

def main():
    OUT.mkdir(parents=True,exist_ok=True)
    # Pin the hole choice against the binary DTB before generating anything.
    root,_=fdt_probe.parse_dtb(REF.read_bytes())
    used=[]
    for n in root.walk():
        if 'phandle' in n.props and len(n.props['phandle'])==4:
            used.append(struct.unpack('>I',n.props['phandle'])[0])
    maxph=max(used); allnew=[VOTER_PH,*PH.values()]
    must(maxph==0x704,f'unexpected d1e max phandle {maxph:#x}')
    must(all(x<maxph and x not in used for x in allnew),'new phandles are not low holes')
    src=DTS_IN.read_text()
    must(src.count('apps-smmu@15000000 {')==1,'apps-smmu anchor')
    must(src.count('ssusb@a600000 {')==1,'ssusb anchor')
    must('interconnect-names' not in src,'input already has interconnect-names')
    voter_block='\t\t\t\tbcm_voter {\n\t\t\t\t\tcompatible = "qcom,bcm-voter";\n\t\t\t\t};'
    must(src.count(voter_block)==1,'bcm_voter block shape')
    src=src.replace(voter_block,'\t\t\t\tbcm_voter {\n\t\t\t\t\tcompatible = "qcom,bcm-voter";\n'+f'\t\t\t\t\tphandle = <0x{VOTER_PH:x}>;\n'+'\t\t\t\t};',1)
    chunks=[]
    for key,name,compat,reg,clocks,voters in PROVIDERS:
        lines=[f'\t\t{name} {{']
        if reg: lines.append(f'\t\t\treg = <0x{reg[0]:x} 0x{reg[1]:x}>;')
        lines += [f'\t\t\tcompatible = "{compat}";','\t\t\t#interconnect-cells = <0x01>;','\t\t\tqcom,skip-qos;']
        if clocks: lines.append('\t\t\tclocks = '+', '.join(f'<0x{GCC_PH:x} 0x{c:x}>' for c in clocks)+';')
        lines.append('\t\t\tqcom,bcm-voter-names = '+', '.join(f'"{v}"' for v in voters)+';')
        lines.append('\t\t\tqcom,bcm-voters = '+', '.join(f'<0x{VOTER_PH:x}>' for _ in voters)+';')
        lines.append(f'\t\t\tphandle = <0x{PH[key]:x}>;')
        lines.append('\t\t};')
        chunks.append('\n'.join(lines))
    anchor='\t\tssusb@a600000 {\n'; must(src.count(anchor)==1,'ssusb insertion anchor')
    src=src.replace(anchor,'\n\n'.join(chunks)+'\n\n'+anchor,1)
    icc=('\t\t\tinterconnect-names = "usb-ddr", "usb-ipa", "ddr-usb";\n'
        '\t\t\tinterconnects = '
        f'<0x{PH["aggre1_noc"]:x} 0x{MASTER_USB3_0:x} 0x{PH["mc_virt"]:x} 0x{SLAVE_EBI1:x}>,\n'
        f'\t\t\t\t<0x{PH["aggre1_noc"]:x} 0x{MASTER_USB3_0:x} 0x{PH["config_noc"]:x} 0x{SLAVE_IPA_CFG:x}>,\n'
        f'\t\t\t\t<0x{PH["gem_noc"]:x} 0x2 0x{PH["config_noc"]:x} 0x{SLAVE_USB3_0:x}>;\n'
        '\t\t\tqcom,interconnect-values-nom = <0xf4240 0x1312d0>,\n'
        '\t\t\t\t<0x0 0x960>, <0x0 0x9c40>;\n'
        '\t\t\tqcom,interconnect-values-svs = <0x3a980 0xaae60>,\n'
        '\t\t\t\t<0x0 0x960>, <0x0 0x9c40>;\n')
    smr='\t\t\tiommus = <0x47 0x00 0x00>;\n'; must(src.count(smr)==1,'ssusb iommus anchor')
    src=src.replace(smr,smr+icc,1)
    # apps-smmu legacy 161->627 == system_noc MASTER_GEM_NOC_SNOC (53)
    # to config_noc SLAVE_IMEM_CFG (528).  devm_of_icc_get(dev,NULL) consumes
    # entry zero; qcom,active-only mirrors the legacy active-only semantics.
    # Insert before the apps-smmu phandle line: properties must precede the
    # TBU child nodes, so appending at the end of the node is invalid DTS.
    a='apps-smmu@15000000 {'
    pos=src.index(a)
    endpos=src.index('\n\t\t};',pos)
    block=src[pos:endpos]
    must('qcom,skip-init' in block,'apps-smmu skip-init missing')
    must('interconnects' not in block,'apps-smmu already has interconnects')
    add=(f'\t\t\tinterconnects = <0x{PH["system_noc"]:x} 0x{MASTER_GEM_NOC_SNOC:x} 0x{PH["config_noc"]:x} 0x{SLAVE_IMEM_CFG:x}>;\n'
         '\t\t\tqcom,active-only;\n')
    phline='\t\t\tphandle = <0x47>;\n'
    pp=src.index(phline,pos)
    must(pp<endpos,'apps-smmu phandle insertion point')
    src=src[:pp]+add+src[pp:]
    dts=OUT/'phase2-icc-r2.dts'; dtb=OUT/'phase2-icc-r2.dtb'
    dts.write_text(src)
    r=subprocess.run([str(DTC),'-I','dts','-O','dtb','-o',str(dtb),str(dts)],capture_output=True,text=True)
    (OUT/'dtc.log').write_text(r.stdout+r.stderr)
    must(r.returncode==0,'dtc failed; see dtb/dtc.log')
    # Structural diff + exact contract verification.
    newroot,_=fdt_probe.parse_dtb(dtb.read_bytes())
    def canon(rt):
        return {n.path:{k:bytes(v) for k,v in n.props.items()} for n in rt.walk()}
    a,b=canon(root),canon(newroot)
    added_nodes=sorted(set(b)-set(a)); removed_nodes=sorted(set(a)-set(b))
    added=[]; removed=[]; changed=[]
    for p in sorted(set(a)&set(b)):
        for q in sorted(set(b[p])-set(a[p])): added.append([p,q])
        for q in sorted(set(a[p])-set(b[p])): removed.append([p,q])
        for q in sorted(set(a[p])&set(b[p])):
            if a[p][q]!=b[p][q]: changed.append([p,q,a[p][q].hex(),b[p][q].hex()])
    expected_nodes={ '/soc/interconnect@1500000','/soc/interconnect@16e0000','/soc/interconnect@1620000','/soc/interconnect@9100000','/soc/interconnect@2'}
    expected_props={
      ('/soc/rsc@18200000/drv@2/bcm_voter','phandle'),
      ('/soc/ssusb@a600000','interconnect-names'),('/soc/ssusb@a600000','interconnects'),
      ('/soc/ssusb@a600000','qcom,interconnect-values-nom'),('/soc/ssusb@a600000','qcom,interconnect-values-svs'),
      ('/soc/apps-smmu@15000000','interconnects'),('/soc/apps-smmu@15000000','qcom,active-only')}
    ph2path={}
    for n in newroot.walk():
        if 'phandle' in n.props: ph2path[struct.unpack('>I',n.props['phandle'])[0]]=n.path
    def words(prop): return struct.unpack('>%dI'%(len(prop)//4),prop)
    ss=fdt_probe.find(newroot,'/soc/ssusb@a600000'); smmu=fdt_probe.find(newroot,'/soc/apps-smmu@15000000')
    sw=words(ss.props['interconnects']); mw=words(smmu.props['interconnects'])
    triples=[]
    for i in range(0,len(sw),4):
        triples.append({'src':ph2path.get(sw[i]),'src_id':sw[i+1],'dst':ph2path.get(sw[i+2]),'dst_id':sw[i+3]})
    smmu_path={'src':ph2path.get(mw[0]),'src_id':mw[1],'dst':ph2path.get(mw[2]),'dst_id':mw[3]}
    # Max phandle preservation is the core R2 regression fix.
    newused=[]
    for n in newroot.walk():
        if 'phandle' in n.props: newused.append(struct.unpack('>I',n.props['phandle'])[0])
    checks={
      'added_nodes_exact':set(added_nodes)==expected_nodes,
      'added_props_exact':{(p,q) for p,q in added}==expected_props,
      'no_removed_nodes':not removed_nodes,'no_removed_props':not removed,'no_changed_props':not changed,
      'max_phandle_still_704':max(newused)==0x704,
      'new_phandles_below_max':all(x<0x704 for x in allnew),
      'new_phandles_unique':len(set(allnew))==len(allnew) and not(set(allnew)&set(used)),
      'ssusb_iommus_kept':ss.props['iommus'].hex()=='000000470000000000000000',
      'apps_smmu_skip_init_kept':'qcom,skip-init' in smmu.props,
      'ssusb_icc_three':len(triples)==3,
      'ssusb_icc_endpoints':[(t['src'],t['src_id'],t['dst'],t['dst_id']) for t in triples]==[
        ('/soc/interconnect@16e0000',46,'/soc/interconnect@2',512),
        ('/soc/interconnect@16e0000',46,'/soc/interconnect@1500000',529),
        ('/soc/interconnect@9100000',2,'/soc/interconnect@1500000',547)],
      'apps_smmu_icc_path':(smmu_path['src'],smmu_path['src_id'],smmu_path['dst'],smmu_path['dst_id'])==('/soc/interconnect@1620000',53,'/soc/interconnect@1500000',528),
      'dr_mode_otg':'dr_mode' in fdt_probe.find(newroot,'/soc/ssusb@a600000/dwc3@a600000').props,
      'maximum_speed_super':b'super-speed' in fdt_probe.find(newroot,'/soc/ssusb@a600000/dwc3@a600000').props.get('maximum-speed',b''),
    }
    report={'ref_sha256':__import__('hashlib').sha256(REF.read_bytes()).hexdigest(),
      'new_sha256':__import__('hashlib').sha256(dtb.read_bytes()).hexdigest(),
      'ref_nodes':len(a),'new_nodes':len(b),'added_nodes':added_nodes,'removed_nodes':removed_nodes,
      'added_props':added,'removed_props':removed,'changed_props':changed,
      'provider_phandles':{k:hex(v) for k,v in PH.items()},'apps_voter_phandle':hex(VOTER_PH),
      'base_max_phandle':hex(maxph),'icc_triples':triples,'apps_smmu_icc':smmu_path,'checks':checks,
      'failed':[k for k,v in checks.items() if not v]}
    (OUT/'diff-vs-s2.json').write_text(json.dumps(report,indent=2,sort_keys=True)+'\n')
    print(json.dumps(report,indent=2,sort_keys=True))
    return 1 if report['failed'] else 0
if __name__=='__main__': raise SystemExit(main())
