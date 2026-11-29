#!/usr/bin/env python3
"""Build and validate the SCM-readiness DT: 7216 DT plus only /firmware/qcom_scm."""
from __future__ import annotations
import hashlib,json,struct,subprocess
from pathlib import Path
TASK=Path(__file__).resolve().parents[1]
OUT=TASK/'candidate'; EV=TASK/'evidence'; LOG=TASK/'logs'
BASE=TASK/'source/tested-7216-baseline/dtb-v3e.dtb'
DTBO=TASK/'source/dt/stock-dtbo-entry-0'
DTC=Path('/home/bruce/kernel_build/oneplus11_a16/kernel_platform/out/kona-thinlto/host/bin/dtc')
UFDT=Path('/home/bruce/kernel_build/oneplus11_a16/kernel_platform/out/kona-thinlto/host/bin/ufdt_apply_overlay')
EXPECTED_BASE='2800295f7065db99cca0e1f5daa044bdaab60b0fc126105b3987c6040111381f'
EXPECTED_DTBO='568bfdda1182c544dff3c6b3d5f1aeed0c75210b4c59b5435527c967792c1cf6'
SCM='/firmware/qcom_scm'; SMB5='/soc/qcom,spmi@c440000/qcom,pm8150b@2/qcom,qpnp-smb5'; PDPHY='/soc/qcom,spmi@c440000/qcom,pm8150b@2/qcom,usb-pdphy@1700'
IIO_IDS=[4,3,13,2,31,29,30,0,32,12,11,10,1,7]
IIO_NAMES=['pd_active','typec_cc_orientation','connector_type','typec_power_role','pd_usb_suspend_supported','typec_src_rp','pd_in_hard_reset','pr_current_max','pr_swap','pd_voltage_min','pd_voltage_max','real_type','typec_mode','pe_start']

def sha(b):return hashlib.sha256(b).hexdigest()
def shaf(p):return sha(Path(p).read_bytes())
def run(cmd,log):
 r=subprocess.run([str(x) for x in cmd],capture_output=True,text=True)
 Path(log).write_text('$ '+' '.join(map(str,cmd))+'\n'+r.stdout+r.stderr)
 if r.returncode:raise RuntimeError(f'command failed: {cmd}; see {log}')

def parse_fdt(path):
 b=Path(path).read_bytes()
 magic,total,offst,offstr,offrsv,ver,compat,bootcpuid,szstr,szstruct=struct.unpack('>10I',b[:40])
 if magic!=0xd00dfeed:raise ValueError('bad DTB magic')
 nodes={};order=[];stack=[];pos=offst
 while pos+4<=offst+szstruct:
  tok=struct.unpack_from('>I',b,pos)[0];pos+=4
  if tok==1:
   end=b.index(b'\0',pos);name=b[pos:end].decode('utf-8','replace');pos=(end+4)&~3
   if not stack:path='/' if name=='' else '/'+name
   elif stack[-1]=='/':path='/'+name
   else:path=stack[-1]+'/'+name
   stack.append(path);nodes[path]={'props':{},'prop_order':[]};order.append(path)
  elif tok==2:
   if not stack:raise ValueError('END_NODE outside node')
   stack.pop()
  elif tok==3:
   ln,noff=struct.unpack_from('>II',b,pos);pos+=8
   end=b.index(b'\0',offstr+noff);pn=b[offstr+noff:end].decode('utf-8','replace')
   if not stack:raise ValueError('property outside node')
   nodes[stack[-1]]['props'][pn]=b[pos:pos+ln];nodes[stack[-1]]['prop_order'].append(pn);pos=(pos+ln+3)&~3
  elif tok==4:continue
  elif tok==9:break
  else:raise ValueError(f'bad FDT token {tok}')
 if stack:raise ValueError('unterminated FDT')
 ph={}
 for p,n in nodes.items():
  v=n['props'].get('phandle')
  if v is not None:
   if len(v)!=4:raise ValueError('bad phandle length '+p)
   h=struct.unpack('>I',v)[0];ph.setdefault(h,[]).append(p)
 return {'bytes':b,'nodes':nodes,'order':order,'phandles':ph,'duplicates':sorted(h for h,x in ph.items() if len(x)!=1)}
def strings(v):
 if not v or not v.endswith(b'\0'):return []
 return [x.decode('utf-8','replace') for x in v[:-1].split(b'\0')]
def cells(t,p,prop):
 v=t['nodes'][p]['props'][prop]
 if len(v)%4:raise ValueError(p+'/'+prop+' not cell aligned')
 return list(struct.unpack('>'+'I'*(len(v)//4),v))
def one(t,p,prop):return cells(t,p,prop)[0]
def phandle_path(t,h):
 x=t['phandles'].get(h,[])
 if len(x)!=1:raise ValueError(f'phandle 0x{h:x} resolves to {len(x)}')
 return x[0]
def canon(t):return {p:{k:v.hex() for k,v in n['props'].items()} for p,n in t['nodes'].items()}
def diff(a,b):
 ca,cb=canon(a),canon(b);out=[]
 for p in sorted(set(ca)|set(cb)):
  if p not in ca:out.append({'path':p,'change':'node_added','properties':sorted(cb[p])})
  elif p not in cb:out.append({'path':p,'change':'node_removed','properties':sorted(ca[p])})
  else:
   ps=[k for k in sorted(set(ca[p])|set(cb[p])) if ca[p].get(k)!=cb[p].get(k)]
   if ps:out.append({'path':p,'change':'properties_changed','properties':ps})
 return out
def validate_scm_tree(t,label):
 if t['duplicates']:raise ValueError('duplicate phandles')
 n=t['nodes'].get(SCM)
 if not n:raise ValueError('missing scm node')
 if set(n['props'])!={'compatible'}:raise ValueError(f'{label}: scm properties are not compatible-only: '+repr(sorted(n['props'])))
 if strings(n['props']['compatible'])!=['qcom,scm']:raise ValueError(f'{label}: compatible is not exact single qcom,scm')
 forbidden=[]
 scan=[]
 for p,x in t['nodes'].items():
  comp=strings(x['props'].get('compatible',b''))
  if any(c.startswith('qcom,scm') for c in comp):scan.append({'path':p,'compatible':comp})
  if any(c=='qcom,tee-shared-memory-bridge' for c in comp):forbidden.append({'path':p,'compatible':comp})
 if scan!=[{'path':SCM,'compatible':['qcom,scm']}]:raise ValueError('SCM compatible scan mismatch: '+repr(scan))
 if forbidden:raise ValueError('TEE bridge node present: '+repr(forbidden))
 return {'path':SCM,'compatible':['qcom,scm'],'properties':['compatible'],'status':'absent (available by default)','no_irq_clock_reg_dload_properties':True,'other_scm_compatible_nodes':0,'tee_bridge_nodes':0}
def validate_iio(base,final,eff):
 # Dynamic evidence: compare against the actual 7216 baseline and require the
 # effective references to resolve to SMB5 in original order.
 def raw(t,path,prop):return cells(t,path,prop)
 if raw(base,PDPHY,'io-channels')!=raw(final,PDPHY,'io-channels'):raise ValueError('base 14-IIO forward references changed')
 vals=raw(eff,PDPHY,'io-channels')
 if len(vals)!=28:raise ValueError('effective io-channels is not 14 pairs')
 smb=one(eff,SMB5,'phandle')
 if phandle_path(eff,smb)!=SMB5:raise ValueError('SMB5 phandle does not resolve')
 rows=[]
 for i,(name,cid) in enumerate(zip(IIO_NAMES,IIO_IDS)):
  if vals[2*i]!=smb or vals[2*i+1]!=cid:raise ValueError(f'effective IIO pair {i} mismatch')
  rows.append({'index':i,'name':name,'provider':SMB5,'phandle':smb,'channel_id':cid})
 names=strings(eff['nodes'][PDPHY]['props']['io-channel-names'])
 if names!=IIO_NAMES:raise ValueError('IIO names mismatch')
 return {'pairs':rows,'smb5_effective_phandle':smb,'base_forward_refs_byte_identical_to_7216':True,'dynamic_rebase_performed':'not needed: SCM child has no phandle and all baseline phandles are unchanged'}
def main():
 OUT.mkdir(exist_ok=True);EV.mkdir(exist_ok=True);LOG.mkdir(exist_ok=True)
 if shaf(BASE)!=EXPECTED_BASE:raise RuntimeError('7216 DTB pin mismatch')
 if shaf(DTBO)!=EXPECTED_DTBO:raise RuntimeError('stock DTBO pin mismatch')
 for x in (DTC,UFDT):
  if not x.exists():raise RuntimeError(f'missing host tool {x}')
 base_dts=EV/'baseline-7216.dts';base_round=EV/'baseline-7216-roundtrip.dtb'
 run([DTC,'-I','dtb','-O','dts','-o',base_dts,BASE],LOG/'dtc-baseline.log')
 run([DTC,'-I','dts','-O','dtb','-o',base_round,base_dts],LOG/'dtc-baseline-roundtrip.log')
 if shaf(base_round)!=EXPECTED_BASE:raise RuntimeError('7216 DTS roundtrip is not byte-identical')
 text=base_dts.read_text()
 anchor='\tfirmware {\n\t\tphandle = <0x62f>;\n\n\t\tandroid {'
 replacement='\tfirmware {\n\t\tphandle = <0x62f>;\n\n\t\tqcom_scm {\n\t\t\tcompatible = "qcom,scm";\n\t\t};\n\n\t\tandroid {'
 if text.count(anchor)!=1:raise RuntimeError('firmware insertion anchor count != 1')
 final_dts=OUT/'scm-readiness-base.dts';final_dts.write_text(text.replace(anchor,replacement,1))
 final_dtb=OUT/'dtb-v3e.dtb'
 run([DTC,'-I','dts','-O','dtb','-o',final_dtb,final_dts],LOG/'dtc-final.log')
 run([UFDT,BASE,DTBO,EV/'baseline-7216-effective.dtb'],LOG/'ufdt-baseline.log')
 for i in (1,2):run([UFDT,final_dtb,DTBO,EV/f'final-effective-pass{i}.dtb'],LOG/f'ufdt-final-pass{i}.log')
 run([DTC,'-I','dtb','-O','dts','-o',EV/'final-effective-pass1.dts',EV/'final-effective-pass1.dtb'],LOG/'dtc-final-effective.log')
 base=parse_fdt(BASE);final=parse_fdt(final_dtb);beff=parse_fdt(EV/'baseline-7216-effective.dtb');eff1=parse_fdt(EV/'final-effective-pass1.dtb');eff2=parse_fdt(EV/'final-effective-pass2.dtb')
 base_diff=diff(base,final);eff_diff=diff(beff,eff1)
 expected=[{'path':SCM,'change':'node_added','properties':['compatible']}]
 if base_diff!=expected:raise RuntimeError('base semantic diff mismatch: '+json.dumps(base_diff))
 if eff_diff!=expected:raise RuntimeError('effective semantic diff mismatch: '+json.dumps(eff_diff))
 if set(base['phandles'])!=set(final['phandles']) or base['phandles']!=final['phandles']:raise RuntimeError('phandle map changed by SCM insertion')
 if shaf(EV/'final-effective-pass1.dtb')!=shaf(EV/'final-effective-pass2.dtb'):raise RuntimeError('two stock-DTBO merges differ')
 scm_base=validate_scm_tree(final,'base');scm_eff=validate_scm_tree(eff1,'effective');iio=validate_iio(base,final,eff1)
 if validate_iio(base,final,eff2)['smb5_effective_phandle']!=iio['smb5_effective_phandle']:raise RuntimeError('second merge IIO validation differs')
 report={'result':'PASS','base_7216_dtb_sha256':EXPECTED_BASE,'stock_dtbo_entry0_sha256':EXPECTED_DTBO,'candidate_base_dtb_sha256':shaf(final_dtb),'baseline_effective_dtb_sha256':shaf(EV/'baseline-7216-effective.dtb'),'merged_effective_pass1_sha256':shaf(EV/'final-effective-pass1.dtb'),'merged_effective_pass2_sha256':shaf(EV/'final-effective-pass2.dtb'),'two_merge_validations_identical':True,'base_semantic_diff':base_diff,'effective_semantic_diff':eff_diff,'scm_validation':scm_eff,'scm_base_validation':scm_base,'iio_validation':iio,'phandle_evidence':{'scm_node_has_phandle':False,'base_phandle_count':len(base['phandles']),'candidate_phandle_count':len(final['phandles']),'phandle_map_byte_identical':True,'stock_dtbo_modified':False},'latest_7216_register_repair_retained':True,'no_old_15_entry_table_or_sentinel_reintroduced':True}
 (EV/'dt-validation.json').write_text(json.dumps(report,indent=2,sort_keys=True)+'\n')
 print(json.dumps({'result':'PASS','dtb':report['candidate_base_dtb_sha256'],'effective':report['merged_effective_pass1_sha256'],'iio_phandle':hex(iio['smb5_effective_phandle'])}))
if __name__=='__main__':main()
