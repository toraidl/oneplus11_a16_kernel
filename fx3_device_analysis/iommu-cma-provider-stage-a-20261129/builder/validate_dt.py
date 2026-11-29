#!/usr/bin/env python3
"""Validate the pinned private IOMMU-provider DT, stock-DTBO merge, semantic diff, and negative host fixtures."""
import hashlib,json,re,subprocess,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from fdtlib import FDT,diff_trees,cells,one,strings,sha256_file
T=Path(__file__).resolve().parents[1];SRC=T/'source';OUT=T/'out';EV=T/'evidence';FIX=T/'fixtures';LOG=T/'logs'
for d in (OUT,EV,FIX,LOG):d.mkdir(exist_ok=True)
DTC='/home/bruce/kernel_build/oneplus11_a16/kernel_platform/out/kona-thinlto/host/bin/dtc'
UFDT='/home/bruce/kernel_build/oneplus11_a16/kernel_platform/out/kona-thinlto/host/bin/ufdt_apply_overlay'
APPS='/soc/apps-smmu@15000000';GCC='/soc/qcom,gcc@100000';PDPHY='/soc/qcom,spmi@c440000/qcom,pm8150b@2/qcom,usb-pdphy@1700';SMB5='/soc/qcom,spmi@c440000/qcom,pm8150b@2/qcom,qpnp-smb5';CMA='/reserved-memory/linux,cma';DMADEV='/soc/dma_dev';SSPHY0='/soc/ssphy@88e8000';SSPHY1='/soc/ssphy@88eb000';TLMM='/soc/pinctrl@f000000';PCIE='anoc_1_pcie_tbu@151a1000'
TBUS={'anoc_1_tbu@15185000':(0,36),'anoc_2_tbu@15189000':(0x400,36),'mnoc_hf_0_tbu@1518d000':(0x800,32),'mnoc_hf_1_tbu@15191000':(0xc00,32),'compute_dsp_1_tbu@15195000':(0x1000,32),'compute_dsp_0_tbu@15199000':(0x1400,32),'adsp_tbu@1519d000':(0x1800,32),'anoc_1_pcie_tbu@151a1000':(0x1c00,36),'mnoc_sf_0_tbu@151a5000':(0x2000,32),'mnoc_sf_1_tbu@151a9000':(0x2400,32)}
IIO_IDS=[4,3,13,2,31,29,30,0,32,12,11,10,1,7]
def run(cmd,log):
 r=subprocess.run(cmd,text=True,capture_output=True);Path(log).write_text('$ '+' '.join(cmd)+'\n'+r.stdout+r.stderr)
 if r.returncode:raise RuntimeError('failed '+str(cmd))
def validate(tr,effective):
 e=[]
 for p in [APPS,GCC,PDPHY,SMB5,CMA,DMADEV,SSPHY0,SSPHY1,TLMM]:
  if p not in tr.nodes:e.append('missing '+p)
 if e:return e
 for node,(sid,width) in TBUS.items():
  p=APPS+'/'+node;pr=tr.nodes.get(p,{}).get('props',{})
  if not pr:e.append('missing '+p);continue
  if cells(pr.get('qcom,iova-width',b''))!=[width]:e.append(node+' width')
  if cells(pr.get('qcom,stream-id-range',b''))!=[sid,0x400]:e.append(node+' sid')
 spec=tr.parse_specifiers(APPS+'/'+PCIE,'clocks','#clock-cells')
 if len(spec)!=1 or spec[0]['provider']!=GCC or spec[0]['args']!=[4]:e.append('pcie clock not gcc4')
 dp=tr.props(DMADEV);cp=tr.props(CMA)
 if 'qcom,iommu-dma' not in strings(dp.get('compatible',b'')):e.append('dma compatible')
 if 'dma-coherent' in dp or 'reg' in dp:e.append('dma coherent or new reg')
 mr=dp.get('memory-region',b'')
 if len(mr)!=4:e.append('memory-region not scalar')
 else:
  try:
   if tr.phandle_path(one(mr))!=CMA:e.append('memory-region target not linux,cma')
  except Exception:e.append('memory-region unresolved')
 if cells(cp.get('size',b''))!=[0,0x2000000] or cells(cp.get('alignment',b''))!=[0,0x400000] or 'reusable' not in cp or 'linux,cma-default' not in cp or 'no-map' in cp or 'reg' in cp:e.append('cma shape')
 if cells(cp.get('alloc-ranges',b''))!=[0,0,0,0xffffffff]:e.append('cma alloc-ranges')
 if len(tr.props(SSPHY0)['qcom,qmp-phy-reg-offset'])!=52:e.append('ssphy reg not 13')
 init=tr.props(SSPHY0)['qcom,qmp-phy-init-seq']
 if len(init)!=1152 or b'\xff\xff\xff\xff' in init:e.append('ssphy init not exact 144 sentinel-free pairs')
 if tr.props(SSPHY1).get('status')!=b'disabled\0':e.append('secondary not disabled')
 if cells(tr.props(TLMM)['gpio-reserved-ranges'])!=[28,4,40,4]:e.append('tlmm reserved')
 raw=cells(tr.props(PDPHY)['io-channels'])
 if len(raw)!=28 or [raw[2*i+1] for i in range(14)]!=IIO_IDS:e.append('iio ids')
 if effective:
  smb=one(tr.props(SMB5)['phandle'])
  if any(tr.phandle_path(raw[2*i])!=SMB5 or raw[2*i]!=smb for i in range(14)):e.append('iio provider fixedpoint')
 return e
def compile_dts(txt,name):
 dts=FIX/(name+'.dts');dtb=FIX/(name+'.dtb');dts.write_text(txt)
 run([DTC,'-I','dts','-O','dtb','-o',str(dtb),str(dts)],LOG/('dtc-'+name+'.log'))
 return dtb
def main():
 pins={'before-base.dtb':'2800295f7065db99cca0e1f5daa044bdaab60b0fc126105b3987c6040111381f','after-base.dtb':'712f5f1e832b36b7c69c485deec35020d06d704e89106230b2f7935ac12420e0','after-effective.dtb':'6fa540c7c0e2109ae1de99e70b4bd472b6c73a1188efe2f8ca178595a4942f23','stock-dtbo-entry-0':'568bfdda1182c544dff3c6b3d5f1aeed0c75210b4c59b5435527c967792c1cf6'}
 for n,h in pins.items():
  if sha256_file(SRC/'dt'/n)!=h:raise RuntimeError('pin mismatch '+n)
 merged=OUT/'after-effective-remerged.dtb'
 run([UFDT,str(SRC/'dt/after-base.dtb'),str(SRC/'dt/stock-dtbo-entry-0'),str(merged)],LOG/'ufdt-after-effective.log')
 if hashlib.sha256(merged.read_bytes()).hexdigest()!=pins['after-effective.dtb']:raise RuntimeError('stock DTBO merge does not reproduce pinned effective tree')
 before=FDT(SRC/'dt/before-base.dtb');after=FDT(SRC/'dt/after-base.dtb');beff=FDT(SRC/'dt/before-effective.dtb');aeff=FDT(SRC/'dt/after-effective.dtb')
 berr=validate(after,False);eerr=validate(aeff,True)
 if berr or eerr:raise RuntimeError('validation failure '+repr((berr,eerr)))
 bd=diff_trees(before,after);ed=diff_trees(beff,aeff)
 logical_paths={APPS+'/'+n for n in TBUS}|{CMA,PDPHY,DMADEV}
 unexpected=[]
 rebase=[]
 for d in ed:
  if d['path'] in logical_paths:continue
  mech=d['change']=='properties_changed'
  if mech:
   for pr in d.get('properties',[]):
    vb=beff.nodes[d['path']]['props'].get(pr,b'');va=aeff.nodes[d['path']]['props'].get(pr,b'')
    if len(vb)!=len(va) or len(vb)%4:mech=False;break
    wb=cells(vb);wa=cells(va);ds=[wa[i]-wb[i] for i in range(len(wb)) if wa[i]!=wb[i]]
    if not ds or any(x!=1 for x in ds):mech=False;break
  (rebase if mech else unexpected).append(d)
 if unexpected:raise RuntimeError('unexpected effective diff '+repr(unexpected[:5]))
 # Negative fixtures with meaningful failures.
 text=(SRC/'dt/after-base.dts').read_text();fixtures=[]
 def add(name,mut,needle):
  try:dtb=compile_dts(mut(text),name);errs=validate(FDT(dtb),False)
  except Exception as x:errs=['tool/parse failure: '+str(x)]
  ok=any(needle in x for x in errs)
  fixtures.append({'fixture':name,'expected_failure':needle,'rejected':ok,'errors':errs[:8]})
  if not ok:raise RuntimeError('negative fixture not rejected '+name)
 add('negative-old-clock3',lambda s:s.replace('clocks = <0x16 0x04>;','clocks = <0x16 0x03>;',1),'pcie clock')
 add('negative-wrong-memory-region',lambda s:s.replace('memory-region = <0x704>;','memory-region = <0x16>;',1),'memory-region')
 add('negative-dma-coherent',lambda s:s.replace('memory-region = <0x704>;','memory-region = <0x704>;\n\t\t\tdma-coherent;',1),'dma coherent')
 add('negative-missing-cma-default',lambda s:s.replace('\t\t\tlinux,cma-default;\n','',1),'cma shape')
 # Old pre-rebase IIO phandle must be rejected after the pinned stock-DTBO merge.
 oldiio=compile_dts(text.replace('0x7ad 0x4','0x7ac 0x4',1),'negative-old-iio-phandle')
 oldeff=FIX/'negative-old-iio-phandle-effective.dtb'
 run([UFDT,str(oldiio),str(SRC/'dt/stock-dtbo-entry-0'),str(oldeff)],LOG/'ufdt-negative-old-iio.log')
 olderrs=validate(FDT(oldeff),True);ok=any('iio' in x for x in olderrs)
 fixtures.append({'fixture':'negative-old-iio-phandle','expected_failure':'iio provider fixedpoint','rejected':ok,'errors':olderrs[:8]})
 if not ok:raise RuntimeError('negative fixture not rejected negative-old-iio-phandle')
 report={'result':'PASS','pins':pins,'remerged_effective_sha256':hashlib.sha256(merged.read_bytes()).hexdigest(),'base_diff_entries':len(bd),'effective_diff_entries':len(ed),'classified_overlay_plus1_entries':len(rebase),'unexpected_effective_entries':unexpected,'logical_contract':{'tbu_widths':10,'pcie_clock_gcc_index':4,'iio_channels':14,'effective_smb5_phandle':hex(one(aeff.props(SMB5)['phandle'])),'cma_size_mib':32,'cma_alignment_mib':4,'dma_dev':'qcom,iommu-dma','no_dma_coherent':True,'secondary_ssphy_disabled':True,'ssphy_reg_entries':13,'ssphy_init_pairs':144},'negative_fixtures':fixtures}
 (EV/'dt-stagea-validation.json').write_text(json.dumps(report,indent=2,sort_keys=True)+'\n')
 (EV/'semantic-diff-base.json').write_text(json.dumps(bd,indent=2,sort_keys=True)+'\n')
 (EV/'semantic-diff-effective.json').write_text(json.dumps(ed,indent=2,sort_keys=True)+'\n')
 print(json.dumps({'result':'PASS','fixtures':len(fixtures),'rebase_entries':len(rebase)}))
if __name__=='__main__':main()
