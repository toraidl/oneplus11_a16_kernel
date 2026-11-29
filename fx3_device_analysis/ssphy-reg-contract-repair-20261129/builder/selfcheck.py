#!/usr/bin/env python3
"""Host-only fixtures for the exact variable-length SSPHY DT gate core."""
import ctypes,json,struct,subprocess,tempfile
from pathlib import Path
TASK=Path(__file__).resolve().parents[1]

def words(*xs): return b''.join(struct.pack('>I',x) for x in xs)
def names(xs): return b''.join(x.encode()+b'\0' for x in xs)
def main():
    gcc,rpmh,fixed,sleep=22,21,1795,883
    prov_types=[
      ('unsigned long phandle;unsigned int kind;unsigned int cells;',gcc,1,1),
      ('',rpmh,2,1),('',fixed,3,0),('',sleep,4,1)]
    clock_names=['aux_clk','pipe_clk','pipe_clk_mux','pipe_clk_ext_src','ref_clk_src','com_aux_clk']
    reset_names=['global_phy_reset','phy_reset']
    gcc_names=['bi_tcxo','bi_tcxo_ao','sleep_clk','usb3_phy_wrapper_gcc_usb30_pipe_clk']
    valid_clocks=words(gcc,185,gcc,188,gcc,189,fixed,rpmh,0,gcc,187)
    valid_resets=words(gcc,36,gcc,38)
    valid_gcc=words(rpmh,0,rpmh,1,sleep,0,fixed)
    results=[]
    with tempfile.TemporaryDirectory(prefix='ssphy-dt-gate-') as td:
        d=Path(td); src=d/'check.c'
        src.write_text(r'''
#include <stdint.h>
typedef unsigned long u64;
'''+ (TASK/'source/ssphy_dt_gate_core.h').read_text() + (TASK/'source/ssphy_qmp_init_expected.h').read_text() + r'''
struct dt_provider_desc *noop(void);
int check_names(const char *n,long l,int which){
 static const char *const cn[]={"aux_clk","pipe_clk","pipe_clk_mux","pipe_clk_ext_src","ref_clk_src","com_aux_clk"};
 static const char *const rn[]={"global_phy_reset","phy_reset"};
 static const char *const gn[]={"bi_tcxo","bi_tcxo_ao","sleep_clk","usb3_phy_wrapper_gcc_usb30_pipe_clk"};
 if(which==0)return dt_validate_names_core(n,l,cn,6);
 if(which==1)return dt_validate_names_core(n,l,rn,2);
 return dt_validate_names_core(n,l,gn,4);
}
int check_specs(const unsigned char*b,long l,unsigned long g,unsigned long r,unsigned long f,unsigned long s,int which){
 struct dt_provider_desc p[4]={{g,1,1},{r,2,1},{f,3,0},{s,4,1}};
 static const struct dt_expected_spec cw[]={{1,1,185},{1,1,188},{1,1,189},{3,0,0},{2,1,0},{1,1,187}};
 static const struct dt_expected_spec rw[]={{1,1,36},{1,1,38}};
 static const struct dt_expected_spec gw[]={{2,1,0},{2,1,1},{4,1,0},{3,0,0}};
 if(which==0)return dt_parse_validate_specs_core(b,l,p,4,cw,6);
 if(which==1)return dt_parse_validate_specs_core(b,l,p,4,rw,2);
 return dt_parse_validate_specs_core(b,l,p,4,gw,4);
}
int check_status(const char*s){return dt_status_disabled_valid_core(s);}
int check_reg_offsets(const unsigned char*b,long l,int exact13){return dt_validate_qmp_reg_offsets_core(b,l,exact13);}
int check_init_seq(const unsigned char*b,long l){return dt_validate_qmp_init_seq_core(b,l,ssphy_qmp_init_expected_be,SSPHY_QMP_INIT_EXPECTED_LEN);}
int check_override_seq(const unsigned char*b,long l){return dt_validate_qmp_override_seq_core(b,l);}
''')
        subprocess.run(['cc','-shared','-fPIC','-Wall','-Wextra','-Werror','-O2',str(src),'-o',str(d/'check.so')],check=True)
        lib=ctypes.CDLL(str(d/'check.so'))
        lib.check_specs.argtypes=[ctypes.c_char_p,ctypes.c_long,ctypes.c_ulong,ctypes.c_ulong,ctypes.c_ulong,ctypes.c_ulong,ctypes.c_int];lib.check_specs.restype=ctypes.c_int
        lib.check_names.argtypes=[ctypes.c_char_p,ctypes.c_long,ctypes.c_int];lib.check_names.restype=ctypes.c_int
        lib.check_status.argtypes=[ctypes.c_char_p];lib.check_status.restype=ctypes.c_int
        lib.check_reg_offsets.argtypes=[ctypes.c_char_p,ctypes.c_long,ctypes.c_int];lib.check_reg_offsets.restype=ctypes.c_int
        lib.check_init_seq.argtypes=[ctypes.c_char_p,ctypes.c_long];lib.check_init_seq.restype=ctypes.c_int
        lib.check_override_seq.argtypes=[ctypes.c_char_p,ctypes.c_long];lib.check_override_seq.restype=ctypes.c_int
        def spec(label,blob,which=0,expected=0,g=gcc,r=rpmh,f=fixed,s=sleep):
            actual=lib.check_specs(blob,len(blob),g,r,f,s,which)
            results.append({'case':label,'kind':'spec','actual':actual,'expected':expected,'pass':actual==expected})
            assert actual==expected,(label,actual,expected)
        def nm(label,blob,which=0,expected=0):
            actual=lib.check_names(blob,len(blob),which)
            results.append({'case':label,'kind':'names','actual':actual,'expected':expected,'pass':actual==expected})
            assert actual==expected,(label,actual,expected)
        spec('valid repaired six-clock variable-length contract',valid_clocks)
        spec('old aux clock 194 is rejected',words(gcc,194,gcc,188,gcc,189,fixed,rpmh,0,gcc,187),expected=118)
        spec('fixed-clock zero-argument tuple remains aligned',valid_clocks)
        spec('old pipe external source provider shape rejected',words(gcc,185,gcc,188,gcc,189,gcc,1,rpmh,0,gcc,187),expected=114)
        spec('truncated non-cell-aligned clock tuple rejected',valid_clocks[:-2],expected=111)
        spec('truncated final clock tuple rejected',valid_clocks[:-4],expected=117)
        spec('extra clock tuple rejected',valid_clocks+words(gcc,187),expected=119)
        spec('dynamic post-rebase fixed-clock phandle accepted',valid_clocks.replace(words(fixed),words(3999),1),f=3999)
        spec('stale pre-rebase fixed-clock phandle rejected',valid_clocks,f=3999,expected=113)
        spec('valid reset contract',valid_resets,which=1)
        spec('wrong reset id rejected',words(gcc,37,gcc,38),which=1,expected=118)
        spec('valid GCC parent inputs',valid_gcc,which=2)
        spec('malformed original GCC input lacking sleep argument rejected',words(rpmh,0,rpmh,1,sleep,fixed),which=2,expected=118)
        nm('valid six clock names',names(clock_names))
        nm('non-NUL terminated clock names rejected',names(clock_names)[:-1],expected=103)
        nm('extra clock name rejected',names(clock_names)+b'extra\0',expected=104)
        nm('wrong clock name rejected',names(clock_names).replace(b'aux_clk',b'xux_clk',1),expected=102)
        nm('valid reset names',names(reset_names),which=1)
        nm('valid gcc input names',names(gcc_names),which=2)
        def qreg(label,blob,expected=0,exact13=1):
            actual=lib.check_reg_offsets(blob,len(blob),exact13)
            results.append({'case':label,'kind':'qmp_reg_offsets','actual':actual,'expected':expected,'pass':actual==expected})
            assert actual==expected,(label,actual,expected)
        def qinit(label,blob,expected=0):
            actual=lib.check_init_seq(blob,len(blob))
            results.append({'case':label,'kind':'qmp_init_seq','actual':actual,'expected':expected,'pass':actual==expected})
            assert actual==expected,(label,actual,expected)
        def qover(label,blob,expected=0):
            actual=lib.check_override_seq(blob,len(blob))
            results.append({'case':label,'kind':'qmp_override_seq','actual':actual,'expected':expected,'pass':actual==expected})
            assert actual==expected,(label,actual,expected)
        old15=[0x1c14,0x1f08,0x1f14,0x1c40,0x1c00,0x1c44,0xffff,0x2a18,8,4,0x1c,0,0x10,0x0c,0x1c8c]
        new13=[0x1c14,0x1f08,0x1f14,0x1c40,0x1c00,0x1c44,0xffff,8,4,0x1c,0,0x10,0x1c8c]
        valid_reg=words(*new13)
        qreg('valid repaired thirteen-entry register table',valid_reg)
        qreg('old fifteen-entry BSP-shaped table rejected before use',words(*old15),expected=411)
        qreg('blind first-thirteen truncation keeps misaligned semantics rejected',words(*old15[:13]),expected=413)
        qreg('delete-only-legacy-pdctl leaves bad optional tail rejected',words(*(old15[:7]+old15[8:14])),expected=413)
        bad=list(new13);bad[0]+=1
        qreg('unaligned register offset rejected',words(*bad),expected=416)
        bad=list(new13);bad[0]=0x3000
        qreg('out-of-range register offset rejected',words(*bad),expected=416)
        qreg('generic fourteen-entry valid optional TYPEC_STATUS tail accepted',valid_reg+words(0x24),exact13=0)
        qreg('candidate exact target rejects optional tail even when valid',valid_reg+words(0x24),expected=415)
        qreg('invalid nonzero optional TYPEC tail rejected',valid_reg+words(0xffff),exact13=0,expected=416)
        qreg('truncated register table rejected',valid_reg[:-4],expected=412)
        # Expected init bytes are the exact 144-pair 5.15 Kona sequence copied by the generated header.
        import re
        hdr=(TASK/'source/ssphy_qmp_init_expected.h').read_text()
        init_blob=bytes(int(x,16) for x in re.findall(r'0x([0-9a-fA-F]{2})',hdr))
        assert len(init_blob)==1152
        qinit('valid exact repaired init sequence',init_blob)
        qinit('terminal sentinel pair is treated as data and rejected',init_blob+words(0xffffffff,0xffffffff),expected=421)
        qinit('truncated whole-pair init sequence rejected',init_blob[:-8],expected=424)
        qinit('non-pair init length rejected',init_blob[:-1],expected=420)
        mut=bytearray(init_blob);mut[0]=0x30
        qinit('out-of-range init offset rejected',bytes(mut),expected=423)
        mut=bytearray(init_blob);mut[3]=0x11
        qinit('unaligned init offset rejected',bytes(mut),expected=422)
        mut=bytearray(init_blob);mut[4:8]=words(0xffffffff)
        qinit('sentinel value in init pair rejected',bytes(mut),expected=421)
        mut=bytearray(init_blob);mut[100]^=1
        qinit('single-byte tuning mutation rejected by exact target compare',bytes(mut),expected=426)
        qover('absent override sequence accepted as empty',b'')
        qover('valid bounded override shape generically accepted',words(0x1010,1))
        qover('override terminal sentinel rejected',words(0xffffffff,0xffffffff),expected=431)
        qover('override unaligned offset rejected',words(0x1011,1),expected=432)
        qover('override out-of-range offset rejected',words(0x3000,1),expected=433)
        for label,text,exp in [('secondary disabled accepted','disabled',1),('secondary still enabled rejected','okay',0),('secondary ok rejected','ok',0),('secondary empty rejected','',0)]:
            actual=lib.check_status(text.encode())
            results.append({'case':label,'kind':'status','actual':actual,'expected':exp,'pass':actual==exp})
            assert actual==exp,(label,actual,exp)
    out={'result':'PASS','fixture_count':len(results),'cases':results,'coverage':['old 194','fixed-clock zero arguments','truncated tuple','non-NUL names','secondary still enabled','phandle rebasing','malformed original GCC sleep input','wrong provider','reset mismatch','old 15-entry register table','semantic deletion versus blind truncation','optional TYPEC_STATUS tail','aligned/in-range register offsets','exact init byte sequence','init terminal sentinel','out-of-range/unaligned init and override addresses']}
    (TASK/'fixtures/host-selfcheck.json').write_text(json.dumps(out,indent=2)+'\n')
    print(json.dumps({'result':'PASS','fixtures':len(results)}))
if __name__=='__main__':main()
