#!/usr/bin/env python3
"""Host-only private SMMU DT draft generator/validator. No boot packaging, no device."""
from __future__ import annotations
import difflib,hashlib,json,re,struct,subprocess
from pathlib import Path
TASK=Path(__file__).resolve().parents[1]; EV=TASK/'evidence'; OUT=TASK/'out'; DRAFT=TASK/'draft'; LOG=TASK/'logs'
for x in (EV,OUT,DRAFT,LOG): x.mkdir(exist_ok=True)
SC=Path('/home/bruce/kernel_build/fx3_device_analysis/ssphy-clock-contract-repair-20261129')
BASE_DTS=SC/'candidate/repaired-base.dts'; BASE_DTB=SC/'candidate/dtb-v3e.dtb'; DTBO=SC/'source/dt/stock-dtbo-entry-0'
DTC=Path('/home/bruce/kernel_build/oneplus11_a16/kernel_platform/out/kona-thinlto/host/bin/dtc')
UFDT=Path('/home/bruce/kernel_build/oneplus11_a16/kernel_platform/out/kona-thinlto/host/bin/ufdt_apply_overlay')
IIO_IDS=[4,3,13,2,31,29,30,0,32,12,11,10,1,7]
IIO_NAMES=['pd_active','typec_cc_orientation','connector_type','typec_power_role','pd_usb_suspend_supported','typec_src_rp','pd_in_hard_reset','pr_current_max','pr_swap','pd_voltage_min','pd_voltage_max','real_type','typec_mode','pe_start']
SMB5='/soc/qcom,spmi@c440000/qcom,pm8150b@2/qcom,qpnp-smb5'
PDPHY='/soc/qcom,spmi@c440000/qcom,pm8150b@2/qcom,usb-pdphy@1700'
CMA='/reserved-memory/linux,cma'; DMADEV='/soc/dma_dev'; APPS='/soc/apps-smmu@15000000'
# Exact per-node values cross-checked against qcom/proprietary/devicetree/qcom/msm-arm-smmu-kona.dtsi.
TBUS={
 'anoc_1_tbu@15185000':(0x0,36,'0x15185000 0x1000 0x15182200 0x08'),
 'anoc_2_tbu@15189000':(0x400,36,'0x15189000 0x1000 0x15182208 0x08'),
 'mnoc_hf_0_tbu@1518d000':(0x800,32,'0x1518d000 0x1000 0x15182210 0x08'),
 'mnoc_hf_1_tbu@15191000':(0xc00,32,'0x15191000 0x1000 0x15182218 0x08'),
 'compute_dsp_1_tbu@15195000':(0x1000,32,'0x15195000 0x1000 0x15182220 0x08'),
 'compute_dsp_0_tbu@15199000':(0x1400,32,'0x15199000 0x1000 0x15182228 0x08'),
 'adsp_tbu@1519d000':(0x1800,32,'0x1519d000 0x1000 0x15182230 0x08'),
 'anoc_1_pcie_tbu@151a1000':(0x1c00,36,'0x151a1000 0x1000 0x15182238 0x08'),
 'mnoc_sf_0_tbu@151a5000':(0x2000,32,'0x151a5000 0x1000 0x15182240 0x08'),
 'mnoc_sf_1_tbu@151a9000':(0x2400,32,'0x151a9000 0x1000 0x15182248 0x08')}
def sha(p): return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def run(cmd,log):
 r=subprocess.run([str(x) for x in cmd],text=True,capture_output=True)
 (LOG/log).write_text('$ '+' '.join(map(str,cmd))+'\n'+r.stdout+r.stderr)
 if r.returncode: raise RuntimeError(f'{cmd} failed, see {log}')
def parse_fdt(path):
 b=Path(path).read_bytes(); magic,total,offst,offstr,offrsv,ver,compat,bootcpuid,szstr,szstruct=struct.unpack('>10I',b[:40])
 if magic!=0xd00dfeed: raise ValueError('bad dtb magic')
 nodes={}; stack=[]; pos=offst
 while pos+4<=offst+szstruct:
  tok=struct.unpack_from('>I',b,pos)[0]; pos+=4
  if tok==1:
   end=b.index(b'\0',pos); nm=b[pos:end].decode(); pos=(end+4)&~3
   p='/' if not stack else (stack[-1].rstrip('/')+'/'+nm)
   stack.append(p); nodes[p]={'props':{}}
  elif tok==2: stack.pop()
  elif tok==3:
   ln,noff=struct.unpack_from('>II',b,pos); pos+=8; ne=b.index(b'\0',offstr+noff); nm=b[offstr+noff:ne].decode(); nodes[stack[-1]]['props'][nm]=b[pos:pos+ln]; pos=(pos+ln+3)&~3
  elif tok==4: pass
  elif tok==9: break
  else: raise ValueError(f'bad token {tok}')
 ph={}
 for p,n in nodes.items():
  v=n['props'].get('phandle')
  if v and len(v)==4: ph.setdefault(struct.unpack('>I',v)[0],[]).append(p)
 return {'nodes':nodes,'ph':ph}
def u32(v): return struct.unpack('>I',v)[0]
def cells(v): return list(struct.unpack('>'+'I'*(len(v)//4),v))
def strings(v): return [x.decode() for x in v[:-1].split(b'\0')] if v else []
def one(tr,p,pr): return u32(tr['nodes'][p]['props'][pr])
def phpath(tr,h):
 xs=tr['ph'].get(h,[])
 if len(xs)!=1: raise ValueError(f'phandle {h:x} resolves {len(xs)}')
 return xs[0]
def patch(src,iioh):
 s=src
 for node,(sid,width,regs) in TBUS.items():
  start=s.find('\t\t\t'+node+' {')
  if start<0: raise ValueError('missing TBU node '+node)
  m=re.search(r'\t\t\t\tqcom,stream-id-range = <0x[0-9a-f]+ 0x400>;\n',s[start:start+1800])
  if not m: raise ValueError('missing TBU stream anchor '+node)
  pos=start+m.start(); end=start+m.end()
  if 'qcom,iova-width' not in s[end:end+500]:
   s=s[:end]+f'\t\t\t\tqcom,iova-width = <0x{width:x}>;\n'+s[end:]
 cma_old='\t\tlinux,cma {\n\t\t\tcompatible = "shared-dma-pool";\n\t\t\talloc-ranges = <0x00 0x00 0x00 0xffffffff>;\n\t\t\treusable;\n\t\t\talignment = <0x00 0x400000>;\n\t\t\tsize = <0x00 0x2000000>;\n\t\t\tlinux,cma-default;\n\t\t};'
 cma_new=cma_old.replace('\t\t\tlinux,cma-default;','\t\t\tlinux,cma-default;\n\t\t\tphandle = <0x704>;')
 if s.count(cma_old)!=1: raise ValueError('linux,cma anchor count '+str(s.count(cma_old)))
 s=s.replace(cma_old,cma_new,1)
 anchor='\n\t\tkgsl_iommu_test_device {'
 if s.count(anchor)!=1: raise ValueError('dma_dev insertion anchor count')
 dma='\n\t\tdma_dev {\n\t\t\tcompatible = "qcom,iommu-dma";\n\t\t\tmemory-region = <0x704>;\n\t\t};\n'
 s=s.replace(anchor,dma+anchor,1)
 # Rewrite all 14 PDPHY forward refs to the actual post-merge SMB5 phandle.
 names='pd_active\\0typec_cc_orientation\\0connector_type\\0typec_power_role\\0pd_usb_suspend_supported\\0typec_src_rp\\0pd_in_hard_reset\\0pr_current_max\\0pr_swap\\0pd_voltage_min\\0pd_voltage_max\\0real_type\\0typec_mode\\0pe_start'
 rx=re.compile(r'io-channels = <(?:0x[0-9a-f]+ 0x[0-9a-f]+(?: )?){14}>;\n(\t\t\t\t\tio-channel-names = "'+re.escape(names)+'";)')
 def repl(m): return 'io-channels = <'+' '.join(f'0x{iioh:x} 0x{x:x}' for x in IIO_IDS)+'>;\n'+m.group(1)
 s2,n=rx.subn(repl,s,count=1)
 if n!=1: raise ValueError('PDPHY IIO property anchor count '+str(n))
 return s2
def validate(tr):
 N=tr['nodes']; errs=[]
 for p in [CMA,DMADev if False else DMADEV,APPS,SMB5,PDPHY]:
  if p not in N: errs.append('missing '+p)
 for node,(sid,width,regs) in TBUS.items():
  p=APPS+'/'+node
  if p not in N: errs.append('missing '+p); continue
  pr=N[p]['props']
  if one(tr,p,'qcom,iova-width')!=width: errs.append(f'{node} width mismatch')
  if cells(pr['qcom,stream-id-range'])!=[sid,0x400]: errs.append(f'{node} sid mismatch')
  if 'qcom,iommu-dma' not in strings(N[DMADEV]['props'].get('compatible',b'')): errs.append('dma_dev compatible mismatch')
 mr=N[DMADEV]['props'].get('memory-region')
 if not mr or len(mr)!=4: errs.append('dma_dev memory-region not scalar')
 elif phpath(tr,u32(mr))!=CMA: errs.append('dma_dev memory-region does not resolve to linux,cma')
 cpr=N[CMA]['props']
 cma={'size_cells':cells(cpr['size']),'alignment_cells':cells(cpr['alignment']),'reusable':'reusable' in cpr,'default':'linux,cma-default' in cpr,'no_map':'no-map' in cpr,'phandle':one(tr,CMA,'phandle')}
 if cma['size_cells']!=[0,0x2000000] or not cma['reusable'] or not cma['default'] or cma['no_map']: errs.append('linux,cma shape mismatch')
 if 'dma-coherent' in N[DMADEV]['props']: errs.append('dma_dev must not be dma-coherent')
 smb=one(tr,SMB5,'phandle'); raw=cells(N[PDPHY]['props']['io-channels']); pairs=[]
 for i,x in enumerate(IIO_IDS):
  h=raw[2*i]; pairs.append({'name':IIO_NAMES[i],'phandle':h,'channel':raw[2*i+1],'provider':phpath(tr,h)})
  if h!=smb or raw[2*i+1]!=x: errs.append(f'IIO pair {i} mismatch')
 dup=[h for h,x in tr['ph'].items() if len(x)>1]
 if dup: errs.append('duplicate phandles '+repr(dup[:8]))
 return {'errors':errs,'smb5_phandle':smb,'iio_pairs':pairs,'linux_cma':cma,'tbu_widths':{n:one(tr,APPS+'/'+n,'qcom,iova-width') for n in TBUS},'dma_dev_memory_region':phpath(tr,u32(mr)) if mr and len(mr)==4 else None,'phandle_count':len(tr['ph'])}
def main():
 src=BASE_DTS.read_text(); orig_iio=int(re.search(r'io-channels = <0x([0-9a-f]+) 0x4 ',src).group(1),16)
 chosen=orig_iio; rounds=[]
 for attempt in range(3):
  txt=patch(src,chosen)
  dts=DRAFT/'iommu-provider-base.dts'; dtb=OUT/'iommu-provider-base.dtb'; eff=OUT/'iommu-provider-effective.dtb'; effdts=OUT/'iommu-provider-effective.dts'
  dts.write_text(txt)
  run([DTC,'-I','dts','-O','dtb','-o',dtb,dts],f'dtc-attempt{attempt}.log')
  run([UFDT,dtb,DTBO,eff],f'ufdt-attempt{attempt}.log')
  run([DTC,'-I','dtb','-O','dts','-o',effdts,eff],f'dtc-decompile-attempt{attempt}.log')
  tr=parse_fdt(eff); val=validate(tr); rounds.append({'attempt':attempt,'input_iio_phandle':chosen,'effective_smb5_phandle':val['smb5_phandle'],'errors':val['errors']})
  if val['smb5_phandle']==chosen: break
  chosen=val['smb5_phandle']
 else: raise RuntimeError('IIO phandle did not converge')
 diff=''.join(difflib.unified_diff(src.splitlines(True),txt.splitlines(True),fromfile=str(BASE_DTS),tofile=str(dts)))
 (DRAFT/'iommu-provider-base.diff').write_text(diff)
 matrix={'input_pins':{p.name:sha(p) for p in [BASE_DTS,BASE_DTB,DTBO]},'reference':'qcom/proprietary/devicetree/qcom/msm-arm-smmu-kona.dtsi','tbus':[{'node':n,'sid_start':v[0],'sid_len':0x400,'iova_width':v[1],'reg_cells':v[2]} for n,v in TBUS.items()], 'rationale':'anoc/PCIe TBUs use 36-bit IOVA in local 5.15 kona reference; mm/DSP TBUs use 32. No blanket 32.'}
 (EV/'dt-node-matrix.json').write_text(json.dumps(matrix,indent=2))
 result={'status':'PASS' if not rounds[-1]['errors'] else 'FAIL','rounds':rounds,'final':val,'artifacts':{p.name:sha(p) for p in [dts,dtb,eff,effdts,DRAFT/'iommu-provider-base.diff']},'host_tools':{'dtc':str(DTC),'ufdt_apply_overlay':str(UFDT)},'constraints':'offline DTS compile/merge only; no boot image packaging and no device operation'}
 (EV/'dt-host-validation.json').write_text(json.dumps(result,indent=2))
 print(json.dumps({'status':result['status'],'rounds':rounds,'effective':str(eff),'dtb_sha':sha(eff)},indent=2))
 if rounds[-1]['errors']: raise SystemExit(2)
if __name__=='__main__': main()
