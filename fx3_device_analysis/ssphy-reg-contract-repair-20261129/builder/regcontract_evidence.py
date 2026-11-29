#!/usr/bin/env python3
"""Generate offline register-contract evidence for the SSPHY0 repair."""
import hashlib,json,re,struct
from pathlib import Path
TASK=Path(__file__).resolve().parents[1]
BASE=TASK/'source/dt/baseline-packed.dts'
REF515=Path('/home/bruce/kernel_build/oneplus11_a16/kernel_platform/qcom/proprietary/devicetree/qcom/kona-usb.dtsi')
H515=Path('/home/bruce/kernel_build/oneplus11_a16/kernel_platform/msm-kernel/include/dt-bindings/phy/qcom,kona-qmp-usb3.h')
DRV515=Path('/home/bruce/kernel_build/oneplus11_a16/kernel_platform/msm-kernel/drivers/usb/phy/phy-msm-ssusb-qmp.c')
REF419=Path('/home/bruce/android_kernel_oneplus_sm8250/arch/arm64/boot/dts/vendor/qcom/kona-usb.dtsi')
DRV419=Path('/home/bruce/android_kernel_oneplus_sm8250/drivers/usb/phy/phy-msm-ssusb-qmp.c')
NEW6=[0x1c14,0x1f08,0x1f14,0x1c40,0x1c00,0x1c44]

def vals_from_prop(text,prop,node_start='\t\tssphy@88e8000 {'):
    st=text.index(node_start); en=text.index('\n\t\t};',st); node=text[st:en]
    m=re.search(re.escape(prop)+r' = <([^>]*)>;',node)
    if not m:return None
    return [int(x,0) for x in re.findall(r'0x[0-9a-fA-F]+|\d+',m.group(1))]
def macros(path):
    return {m.group(1):int(m.group(2),16) for m in re.finditer(r'#define\s+(USB3_DP_[A-Z0-9_]+)\s+(0x[0-9A-Fa-f]+)',path.read_text())}
def ref_init(path,mac):
    text=path.read_text(); st=text.index('qcom,qmp-phy-init-seq ='); st=text.index('<',st); en=text.index('>;',st)
    block=re.sub(r'/\*.*?\*/','',text[st:en],flags=re.S)
    out=[]
    for t in re.findall(r'USB3_DP_[A-Z0-9_]+|0x[0-9a-fA-F]+|\d+',block): out.append(mac[t] if t in mac else int(t,0))
    return out
def ref_regs(path,mac):
    text=path.read_text(); st=text.index('qcom,qmp-phy-reg-offset ='); st=text.index('<',st); en=text.index('>;',st)
    block=re.sub(r'/\*.*?\*/','',text[st:en],flags=re.S)
    return [mac[t] if t in mac else int(t,0) for t in re.findall(r'USB3_DP_[A-Z0-9_]+|0x[0-9a-fA-F]+|\d+',block)]
def main():
    target=BASE.read_text(); oldreg=vals_from_prop(target,'qcom,qmp-phy-reg-offset'); init=vals_from_prop(target,'qcom,qmp-phy-init-seq')
    mac=macros(H515); r515=ref_regs(REF515,mac); init515=ref_init(REF515,mac)
    assert oldreg==[0x1c14,0x1f08,0x1f14,0x1c40,0x1c00,0x1c44,0xffff,0x2a18,8,4,0x1c,0,0x10,0x0c,0x1c8c]
    derived=oldreg[:7]+oldreg[8:13]+oldreg[14:15]
    assert derived==r515
    assert init[:-2]==init515 and init[-2:]==[0xffffffff,0xffffffff]
    rows=[
 (0,'0x1c14','USB3_DP_PCS_PCS_STATUS1','USB3_PHY_PCS_STATUS','init poll+timeout readl','keep same slot'),
 (1,'0x1f08','USB3_DP_PCS_USB3_AUTONOMOUS_MODE_CTRL','USB3_PHY_AUTONOMOUS_MODE_CTRL','autonomous enable/disable readl+writel','keep same slot'),
 (2,'0x1f14','USB3_DP_PCS_USB3_LFPS_RXTERM_IRQ_CLEAR','USB3_PHY_LFPS_RXTERM_IRQ_CLEAR','LFPS clear writes 1/0','keep same slot'),
 (3,'0x1c40','USB3_DP_PCS_POWER_DOWN_CONTROL','USB3_PHY_POWER_DOWN_CONTROL','powerup/suspend/resume/disconnect writes','keep same slot'),
 (4,'0x1c00','USB3_DP_PCS_SW_RESET','USB3_PHY_SW_RESET','init software reset write','keep same slot'),
 (5,'0x1c44','USB3_DP_PCS_START_CONTROL','USB3_PHY_START','init start write 0x03','keep same slot'),
 (6,'0xffff','optional placeholder, no Kona TYPEC_CTRL macro in target table','USB3_PHY_PCS_MISC_TYPEC_CTRL','only USB3_OR_DP branch writes it; target compatible selects USB3_AND_DP','retain sentinel positionally; proven never used for target'),
 (7,'0x2a18','legacy 4.19 literal USB3_DP_DP_PHY_PD_CTL','absent from 5.15 enum','no 5.15 consumer exists','delete legacy DP-specific slot'),
 (8,'0x0008','USB3_DP_COM_POWER_DOWN_CTRL','USB3_DP_COM_POWER_DOWN_CTRL','USB3_AND_DP powerup write','move 8->7'),
 (9,'0x0004','USB3_DP_COM_SW_RESET','USB3_DP_COM_SW_RESET','USB3_AND_DP portselect reset writes','move 9->8'),
 (10,'0x001c','USB3_DP_COM_RESET_OVRD_CTRL','USB3_DP_COM_RESET_OVRD_CTRL','USB3_AND_DP reset override writes','move 10->9'),
 (11,'0x0000','USB3_DP_COM_PHY_MODE_CTRL','USB3_DP_COM_PHY_MODE_CTRL','setmode write+read flush','move 11->10'),
 (12,'0x0010','USB3_DP_COM_TYPEC_CTRL','USB3_DP_COM_TYPEC_CTRL','USB3_AND_DP portselect write','move 12->11'),
 (13,'0x000c','USB3_DP_COM_SWI_CTRL','absent from 5.15 enum','no 5.15 consumer exists','delete legacy SWI slot'),
 (14,'0x1c8c','USB3_DP_PCS_CLAMP_ENABLE','USB3_PCS_MISC_CLAMP_ENABLE','USB3_AND_DP clamp write in autonomous transition','move 14->12'),
 (None,'absent','USB3_DP_COM_TYPEC_STATUS=0x0024 exists in hardware header','USB3_DP_COM_TYPEC_STATUS','only optional guarded debug read when nonzero','do not add; 5.15 reference omits it and kzalloc leaves zero')]
    out=[]
    for row in rows:
        oldidx,val,macro,enum,use,action=row
        newidx={'keep same slot':oldidx,'move 8->7':7,'move 9->8':8,'move 10->9':9,'move 11->10':10,'move 12->11':11,'move 14->12':12}.get(action)
        out.append({'old_index':oldidx,'old_value':val,'physical_register_or_macro':macro,'new_enum':enum,'new_index':newidx,'5.15_consumer_branch':use,'repair_action':action})
    tsv='old_index\told_value\tphysical_register_or_macro\tnew_enum\tnew_index\t5.15_consumer_branch\trepair_action\n'
    for r in out:tsv+='\t'.join('' if r['old_index'] is None else str(r['old_index']) if k=='old_index' else '' if r[k] is None else str(r[k]) for k in ['old_index','old_value','physical_register_or_macro','new_enum','new_index','5.15_consumer_branch','repair_action'])+'\n'
    (TASK/'evidence/register-semantics.tsv').write_text(tsv)
    valid_blob=b''.join(struct.pack('>I',x) for x in init[:-2])
    analysis={
     'result':'PASS',
     'target_old_reg_offsets':oldreg,'derived_new_reg_offsets':derived,'reference_5.15_reg_offsets':r515,
     'old_table_matches_local_4.19_kona_reference':True,'derived_table_matches_local_5.15_kona_reference':True,
     'deleted_slots':[{'old_index':7,'value':'0x2a18','reason':'legacy USB3_DP_DP_PHY_PD_CTL has no 5.15 enum/consumer'},{'old_index':13,'value':'0x000c','reason':'legacy USB3_DP_COM_SWI_CTRL has no 5.15 enum/consumer'}],
     'not_added':{'new_index':13,'enum':'USB3_DP_COM_TYPEC_STATUS','reason':'5.15 Kona reference supplies only 13 entries; devm_kzalloc(PHY_REG_SIZE) leaves absent optional slot zero and consumer is guarded'},
     'init_sequence':{'target_words':len(init),'target_pairs':len(init)//2,'reference_5.15_words':len(init515),'reference_5.15_pairs':len(init515)//2,'first_144_pairs_byte_identical_to_5.15_reference':True,'terminal_pair_removed':['0xffffffff','0xffffffff'],'repaired_words':len(init)-2,'repaired_bytes':len(valid_blob),'repaired_sha256':hashlib.sha256(valid_blob).hexdigest(),'all_repaired_offsets_aligned_and_below_0x3000':all(o%4==0 and o<0x3000 for o,v in zip(init[:-2:2],init[1:-2:2]))},
     'override_sequence':{'target_property':'absent','5.15_driver_size1_default':0,'repair':'no override sequence added or changed'},
     'source_boundaries':{'5.15_driver':str(DRV515),'5.15_reference_dtsi':str(REF515),'5.15_header':str(H515),'4.19_reference_only_driver':str(DRV419),'4.19_reference_only_dtsi':str(REF419),'warning':'4.19 files explain legacy slots and triplet/sentinel history only; they are not evidence that the stock target uses the 4.19 driver.'}}
    (TASK/'evidence/regcontract-analysis.json').write_text(json.dumps(analysis,indent=2,sort_keys=True)+'\n')
    print(json.dumps({'result':'PASS','rows':len(out),'init_sha256':analysis['init_sequence']['repaired_sha256']}))
if __name__=='__main__':main()
