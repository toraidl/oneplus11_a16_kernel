#!/usr/bin/env python3
"""Build paired read-only HS-PHY/SMB5 diagnostic arms on tested TLMM baseline."""
from __future__ import annotations
import argparse, difflib, gzip, hashlib, importlib.util, json, os, shutil, struct, subprocess, sys
from pathlib import Path
sys.dont_write_bytecode = True
TASK=Path(__file__).resolve().parents[1]
ROOT=TASK.parents[1]
INPUT=TASK/'source/input'
BASE=INPUT/'mask-baseline'
ADD=INPUT/'additional-modules'
ABI=INPUT/'abi'
BUILD=TASK/'builder'
CLANG=ROOT/'oneplus11_a16/kernel_platform/prebuilts/clang/host/linux-x86/clang-r450784e/bin/clang'
BASE_EXPECTED={
 'usb-cascade-repair.img':'1252592f80763139669056d49983f2a8fd28df03b27fcd96743b5baeac76af74',
 'kernel.Image':'0ff4cfba48ec933b9aa5683a3ccd0240e0f1640ea1cd1c544fc261e29448de0d',
 'dtb-v3e.dtb':'0839955a245bb45e3210814833c818c230b1c372bea2daf37c0fccdd075b40db',
 'cmdline.txt':'91fce6a370f0f8d4cba3a7685c3db05a90fae7554498a9d4e19c3024914b1e27',
 'initramfs-kcap.cpio':'408ba6dd863303be0d91d0f70b139ff1717c463faf0fbf16e3764229072ed31c',
 'kernel-Module.symvers':'b728e000817dc26692a2a6f2dd69fbd8104a47e83cbbcd764f29a23dd79ea90f',
 'peer-Module.symvers':'925ddca2c4bde9d8c9b1e902e74e3119194cc33036a1dfe2164204394b1512ae',
}
ADDED=('rtc-pm8xxx.ko','qcom-vadc-common.ko','qcom-spmi-adc5.ko','qpnp-smb5-main.ko','phy-msm-snps-hs.ko')
FORBIDDEN=('ufs','writer','usb-pd','pdphy','redriver','eud','dwc3','phy-msm-ssusb-qmp','phy-generic')
ALLOWED_PHY_MODULE='phy-msm-snps-hs.ko'

def sha(b:bytes)->str:return hashlib.sha256(b).hexdigest()
def shafile(p:Path)->str:return sha(p.read_bytes())
def parse_newc(data:bytes):
 recs=[]; off=0
 while off+110<=len(data):
  h=data[off:off+110]
  if h[:6]!=b'070701':raise ValueError(f'bad newc magic at {off}')
  f=[int(h[6+i*8:14+i*8],16) for i in range(13)]; size,namesz=f[6],f[11]
  no=off+110; name=data[no:no+namesz-1].decode(); po=(no+namesz+3)&~3; end=po+size; nxt=(end+3)&~3
  if namesz<1 or nxt>len(data):raise ValueError('truncated CPIO record')
  recs.append({'name':name,'fields':f,'payload':data[po:end],'raw':data[off:nxt]}); off=nxt
  if name=='TRAILER!!!':
   if any(data[off:]):raise ValueError('nonzero bytes after CPIO trailer')
   return recs
 raise ValueError('missing CPIO trailer')
def p4(b):return b+b'\0'*((-len(b))%4)
def newc(name,payload,mode=0o100644):
 f=[0,mode,0,0,1,0,len(payload),0,0,0,0,len(name.encode())+1,0]
 return p4(('070701'+''.join(f'{x:08x}' for x in f)).encode()+name.encode()+b'\0')+p4(payload)
def replace(rec,payload):
 f=list(rec['fields']);f[6]=len(payload);h=('070701'+''.join(f'{x:08x}' for x in f)).encode()
 return p4(h+rec['name'].encode()+b'\0')+p4(payload)
def verify_boot(image,kernel,ramdisk_gz,dtb,cmdline):
 if image[:8]!=b'ANDROID!':raise ValueError('invalid boot image magic')
 ksize=struct.unpack_from('<I',image,8)[0];rsize=struct.unpack_from('<I',image,16)[0];page=struct.unpack_from('<I',image,36)[0];ver=struct.unpack_from('<I',image,40)[0];hsize=struct.unpack_from('<I',image,1644)[0];dsize=struct.unpack_from('<I',image,1648)[0]
 if (page,ver,hsize,dsize,ksize,rsize)!=(4096,2,1660,len(dtb),len(kernel),len(ramdisk_gz)):raise ValueError('boot-v2 header/input geometry mismatch')
 ks=page;rs=ks+((ksize+page-1)//page)*page;ds=rs+((rsize+page-1)//page)*page
 if image[ks:ks+ksize]!=kernel or image[rs:rs+rsize]!=ramdisk_gz or image[ds:ds+dsize]!=dtb:raise ValueError('boot-v2 component readback mismatch')
 if image[64:576].split(b'\0',1)[0]+image[608:1632].split(b'\0',1)[0]!=cmdline:raise ValueError('boot-v2 cmdline readback mismatch')
 return {'header_version':ver,'page_size':page,'kernel_bytes':ksize,'ramdisk_bytes':rsize,'dtb_bytes':dsize,'cmdline_bytes':len(cmdline),'component_readback':'PASS'}
def get_helper_block():
 ref=(INPUT/'reference/v3-init-provider-diagnostics.c').read_text()
 start=ref.index('static int byte_contains(');end=ref.index('static void diag(void){',start)
 block=ref[start:end]
 # The historical helper source logged its hard-coded channel reference as if it were a metadata result.
 block=block.replace('FX3DIAG: ADC5-CHANNEL-META name=', 'FX3DIAG: ADC5-CHANNEL-REFERENCE-STATIC name=')
 block=block.replace('required_channels=mid_voltage,usb_in_current,sbux_res,vph_voltage,chg_temp', 'required_channels_reference=mid_voltage,usb_in_current,sbux_res,vph_voltage,chg_temp')
 old='''\tadc=adc5_find(adcdev,sizeof(adcdev));line[0]=0;p=addstr(line,0,sizeof(line),"FX3DIAG: ADC5-LIVE provider_iio_bound=");p=addstr(line,p,sizeof(line),adc?"1":"0");
\tif(adc){'''
 new='''\tadc=adc5_find(adcdev,sizeof(adcdev));line[0]=0;p=addstr(line,0,sizeof(line),"FX3DIAG: ADC5-LIVE provider_iio_bound=");p=addstr(line,p,sizeof(line),adc?"1":"0");
\tp=addfile(line,p,sizeof(line)," smb5_io_channel_names=","/sys/firmware/devicetree/base/soc/qcom,spmi@c440000/qcom,pm8150b@2/qcom,qpnp-smb5/io-channel-names",1);
\tp=addstr(line,p,sizeof(line)," required_channels_reference=mid_voltage,usb_in_current,sbux_res,vph_voltage,chg_temp");
\tif(adc){'''
 if block.count(old)!=1:raise ValueError('ADC live logging insertion anchor is not unique')
 block=block.replace(old,new,1)
 for duplicate in (
  '\n\t\tp=addfile(line,p,sizeof(line)," smb5_io_channel_names=","/sys/firmware/devicetree/base/soc/qcom,spmi@c440000/qcom,pm8150b@2/qcom,qpnp-smb5/io-channel-names",1);',
  '\n\t\tp=addstr(line,p,sizeof(line)," required_channels_reference=mid_voltage,usb_in_current,sbux_res,vph_voltage,chg_temp");',
 ):
  if block.count(duplicate)!=1:raise ValueError('duplicate provider-gated SMB5 channel metadata not found uniquely')
  block=block.replace(duplicate,'',1)
 return block

def build_init(base_source:str, smb5:bool):
 src=base_source
 exact='loadrep_params("/modules/pinctrl-msm.ko", "fx3_diag_skip_direction=-1 fx3_diag_real_direction_first=0 fx3_diag_real_direction_last=1000000 fx3_diag_force_input_first=0 fx3_diag_force_input_last=-1 fx3_diag_skip_range_first=0 fx3_diag_skip_range_last=-1 fx3_diag_trace_direction=1");'
 if src.count(exact)!=1:raise ValueError('tested mask baseline TLMM parameter invocation changed')
 if any(x in src for x in ('fx3_diag_real_direction_last=22','fx3_diag_force_input_first=23','fx3_diag_force_input_last=45')):raise ValueError('stale v30h directional coverage detected')
 if src.count('loadrep("/modules/qcom-spmi-pmic.ko");')!=1 or src.count('loadrep("/modules/pinctrl-kona.ko");')!=1:raise ValueError('baseline module-load anchors changed')
 if src.count('static void diag(void){')!=1 or src.count('\tdiag_spmi();')!=1:raise ValueError('baseline diagnostic anchors changed')
 if src.count('klog("FX3DIAG: init-alive\\n");')!=1:raise ValueError('baseline init marker changed')
 src=src.replace('static void diag(void){', get_helper_block()+r'''
static void diag_tlmm_reserved_ranges_live(void){
 char line[512];int p=0;line[0]=0;
 p=addstr(line,p,sizeof(line),"FX3DIAG: TLMM-RESERVED-RANGES-LIVE source=sysfs gpio-reserved-ranges_hex=");
 p=addfile(line,p,sizeof(line),"","/sys/firmware/devicetree/base/soc/pinctrl@f000000/gpio-reserved-ranges",2);
 if(p<sizeof(line)-2){line[p++]='\n';line[p]=0;}klog(line);
}
static void diag(void){''',1)
 src=src.replace('\tloadrep("/modules/qcom-spmi-pmic.ko");','\tloadrep("/modules/qcom-spmi-pmic.ko");\n\tloadrep("/modules/rtc-pm8xxx.ko");\n\tloadrep("/modules/qcom-vadc-common.ko");\n\tloadrep("/modules/qcom-spmi-adc5.ko");',1)
 src=src.replace('\tdiag_spmi();','\tdiag_spmi();\n\tdiag_tlmm_reserved_ranges_live();\n\tdiag_adc5_nodes();\n\tdiag_rtc_adc();',1)
 src=src.replace('klog("FX3DIAG: init-alive\\n");','klog("FX3DIAG: init-alive\\n");\n\tklog("FX3DIAG: DIAGNOSTIC_ONLY standard-mask baseline; read-only TLMM direction trace; no GPIO direction writes\\n");',1)
 old_phase='klog("FX3ISO: downstream_loads=0 tlmm_load=2 usbpd_pdphy_phy_redriver_eud_dwc3_load=0\\n");'
 new_phase='klog("FX3ISO: phase=validated-base-and-TLMM hsphy_provider_load_follows; usbpd_pdphy_ssphy_generic_phy_redriver_eud_dwc3_loads=0\\n");'
 if src.count(old_phase)!=1:raise ValueError('old downstream module phase marker changed')
 src=src.replace(old_phase,new_phase,1)
 old_smb5='klog("FX3ISO: smb5_driver_load=0\\n");'
 if src.count(old_smb5)!=1:raise ValueError('baseline SMB5 phase marker changed')
 src=src.replace(old_smb5,'klog("FX3ISO: smb5_stage_preload=0\\n");',1)
 hs_helpers=r'''#define SYS_readlinkat 78
static int read_text_value(const char *path,char *out,int cap){
	long fd=sc4(SYS_openat,AT_FDCWD,(long)path,O_RDONLY,0);long n;int i,j=0;
	if(fd<0)return -1;n=sc3(SYS_read,fd,(long)db,255);sc3(SYS_close,fd,0,0);
	if(n<0)return -2;if(n==0)return 0;if(n>255)n=255;
	for(i=0;i<n&&j<cap-1;i++){unsigned char c=(unsigned char)db[i];if(!c)break;if(c=='\n'||c=='\r')continue;if(c>=32&&c<127)out[j++]=c;else out[j++]='?';}
	while(j>0&&out[j-1]==' ')j--;out[j]=0;return j?1:0;
}
static int read_link_value(const char *path,char *out,int cap){
	long n=sc4(SYS_readlinkat,AT_FDCWD,(long)path,(long)out,cap-1);if(n<0)return -1;if(n==0)return 0;if(n>=cap)n=cap-1;out[n]=0;return 1;
}
static void diag_hsphy_live(void){
	char line[1800];int p=0;
	line[0]=0;p=addstr(line,p,sizeof(line),"FX3DIAG: HSPHY-DT-LIVE node=/soc/hsphy@88e3000 compatible=");
	p=addfile(line,p,sizeof(line),"","/sys/firmware/devicetree/base/soc/hsphy@88e3000/compatible",1);
	p=addfile(line,p,sizeof(line)," status=","/sys/firmware/devicetree/base/soc/hsphy@88e3000/status",0);
	p=addfile(line,p,sizeof(line)," reg_hex=","/sys/firmware/devicetree/base/soc/hsphy@88e3000/reg",2);
	p=addfile(line,p,sizeof(line)," clock_names=","/sys/firmware/devicetree/base/soc/hsphy@88e3000/clock-names",1);
	p=addfile(line,p,sizeof(line)," clocks_hex=","/sys/firmware/devicetree/base/soc/hsphy@88e3000/clocks",2);
	p=addfile(line,p,sizeof(line)," reset_names=","/sys/firmware/devicetree/base/soc/hsphy@88e3000/reset-names",1);
	p=addfile(line,p,sizeof(line)," resets_hex=","/sys/firmware/devicetree/base/soc/hsphy@88e3000/resets",2);
	p=addfile(line,p,sizeof(line)," vdd_supply_phandle_hex=","/sys/firmware/devicetree/base/soc/hsphy@88e3000/vdd-supply",2);
	p=addfile(line,p,sizeof(line)," vdda18_supply_phandle_hex=","/sys/firmware/devicetree/base/soc/hsphy@88e3000/vdda18-supply",2);
	p=addfile(line,p,sizeof(line)," vdda33_supply_phandle_hex=","/sys/firmware/devicetree/base/soc/hsphy@88e3000/vdda33-supply",2);
	if(p<sizeof(line)-2){line[p++]='\n';line[p]=0;}klog(line);
	line[0]=0;p=addstr(line,p,sizeof(line),"FX3DIAG: HSPHY-LIVE device=88e3000.hsphy compatible=");
	p=addfile(line,p,sizeof(line),"","/sys/bus/platform/devices/88e3000.hsphy/of_node/compatible",1);
	p=addfile(line,p,sizeof(line)," status=","/sys/bus/platform/devices/88e3000.hsphy/of_node/status",0);
	p=addfile(line,p,sizeof(line)," modalias=","/sys/bus/platform/devices/88e3000.hsphy/modalias",0);
	p=addfile(line,p,sizeof(line)," uevent=","/sys/bus/platform/devices/88e3000.hsphy/uevent",0);
	p=addstr(line,p,sizeof(line)," driver_bound=");p=addstr(line,p,sizeof(line),exists("/sys/bus/platform/devices/88e3000.hsphy/driver")?"1":"0");
	p=addstr(line,p,sizeof(line)," driver_registered=");p=addstr(line,p,sizeof(line),exists("/sys/bus/platform/drivers/msm-usb-hsphy")?"1":"0");
	if(p<sizeof(line)-2){line[p++]='\n';line[p]=0;}klog(line);
}
static void diag_dpdm_regulator(void){
	char dent[4096],path[320],attr[256],link[256],line[1200];long fd;int found=0,scan=1,name_errors=0;
	fd=sc4(SYS_openat,AT_FDCWD,(long)"/sys/class/regulator",O_RDONLY,0);
	if(fd<0){klog("FX3DIAG: HSPHY-DPDM-REG class_scan=OPENFAIL object=UNKNOWN\n");return;}
	for(;;){long n=sc3(SYS_getdents64,fd,(long)dent,sizeof(dent)),pos=0;if(n<0){scan=0;break;}if(n==0)break;
		while(pos+19<n){unsigned short reclen=(unsigned short)((unsigned char)dent[pos+16]|((unsigned char)dent[pos+17]<<8));char *name=dent+pos+19;int i,j=0,rc;
			if(reclen<20||pos+reclen>n){scan=0;break;}
			if(name[0]=='r'&&name[1]=='e'&&name[2]=='g'&&name[3]=='u'&&name[4]=='l'&&name[5]=='a'&&name[6]=='t'&&name[7]=='o'&&name[8]=='r'&&name[9]=='.'){
				while(name[j]&&j<100)j++;path[0]=0;for(i=0;i<j;i++)path[i]=name[i];path[j]=0;
				{char q[320];int k=0;const char *pre="/sys/class/regulator/";while(pre[k]){q[k]=pre[k];k++;}for(i=0;i<j&&k<300;i++)q[k++]=name[i];q[k]=0;
					int x=k;const char *suf="/name";for(i=0;suf[i];i++)q[x++]=suf[i];q[x]=0;rc=read_text_value(q,attr,sizeof(attr));if(rc<0)name_errors++;
					if(rc==1&&attr[0]=='h'&&attr[1]=='s'&&attr[2]=='p'&&attr[3]=='h'&&attr[4]=='y'&&attr[5]=='@'&&attr[6]=='8'&&attr[7]=='8'&&attr[8]=='e'&&attr[9]=='3'&&attr[10]=='0'&&attr[11]=='0'&&attr[12]=='0'){
						found=1;line[0]=0;int p=0;p=addstr(line,p,sizeof(line),"FX3DIAG: HSPHY-DPDM-REG class_scan=OK object=");p=addstr(line,p,sizeof(line),path);p=addstr(line,p,sizeof(line)," name=");p=addstr(line,p,sizeof(line),attr);p=addstr(line,p,sizeof(line)," name_read=OK of_node=");
						{int z=k;const char *s="/of_node";for(i=0;s[i];i++)q[z++]=s[i];q[z]=0;}x=read_link_value(q,link,sizeof(link));if(x==1)p=addstr(line,p,sizeof(line),link);else p=addstr(line,p,sizeof(line),x==0?"<empty>":"<readlink-fail>");p=addstr(line,p,sizeof(line),x==1?" of_node_read=OK":" of_node_read=FAIL");
						{int z=k;const char *s="/device";for(i=0;s[i];i++)q[z++]=s[i];q[z]=0;}x=read_link_value(q,link,sizeof(link));p=addstr(line,p,sizeof(line)," parent_device=");if(x==1)p=addstr(line,p,sizeof(line),link);else p=addstr(line,p,sizeof(line),x==0?"<empty>":"<readlink-fail>");p=addstr(line,p,sizeof(line),x==1?" parent_read=OK":" parent_read=FAIL");
						p=addstr(line,p,sizeof(line)," parent_driver_bound=");p=addstr(line,p,sizeof(line),exists("/sys/bus/platform/devices/88e3000.hsphy/driver")?"1":"0");if(p<sizeof(line)-2){line[p++]='\n';line[p]=0;}klog(line);
					}
				}
			}
			pos+=reclen;
		}
		if(!scan)break;
	}
	sc3(SYS_close,fd,0,0);
	if(!found){if(!scan)klog("FX3DIAG: HSPHY-DPDM-REG class_scan=READFAIL object=UNKNOWN\n");else if(name_errors)klog("FX3DIAG: HSPHY-DPDM-REG class_scan=OK object=UNKNOWN name_read=FAIL\n");else klog("FX3DIAG: HSPHY-DPDM-REG class_scan=OK object=NOT-FOUND name_read=OK no_match=1\n");}
}
'''
 if src.count('static void diag(void){')!=1:raise ValueError('diag insertion anchor changed')
 src=src.replace('static void diag(void){',hs_helpers+'\nstatic void diag(void){',1)
 deferred_old='''\t\t\tif(n>0){
\t\t\t\tdb[n]=0;
\t\t\t\tklog("FX3DIAG: deferred-list:\\n");
\t\t\t\tklog(db);
\t\t\t\tklog("\\n");
\t\t\t}else klog("FX3DIAG: deferred empty\\n");
\t\t}else klog("FX3DIAG: no devices_deferred\\n");'''
 deferred_new='''\t\t\tif(n>0){
\t\t\t\tdb[n]=0;
\t\t\t\tklog("FX3DIAG: deferred-list status=DATA\\n");
\t\t\t\tklog(db);
\t\t\t\tklog("\\n");
\t\t\t}else if(n==0)klog("FX3DIAG: deferred-list status=EMPTY\\n");
\t\t\telse klog("FX3DIAG: deferred-list status=READFAIL\\n");
\t\t}else klog("FX3DIAG: deferred-list status=OPENFAIL\\n");'''
 if src.count(deferred_old)!=1:raise ValueError('deferred-list diagnostic anchor changed')
 src=src.replace(deferred_old,deferred_new,1)
 old_end='\tklog("FX3DIAG: end\\n");'
 if src.count(old_end)!=1:raise ValueError('diag end marker changed')
 src=src.replace(old_end,'\tdiag_hsphy_live();\n\tdiag_dpdm_regulator();\n'+old_end,1)
 anchor='\tloadrep("/modules/pinctrl-kona.ko");'
 tail='''\n\t/* Bounded RTC/ADC and TLMM settle, then register the HS-PHY supplier. */
\t{int retry;char rp[512],ap[512];for(retry=0;retry<12;retry++){if(rtc_alarmtimer_selected(rp,sizeof(rp))&&adc5_find(ap,sizeof(ap)))break;nsleep(1);}}
\tloadrep("/modules/phy-msm-snps-hs.ko");
\t/* Wait at most 12 seconds for HS-PHY probe and deferred supplier retries. */
\t{int retry,bound=0;for(retry=0;retry<12;retry++){if(exists("/sys/bus/platform/devices/88e3000.hsphy/driver")){bound=1;break;}nsleep(1);}if(bound)klog("FX3DIAG: HSPHY-WAIT result=BOUND wait_limit_s=12\\n");else klog("FX3DIAG: HSPHY-WAIT result=TIMEOUT wait_limit_s=12\\n");}
'''
 if smb5: tail+='\tloadrep("/modules/qpnp-smb5-main.ko");'
 else: tail+='\tklog("FX3DIAG: PROVIDER_ONLY smb5_load=0\\n");'
 if src.count(anchor)!=1:raise ValueError('Kona load anchor changed')
 src=src.replace(anchor,anchor+tail,1)
 if not smb5 and 'loadrep("/modules/qpnp-smb5-main.ko");' in src:raise ValueError('provider-only arm unexpectedly loads SMB5')
 if smb5 and src.count('loadrep("/modules/qpnp-smb5-main.ko");')!=1:raise ValueError('SMB5 arm must have exactly one consumer module load')
 return src

def get_auditor():
 original=(TASK/'source/tools/audit_module_abi.original.py').read_text()
 old='with tempfile.TemporaryDirectory(prefix="fx3-module-abi-") as temp_dir:'
 new='with tempfile.TemporaryDirectory(prefix="fx3-module-abi-", dir=Path(__file__).resolve().parent / ".audit-tmp") as temp_dir:'
 if original.count(old)!=1:raise ValueError('ABI auditor scratch rule changed')
 (BUILD/'.audit-tmp').mkdir(parents=True,exist_ok=True)
 path=BUILD/'audit_module_abi.py';path.write_text(original.replace(old,new))
 spec=importlib.util.spec_from_file_location('audit_module_abi',path);mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod);return mod

def modules_dep(modules):
 names={Path(n).name for n in modules};lines=[];report={};tmp=BUILD/'.modinfo'
 if tmp.exists():shutil.rmtree(tmp)
 tmp.mkdir(parents=True)
 for name,data in sorted(modules.items()):
  p=tmp/Path(name).name;p.write_bytes(data)
  r=subprocess.run(['modinfo','-F','depends',str(p)],capture_output=True,text=True)
  if r.returncode:raise RuntimeError(f'modinfo failed for {name}: {r.stderr.strip()}')
  deps=[x.strip()+'.ko' for x in r.stdout.strip().split(',') if x.strip()]
  missing=sorted(set(deps)-names)
  if missing:raise ValueError(f'{name} requires missing modules {missing}')
  paths=['modules/'+d for d in deps];lines.append(name+':'+((' '+' '.join(paths)) if paths else '')+'\n');report[name]={'modinfo_depends':deps,'resolved_paths':paths}
 shutil.rmtree(tmp)
 return ''.join(lines).encode(),report

def manifest(directory):
 rows=[]
 for p in sorted(x for x in directory.rglob('*') if x.is_file() and x.name!='SHA256SUMS.txt'):
  rows.append(f'{shafile(p)}  {p.relative_to(directory)}')
 (directory/'SHA256SUMS.txt').write_text('\n'.join(rows)+'\n')
 return rows

def build_arm(name,smb5,force=False):
 out=TASK/'candidates'/name
 if out.exists() and any(out.iterdir()):
  if not force:raise SystemExit(f'output exists; use --force: {out}')
  shutil.rmtree(out)
 out.mkdir(parents=True,exist_ok=True)
 base_cpio=(BASE/'initramfs-kcap.cpio').read_bytes();records=parse_newc(base_cpio);rmap={r['name']:r for r in records}
 if len(rmap)!=len(records):raise ValueError('duplicate CPIO names')
 base_source=(BASE/'init_kexecfull.c').read_text();updated=build_init(base_source,smb5)
 compiler=subprocess.run([str(CLANG),'--version'],capture_output=True,text=True,check=True).stdout.splitlines()[0]
 initc=out/'init_kexecfull.c';initc.write_text(updated);initbin=out/'init_kexecfull'
 cmd=[str(CLANG),'--target=aarch64-linux-gnu','-fuse-ld=lld','-nostdlib','-static','-fno-pie','-fno-builtin','-Wl,-e,_start','-Wl,--build-id=none','-O2','-o',str(initbin),str(initc)]
 tmp=BUILD/'.tmp';tmp.mkdir(exist_ok=True);env=os.environ.copy();env['TMPDIR']=str(tmp)
 subprocess.run(cmd,check=True,cwd=TASK,env=env)
 (out/'init-compile-command.txt').write_text(' '.join(cmd)+'\n')
 (out/'init_kexecfull.patch').write_text('\n'.join(difflib.unified_diff(base_source.splitlines(),updated.splitlines(),fromfile='mask-baseline/init_kexecfull.c',tofile=f'{name}/init_kexecfull.c',lineterm=''))+'\n')
 modules={r['name']:r['payload'] for r in records if r['name'].startswith('modules/') and r['name'].endswith('.ko')}
 add_src={n:(ADD/'qpnp-smb5-main.original.ko' if n=='qpnp-smb5-main.ko' else ADD/n) for n in ADDED}
 # Patch only the reviewed fixed-width SMB5 compatible match field.
 patch_path=TASK/'source/tools/patch_qpnp_smb5_match.py';spec=importlib.util.spec_from_file_location('smb5match',patch_path);patcher=importlib.util.module_from_spec(spec);spec.loader.exec_module(patcher)
 original_smb5=add_src['qpnp-smb5-main.ko'].read_bytes();patched,offset=patcher.patch(original_smb5)
 (out/'qpnp-smb5-main.patched.ko').write_bytes(patched);add_src['qpnp-smb5-main.ko']=None
 for n,p in add_src.items():
  key='modules/'+n
  if key in rmap:raise ValueError(f'addition already in CPIO: {key}')
  modules['modules/'+n]=patched if n=='qpnp-smb5-main.ko' else p.read_bytes()
 dep,dep_report=modules_dep(modules);replacements={'init':initbin.read_bytes()};additions={}
 if 'modules/modules.dep' in rmap:replacements['modules/modules.dep']=dep
 else:additions['modules/modules.dep']=dep
 for n in ADDED:additions['modules/'+n]=modules['modules/'+n]
 parts=[]
 for r in records:
  if r['name']=='TRAILER!!!':
   for n,p in additions.items():parts.append(newc(n,p))
   parts.append(r['raw'])
  elif r['name'] in replacements:parts.append(replace(r,replacements[r['name']]))
  else:parts.append(r['raw'])
 raw=b''.join(parts);gz=gzip.compress(raw,compresslevel=9,mtime=0)
 (out/'initramfs-kcap.cpio').write_bytes(raw);(out/'initramfs-kcap.cpio.gz').write_bytes(gz)
 nr=parse_newc(raw);nmap={r['name']:r for r in nr}
 if len(nmap)-1!=len(rmap)-1+len(additions):raise ValueError('CPIO entry count mismatch')
 rows=[]
 for key in sorted(set(rmap)|set(nmap)):
  a=rmap.get(key);b=nmap.get(key);p0=a['payload'] if a else None;p1=b['payload'] if b else None
  status='ADDED' if a is None else 'REMOVED' if b is None else 'UNCHANGED' if p0==p1 and a['fields']==b['fields'] else 'CHANGED'
  rows.append({'path':key,'status':status,'baseline_payload_sha256':sha(p0) if p0 is not None else None,'candidate_payload_sha256':sha(p1) if p1 is not None else None,'baseline_size':len(p0) if p0 is not None else None,'candidate_size':len(p1) if p1 is not None else None,'baseline_newc_fields':a['fields'] if a else None,'candidate_newc_fields':b['fields'] if b else None,'metadata_changed':bool(a and b and a['fields']!=b['fields'])})
 actual_changed={x['path'] for x in rows if x['status']=='CHANGED'};actual_added={x['path'] for x in rows if x['status']=='ADDED'}
 expected_changed={'init'}|({'modules/modules.dep'} if 'modules/modules.dep' in rmap else set())
 expected_added=set(additions)
 if actual_changed!=expected_changed or actual_added!=expected_added or any(x['status']=='REMOVED' for x in rows):raise ValueError(f'unexpected baseline CPIO delta: changed={actual_changed} added={actual_added}')
 (out/'cpio-entry-diff.json').write_text(json.dumps(rows,indent=2,sort_keys=True)+'\n')
 (out/'cpio-entry-diff.txt').write_text('Provenance: tested standard-mask CPIO to candidate; includes payload SHA-256, size, all 13 newc fields and metadata-change flag.\n'+f'baseline_entries={len(rmap)-1} candidate_entries={len(nmap)-1}\nchanged={sorted(actual_changed)} added={sorted(actual_added)}\n'+'\n'.join(f"{x['status']:9} {x['path']} payload={x['baseline_payload_sha256']} -> {x['candidate_payload_sha256']} metadata_changed={x['metadata_changed']}" for x in rows)+'\n')
 count=sum(1 for n in nmap if n.startswith('modules/') and n.endswith('.ko'))
 if count!=29:raise ValueError(f'expected 29 packaged modules; found {count}')
 phy_modules=sorted(Path(n).name for n in nmap if n.startswith('modules/') and n.endswith('.ko') and 'phy' in Path(n).name.lower())
 if phy_modules!=[ALLOWED_PHY_MODULE]:raise ValueError(f'PHY allowlist violation: {phy_modules}')
 for modname in ('qcom-pdc.ko','pinctrl-msm.ko','pinctrl-kona.ko'):
  key='modules/'+modname
  if key not in nmap or nmap[key]['payload']!=rmap[key]['payload']:raise ValueError(f'{key} changed from mask baseline')
 for key in ('rkernel','rinitrd'):
  if nmap[key]['payload']!=rmap[key]['payload']:raise ValueError(f'{key} reader payload changed')
 lowered='\n'.join(updated.splitlines()).lower()
 for line in updated.splitlines():
  if 'loadrep(' in line or 'loadrep_params(' in line:
   if any(x in line.lower() for x in FORBIDDEN):raise ValueError('forbidden descendant module load reference: '+line.strip())
 if smb5 and updated.count('loadrep("/modules/qpnp-smb5-main.ko");')!=1:raise ValueError('SMB5 should be loaded once')
 if updated.count('loadrep("/modules/phy-msm-snps-hs.ko");')!=1:raise ValueError('HS-PHY provider should be loaded exactly once')
 if any(x in lowered for x in ('/modules/phy-generic.ko','/modules/phy-msm-ssusb-qmp.ko','/modules/usb-pd', '/modules/qpnp-eud')):raise ValueError('forbidden USB descendant module path present')
 if not smb5 and 'PROVIDER_ONLY smb5_load=0' not in updated:raise ValueError('missing provider-only explicit marker')
 auditmod=get_auditor();packmods={n:r['payload'] for n,r in nmap.items() if n.startswith('modules/') and n.endswith('.ko')}
 audit=auditmod.audit_module_versions(packmods,ABI/'kernel-Module.symvers',ABI/'peer-Module.symvers',BASE_EXPECTED['kernel.Image'])
 (out/'module-abi-audit.json').write_text(json.dumps(audit,indent=2,sort_keys=True)+'\n')
 if not audit.get('all_import_crcs_match') or audit.get('mismatches') or audit.get('untracked_imports'):raise ValueError('package-derived ABI audit failed')
 hsrow=next((x for x in audit.get('modules',[]) if x.get('module')=='modules/phy-msm-snps-hs.ko'),None)
 if not hsrow or hsrow.get('mismatches') or hsrow.get('untracked'):raise ValueError('HS-PHY exact-image ABI row missing or not clean')
 (out/'modules.dep').write_bytes(dep)
 (out/'module-dependencies.json').write_text(json.dumps({'source':'modinfo over every actual module payload in final CPIO','module_count':count,'entries':dep_report,'module_load_gates':{'arm_a_hsphy_provider_only':['rtc-pm8xxx.ko','qcom-vadc-common.ko','qcom-spmi-adc5.ko','phy-msm-snps-hs.ko','explicit PROVIDER_ONLY marker; no SMB5 load'],'arm_b_hsphy_then_smb5':['rtc-pm8xxx.ko','qcom-vadc-common.ko','qcom-spmi-adc5.ko','phy-msm-snps-hs.ko','one qpnp-smb5-main.ko load']},'allowed_phy_module_only':ALLOWED_PHY_MODULE,'forbidden_module_families_absent':list(FORBIDDEN)},indent=2,sort_keys=True)+'\n')
 cmdline=(BASE/'cmdline.txt').read_bytes().rstrip(b'\n');kernel=(BASE/'kernel.Image').read_bytes();dtb=(BASE/'dtb-v3e.dtb').read_bytes()
 for component_name,data in [('kernel.Image',kernel),('dtb-v3e.dtb',dtb)]:shutil.copy2(BASE/component_name,out/component_name)
 shutil.copy2(BASE/'cmdline.txt',out/'cmdline.txt');shutil.copy2(TASK/'source/input/mask-baseline/pack_boot.py',out/'pack_boot.py')
 img=out/'usb-cascade-repair.img';subprocess.run([sys.executable,str(out/'pack_boot.py'),str(img),str(BASE/'kernel.Image'),str(out/'initramfs-kcap.cpio.gz'),str(BASE/'dtb-v3e.dtb'),cmdline.decode('ascii')],check=True,cwd=TASK)
 br=verify_boot(img.read_bytes(),kernel,gz,dtb,cmdline);(out/'bootv2-readback.json').write_text(json.dumps(br,indent=2,sort_keys=True)+'\n')
 (out/'smb5-match-patch.json').write_text(json.dumps({'original_sha256':sha(original_smb5),'patched_sha256':sha(patched),'patched_field_file_offset':f'0x{offset:x}','added_compatible':'qcom,qpnp-smb5','other_module_bytes_changed':'none outside reviewed fixed-width compatible field'},indent=2)+'\n')
 (out/'build-provenance.json').write_text(json.dumps({'candidate':'DIAGNOSTIC_ONLY; '+('HS-PHY supplier followed by one SMB5 load' if smb5 else 'HS-PHY provider only; no SMB5 load'),'baseline':'device-tested iio-gate-fix-20261129 provider/consumer inputs; frozen exact input tree under source/input/mask-baseline','baseline_image_sha256':BASE_EXPECTED['usb-cascade-repair.img'],'baseline_cpio_sha256':BASE_EXPECTED['initramfs-kcap.cpio'],'clang_version':compiler,'init_compile_command':cmd,'kernel_sha256':sha(kernel),'dtb_sha256':sha(dtb),'cmdline_sha256':sha(cmdline),'newc_count':count,'imports':audit['total_imports'],'module_layout_crc':audit['module_layout_crc'],'tlmm_parameters_exact_from_tested_mask_init':'fx3_diag_skip_direction=-1 fx3_diag_real_direction_first=0 fx3_diag_real_direction_last=1000000 fx3_diag_force_input_first=0 fx3_diag_force_input_last=-1 fx3_diag_skip_range_first=0 fx3_diag_skip_range_last=-1 fx3_diag_trace_direction=1','TLMM_actions':'read-only diagnostics; runtime gpio-reserved-ranges read through sysfs; no direction writes','added_payloads':list(ADDED),'forbidden_descendants_absent':['UFS','writer','USB-PD','PDPHY','SS PHY','generic PHY','redriver','EUD','DWC3 descendants'],'allowed_phy_module_only':ALLOWED_PHY_MODULE,'runtime_gate':'HS-PHY bind and DPDM regulator class object are observed separately from finit_module rc; no USB PHY init or UDC pass inferred','prior_smb5_capture_sha256':'67395466e1bc52892c2b2e4e59cdf45056fddb37c367d320410d80f22eed00ff'},indent=2,sort_keys=True)+'\n')
 manifest(out)
 return {'name':name,'image_sha256':shafile(img),'cpio_sha256':shafile(out/'initramfs-kcap.cpio'),'gzip_sha256':shafile(out/'initramfs-kcap.cpio.gz'),'bootv2':br,'module_count':count,'imports':audit['total_imports'],'changed':[x['path'] for x in rows if x['status']=='CHANGED'],'added':[x['path'] for x in rows if x['status']=='ADDED']}

def main():
 ap=argparse.ArgumentParser();ap.add_argument('--force',action='store_true');args=ap.parse_args()
 for name,want in BASE_EXPECTED.items():
  p=(BASE/name) if name not in ('kernel-Module.symvers','peer-Module.symvers') else (ABI/name)
  if shafile(p)!=want:raise SystemExit(f'frozen input hash mismatch: {p}')
 if shafile(BASE/'usb-cascade-repair.img')!=BASE_EXPECTED['usb-cascade-repair.img']:raise SystemExit('mask baseline image hash mismatch')
 if not CLANG.is_file():raise SystemExit(f'missing pinned clang: {CLANG}')
 results=[build_arm('arm-b-hsphy-then-smb5',True,args.force),build_arm('arm-a-hsphy-provider-only',False,args.force)]
 report={'baselines':{'tested_standard_mask_image_sha256':BASE_EXPECTED['usb-cascade-repair.img'],'previous_v3_smb5_image_sha256':'42272cc9c6f24b1894229badf4992cc55cb7eec31dd9ca558e764bf8e0caa9a8','previous_v3_provider_only_image_sha256':'cf2841e74cfd976c5295bd8d028e5da8e146145422edb9e6740522f66f2e8149','kernel_sha256':BASE_EXPECTED['kernel.Image'],'mask_dtb_sha256':BASE_EXPECTED['dtb-v3e.dtb'],'cmdline_sha256':BASE_EXPECTED['cmdline.txt']},'arms':results,'stock_dtbo_merge_readback':json.loads((BASE/'dtbo-merge-evidence.json').read_text()),'notes':['The mask base DTB was re-read from the packed boot-v2 image and verified by SHA.','Stock DTBO entry 0 merge evidence is frozen and reports gpio-reserved-ranges cells [28,4,40,4] retained.','The live TLMM reserved-range log reads the property from sysfs; it does not print the static list as runtime evidence.','No device command was executed.']}
 (TASK/'report/candidate-pair-audit.json').write_text(json.dumps(report,indent=2,sort_keys=True)+'\n')
 # Paired CPIO audit: arms must differ only in init.
 a=parse_newc((TASK/'candidates/arm-b-hsphy-then-smb5/initramfs-kcap.cpio').read_bytes());b=parse_newc((TASK/'candidates/arm-a-hsphy-provider-only/initramfs-kcap.cpio').read_bytes());am={x['name']:x for x in a};bm={x['name']:x for x in b}
 if set(am)!=set(bm):raise ValueError('paired CPIO entry sets differ')
 pair=[n for n in sorted(am) if am[n]['payload']!=bm[n]['payload'] or am[n]['fields']!=bm[n]['fields']]
 if pair!=['init']:raise ValueError(f'paired CPIO must differ only in init; got {pair}')
 if shafile(TASK/'candidates/arm-b-hsphy-then-smb5/kernel.Image')!=shafile(TASK/'candidates/arm-a-hsphy-provider-only/kernel.Image') or shafile(TASK/'candidates/arm-b-hsphy-then-smb5/dtb-v3e.dtb')!=shafile(TASK/'candidates/arm-a-hsphy-provider-only/dtb-v3e.dtb') or shafile(TASK/'candidates/arm-b-hsphy-then-smb5/cmdline.txt')!=shafile(TASK/'candidates/arm-a-hsphy-provider-only/cmdline.txt'):raise ValueError('paired boot components diverged')
 by_name={x['name']:x for x in results}
 pair_report={'paired_cpio_difference':'PASS: only init payload differs; newc metadata identical','paired_changed_entries':pair,'entry_count':len(am)-1,'arm_a_hsphy_provider_only_image_sha256':by_name['arm-a-hsphy-provider-only']['image_sha256'],'arm_b_hsphy_then_smb5_image_sha256':by_name['arm-b-hsphy-then-smb5']['image_sha256'],'kernel_dtb_cmdline':'byte-identical to tested mask baseline in both arms'}
 (TASK/'report/paired-diff.json').write_text(json.dumps(pair_report,indent=2,sort_keys=True)+'\n')
 for d in (TASK/'candidates/arm-b-hsphy-then-smb5',TASK/'candidates/arm-a-hsphy-provider-only'):manifest(d)
 print(json.dumps({'arms':results,'pair':pair_report},indent=2))
if __name__=='__main__':main()
