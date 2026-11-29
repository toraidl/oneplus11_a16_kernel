#!/usr/bin/env python3
import sys,struct,hashlib,json,shutil,subprocess
from pathlib import Path
TASK=Path('/home/bruce/kernel_build/fx3_device_analysis/usb-phy-core-private-build-20261129')
BASE=Path('/home/bruce/kernel_build/fx3_device_analysis/ssphy-reg-contract-repair-20261129/candidate')
OUT=TASK/'candidate-boot-v2'
def sha(b): return hashlib.sha256(b).hexdigest()
def shaf(p): return sha(Path(p).read_bytes())
def read_bootv2(image):
 if image[:8]!=b'ANDROID!': raise ValueError('bad boot magic')
 ks=struct.unpack_from('<I',image,8)[0]; rs=struct.unpack_from('<I',image,16)[0]
 page=struct.unpack_from('<I',image,36)[0]; ver=struct.unpack_from('<I',image,40)[0]; ds=struct.unpack_from('<I',image,1648)[0]
 if (ver,page)!=(2,4096): raise ValueError('not boot-v2/4096')
 k0=page; r0=k0+((ks+page-1)//page)*page; d0=r0+((rs+page-1)//page)*page
 cmd=image[64:576].split(b'\0',1)[0]+image[608:1632].split(b'\0',1)[0]
 return {'header_version':ver,'page_size':page,'kernel_size':ks,'ramdisk_size':rs,'dtb_size':ds,'kernel_offset':k0,'ramdisk_offset':r0,'dtb_offset':d0,'kernel_sha256':sha(image[k0:k0+ks]),'ramdisk_gzip_sha256':sha(image[r0:r0+rs]),'dtb_sha256':sha(image[d0:d0+ds]),'cmdline':cmd.decode(),'cmdline_sha256':sha(cmd),'kernel_padding_valid':not any(image[k0+ks:r0]),'ramdisk_padding_valid':not any(image[r0+rs:d0])}
def main():
 kernel=Path(sys.argv[1]); OUT.mkdir(exist_ok=True)
 baseimg=BASE/'usb-cascade-repair.img'
 if shaf(baseimg)!='7216c140777dc936578ae273212bfad5446f17611a01990081eeaf2134084db9': raise SystemExit('7216 base image pin mismatch')
 for name in ['initramfs-kcap.cpio','initramfs-kcap.cpio.gz','dtb-v3e.dtb','cmdline.txt','pack_boot.py','modules.dep','module-abi-audit.json','bootv2-readback.json']:
  shutil.copy2(BASE/name,OUT/name)
 shutil.copy2(kernel,OUT/'kernel.Image')
 cmdline=(OUT/'cmdline.txt').read_text().strip()
 subprocess.run([sys.executable,str(OUT/'pack_boot.py'),str(OUT/'usb-phy-core-candidate.img'),str(OUT/'kernel.Image'),str(OUT/'initramfs-kcap.cpio.gz'),str(OUT/'dtb-v3e.dtb'),cmdline],check=True,stdout=(OUT/'pack.log').open('w'))
 boot=read_bootv2((OUT/'usb-phy-core-candidate.img').read_bytes())
 preservation={
  'base_7216_image_sha256':shaf(baseimg),
  'cpio_byte_identical_to_7216':shaf(OUT/'initramfs-kcap.cpio')==shaf(BASE/'initramfs-kcap.cpio'),
  'cpio_gzip_byte_identical_to_7216':(OUT/'initramfs-kcap.cpio.gz').read_bytes()==(BASE/'initramfs-kcap.cpio.gz').read_bytes(),
  'dtb_byte_identical_to_7216':(OUT/'dtb-v3e.dtb').read_bytes()==(BASE/'dtb-v3e.dtb').read_bytes(),
  'cmdline_byte_identical_to_7216':(OUT/'cmdline.txt').read_bytes()==(BASE/'cmdline.txt').read_bytes(),
  'modules_dep_byte_identical_to_7216':(OUT/'modules.dep').read_bytes()==(BASE/'modules.dep').read_bytes(),
  'readback_ramdisk_matches_input_gzip':boot['ramdisk_gzip_sha256']==shaf(OUT/'initramfs-kcap.cpio.gz'),
  'readback_dtb_matches_input':boot['dtb_sha256']==shaf(OUT/'dtb-v3e.dtb'),
  'readback_cmdline_matches_input':boot['cmdline']==cmdline,
 }
 preservation['all_payloads_except_kernel_byte_identical']=all(v for k,v in preservation.items() if k.endswith('7216') or k.startswith('readback_'))
 result={'bootv2_readback':boot,'preservation':preservation,'sha256':{p.name:shaf(p) for p in sorted(OUT.iterdir()) if p.is_file()}}
 (OUT/'candidate-readback.json').write_text(json.dumps(result,indent=2,sort_keys=True)+'\n')
 print(json.dumps({'image':str(OUT/'usb-phy-core-candidate.img'),'image_sha256':shaf(OUT/'usb-phy-core-candidate.img'),'preservation_pass':preservation['all_payloads_except_kernel_byte_identical']},indent=2))
 return 0 if preservation['all_payloads_except_kernel_byte_identical'] else 1
if __name__=='__main__': sys.exit(main())
