#!/usr/bin/env python3
"""Collect validated WLAN modules and generate load/dep fragments."""
import shutil, subprocess
from pathlib import Path

STAGE=Path(__file__).resolve().parent
PLAT=STAGE/'work/wlan-src/platform'
WLAN=STAGE/'work/wlan-src/qcacld-3.0'
OUT=Path('/tmp/e5-wifi-out')
STRIP=Path('/home/bruce/kernel_build/oneplus11_a16/kernel_platform/prebuilts/clang/host/linux-x86/clang-r450784e/bin/llvm-strip')
KO=STAGE/'ko'
ORDER=[
 'cfg80211.ko',
 'qrtr-mhi.ko',
 'cnss_prealloc.ko',
 'cnss_utils.ko',
 'cnss_plat_ipc_qmi_svc.ko',
 'wlan_firmware_service.ko',
 'cnss2.ko',
 'cnss_nl.ko',
 'qca_cld3_wlan.ko',
]
SRC={
 'cfg80211.ko':OUT/'net/wireless/cfg80211.ko',
 'qrtr-mhi.ko':OUT/'net/qrtr/qrtr-mhi.ko',
 'cnss_prealloc.ko':PLAT/'cnss_prealloc/cnss_prealloc.ko',
 'cnss_utils.ko':PLAT/'cnss_utils/cnss_utils.ko',
 'cnss_plat_ipc_qmi_svc.ko':PLAT/'cnss_utils/cnss_plat_ipc_qmi_svc.ko',
 'wlan_firmware_service.ko':PLAT/'cnss_utils/wlan_firmware_service.ko',
 'cnss2.ko':PLAT/'cnss2/cnss2.ko',
 'cnss_nl.ko':PLAT/'cnss_genl/cnss_nl.ko',
 'qca_cld3_wlan.ko':WLAN/'qca_cld3_wlan.ko',
}

def modinfo(path, field):
    r=subprocess.run(['modinfo','-F',field,str(path)],text=True,capture_output=True)
    if r.returncode: raise RuntimeError(f'modinfo {field} failed for {path}: {r.stderr}')
    return r.stdout.strip()

def main():
    KO.mkdir(exist_ok=True)
    missing=[str(SRC[x]) for x in ORDER if not SRC[x].is_file()]
    if missing: raise SystemExit('missing modules:\n'+'\n'.join(missing))
    rows=[]; info=[]
    for name in ORDER:
        shutil.copy2(SRC[name],KO/name)
        subprocess.run([str(STRIP),'--strip-unneeded','--remove-section=.BTF',str(KO/name)],check=True)
        deps=modinfo(KO/name,'depends')
        depnames=[x+'.ko' for x in deps.split(',') if x]
        rows.append(name+':'+(' '+' '.join(depnames) if depnames else ''))
        info.append(f'== {name}\nvermagic={modinfo(KO/name,"vermagic")}\ndepends={deps}\n')
    (KO/'modules.order.fragment').write_text('\n'.join(ORDER)+'\n')
    (KO/'modules.dep.fragment').write_text('\n'.join(rows)+'\n')
    (KO/'modinfo.txt').write_text('\n'.join(info))
    print('collected',len(ORDER),'modules')
if __name__=='__main__': main()
