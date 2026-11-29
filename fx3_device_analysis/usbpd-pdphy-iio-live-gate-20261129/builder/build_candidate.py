#!/usr/bin/env python3
"""Add a runtime DT IIO gate without changing the mapped DT or module set."""
import difflib
import gzip
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import shutil
import struct
import subprocess
import sys

TASK = Path(__file__).resolve().parents[1]
ROOT = TASK.parents[1]
PREV = TASK.parent / "usbpd-pdphy-iio-map-20261129/candidate"
PD = TASK.parent / "usbpd-pdphy-candidate-20261129"
OUT = TASK / "candidate"
EXPECTED = "e9b38e6b29bf00fc8d4b7e467c9ad8668dc9faaa25a5444a837efe460917fe4a"
CLANG = ROOT / "oneplus11_a16/kernel_platform/prebuilts/clang/host/linux-x86/clang-r450784e/bin/clang"

def sha(data):
    return hashlib.sha256(data).hexdigest()

def main():
    if OUT.exists():
        raise SystemExit("refusing to overwrite candidate output")
    if sha((PREV / "usb-cascade-repair.img").read_bytes()) != EXPECTED:
        raise SystemExit("mapped candidate image changed")
    spec = importlib.util.spec_from_file_location("pd_builder", PD / "builder/build_candidate.py")
    old = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(old)
    OUT.mkdir()
    source = (PD / "candidate/init_kexecfull.c").read_text()
    original_source = source
    helper = (TASK / "source/iio_live_gate.h").read_text()
    helper += r'''
static int pdphy_live_iio_gate(void) {
 static const char *const pp="/sys/firmware/devicetree/base/soc/qcom,spmi@c440000/qcom,pm8150b@2/qcom,usb-pdphy@1700/";
 static const char *const sp="/sys/firmware/devicetree/base/soc/qcom,spmi@c440000/qcom,pm8150b@2/qcom,qpnp-smb5/";
 char path[320],names[512],line[1600],nb[32]; unsigned char refs[113],ph[5],cells[5];
 long nr,nn,np,nc; int p,base,rc,i;
 base=addstr(path,0,sizeof(path),pp);addstr(path,base,sizeof(path),"io-channels");
 nr=readprop(path,refs,sizeof(refs));
 line[0]=0;p=addstr(line,0,sizeof(line),"FX3DIAG: PDPHY-IIO-LIVE refs_hex=");p=addfile(line,p,sizeof(line),"",path,2);
 addstr(path,base,sizeof(path),"io-channel-names");nn=readprop(path,(unsigned char *)names,sizeof(names));
 p=addfile(line,p,sizeof(line)," names=",path,1);p=addstr(line,p,sizeof(line),"\n");klog(line);
 base=addstr(path,0,sizeof(path),sp);addstr(path,base,sizeof(path),"phandle");
 np=readprop(path,ph,sizeof(ph));line[0]=0;p=addstr(line,0,sizeof(line),"FX3DIAG: SMB5-IIO-PROVIDER-LIVE phandle_hex=");p=addfile(line,p,sizeof(line),"",path,2);
 addstr(path,base,sizeof(path),"#io-channel-cells");nc=readprop(path,cells,sizeof(cells));
 p=addfile(line,p,sizeof(line)," cells_hex=",path,2);p=addstr(line,p,sizeof(line),"\n");klog(line);
 rc=pdphy_validate_iio(refs,nr,names,nn,ph,np,cells,nc);
 if(!exists("/sys/bus/platform/devices/c440000.qcom,spmi:qcom,pm8150b@2:qcom,qpnp-smb5/driver"))rc=5;
 line[0]=0;p=addstr(line,0,sizeof(line),"FX3DIAG: PDPHY-IIO-GATE result=");p=addstr(line,p,sizeof(line),rc?"FAIL":"PASS");
 num2str(rc,nb);p=addstr(line,p,sizeof(line)," code=");p=addstr(line,p,sizeof(line),nb);
 p=addstr(line,p,sizeof(line)," expected_channels=14\n");klog(line);
 if(rc)return 0;
 for(i=0;i<14;i++) {
  line[0]=0;p=addstr(line,0,sizeof(line),"FX3DIAG: PDPHY-IIO-CHANNEL name=");p=addstr(line,p,sizeof(line),pdphy_iio_names[i]);
  num2str(pdphy_be32(refs+8*i),nb);p=addstr(line,p,sizeof(line)," provider_phandle=");p=addstr(line,p,sizeof(line),nb);
  num2str(pdphy_be32(refs+8*i+4),nb);p=addstr(line,p,sizeof(line)," channel_id=");p=addstr(line,p,sizeof(line),nb);
  p=addstr(line,p,sizeof(line)," verified=1\n");klog(line);
 }
 return 1;
}
'''
    anchor = "static void diag_pdphy_live(void){"
    assert source.count(anchor) == 1
    source = source.replace(anchor, helper + "\n" + anchor, 1)
    first = '\t/* usbpd registers the USB-PD class; qpnp-pdphy then creates its child. */'
    last = '\n\tklog("FX3ISO: phase=validated-base-and-TLMM hsphy_provider_load_follows; usbpd_pdphy_ssphy_generic_phy_redriver_eud_dwc3_loads=0\\n");'
    assert source.count(first) == 1 and source.count(last) == 1
    a, b = source.index(first), source.index(last)
    block = source[a:b]
    source = source[:a] + '\tif(pdphy_live_iio_gate()){\n' + block + '\n\t}else klog("FX3DIAG: USBPD-PDPHY SKIPPED reason=live_iio_gate_failed\\n");\n' + source[b:]
    source = source.replace(last, '\n\tklog("FX3ISO: phase=usbpd-pdphy-live-iio-gated; ssphy_generic_phy_redriver_eud_dwc3_loads=0\\n");', 1)
    (OUT / "init_kexecfull.c").write_text(source)
    (OUT / "init_kexecfull.patch").write_text("".join(difflib.unified_diff(original_source.splitlines(True),source.splitlines(True),fromfile="previous-init",tofile="live-gated-init")))
    command = [str(CLANG),"--target=aarch64-linux-gnu","-fuse-ld=lld","-nostdlib","-static","-fno-pie","-fno-builtin","-Werror=implicit-function-declaration","-Wl,-e,_start","-Wl,--build-id=none","-O2","-o",str(OUT / "init_kexecfull"),str(OUT / "init_kexecfull.c")]
    env = os.environ.copy()
    env["TMPDIR"] = str(OUT)
    subprocess.run(command,check=True,env=env)
    (OUT / "init-compile-command.json").write_text(json.dumps(command,indent=2)+"\n")
    rows = old.parse_newc((PREV / "initramfs-kcap.cpio").read_bytes())
    init = (OUT / "init_kexecfull").read_bytes()
    cpio = b"".join(old.replace(r,init) if r["name"] == "init" else r["raw"] for r in rows)
    new = old.parse_newc(cpio)
    changes = [r["name"] for r,n in zip(rows,new) if (r["fields"],r["payload"]) != (n["fields"],n["payload"])]
    assert changes == ["init"] and len(rows) == len(new)
    assert sum(r["name"].endswith(".ko") for r in new)==31
    (OUT / "initramfs-kcap.cpio").write_bytes(cpio)
    gz = gzip.compress(cpio,compresslevel=9,mtime=0)
    (OUT / "initramfs-kcap.cpio.gz").write_bytes(gz)
    for name in ("kernel.Image","dtb-v3e.dtb","cmdline.txt","pack_boot.py"):
        shutil.copy2(PREV / name,OUT / name)
    subprocess.run([sys.executable,str(OUT/"pack_boot.py"),str(OUT/"usb-cascade-repair.img"),str(OUT/"kernel.Image"),str(OUT/"initramfs-kcap.cpio.gz"),str(OUT/"dtb-v3e.dtb"),(OUT/"cmdline.txt").read_text().strip()],check=True,cwd=TASK)
    image=(OUT/"usb-cascade-repair.img").read_bytes()
    ks,rs,ds=[struct.unpack_from("<I",image,off)[0] for off in (8,16,1648)]
    rk=4096;rr=rk+((ks+4095)//4096)*4096;rd=rr+((rs+4095)//4096)*4096
    assert image[rk:rk+ks]==(PREV/"kernel.Image").read_bytes()
    assert image[rr:rr+rs]==gz and image[rd:rd+ds]==(PREV/"dtb-v3e.dtb").read_bytes()
    assert image[64:576].split(b"\0",1)[0]+image[608:1632].split(b"\0",1)[0]==(PREV/"cmdline.txt").read_bytes()
    audit=json.loads((TASK.parent/"usbpd-pdphy-iio-map-20261129/source/module-abi-audit.json").read_text())
    assert audit["strict_crc_match"] and audit["module_count"]==31 and audit["total_imports"]==1448
    assert not audit["mismatches"] and not audit["untracked_imports"]
    report={"image_sha256":sha(image),"previous_image_sha256":EXPECTED,"cpio_changed_paths":changes,"module_count":31,"modules_byte_identical":True,"unchanged_module_abi_audit":audit,"dtb_sha256":sha((OUT/"dtb-v3e.dtb").read_bytes()),"kernel_sha256":sha((OUT/"kernel.Image").read_bytes()),"bootv2_payload_readback":"PASS","runtime_gate":"14 names/IDs and live SMB5 provider phandle/cells/bound, before USBPD/PDPHY load","device_operations_performed":False}
    (OUT/"build-audit.json").write_text(json.dumps(report,indent=2)+"\n")
    print(json.dumps({k:v for k,v in report.items() if k!="unchanged_module_abi_audit"},indent=2))

if __name__=="__main__":
    main()
