#!/usr/bin/env python3
"""Build offline Arm A/B boot-v2 packages from tested 7216 payload bytes.

Only the kernel Image differs. The CPIO/gzip, DTB, cmdline, modules, reader and
reader initramfs are copied byte-for-byte from the reviewed/tested 7216 package.
No device command is executed by this script.
"""
import hashlib,json,shutil,struct,subprocess,sys
from pathlib import Path
TASK=Path('/home/bruce/kernel_build/fx3_device_analysis/usb-phy-core-controlled-pair-20261129')
BASE=Path('/home/bruce/kernel_build/fx3_device_analysis/ssphy-reg-contract-repair-20261129/candidate')
BASE_IMAGE_SHA='7216c140777dc936578ae273212bfad5446f17611a01990081eeaf2134084db9'
ARMS={
 'arm-a-unpatched': TASK/'builds/baseline-artifacts/arch_arm64_boot_Image',
 'arm-b-patched': TASK/'builds/patched-artifacts/arch_arm64_boot_Image',
}
def sha_bytes(b): return hashlib.sha256(b).hexdigest()
def shaf(p): return sha_bytes(Path(p).read_bytes())
def read_bootv2(image):
 if image[:8]!=b'ANDROID!': raise ValueError('bad boot magic')
 ks=struct.unpack_from('<I',image,8)[0]; rs=struct.unpack_from('<I',image,16)[0]
 page=struct.unpack_from('<I',image,36)[0]; ver=struct.unpack_from('<I',image,40)[0]; ds=struct.unpack_from('<I',image,1648)[0]
 if (ver,page)!=(2,4096): raise ValueError('not boot-v2/4096')
 k0=page; r0=k0+((ks+page-1)//page)*page; d0=r0+((rs+page-1)//page)*page
 cmd=image[64:576].split(b'\0',1)[0]+image[608:1632].split(b'\0',1)[0]
 return {'header_version':ver,'page_size':page,'kernel_size':ks,'ramdisk_size':rs,'dtb_size':ds,'kernel_offset':k0,'ramdisk_offset':r0,'dtb_offset':d0,'kernel_sha256':sha_bytes(image[k0:k0+ks]),'ramdisk_gzip_sha256':sha_bytes(image[r0:r0+rs]),'dtb_sha256':sha_bytes(image[d0:d0+ds]),'cmdline':cmd.decode(),'cmdline_sha256':sha_bytes(cmd),'kernel_padding_valid':not any(image[k0+ks:r0]),'ramdisk_padding_valid':not any(image[r0+rs:d0])}
def make_wrapper(hashes):
 prior=Path('/home/bruce/kernel_build/fx3_device_analysis/ssphy-reg-contract-repair-20261129/builder/reviewed_run.py')
 text=prior.read_text()
 old='''ARMS = {\n    "ssphy-reg-repair": ("ssphy-reg-contract-repair", "usbfix-ssphy-reg-contract-repair-reviewed-20261129", "7216c140777dc936578ae273212bfad5446f17611a01990081eeaf2134084db9"),\n}\n'''
 new='''ARMS = {\n    "arm-a-unpatched": ("usb-phy-core-controlled-arm-a", "usbfix-phy-core-arm-a-unpatched-reviewed-20261129", "'''+hashes['arm-a-unpatched']+'''", "packages/arm-a-unpatched/usb-phy-core-arm-a-unpatched.img"),\n    "arm-b-patched": ("usb-phy-core-controlled-arm-b", "usbfix-phy-core-arm-b-patched-reviewed-20261129", "'''+hashes['arm-b-patched']+'''", "packages/arm-b-patched/usb-phy-core-arm-b-patched.img"),\n}\n'''
 if old not in text: raise RuntimeError('reviewed_run ARMS template not found')
 text=text.replace(old,new)
 text=text.replace('arm, tag, expected_hash = ARMS[args.arm]\n    image = TASK / "candidate" / "usb-cascade-repair.img"','arm, tag, expected_hash, image_rel = ARMS[args.arm]\n    image = TASK / image_rel')
 out=TASK/'builder/reviewed_run.py'; out.write_text(text); out.chmod(0o755)
 subprocess.run([sys.executable,'-m','py_compile',str(out)],check=True)
 return out
def main():
 if shaf(BASE/'usb-cascade-repair.img')!=BASE_IMAGE_SHA: raise SystemExit('7216 base image pin mismatch')
 pkroot=TASK/'packages'; pkroot.mkdir(exist_ok=True)
 results={}; image_hashes={}
 payload_names=['initramfs-kcap.cpio','initramfs-kcap.cpio.gz','dtb-v3e.dtb','cmdline.txt','pack_boot.py','modules.dep','module-abi-audit.json','module-dependency-closure.json','init_kexecfull','init_kexecfull.c','init_kexecfull.patch','bootv2-readback.json','build-provenance.json']
 basehash={n:shaf(BASE/n) for n in payload_names}
 for arm,kernel in ARMS.items():
  if not kernel.exists(): raise SystemExit(f'missing kernel artifact for {arm}: {kernel}')
  out=pkroot/arm; out.mkdir(exist_ok=True)
  for n in payload_names: shutil.copy2(BASE/n,out/n)
  shutil.copy2(kernel,out/'kernel.Image')
  cmdline=(out/'cmdline.txt').read_text().strip()
  imgname=f'usb-phy-core-{arm}.img'
  with (out/'pack.log').open('w') as log:
   subprocess.run([sys.executable,str(out/'pack_boot.py'),str(out/imgname),str(out/'kernel.Image'),str(out/'initramfs-kcap.cpio.gz'),str(out/'dtb-v3e.dtb'),cmdline],check=True,stdout=log)
  image=out/imgname; boot=read_bootv2(image.read_bytes())
  image_hashes[arm]=shaf(image)
  preservation={
   'base_7216_image_sha256':BASE_IMAGE_SHA,
   'cpio_byte_identical_to_7216':(out/'initramfs-kcap.cpio').read_bytes()==(BASE/'initramfs-kcap.cpio').read_bytes(),
   'cpio_gzip_byte_identical_to_7216':(out/'initramfs-kcap.cpio.gz').read_bytes()==(BASE/'initramfs-kcap.cpio.gz').read_bytes(),
   'dtb_byte_identical_to_7216':(out/'dtb-v3e.dtb').read_bytes()==(BASE/'dtb-v3e.dtb').read_bytes(),
   'cmdline_byte_identical_to_7216':(out/'cmdline.txt').read_bytes()==(BASE/'cmdline.txt').read_bytes(),
   'modules_dep_byte_identical_to_7216':(out/'modules.dep').read_bytes()==(BASE/'modules.dep').read_bytes(),
   'reader_binary_byte_identical_to_7216':(out/'init_kexecfull').read_bytes()==(BASE/'init_kexecfull').read_bytes(),
   'reader_source_byte_identical_to_7216':(out/'init_kexecfull.c').read_bytes()==(BASE/'init_kexecfull.c').read_bytes(),
   'readback_ramdisk_matches_input_gzip':boot['ramdisk_gzip_sha256']==shaf(out/'initramfs-kcap.cpio.gz'),
   'readback_dtb_matches_input':boot['dtb_sha256']==shaf(out/'dtb-v3e.dtb'),
   'readback_cmdline_matches_input':boot['cmdline']==cmdline,
   'readback_kernel_matches_arm_image':boot['kernel_sha256']==shaf(out/'kernel.Image'),
  }
  preservation['all_payloads_except_kernel_byte_identical']=all(v for k,v in preservation.items() if k.endswith('7216'))
  preservation['readback_pass']=all(v for k,v in preservation.items() if k.startswith('readback_'))
  results[arm]={'image':str(image),'image_sha256':image_hashes[arm],'kernel_sha256':shaf(out/'kernel.Image'),'bootv2_readback':boot,'preservation':preservation,'payload_input_hashes':basehash,'scope_preservation':'byte-identical CPIO/DTB/cmdline preserve 13-register table, 144 init pairs, clock contract, secondary-disabled state, 14-IIO/1964 expectations, 173 GPIO reads, all 32 module payloads, reader binary, and reader initramfs exactly; no SCM/IOMMU/EUD/DWC3/redriver/UFS addition or PHY init was introduced'}
  (out/'candidate-readback.json').write_text(json.dumps(results[arm],indent=2,sort_keys=True)+'\n')
 wrapper=make_wrapper(image_hashes)
 commands=TASK/'builder/reviewed_runcommands.txt'
 commands.write_text(f'''# Controlled USB PHY core experiment — reviewed commands, NOT executed by this worker.\n# No prepare/boot was run. Each arm requires separate root authorization; Arm B is contingent on root review of Arm A results. Never run both arms automatically in sequence.\n\n# Syntax-only check performed offline: python3 -m py_compile {wrapper}\n# Optional help-only invocation permitted, not performed here:\npython3 {wrapper} --help\n\n# Future Arm A only, only after root review and separate device authorization:\npython3 {wrapper} arm-a-unpatched --boot\n# Arm A pinned image SHA256: {image_hashes['arm-a-unpatched']}\n# Arm A expectation is only a prediction: SDP registration may still fail -22 while the rest of the baseline behavior is compared.\n\n# Future Arm B only after Arm A results are reviewed and a new authorization is issued:\npython3 {wrapper} arm-b-patched --boot\n# Arm B pinned image SHA256: {image_hashes['arm-b-patched']}\n# Arm B expectation is only a prediction: no charger-cables log and continued actual SSPHY bind.\n''')
 pair={'arms':results,'pairwise':{'ramdisk_gzip_identical':results['arm-a-unpatched']['bootv2_readback']['ramdisk_gzip_sha256']==results['arm-b-patched']['bootv2_readback']['ramdisk_gzip_sha256'],'dtb_identical':results['arm-a-unpatched']['bootv2_readback']['dtb_sha256']==results['arm-b-patched']['bootv2_readback']['dtb_sha256'],'cmdline_identical':results['arm-a-unpatched']['bootv2_readback']['cmdline_sha256']==results['arm-b-patched']['bootv2_readback']['cmdline_sha256'],'only_kernel_intended_to_differ':results['arm-a-unpatched']['bootv2_readback']['kernel_sha256']!=results['arm-b-patched']['bootv2_readback']['kernel_sha256']},'reviewed_runcommands':str(commands),'reviewed_runcommands_sha256':shaf(commands),'wrapper':str(wrapper),'wrapper_sha256':shaf(wrapper),'device_execution_performed':False}
 (TASK/'evidence/boot-package-pair-audit.json').write_text(json.dumps(pair,indent=2,sort_keys=True)+'\n')
 print(json.dumps({'arm_a':image_hashes['arm-a-unpatched'],'arm_b':image_hashes['arm-b-patched'],'readback_pass':all(results[a]['preservation']['readback_pass'] for a in results),'payloads_preserved':all(results[a]['preservation']['all_payloads_except_kernel_byte_identical'] for a in results)},indent=2))
 return 0 if pair['pairwise']['ramdisk_gzip_identical'] and pair['pairwise']['dtb_identical'] and pair['pairwise']['cmdline_identical'] else 2
if __name__=='__main__': sys.exit(main())
