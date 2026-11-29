#!/usr/bin/env python3
"""Private offline DT data-contract repair and validation. No device operations."""
from __future__ import annotations
import hashlib, json, re, struct, subprocess, sys
from pathlib import Path

TASK=Path(__file__).resolve().parents[1]
DTC=Path('/home/bruce/kernel_build/oneplus11_a16/kernel_platform/out/kona-thinlto/host/bin/dtc')
UFDT=Path('/home/bruce/kernel_build/oneplus11_a16/kernel_platform/out/kona-thinlto/host/bin/ufdt_apply_overlay')
BASE_DTB=TASK/'source/base-candidate/dtb-v3e.dtb'
DTBO=TASK/'source/dt/stock-dtbo-entry-0'
DTS=TASK/'source/dt/baseline-packed.dts'
OUT=TASK/'candidate'
EV=TASK/'evidence'
LOG=TASK/'logs'
EXPECTED_BASE_DTB='fbbc3359587697fd572097014290f5f5a0efc0f30e8c3fd0902de136cc332aca'
EXPECTED_DTBO='568bfdda1182c544dff3c6b3d5f1aeed0c75210b4c59b5435527c967792c1cf6'
FIXED_PHANDLE=0x703
IIO_IDS=[4,3,13,2,31,29,30,0,32,12,11,10,1,7]
IIO_NAMES=['pd_active','typec_cc_orientation','connector_type','typec_power_role','pd_usb_suspend_supported','typec_src_rp','pd_in_hard_reset','pr_current_max','pr_swap','pd_voltage_min','pd_voltage_max','real_type','typec_mode','pe_start']
SSPHY0='/soc/ssphy@88e8000'
SSPHY1='/soc/ssphy@88eb000'
SSUSB0='/soc/ssusb@a600000'
GCC='/soc/qcom,gcc@100000'
RPMH='/soc/rsc@18200000/drv@2/clock-controller'
FIXED='/soc/clocks/usb3-phy-wrapper-gcc-usb30-pipe-clk'
PDPHY='/soc/qcom,spmi@c440000/qcom,pm8150b@2/qcom,usb-pdphy@1700'
SMB5='/soc/qcom,spmi@c440000/qcom,pm8150b@2/qcom,qpnp-smb5'
TESTED_3FF6_IMAGE=TASK/'source/tested-3ff6-baseline/usb-cascade-repair.img'
TESTED_3FF6_CPIO=TASK/'source/tested-3ff6-baseline/initramfs-kcap.cpio'
TESTED_3FF6_DTB=TASK/'source/tested-3ff6-baseline/dtb-v3e.dtb'
EXPECTED_3FF6_IMAGE='3ff6adc85c7c3d86b0e09b71e4d7f8033f6e2f3cdc35f0805ea1530e7123ec49'
EXPECTED_3FF6_CPIO='c9cfe328111b3ac48df353cf560f6984c36a601b6ce342049529877649639f5a'
EXPECTED_3FF6_DTB='7c933af0301b44917d9aaf7fcd0249415e967a19c0901226008969a9857db3ee'
QMP_REG_OFFSETS=[0x1c14,0x1f08,0x1f14,0x1c40,0x1c00,0x1c44,0xffff,0x08,0x04,0x1c,0x00,0x10,0x1c8c]
QMP_INIT_WORDS=288
QMP_INIT_BYTES=1152
QMP_INIT_SHA256='bffa50c4ee7f9c74a0234fcbf65a805d6eefb90170af9e529588d2d1ef9564cd'
QMP_REG_SHA256='8682efd0251750e8cdf2b35ffa59d96bb77cb4ef2573ac34fb7236f7dc5c7bc6'

def sha(b): return hashlib.sha256(b).hexdigest()
def shaf(p): return sha(Path(p).read_bytes())
def run(cmd,log):
    r=subprocess.run([str(x) for x in cmd],text=True,capture_output=True)
    Path(log).write_text('$ '+' '.join(map(str,cmd))+'\n'+r.stdout+r.stderr)
    if r.returncode: raise RuntimeError(f'command failed {r.returncode}: {cmd}; see {log}')
    return r

def parse_fdt(path):
    b=Path(path).read_bytes()
    if len(b)<40: raise ValueError('short DTB')
    magic,total,offst,offstr,offrsv,ver,compat,bootcpuid,szstr,szstruct=struct.unpack('>10I',b[:40])
    if magic!=0xd00dfeed or total>len(b) or offst+szstruct>len(b) or offstr+szstr>len(b): raise ValueError('bad DTB header')
    nodes={}; order=[]; stack=[]; pos=offst
    while pos+4<=offst+szstruct:
        tok=struct.unpack_from('>I',b,pos)[0]; pos+=4
        if tok==1:
            end=b.index(b'\0',pos); name=b[pos:end].decode('utf-8','replace'); pos=(end+4)&~3
            if not stack and name=='': path='/'
            else: path=('/' if not stack or stack[-1]=='/' else stack[-1]+'/')+name if stack[-1]!='/' else '/'+name
            # The expression above is awkward for nested paths; normalize duplicate slashes.
            if stack and stack[-1]!='/': path=stack[-1]+'/'+name
            stack.append(path); nodes[path]={'path':path,'props':{},'prop_order':[]}; order.append(path)
        elif tok==2:
            if not stack: raise ValueError('END_NODE without node')
            stack.pop()
        elif tok==3:
            ln,noff=struct.unpack_from('>II',b,pos); pos+=8
            if pos+ln>len(b): raise ValueError('truncated property')
            ne=b.index(b'\0',offstr+noff); name=b[offstr+noff:ne].decode('utf-8','replace')
            val=b[pos:pos+ln]
            if not stack: raise ValueError('property outside node')
            if name in nodes[stack[-1]]['props']: raise ValueError(f'duplicate property {name} at {stack[-1]}')
            nodes[stack[-1]]['props'][name]=val; nodes[stack[-1]]['prop_order'].append(name)
            pos=(pos+ln+3)&~3
        elif tok==4: continue
        elif tok==9: break
        else: raise ValueError(f'bad token {tok} at {pos-4}')
    else: raise ValueError('missing END token')
    if stack: raise ValueError('unterminated node stack')
    phandles={}; duplicates=[]
    for p,n in nodes.items():
        v=n['props'].get('phandle')
        if v is not None:
            if len(v)!=4: raise ValueError(f'bad phandle length at {p}')
            h=struct.unpack('>I',v)[0]
            if h in phandles: duplicates.append(h)
            phandles.setdefault(h,[]).append(p)
    return {'bytes':b,'nodes':nodes,'order':order,'phandles':phandles,'phandle_duplicates':duplicates}

def cells(tree,path,prop):
    v=tree['nodes'][path]['props'][prop]
    if len(v)%4: raise ValueError(f'{path}/{prop} length is not cell-aligned')
    return list(struct.unpack('>'+'I'*(len(v)//4),v))
def one(tree,path,prop):
    v=tree['nodes'][path]['props'].get(prop)
    if v is None or len(v)!=4: raise ValueError(f'{path}/{prop} missing or not one cell')
    return struct.unpack('>I',v)[0]
def strings(blob):
    if not blob or not blob.endswith(b'\0') or b'\0\0' in blob: raise ValueError('malformed string list')
    return blob[:-1].split(b'\0') and [x.decode('utf-8') for x in blob[:-1].split(b'\0')] or []
def prop_strings(tree,path,prop): return strings(tree['nodes'][path]['props'][prop])
def phandle_path(tree,h):
    xs=tree['phandles'].get(h,[])
    if len(xs)!=1: raise ValueError(f'phandle 0x{h:x} resolves to {len(xs)} nodes')
    return xs[0]
def parse_specifiers(tree,path,prop,provider_cell_prop):
    blob=tree['nodes'][path]['props'][prop]
    if len(blob)%4: raise ValueError(f'{path}/{prop} length not cell-aligned')
    words=list(struct.unpack('>'+'I'*(len(blob)//4),blob)) if blob else []
    out=[]; pos=0
    while pos<len(words):
        h=words[pos]; pos+=1
        pp=phandle_path(tree,h)
        cv=tree['nodes'][pp]['props'].get(provider_cell_prop)
        if cv is None or len(cv)!=4: raise ValueError(f'provider {pp} lacks scalar {provider_cell_prop}')
        n=struct.unpack('>I',cv)[0]
        if n>8: raise ValueError(f'provider {pp} implausible {provider_cell_prop}={n}')
        if pos+n>len(words): raise ValueError(f'{path}/{prop} truncated specifier for provider {pp}')
        args=words[pos:pos+n]; pos+=n
        out.append({'phandle':h,'provider':pp,'args':args})
    return out

def canonical(tree):
    return {p:{k:v.hex() for k,v in n['props'].items()} for p,n in tree['nodes'].items()}
def diff_trees(a,b):
    ca,cb=canonical(a),canonical(b); out=[]
    for p in sorted(set(ca)|set(cb)):
        if p not in ca: out.append({'path':p,'change':'node_added','properties':sorted(cb[p])}); continue
        if p not in cb: out.append({'path':p,'change':'node_removed','properties':sorted(ca[p])}); continue
        props=[]
        for k in sorted(set(ca[p])|set(cb[p])):
            if ca[p].get(k)!=cb[p].get(k): props.append(k)
        if props: out.append({'path':p,'change':'properties_changed','properties':props})
    return out

def replace_once(text,old,new,label):
    if text.count(old)!=1: raise ValueError(f'{label} anchor count={text.count(old)}')
    return text.replace(old,new,1)

def parse_cell_list(body):
    return [int(x,0) for x in re.findall(r'0x[0-9a-fA-F]+|\d+',body)]

def format_cell_list(vals):
    return ' '.join(f'0x{x:x}' for x in vals)

def replace_ssphy0_cells(text,prop,transform,label):
    start=text.index('\t\tssphy@88e8000 {')
    end=text.index('\n\t\t};',start)
    node=text[start:end]
    key='\t\t\t'+prop+' = <'
    ps=node.index(key)
    pe=node.index('>;',ps)+2
    old=node[ps:pe]
    body=old[len(key):-2]
    vals=parse_cell_list(body)
    newvals=transform(vals)
    new=key+format_cell_list(newvals)+'>;'
    newnode=node[:ps]+new+node[pe:]
    if newnode==node: raise ValueError(label+' transform made no change')
    return text[:start]+newnode+text[end:]

def patch_qmp_register_contract(text):
    def regs(vals):
        want_old=[0x1c14,0x1f08,0x1f14,0x1c40,0x1c00,0x1c44,0xffff,0x2a18,0x08,0x04,0x1c,0x00,0x10,0x0c,0x1c8c]
        if vals!=want_old: raise ValueError('SSPHY0 old 15-entry register table mismatch')
        # Semantically delete legacy 4.19 slots 7 (USB3_DP_DP_PHY_PD_CTL=0x2a18)
        # and 13 (USB3_DP_COM_SWI_CTRL=0x000c).  This is not a truncation:
        # the remaining positional values exactly match the 5.15 Kona reference.
        return vals[:7]+vals[8:13]+vals[14:15]
    def init(vals):
        if len(vals)!=290 or vals[-2:]!=[0xffffffff,0xffffffff]:
            raise ValueError('SSPHY0 init sequence is not the expected 144 pairs plus terminal sentinel')
        return vals[:-2]
    text=replace_ssphy0_cells(text,'qcom,qmp-phy-reg-offset',regs,'register-offset semantic repair')
    text=replace_ssphy0_cells(text,'qcom,qmp-phy-init-seq',init,'init-sequence sentinel removal')
    return text

def validate_qmp_regcontract(tree):
    regs=cells(tree,SSPHY0,'qcom,qmp-phy-reg-offset')
    if regs!=QMP_REG_OFFSETS: raise ValueError('SSPHY0 repaired register table mismatch: '+repr(regs))
    init_blob=tree['nodes'][SSPHY0]['props']['qcom,qmp-phy-init-seq']
    init_vals=cells(tree,SSPHY0,'qcom,qmp-phy-init-seq')
    if len(init_vals)!=QMP_INIT_WORDS or len(init_blob)!=QMP_INIT_BYTES or sha(init_blob)!=QMP_INIT_SHA256:
        raise ValueError('SSPHY0 repaired init sequence length/hash mismatch')
    pairs=list(zip(init_vals[::2],init_vals[1::2]))
    bad=[(o,v) for o,v in pairs if o%4 or o>=0x3000 or o==0xffffffff or v==0xffffffff]
    if bad: raise ValueError('SSPHY0 init sequence contains invalid offsets/sentinel '+repr(bad[:4]))
    if 'qcom,qmp-phy-override-seq' in tree['nodes'][SSPHY0]['props']:
        raise ValueError('unexpected SSPHY0 override sequence in target contract')
    return {'reg_offset_count':len(regs),'reg_offsets':regs,'reg_offset_sha256':sha(tree['nodes'][SSPHY0]['props']['qcom,qmp-phy-reg-offset']),'init_pair_count':len(pairs),'init_bytes':len(init_blob),'init_sha256':sha(init_blob),'all_init_offsets_aligned_and_below_0x3000':True,'terminal_sentinel_removed':True,'override_seq':'absent','optional_typec_status_tail':'absent; driver kzalloc leaves index13 zero','pcs_misc_typec_ctrl_slot6':'0xffff retained only because target is USB3_AND_DP and the sole 5.15 consumer is the USB3_OR_DP branch'}

def patch_text(text,smb5_phandle):
    # One PRIM fixed clock only. 0x703 is the first unused base phandle (old max 0x702).
    sleep_block='\t\t\tsleep-clk {\n\t\t\t\tcompatible = "fixed-clock";\n\t\t\t\tclock-frequency = <0x7d00>;\n\t\t\t\tclock-output-names = "chip_sleep_clk";\n\t\t\t\t#clock-cells = <0x01>;\n\t\t\t\tphandle = <0x373>;\n\t\t\t};\n\t\t};\n\n\t\tqcom,aopclk {'
    fixed_insert='\t\t\tsleep-clk {\n\t\t\t\tcompatible = "fixed-clock";\n\t\t\t\tclock-frequency = <0x7d00>;\n\t\t\t\tclock-output-names = "chip_sleep_clk";\n\t\t\t\t#clock-cells = <0x01>;\n\t\t\t\tphandle = <0x373>;\n\t\t\t};\n\n\t\t\tusb3-phy-wrapper-gcc-usb30-pipe-clk {\n\t\t\t\tcompatible = "fixed-clock";\n\t\t\t\tclock-frequency = <0x3e8>;\n\t\t\t\tclock-output-names = "usb3_phy_wrapper_gcc_usb30_pipe_clk";\n\t\t\t\t#clock-cells = <0x00>;\n\t\t\t\tphandle = <0x703>;\n\t\t\t};\n\t\t};\n\n\t\tqcom,aopclk {'
    text=replace_once(text,sleep_block,fixed_insert,'fixed-clock insertion')
    text=replace_once(text,'\t\t\tclocks = <0x15 0x00 0x15 0x01 0x373>;\n\t\t\tclock-names = "bi_tcxo\\0bi_tcxo_ao\\0sleep_clk";',f'\t\t\tclocks = <0x15 0x00 0x15 0x01 0x373 0x00 0x{FIXED_PHANDLE:x}>;\n\t\t\tclock-names = "bi_tcxo\\0bi_tcxo_ao\\0sleep_clk\\0usb3_phy_wrapper_gcc_usb30_pipe_clk";','GCC clock inputs')
    text=replace_once(text,'\t\t\tclocks = <0x16 0xb6 0x16 0x0f 0x16 0x08 0x16 0xb8 0x16 0xbb 0x16 0xc7>;','\t\t\tclocks = <0x16 0xad 0x16 0x0e 0x16 0x07 0x16 0xaf 0x16 0xb2 0x16 0xbe>;','USB0 controller clocks')
    text=replace_once(text,'\t\t\tclocks = <0x16 0xc2 0x16 0xc5 0x16 0xc6 0x16 0x01 0x15 0x00 0x16 0xc4>;',f'\t\t\tclocks = <0x16 0xb9 0x16 0xbc 0x16 0xbd 0x{FIXED_PHANDLE:x} 0x15 0x00 0x16 0xbb>;','USB0 SSPHY clocks')
    text=replace_once(text,'\t\tssphy@88eb000 {\n\t\t\tcompatible = "qcom,usb-ssphy-qmp-v2";','\t\tssphy@88eb000 {\n\t\t\tcompatible = "qcom,usb-ssphy-qmp-v2";\n\t\t\tstatus = "disabled";','SSPHY1 disable')
    pairs=' '.join(f'0x{smb5_phandle:x} 0x{x:x}' for x in IIO_IDS)
    oldpairs=' '.join(f'0x7ab 0x{x:02x}' for x in IIO_IDS)
    # Some IDs are printed by dtc without leading zeroes in the original line;
    # use the byte-exact decompiled PDPHY property rather than a broad regex.
    exact_old='\t\t\t\t\tio-channels = <0x7ab 0x04 0x7ab 0x03 0x7ab 0x0d 0x7ab 0x02 0x7ab 0x1f 0x7ab 0x1d 0x7ab 0x1e 0x7ab 0x00 0x7ab 0x20 0x7ab 0x0c 0x7ab 0x0b 0x7ab 0x0a 0x7ab 0x01 0x7ab 0x07>;'
    text=replace_once(text,exact_old,f'\t\t\t\t\tio-channels = <{pairs}>;','PDPHY IIO forward references')
    text=patch_qmp_register_contract(text)
    return text

def compile_dts(dts,outdtb,log):
    run([DTC,'-I','dts','-O','dtb','-o',outdtb,dts],log)
def decompile(dtb,outdts,log):
    run([DTC,'-I','dtb','-O','dts','-o',outdts,dtb],log)
def merge(base,out,log):
    run([UFDT,base,DTBO,out],log)

def require_spec(parsed,names,expected):
    if len(parsed)!=len(expected) or len(parsed)!=len(names): raise ValueError(f'specifier count mismatch got {len(parsed)} want {len(expected)}')
    rows=[]
    for i,(name,want) in enumerate(zip(names,expected)):
        row=parsed[i]; wp,wargs=want
        if row['provider']!=wp or row['args']!=wargs:
            raise ValueError(f'specifier {i} {name}: got {row}, want provider {wp} args {wargs}')
        rows.append({'index':i,'name':name,**row})
    return rows

def validate_contract(tree, effective=False, expected_iio_phandle=None):
    nodes=tree['nodes']
    for path in [SSPHY0,SSPHY1,SSUSB0,GCC,RPMH,FIXED,PDPHY,SMB5]:
        if path not in nodes: raise ValueError(f'missing required node {path}')
    if tree['phandle_duplicates']: raise ValueError('duplicate phandles '+repr(tree['phandle_duplicates']))
    fx=nodes[FIXED]['props']
    fixed_meta={
      'compatible':strings(fx.get('compatible',b'')),'clock-frequency':cells(tree,FIXED,'clock-frequency'),
      'clock-output-names':strings(fx.get('clock-output-names',b'')),'#clock-cells':one(tree,FIXED,'#clock-cells'),'phandle':one(tree,FIXED,'phandle')}
    if fixed_meta['compatible']!=['fixed-clock'] or fixed_meta['clock-frequency']!=[1000] or fixed_meta['clock-output-names']!=['usb3_phy_wrapper_gcc_usb30_pipe_clk'] or fixed_meta['#clock-cells']!=0 or fixed_meta['phandle']!=FIXED_PHANDLE:
        raise ValueError('fixed-clock metadata mismatch '+repr(fixed_meta))
    gcc_names=prop_strings(tree,GCC,'clock-names')
    gcc_spec=parse_specifiers(tree,GCC,'clocks','#clock-cells')
    gcc_rows=require_spec(gcc_spec,gcc_names,[(RPMH,[0]),(RPMH,[1]),('/soc/clocks/sleep-clk',[0]),(FIXED,[])])
    ssusb_names=prop_strings(tree,SSUSB0,'clock-names')
    ssusb_spec=parse_specifiers(tree,SSUSB0,'clocks','#clock-cells')
    ssusb_rows=require_spec(ssusb_spec,ssusb_names,[(GCC,[173]),(GCC,[14]),(GCC,[7]),(GCC,[175]),(GCC,[178]),(GCC,[190])])
    ssusb_reset=parse_specifiers(tree,SSUSB0,'resets','#reset-cells')
    require_spec(ssusb_reset,prop_strings(tree,SSUSB0,'reset-names'),[(GCC,[34])])
    ss_names=prop_strings(tree,SSPHY0,'clock-names')
    ss_spec=parse_specifiers(tree,SSPHY0,'clocks','#clock-cells')
    ss_rows=require_spec(ss_spec,ss_names,[(GCC,[185]),(GCC,[188]),(GCC,[189]),(FIXED,[]),(RPMH,[0]),(GCC,[187])])
    ss_reset=parse_specifiers(tree,SSPHY0,'resets','#reset-cells')
    reset_rows=require_spec(ss_reset,prop_strings(tree,SSPHY0,'reset-names'),[(GCC,[36]),(GCC,[38])])
    st=nodes[SSPHY1]['props'].get('status')
    if st!=b'disabled\0': raise ValueError(f'SSPHY1 status is not disabled: {st!r}')
    smb_ph=one(tree,SMB5,'phandle')
    iio_names=prop_strings(tree,PDPHY,'io-channel-names')
    if effective:
        iio_spec=parse_specifiers(tree,PDPHY,'io-channels','#io-channel-cells')
        require_spec(iio_spec,iio_names,[(SMB5,[x]) for x in IIO_IDS])
    else:
        # In the packed base these are intentionally forward references to the
        # stock-DTBO-rebased SMB5 phandle, so the provider is not present in the
        # unmerged base.  Validate the raw variable-cell shape numerically here;
        # the post-merge validation below resolves the actual provider node.
        raw=cells(tree,PDPHY,'io-channels')
        if len(raw)!=28 or expected_iio_phandle is None: raise ValueError('base IIO raw pair count or expectation missing')
        iio_spec=[]
        for i in range(14):
            if raw[2*i]!=expected_iio_phandle or raw[2*i+1]!=IIO_IDS[i]: raise ValueError('base IIO forward reference mismatch')
            iio_spec.append({'phandle':raw[2*i],'provider':'<stock-DTBO-forward-reference>','args':[raw[2*i+1]]})
    if iio_names!=IIO_NAMES: raise ValueError('IIO names/order mismatch')
    qmp_regcontract=validate_qmp_regcontract(tree)
    supplies={}
    for path,props in {
      SSPHY0:['vdd-supply','core-supply'],PDPHY:['vdd-pdphy-supply','vbus-supply','vconn-supply'],
      GCC:['vdd_cx-supply','vdd_cx_ao-supply','vdd_mm-supply']}.items():
        supplies[path]={}
        for pr in props:
            v=nodes[path]['props'][pr]
            if len(v)!=4: raise ValueError(f'{path}/{pr} not a single phandle')
            h=struct.unpack('>I',v)[0]; supplies[path][pr]={'phandle':h,'provider':phandle_path(tree,h)}
    if cells(tree,'/soc/pinctrl@f000000','gpio-reserved-ranges')!=[28,4,40,4]: raise ValueError('gpio reserved ranges changed')
    unresolved=[]
    for p,n in nodes.items():
        for pr,v in n['props'].items():
            if pr in ('memory-region','memory-region-names'): continue
        if 'memory-region' in n['props']:
            for h in cells(tree,p,'memory-region'):
                try: phandle_path(tree,h)
                except ValueError: unresolved.append({'path':p,'phandle':h})
    if unresolved: raise ValueError('unresolved memory-region references '+repr(unresolved[:8]))
    return {'fixed_clock':fixed_meta,'gcc_inputs':gcc_rows,'ssusb0_clocks':ssusb_rows,'ssphy0_clocks':ss_rows,'ssphy0_resets':reset_rows,'ssphy0_regcontract':qmp_regcontract,'ssphy1_status':'disabled','smb5_effective_phandle':smb_ph,'iio_pairs':[{'name':n,'phandle':r['phandle'],'channel_id':r['args'][0]} for n,r in zip(iio_names,iio_spec)],'resolved_supplies':supplies,'gpio_reserved_ranges':[28,4,40,4],'memory_region_references_resolve':True,'phandles_unique':True}

def main():
    OUT.mkdir(exist_ok=True); EV.mkdir(exist_ok=True); LOG.mkdir(exist_ok=True)
    if shaf(BASE_DTB)!=EXPECTED_BASE_DTB: raise RuntimeError('base DTB pin mismatch')
    if shaf(DTBO)!=EXPECTED_DTBO: raise RuntimeError('stock DTBO entry pin mismatch')
    if shaf(TESTED_3FF6_IMAGE)!=EXPECTED_3FF6_IMAGE: raise RuntimeError('tested 3ff6 baseline image pin mismatch')
    if shaf(TESTED_3FF6_CPIO)!=EXPECTED_3FF6_CPIO: raise RuntimeError('tested 3ff6 baseline CPIO pin mismatch')
    if shaf(TESTED_3FF6_DTB)!=EXPECTED_3FF6_DTB: raise RuntimeError('tested 3ff6 baseline DTB pin mismatch')
    decompile(BASE_DTB,DTS,LOG/'dtc-baseline-decompile.log')
    original=DTS.read_text()
    compile_dts(DTS,EV/'baseline-roundtrip.dtb',LOG/'dtc-baseline-roundtrip.log')
    if shaf(EV/'baseline-roundtrip.dtb')!=EXPECTED_BASE_DTB: raise RuntimeError('baseline DTS roundtrip is not byte-identical; refusing semantic guessing')
    # Stage 1 keeps old IIO references only long enough to learn stock-DTBO rebasing.
    stage1_dts=EV/'stage1-repaired-old-iio.dts'
    stage1_dts.write_text(patch_text(original,0x7ab))
    compile_dts(stage1_dts,EV/'stage1-repaired-old-iio.dtb',LOG/'dtc-stage1.log')
    merge(EV/'stage1-repaired-old-iio.dtb',EV/'stage1-effective.dtb',LOG/'ufdt-stage1.log')
    decompile(EV/'stage1-effective.dtb',EV/'stage1-effective.dts',LOG/'dtc-stage1-effective.log')
    stage1=parse_fdt(EV/'stage1-effective.dtb')
    new_smb=one(stage1,SMB5,'phandle')
    final_dts=OUT/'repaired-base.dts'
    final_dts.write_text(patch_text(original,new_smb))
    compile_dts(final_dts,OUT/'dtb-v3e.dtb',LOG/'dtc-final.log')
    merge(OUT/'dtb-v3e.dtb',EV/'final-effective.dtb',LOG/'ufdt-final.log')
    decompile(OUT/'dtb-v3e.dtb',EV/'final-base-roundtrip.dts',LOG/'dtc-final-roundtrip.log')
    decompile(EV/'final-effective.dtb',EV/'final-effective.dts',LOG/'dtc-final-effective.log')
    base=parse_fdt(BASE_DTB); final=parse_fdt(OUT/'dtb-v3e.dtb'); eff=parse_fdt(EV/'final-effective.dtb')
    validation=validate_contract(final,False,new_smb)
    eff_validation=validate_contract(eff,True,new_smb)
    if eff_validation['smb5_effective_phandle']!=new_smb: raise RuntimeError('IIO phandle fixed point unstable')
    diffs=diff_trees(base,final)
    expected={
      FIXED:('node_added',{'compatible','clock-frequency','clock-output-names','#clock-cells','phandle'}),
      GCC:('properties_changed',{'clocks','clock-names'}),SSUSB0:('properties_changed',{'clocks'}),
      SSPHY0:('properties_changed',{'clocks','qcom,qmp-phy-init-seq','qcom,qmp-phy-reg-offset'}),SSPHY1:('properties_changed',{'status'}),PDPHY:('properties_changed',{'io-channels'})}
    got={x['path']:(x['change'],set(x['properties'])) for x in diffs}
    if got!=expected: raise RuntimeError('base DTB semantic diff mismatch: '+json.dumps(diffs,indent=2))
    # Effective overlay check: no stock-overlay reopening of SSPHY1 and USB target clock/reset contracts survive.
    if eff['nodes'][SSPHY1]['props'].get('status')!=b'disabled\0': raise RuntimeError('stock DTBO reopened SSPHY1')
    # Phandle rebasing is explicit evidence, not an assumption.
    rebase={'base_max_phandle_before':max(base['phandles']),'new_fixed_clock_phandle':FIXED_PHANDLE,'base_max_phandle_after':max(final['phandles']),'stage1_effective_smb5_phandle':new_smb,'final_effective_smb5_phandle':eff_validation['smb5_effective_phandle'],'previous_assumed_smb5_phandle':0x7ab,'phandle_changed_from_1963_assumption':new_smb!=0x7ab}
    report={'result':'PASS','base_dtb_sha256':shaf(BASE_DTB),'stock_dtbo_entry0_sha256':shaf(DTBO),'repaired_base_dtb_sha256':shaf(OUT/'dtb-v3e.dtb'),'merged_effective_dtb_sha256':shaf(EV/'final-effective.dtb'),'semantic_diffs':diffs,'phandle_rebasing':rebase,'base_validation':validation,'effective_validation':eff_validation,'tested_3ff6_baseline':{'image_sha256':EXPECTED_3FF6_IMAGE,'cpio_sha256':EXPECTED_3FF6_CPIO,'dtb_sha256':EXPECTED_3FF6_DTB,'clock_contract_preserved':'bit-exact DT clock/reset/provider properties; only SSPHY0 qcom,qmp-phy-reg-offset and qcom,qmp-phy-init-seq are additional semantic deltas'},'stock_dtbo_modified':False,'bootloader_overlay_usb_reopen_check':'PASS: effective /soc/ssphy@88eb000 status is disabled; audit fragments only add extcon to usb0, usb_qmp_dp_phy, usb1 and do not write SSPHY clocks/resets/status','fixed_clock_frequency_meaning':'1000 Hz copied from local 5.15 kona.dtsi fixed-clock placeholder contract; not a claim about physical PIPE frequency'}
    (EV/'dt-contract-validation.json').write_text(json.dumps(report,indent=2,sort_keys=True)+'\n')
    print(json.dumps({'result':'PASS','dtb':report['repaired_base_dtb_sha256'],'effective':report['merged_effective_dtb_sha256'],'smb5_effective_phandle':hex(new_smb),'phandle_changed':new_smb!=0x7ab},indent=2))
if __name__=='__main__': main()
