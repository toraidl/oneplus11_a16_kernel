#!/usr/bin/env python3
"""Build the single offline USB-PD/PDPHY candidate from the accepted 29-module image."""
import difflib, gzip, hashlib, importlib.util, json, os, shutil, struct, subprocess, sys
from pathlib import Path

TASK = Path(__file__).resolve().parents[1]
ROOT = TASK.parents[1]
BASE = ROOT / "fx3_device_analysis/hsphy-dpdm-smb5-20261129/candidates/arm-b-hsphy-then-smb5"
BASE_SHA = "cbc34c9402d48676eeaf933ce65290caf3d6c9599c533b8b605d1a60c3042451"
KIMAGE = "0ff4cfba48ec933b9aa5683a3ccd0240e0f1640ea1cd1c544fc261e29448de0d"
DTB = "0839955a245bb45e3210814833c818c230b1c372bea2daf37c0fccdd075b40db"
CMDLINE = "91fce6a370f0f8d4cba3a7685c3db05a90fae7554498a9d4e19c3024914b1e27"
KSV = "b728e000817dc26692a2a6f2dd69fbd8104a47e83cbbcd764f29a23dd79ea90f"
PSV = "925ddca2c4bde9d8c9b1e902e74e3119194cc33036a1dfe2164204394b1512ae"
CLANG = ROOT / "oneplus11_a16/kernel_platform/prebuilts/clang/host/linux-x86/clang-r450784e/bin/clang"
DIST = ROOT / "oneplus11_a16/kernel_platform/out/kona-thinlto/dist"
ABI_DIR = ROOT / "fx3_device_analysis/hsphy-dpdm-smb5-20261129/source/input/abi"
OUT = TASK / "candidate"

def sha(b): return hashlib.sha256(b).hexdigest()
def shaf(p): return sha(Path(p).read_bytes())
def p4(b): return b + b"\0" * (-len(b) % 4)

def parse_newc(data):
    rows, off = [], 0
    while off + 110 <= len(data):
        h = data[off:off+110]
        if h[:6] != b"070701": raise ValueError(f"bad newc magic at {off}")
        fields = [int(h[6+i*8:14+i*8], 16) for i in range(13)]
        size, namesz = fields[6], fields[11]
        no = off + 110
        name = data[no:no+namesz-1].decode()
        po = (no + namesz + 3) & ~3
        end = po + size
        nxt = (end + 3) & ~3
        if namesz < 1 or nxt > len(data): raise ValueError("truncated CPIO")
        rows.append({"name":name,"fields":fields,"payload":data[po:end],"raw":data[off:nxt]})
        off = nxt
        if name == "TRAILER!!!":
            if any(data[off:]): raise ValueError("nonzero tail after CPIO")
            return rows
    raise ValueError("missing trailer")

def newc(name, payload, mode=0o100644):
    f=[0,mode,0,0,1,0,len(payload),0,0,0,0,len(name.encode())+1,0]
    h=("070701"+"".join(f"{x:08x}" for x in f)).encode()
    return p4(h+name.encode()+b"\0")+p4(payload)

def replace(row, payload):
    f=list(row["fields"]); f[6]=len(payload)
    return p4(("070701"+"".join(f"{x:08x}" for x in f)).encode()+row["name"].encode()+b"\0")+p4(payload)

def modinfo(path, field):
    return subprocess.run(["modinfo","-F",field,str(path)],check=True,capture_output=True,text=True).stdout.strip()

def main():
    if shaf(BASE/"usb-cascade-repair.img") != BASE_SHA: raise SystemExit("tested baseline image digest mismatch")
    for name,want in (("kernel.Image",KIMAGE),("dtb-v3e.dtb",DTB),("cmdline.txt",CMDLINE)):
        if shaf(BASE/name) != want: raise SystemExit(f"fixed baseline component mismatch: {name}")
    if OUT.exists(): raise SystemExit(f"refusing to overwrite candidate directory: {OUT}")
    OUT.mkdir(parents=True)
    (TASK/"builder").mkdir(parents=True,exist_ok=True)
    rows=parse_newc((BASE/"initramfs-kcap.cpio").read_bytes())
    rmap={r["name"]:r for r in rows}
    if sum(1 for k in rmap if k.startswith("modules/") and k.endswith(".ko")) != 29: raise ValueError("expected actual 29-module baseline")
    source=(BASE/"init_kexecfull.c").read_text()
    load_anchor='\tloadrep("/modules/qpnp-smb5-main.ko");'
    if source.count(load_anchor)!=1: raise ValueError("SMB5 load anchor mismatch")
    extra=r'''\n\t/* Preserve the proven HS-PHY then SMB5 order; wait for SMB5 provider binding. */
\t{int retry,bound=0;for(retry=0;retry<12;retry++){if(exists("/sys/bus/platform/devices/c440000.qcom,spmi:qcom,pm8150b@2:qcom,qpnp-smb5/driver")){bound=1;break;}nsleep(1);}if(bound)klog("FX3DIAG: SMB5-WAIT result=BOUND wait_limit_s=12\\n");else klog("FX3DIAG: SMB5-WAIT result=TIMEOUT wait_limit_s=12\\n");}
\t/* usbpd registers the USB-PD class; qpnp-pdphy then creates its child. */
\tloadrep("/modules/usbpd.ko");
\t{int retry,ready=0;for(retry=0;retry<4;retry++){if(exists("/sys/class/usbpd")){ready=1;break;}nsleep(1);}if(ready)klog("FX3DIAG: USBPD-CLASS-CORE result=REGISTERED wait_limit_s=4\\n");else klog("FX3DIAG: USBPD-CLASS-CORE result=NOT-REGISTERED wait_limit_s=4\\n");}
\tloadrep("/modules/qpnp-pdphy.ko");
\t{int retry,bound=0;for(retry=0;retry<12;retry++){if(exists("/sys/bus/platform/devices/c440000.qcom,spmi:qcom,pm8150b@2:qcom,usb-pdphy@1700/driver")){bound=1;break;}nsleep(1);}if(bound)klog("FX3DIAG: PDPHY-WAIT result=BOUND wait_limit_s=12\\n");else klog("FX3DIAG: PDPHY-WAIT result=TIMEOUT wait_limit_s=12\\n");}
'''
    extra = extra[2:].replace("\\t", "\t").replace("\\\\n", "\\n")
    source=source.replace(load_anchor,load_anchor+extra,1)
    diagnostic=r'''static void diag_pdphy_live(void){
 char line[1800];int p=0;
 line[0]=0;p=addstr(line,0,sizeof(line),"FX3DIAG: PDPHY-DT-LIVE path=/soc/qcom,spmi@c440000/qcom,pm8150b@2/qcom,usb-pdphy@1700 compatible=");
 p=addfile(line,p,sizeof(line),"","/sys/firmware/devicetree/base/soc/qcom,spmi@c440000/qcom,pm8150b@2/qcom,usb-pdphy@1700/compatible",1);
 p=addfile(line,p,sizeof(line)," status=","/sys/firmware/devicetree/base/soc/qcom,spmi@c440000/qcom,pm8150b@2/qcom,usb-pdphy@1700/status",0);
 p=addfile(line,p,sizeof(line)," reg_hex=","/sys/firmware/devicetree/base/soc/qcom,spmi@c440000/qcom,pm8150b@2/qcom,usb-pdphy@1700/reg",2);
 p=addfile(line,p,sizeof(line)," vdd_pdphy_ref_hex=","/sys/firmware/devicetree/base/soc/qcom,spmi@c440000/qcom,pm8150b@2/qcom,usb-pdphy@1700/vdd-pdphy-supply",2);
 p=addfile(line,p,sizeof(line)," vbus_ref_hex=","/sys/firmware/devicetree/base/soc/qcom,spmi@c440000/qcom,pm8150b@2/qcom,usb-pdphy@1700/vbus-supply",2);
 p=addfile(line,p,sizeof(line)," vconn_ref_hex=","/sys/firmware/devicetree/base/soc/qcom,spmi@c440000/qcom,pm8150b@2/qcom,usb-pdphy@1700/vconn-supply",2);
 p=addfile(line,p,sizeof(line)," irq_names=","/sys/firmware/devicetree/base/soc/qcom,spmi@c440000/qcom,pm8150b@2/qcom,usb-pdphy@1700/interrupt-names",1);
 if(p<sizeof(line)-2){line[p++]='\\n';line[p]=0;}klog(line);
 line[0]=0;p=addstr(line,0,sizeof(line),"FX3DIAG: PDPHY-DEVICE-LIVE device=c440000.qcom,spmi:qcom,pm8150b@2:qcom,usb-pdphy@1700 compatible=");
 p=addfile(line,p,sizeof(line),"","/sys/bus/platform/devices/c440000.qcom,spmi:qcom,pm8150b@2:qcom,usb-pdphy@1700/of_node/compatible",1);
 p=addfile(line,p,sizeof(line)," modalias=","/sys/bus/platform/devices/c440000.qcom,spmi:qcom,pm8150b@2:qcom,usb-pdphy@1700/modalias",0);
 p=addfile(line,p,sizeof(line)," uevent=","/sys/bus/platform/devices/c440000.qcom,spmi:qcom,pm8150b@2:qcom,usb-pdphy@1700/uevent",0);
 p=addstr(line,p,sizeof(line)," driver_bound=");p=addstr(line,p,sizeof(line),exists("/sys/bus/platform/devices/c440000.qcom,spmi:qcom,pm8150b@2:qcom,usb-pdphy@1700/driver")?"1":"0");
 p=addstr(line,p,sizeof(line)," driver_registered=");p=addstr(line,p,sizeof(line),exists("/sys/bus/platform/drivers/qpnp-pdphy")?"1":"0");
 if(p<sizeof(line)-2){line[p++]='\\n';line[p]=0;}klog(line);
}
static int token_eq(const char *s,int n,const char *t){int i=0;while(t[i]&&i<n&&s[i]==t[i])i++;return !t[i]&&i==n;}
static void diag_pdphy_irq_actions(void){
 static const char *want[]={"sig-tx","sig-rx","msg-tx","msg-rx","msg-tx-failed","msg-tx-discarded","msg-rx-discarded"};
 char buf[16384],line[512];long fd=sc4(SYS_openat,AT_FDCWD,(long)"/proc/interrupts",O_RDONLY,0);int seen[7]={0},i,n,j,start,len,found=0;
 if(fd<0){klog("FX3DIAG: PDPHY-IRQ-ACTIONS source=/proc/interrupts status=OPENFAIL\\n");return;}
 long got=sc3(SYS_read,fd,(long)buf,sizeof(buf));sc3(SYS_close,fd,0,0);
 if(got<0){klog("FX3DIAG: PDPHY-IRQ-ACTIONS source=/proc/interrupts status=READFAIL\\n");return;}
 n=(int)got;start=0;while(start<n){j=start;while(j<n&&buf[j]!='\\n')j++;len=j-start;for(i=0;i<7;i++){
  int k=start,hit=0;while(k<j){while(k<j&&(buf[k]==' '||buf[k]=='\\t'||buf[k]==':'))k++;int a=k;while(k<j&&buf[k]!=' '&&buf[k]!='\\t'&&buf[k]!=':'&&buf[k]!='\\r')k++;if(token_eq(buf+a,k-a,want[i])){hit=1;break;}}
  if(hit){seen[i]++;found=1;int take=len<(int)sizeof(line)-1?len:(int)sizeof(line)-1;for(k=0;k<take;k++)line[k]=buf[start+k];line[take]=0;klog("FX3DIAG: PDPHY-IRQ-ACTION ");klog(line);klog("\\n");}
 }start=j+1;}
 for(i=0;i<7;i++){char nb[24];num2str(seen[i],nb);klog("FX3DIAG: PDPHY-IRQ-COUNT action=");klog(want[i]);klog(" count=");klog(nb);klog("\\n");}
 if(n==(int)sizeof(buf))klog("FX3DIAG: PDPHY-IRQ-ACTIONS truncated=1 limit_bytes=16384\\n");else if(!found)klog("FX3DIAG: PDPHY-IRQ-ACTIONS status=NO-MATCH\\n");
}
static void diag_usbpd_and_extcon(void){
 char buf[2048],path[512],link[512],line[1024];long fd;int p;
 klog(exists("/sys/module/usbpd")?"FX3DIAG: USBPD-CORE module_loaded=1 class_registered=":"FX3DIAG: USBPD-CORE module_loaded=0 class_registered=");
 klog(exists("/sys/class/usbpd")?"1\\n":"0\\n");
 fd=sc4(SYS_openat,AT_FDCWD,(long)"/sys/class/usbpd",O_RDONLY,0);
 if(fd>=0){for(;;){long n=sc3(SYS_getdents64,fd,(long)buf,sizeof(buf));long pos=0;if(n<=0)break;while(pos+19<n){unsigned short reclen=(unsigned short)((unsigned char)buf[pos+16]|((unsigned char)buf[pos+17]<<8));char *name=buf+pos+19;int z=0;if(reclen<20||pos+reclen>n)break;while(name[z]&&z<80)z++;if(z>0&&name[0]!='.'){p=addstr(path,0,sizeof(path),"/sys/class/usbpd/");for(int q=0;q<z;q++)path[p++]=name[q];path[p]=0;p=addstr(path,p,sizeof(path),"/device");int r=read_link_value(path,link,sizeof(link));line[0]=0;p=addstr(line,0,sizeof(line),"FX3DIAG: USBPD-CLASS-DEVICE name=");for(int q=0;q<z;q++)line[p++]=name[q];line[p]=0;p=addstr(line,p,sizeof(line)," parent=");p=addstr(line,p,sizeof(line),r==1?link:(r==0?"<empty>":"<readlink-fail>"));p=addstr(line,p,sizeof(line)," parent_read=");p=addstr(line,p,sizeof(line),r==1?"OK":"FAIL");if(p<sizeof(line)-2){line[p++]='\\n';line[p]=0;}klog(line);}pos+=reclen;}}sc3(SYS_close,fd,0,0);}
 fd=sc4(SYS_openat,AT_FDCWD,(long)"/sys/class/extcon",O_RDONLY,0);
 if(fd<0){klog("FX3DIAG: PDPHY-EXTCON class_scan=UNAVAILABLE\\n");return;}
 for(;;){long n=sc3(SYS_getdents64,fd,(long)buf,sizeof(buf));long pos=0;if(n<=0)break;while(pos+19<n){unsigned short reclen=(unsigned short)((unsigned char)buf[pos+16]|((unsigned char)buf[pos+17]<<8));char *name=buf+pos+19;int z=0;if(reclen<20||pos+reclen>n)break;while(name[z]&&z<80)z++;if(z>0&&name[0]!='.'){p=addstr(path,0,sizeof(path),"/sys/class/extcon/");for(int q=0;q<z;q++)path[p++]=name[q];path[p]=0;int end=p;p=addstr(path,p,sizeof(path),"/device");int r=read_link_value(path,link,sizeof(link));line[0]=0;p=addstr(line,0,sizeof(line),"FX3DIAG: PDPHY-EXTCON name=");for(int q=0;q<z;q++)line[p++]=name[q];line[p]=0;p=addstr(line,p,sizeof(line)," parent=");p=addstr(line,p,sizeof(line),r==1?link:(r==0?"<empty>":"<readlink-fail>"));p=addstr(line,p,sizeof(line)," parent_read=");p=addstr(line,p,sizeof(line),r==1?"OK":"FAIL");if(p<sizeof(line)-2){line[p++]='\\n';line[p]=0;}klog(line);path[end]=0;}pos+=reclen;}}
 sc3(SYS_close,fd,0,0);
}
static void diag_pdphy_regulators(void){
 char dent[4096],path[512],attr[256],link[512],line[1200];long fd;int matched=0;
 static const char *targets[]={"pm8150_l2","smb5-vbus","smb5-vconn"};
 fd=sc4(SYS_openat,AT_FDCWD,(long)"/sys/class/regulator",O_RDONLY,0);
 if(fd<0){klog("FX3DIAG: PDPHY-REGULATORS class_scan=OPENFAIL\\n");return;}
 for(;;){long n=sc3(SYS_getdents64,fd,(long)dent,sizeof(dent));long pos=0;if(n<=0)break;while(pos+19<n){unsigned short reclen=(unsigned short)((unsigned char)dent[pos+16]|((unsigned char)dent[pos+17]<<8));char *name=dent+pos+19;int z=0;if(reclen<20||pos+reclen>n)break;while(name[z]&&z<80)z++;if(z>9){int p=addstr(path,0,sizeof(path),"/sys/class/regulator/");for(int q=0;q<z;q++)path[p++]=name[q];path[p]=0;int base=p;p=addstr(path,p,sizeof(path),"/name");int rr=read_text_value(path,attr,sizeof(attr));if(rr==1){for(int t=0;t<3;t++)if(token_eq(attr,(int)__builtin_strlen(attr),targets[t])){matched++;path[base]=0;p=addstr(path,base,sizeof(path),"/of_node");int orc=read_link_value(path,link,sizeof(link));line[0]=0;p=addstr(line,0,sizeof(line),"FX3DIAG: PDPHY-REGULATOR object=");for(int q=0;q<z;q++)line[p++]=name[q];line[p]=0;p=addstr(line,p,sizeof(line)," name=");p=addstr(line,p,sizeof(line),attr);p=addstr(line,p,sizeof(line)," of_node=");p=addstr(line,p,sizeof(line),orc==1?link:(orc==0?"<empty>":"<readlink-fail>"));p=addstr(line,p,sizeof(line)," of_node_read=");p=addstr(line,p,sizeof(line),orc==1?"OK":"FAIL");p=addstr(path,base,sizeof(path),"/device");int prc=read_link_value(path,link,sizeof(link));p=addstr(line,p,sizeof(line)," parent=");p=addstr(line,p,sizeof(line),prc==1?link:(prc==0?"<empty>":"<readlink-fail>"));p=addstr(line,p,sizeof(line)," parent_read=");p=addstr(line,p,sizeof(line),prc==1?"OK":"FAIL");if(p<sizeof(line)-2){line[p++]='\\n';line[p]=0;}klog(line);}}}pos+=reclen;}}
 sc3(SYS_close,fd,0,0);if(!matched)klog("FX3DIAG: PDPHY-REGULATORS class_scan=OK objects=NOT-FOUND\\n");
}
'''
    diagnostic = diagnostic.replace("\\\\n", "\\n").replace("\\\\t", "\\t").replace("\\\\r", "\\r")
    diagnostic = diagnostic.replace('static void diag_pdphy_live(void){', 'static int str_eq(const char *a,const char *b){int i=0;while(a[i]&&b[i]&&a[i]==b[i])i++;return !a[i]&&!b[i];}\nstatic void diag_pdphy_live(void){', 1)
    diagnostic = diagnostic.replace('token_eq(attr,(int)__builtin_strlen(attr),targets[t])', 'str_eq(attr,targets[t])')
    diag_anchor='\tklog("FX3DIAG: end\\n");'
    if source.count(diag_anchor)!=1: raise ValueError("diagnostic insertion anchor mismatch")
    source=source.replace('static void diag(void){',diagnostic+'\nstatic void diag(void){',1)
    source=source.replace(diag_anchor,'\tdiag_pdphy_live();\n\tdiag_pdphy_irq_actions();\n\tdiag_usbpd_and_extcon();\n\tdiag_pdphy_regulators();\n'+diag_anchor,1)
    # The IRQ request helper logs errors but masks them; record the source limitation in the candidate observer marker.
    source=source.replace(diag_anchor,'\tklog("FX3DIAG: PDPHY-IRQ-INTERPRETATION bind_is_not_irq_success; require seven exact action tokens and no Unable_to_get/request errors\\n");\n'+diag_anchor,1)
    (OUT/"init_kexecfull.c").write_text(source)
    (OUT/"init_kexecfull.patch").write_text("\n".join(difflib.unified_diff((BASE/"init_kexecfull.c").read_text().splitlines(),source.splitlines(),fromfile="tested-29/init_kexecfull.c",tofile="usbpd-pdphy/init_kexecfull.c",lineterm=""))+"\n")
    compiler=subprocess.run([str(CLANG),"--version"],check=True,capture_output=True,text=True).stdout.splitlines()[0]
    cmd=[str(CLANG),"--target=aarch64-linux-gnu","-fuse-ld=lld","-nostdlib","-static","-fno-pie","-fno-builtin","-Wl,-e,_start","-Wl,--build-id=none","-O2","-o",str(OUT/"init_kexecfull"),str(OUT/"init_kexecfull.c")]
    env=os.environ.copy();env["TMPDIR"]=str(OUT/"tmp");(OUT/"tmp").mkdir()
    subprocess.run(cmd,check=True,cwd=TASK,env=env)
    shutil.rmtree(OUT/"tmp")
    (OUT/"init-compile-command.txt").write_text(" ".join(cmd)+"\n")
    (OUT/"compiler-version.txt").write_text(compiler+"\n")
    mods={r["name"]:r["payload"] for r in rows if r["name"].startswith("modules/") and r["name"].endswith(".ko")}
    added={}
    mod_records=[]
    for name in ("usbpd.ko","qpnp-pdphy.ko"):
        p=DIST/name; blob=p.read_bytes(); added["modules/"+name]=blob;mods["modules/"+name]=blob
        mod_records.append({"file":name,"source_path":str(p),"sha256":sha(blob),"name":modinfo(p,"name"),"depends":modinfo(p,"depends"),"vermagic":modinfo(p,"vermagic"),"srcversion":modinfo(p,"srcversion"),"aliases":subprocess.run(["modinfo","-F","alias",str(p)],check=True,capture_output=True,text=True).stdout.splitlines()})
    if mod_records[0]["depends"]!="qcom_ipc_logging" or mod_records[1]["depends"]!="usbpd": raise ValueError("unexpected module dependency chain")
    dep_lines=[];dep_report={};tmp=OUT/"modinfo";tmp.mkdir()
    for key,blob in sorted(mods.items()):
        p=tmp/Path(key).name;p.write_bytes(blob); deps=[x.strip()+".ko" for x in modinfo(p,"depends").split(",") if x.strip()]
        missing=sorted(set(deps)-{Path(k).name for k in mods})
        if missing: raise ValueError(f"missing module deps for {key}: {missing}")
        dep_lines.append(key+":"+(" "+" ".join("modules/"+d for d in deps) if deps else "")+"\n")
        dep_report[key]={"modinfo_depends":deps,"resolved_paths":["modules/"+d for d in deps]}
    (OUT/"modinfo").unlink(missing_ok=True) if (OUT/"modinfo").is_file() else None
    shutil.rmtree(tmp)
    dep=b"".join(x.encode() for x in dep_lines)
    (OUT/"modules.dep").write_bytes(dep)
    replacements={"init":(OUT/"init_kexecfull").read_bytes(),"modules/modules.dep":dep}
    parts=[]
    for r in rows:
        if r["name"]=="TRAILER!!!":
            for key,blob in added.items():parts.append(newc(key,blob))
            parts.append(r["raw"])
        elif r["name"] in replacements: parts.append(replace(r,replacements[r["name"]]))
        else: parts.append(r["raw"])
    raw=b"".join(parts); gz=gzip.compress(raw,compresslevel=9,mtime=0)
    (OUT/"initramfs-kcap.cpio").write_bytes(raw);(OUT/"initramfs-kcap.cpio.gz").write_bytes(gz)
    nmap={r["name"]:r for r in parse_newc(raw)}
    if sum(1 for k in nmap if k.startswith("modules/") and k.endswith(".ko"))!=31:raise ValueError("final module count not 31")
    baseline=set(rmap);candidate=set(nmap)
    changes=[];unchanged_count=0
    for k in sorted(baseline|candidate):
        a=rmap.get(k);b=nmap.get(k)
        status="ADDED" if a is None else "REMOVED" if b is None else "UNCHANGED" if (a["payload"],a["fields"])==(b["payload"],b["fields"]) else "CHANGED"
        if status!="UNCHANGED":changes.append({"path":k,"status":status,"baseline_sha256":sha(a["payload"]) if a else None,"candidate_sha256":sha(b["payload"]) if b else None,"baseline_newc_fields":a["fields"] if a else None,"candidate_newc_fields":b["fields"] if b else None,"metadata_changed":bool(a and b and a["fields"]!=b["fields"])})
        elif k!="TRAILER!!!": unchanged_count+=1
    expected={"init","modules/modules.dep","modules/usbpd.ko","modules/qpnp-pdphy.ko"}
    if {x["path"] for x in changes}!=expected:raise ValueError(f"unexpected payload diff: {changes}")
    (OUT/"cpio-entry-diff.json").write_text(json.dumps({"baseline_image_sha256":BASE_SHA,"module_count_baseline":29,"module_count_candidate":31,"baseline_entry_count_excluding_trailer":len(rmap)-1,"candidate_entry_count_excluding_trailer":len(nmap)-1,"unchanged_entry_count_payload_and_all_newc_fields_identical":unchanged_count,"all_unchanged_payloads_and_metadata_identical":True,"only_changed_or_added_entries":changes},indent=2)+"\n")
    (OUT/"module-provenance.json").write_text(json.dumps({"candidate_modules":mod_records,"dependency_map_source":"modinfo from exact modules in final CPIO","modules_dep_sha256":sha(dep),"dependency_map":dep_report,"kernel_symvers_sha256":KSV,"peer_symvers_sha256":PSV,"kernel_image_sha256":KIMAGE,"strict_abi_audit":{"procedure":"modprobe --show-modversions over every module payload extracted from final CPIO; compare imported symbol CRCs to pinned kernel and peer Module.symvers; no vermagic bypass is inferred","kernel_symvers":str(ABI_DIR/"kernel-Module.symvers"),"peer_symvers":str(ABI_DIR/"peer-Module.symvers")}},indent=2)+"\n")
    # Strict imported-CRC audit over packaged payloads; scratch is confined to this candidate.
    kernel={};peer={}
    for path,dst in ((ABI_DIR/"kernel-Module.symvers",kernel),(ABI_DIR/"peer-Module.symvers",peer)):
        for line in path.read_text().splitlines():
            f=line.split("\t")
            if len(f)>=3 and f[0].startswith("0x"):dst[f[1]]=int(f[0],16)
    audit_rows=[]; mismatches=[]; unknown=[];total=0
    audit_tmp=OUT/"abi-tmp";audit_tmp.mkdir()
    for i,(key,blob) in enumerate(sorted(mods.items())):
        mp=audit_tmp/f"{i:02d}.ko";mp.write_bytes(blob)
        result=subprocess.run(["modprobe","--show-modversions",str(mp)],capture_output=True,text=True,check=True)
        ir=[]
        for line in result.stdout.splitlines():
            f=line.split()
            if len(f)>=2 and f[0].startswith("0x"):ir.append((f[1],int(f[0],16)))
        total+=len(ir);bad=0;unk=0;layout=False
        for sym,crc in ir:
            if sym=="module_layout":layout=True
            table=kernel if sym in kernel else peer if sym in peer else None
            if table is None:unknown.append({"module":key,"symbol":sym,"crc":f"0x{crc:08x}"});unk+=1
            elif table[sym]!=crc:mismatches.append({"module":key,"symbol":sym,"import_crc":f"0x{crc:08x}","table_crc":f"0x{table[sym]:08x}"});bad+=1
        audit_rows.append({"module":key,"imports":len(ir),"mismatches":bad,"unknown":unk,"module_layout_present":layout})
    if mismatches or unknown or not all(x["module_layout_present"] for x in audit_rows):raise ValueError("strict packaged module ABI audit failed")
    (OUT/"module-abi-audit.json").write_text(json.dumps({"strict_crc_match":True,"module_count":31,"total_imports":total,"kernel_symvers_sha256":shaf(ABI_DIR/"kernel-Module.symvers"),"peer_symvers_sha256":shaf(ABI_DIR/"peer-Module.symvers"),"mismatches":mismatches,"untracked_imports":unknown,"modules":audit_rows},indent=2)+"\n")
    shutil.rmtree(audit_tmp)
    # Preserve exact tested boot components and use the existing canonical packer.
    for name in ("kernel.Image","dtb-v3e.dtb","cmdline.txt"):shutil.copy2(BASE/name,OUT/name)
    (OUT/"pack_boot.py").write_bytes((BASE/"pack_boot.py").read_bytes())
    cmdline=(OUT/"cmdline.txt").read_text().strip()
    subprocess.run([sys.executable,str(OUT/"pack_boot.py"),str(OUT/"usb-cascade-repair.img"),str(OUT/"kernel.Image"),str(OUT/"initramfs-kcap.cpio.gz"),str(OUT/"dtb-v3e.dtb"),cmdline],check=True,cwd=TASK)
    # Independently read back boot-v2 components.
    image=(OUT/"usb-cascade-repair.img").read_bytes();page=4096;ks=struct.unpack_from("<I",image,8)[0];rs=struct.unpack_from("<I",image,16)[0];ds=struct.unpack_from("<I",image,1648)[0]
    start_k=page;start_r=start_k+((ks+page-1)//page)*page;start_d=start_r+((rs+page-1)//page)*page
    if image[:8]!=b"ANDROID!" or (struct.unpack_from("<I",image,40)[0],struct.unpack_from("<I",image,36)[0],struct.unpack_from("<I",image,1644)[0])!=(2,4096,1660):raise ValueError("boot-v2 header mismatch")
    if image[start_k:start_k+ks]!=(OUT/"kernel.Image").read_bytes() or image[start_r:start_r+rs]!=gz or image[start_d:start_d+ds]!=(OUT/"dtb-v3e.dtb").read_bytes():raise ValueError("boot-v2 payload readback mismatch")
    if sha(image[start_k:start_k+ks])!=KIMAGE or sha(image[start_d:start_d+ds])!=DTB:raise ValueError("boot-v2 fixed payload hashes mismatch")
    actual_cmd=image[64:576].split(b"\0",1)[0]+image[608:1632].split(b"\0",1)[0]
    if actual_cmd!=cmdline.encode("ascii"):raise ValueError("boot-v2 command-line readback mismatch")
    (OUT/"bootv2-readback.json").write_text(json.dumps({"result":"PASS","header_version":2,"page_size":page,"kernel_bytes":ks,"ramdisk_bytes":rs,"dtb_bytes":ds,"kernel_sha256":sha(image[start_k:start_k+ks]),"ramdisk_sha256":sha(image[start_r:start_r+rs]),"dtb_sha256":sha(image[start_d:start_d+ds]),"cmdline_sha256":sha(cmdline.encode()),"image_sha256":sha(image)},indent=2)+"\n")
    source_root=ROOT/"oneplus11_a16/kernel_platform/msm-kernel/drivers/usb/pd"
    provenance={"candidate":"single diagnostic-only arm; actual tested 29-module HS-PHY+SMB5 baseline plus usbpd.ko then qpnp-pdphy.ko","baseline_image_sha256":BASE_SHA,"baseline_cpio_sha256":shaf(BASE/"initramfs-kcap.cpio"),"kernel_image_sha256":KIMAGE,"dtb_sha256":DTB,"cmdline_sha256":CMDLINE,"candidate_image_sha256":sha(image),"candidate_cpio_sha256":sha(raw),"added_modules":{"usbpd.ko":sha(added["modules/usbpd.ko"]),"qpnp-pdphy.ko":sha(added["modules/qpnp-pdphy.ko"])},"module_count":31,"imports_checked":total,"compiler":compiler,"build_command":"python3 /home/bruce/kernel_build/fx3_device_analysis/usbpd-pdphy-candidate-20261129/builder/build_candidate.py","init_compile_command":cmd,"source_hashes":{"policy_engine.c":shaf(source_root/"policy_engine.c"),"qpnp-pdphy.c":shaf(source_root/"qpnp-pdphy.c"),"usbpd.h":shaf(source_root/"usbpd.h")},"strict_symvers":{"kernel_sha256":shaf(ABI_DIR/"kernel-Module.symvers"),"peer_sha256":shaf(ABI_DIR/"peer-Module.symvers")},"cpio_delta_paths":sorted(expected),"device_operations_performed":False}
    (OUT/"build-provenance.json").write_text(json.dumps(provenance,indent=2,sort_keys=True)+"\n")
    sum_rows=[]
    for p in sorted(x for x in OUT.rglob("*") if x.is_file() and x.name!="SHA256SUMS.txt"):
        sum_rows.append(f"{shaf(p)}  {p.relative_to(OUT)}")
    (OUT/"SHA256SUMS.txt").write_text("\n".join(sum_rows)+"\n")
    print(json.dumps({"image_sha256":sha(image),"cpio_sha256":sha(raw),"module_count":31,"changed_entries":changes,"imports":total},indent=2))

if __name__=="__main__":main()
