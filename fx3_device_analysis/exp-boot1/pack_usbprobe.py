#!/usr/bin/env python3
# initramfs packer: init + static dev nodes + /modules/*.ko + /usbmodules.load
from pathlib import Path
import gzip,stat,sys,hashlib,os
E=Path('/home/bruce/kernel_build/fx3_device_analysis/exp-boot1')
DIST=Path('/home/bruce/kernel_build/oneplus11_a16/kernel_platform/out/kona-thinlto/dist')
init=Path(sys.argv[1]); name=sys.argv[2]
MODS=['qcom_ipc_logging.ko','clk-qcom.ko','qcom-scm.ko','qcom_iommu_util.ko','iommu-logger.ko','socinfo.ko','icc-debug.ko','smem.ko','cmd-db.ko','qcom_ipcc.ko','qcom_glink.ko','qcom_glink_smem.ko','glink_pkt.ko','qcom_rpmh.ko','clk-rpmh.ko','gcc-sm8250.ko','gdsc-regulator.ko','icc-rpmh.ko','icc-bcm-voter.ko','arm_smmu.ko','pinctrl-msm.ko','pinctrl-kona.ko','phy-msm-snps-hs.ko','phy-msm-ssusb-qmp.ko','sps_drv.ko','usb_bam.ko','redriver.ko','dwc3-msm.ko']
def p4(b):return b+b'\0'*((4-len(b)%4)%4)
es=[]
def a(n,m,d=b'',x=0,y=0):es.append((n,m,d,x,y))
a('dev',stat.S_IFDIR|0o755);a('proc',stat.S_IFDIR|0o755);a('sys',stat.S_IFDIR|0o755);a('config',stat.S_IFDIR|0o755);a('modules',stat.S_IFDIR|0o755)
a('init',stat.S_IFREG|0o755,init.read_bytes())
a('dev/console',stat.S_IFCHR|0o600,b'',5,1);a('dev/kmsg',stat.S_IFCHR|0o600,b'',1,11);a('dev/null',stat.S_IFCHR|0o666,b'',1,3)
missing=[]
for m in MODS:
    p=DIST/m
    if p.exists(): a('modules/'+m,stat.S_IFREG|0o644,p.read_bytes())
    else: missing.append(m)
a('usbmodules.load',stat.S_IFREG|0o644,('\n'.join(MODS)+'\n').encode())
if missing: print('MISSING:',missing)
r=[];i=1
for n,m,d,x,y in es:
 h=('070701'+''.join(f'{z:08x}' for z in [i,m,0,0,1,0,len(d),0,0,x,y,len(n)+1,0])).encode();r += [p4(h+n.encode()+b'\0'),p4(d)];i+=1
n='TRAILER!!!';h=('070701'+''.join(f'{z:08x}' for z in [0,0,0,0,1,0,0,0,0,0,0,len(n)+1,0])).encode();r.append(p4(h+n.encode()+b'\0'))
c=E/f'out/{name}.cpio';c.write_bytes(b''.join(r));g=E/f'out/{name}.cpio.gz';g.write_bytes(gzip.compress(c.read_bytes(),9));print(g,g.stat().st_size,hashlib.sha256(g.read_bytes()).hexdigest())
