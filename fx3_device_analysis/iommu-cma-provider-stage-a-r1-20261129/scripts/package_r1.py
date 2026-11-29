#!/usr/bin/env python3
"""Package Stage-A R1 by replacing only the two rebuilt module payloads in the reviewed Stage-A candidate."""
import gzip,hashlib,json,shutil,struct,subprocess,sys
from pathlib import Path
R=Path(__file__).resolve().parents[1]
A=Path('/home/bruce/kernel_build/fx3_device_analysis/iommu-cma-provider-stage-a-20261129')
OLD=A/'candidate'
EXPECTED={'old_image':'c65009283c01b4986087ef16193aecd1ac2c31c8e592a64f91b726ef7d2df5d1','old_cpio':'bcb8dce937b3976efc7605f446c4b9de71b5fefb32cf86da928e9e2b1e03a890','kernel':'0ff4cfba48ec933b9aa5683a3ccd0240e0f1640ea1cd1c544fc261e29448de0d','dtb':'712f5f1e832b36b7c69c485deec35020d06d704e89106230b2f7935ac12420e0','cmdline':'91fce6a370f0f8d4cba3a7685c3db05a90fae7554498a9d4e19c3024914b1e27','old_logger':'f42d653dbb713f5952b47269ea1928a6d41d34f6c13c7ee9de5b468ef426dd98','old_util':'8238c1a78cfd24cc6c74748b44e730cfc89d22c36722275f5c51cea9193dc37c','new_util':'764ae0f4f9c694c201b60714e56e3cede49d0299566b3c39472b513bfc052714','new_logger':'348806a82932b8998d765bf4eb3a8c9fa14b482885030a1b88a2e60adc8eea90'}
def sha(b):return hashlib.sha256(b).hexdigest()
def shaf(p):return sha(Path(p).read_bytes())
def parse_newc(data):
 rows=[];off=0
 while off+110<=len(data):
  h=data[off:off+110]
  if h[:6]!=b'070701':raise ValueError(f'bad newc magic at {off}')
  f=[int(h[6+i*8:14+i*8],16) for i in range(13)];ns,sz=f[11],f[6];no=off+110
  name=data[no:no+ns-1].decode();po=(no+ns+3)&~3;end=po+sz;nxt=(end+3)&~3
  rows.append({'name':name,'fields':f[:],'payload':data[po:end],'raw':data[off:nxt]});off=nxt
  if name=='TRAILER!!!':return rows
 raise ValueError('missing trailer')
def newc_entry(name,payload,fields):
 f=fields[:];f[6]=len(payload);enc=name.encode()+b'\0';f[11]=len(enc)
 h=b'070701'+b''.join(f'{x:08x}'.encode() for x in f);rec=h+enc;rec+=b'\0'*((-len(rec))&3);rec+=payload;rec+=b'\0'*((-len(rec))&3);return rec
def read_bootv2(image):
 if image[:8]!=b'ANDROID!':raise ValueError('bad boot magic')
 ks=struct.unpack_from('<I',image,8)[0];rs=struct.unpack_from('<I',image,16)[0];ds=struct.unpack_from('<I',image,1648)[0];page=struct.unpack_from('<I',image,36)[0];ver=struct.unpack_from('<I',image,40)[0]
 if (ver,page)!=(2,4096):raise ValueError('not boot-v2/4096')
 k0=page;r0=k0+((ks+page-1)//page)*page;d0=r0+((rs+page-1)//page)*page
 cmd=image[64:576].split(b'\0',1)[0]+image[608:1632].split(b'\0',1)[0]
 return {'header_version':ver,'page_size':page,'kernel_size':ks,'ramdisk_size':rs,'dtb_size':ds,'kernel_offset':k0,'ramdisk_offset':r0,'dtb_offset':d0,'kernel_sha256':sha(image[k0:k0+ks]),'ramdisk_gzip_sha256':sha(image[r0:r0+rs]),'dtb_sha256':sha(image[d0:d0+ds]),'cmdline':cmd.decode(),'cmdline_sha256':sha(cmd),'kernel_padding_valid':not any(image[k0+ks:r0]),'ramdisk_padding_valid':not any(image[r0+rs:d0])}
def logical_compare(oldrows,newrows):
 old={r['name']:r for r in oldrows};new={r['name']:r for r in newrows}
 added=sorted(set(new)-set(old));removed=sorted(set(old)-set(new));changed=[];meta=[]
 for n in sorted(set(old)&set(new)):
  a=old[n];b=new[n]
  if a['payload']!=b['payload']:changed.append(n)
  fa=a['fields'][:];fb=b['fields'][:];fa[6]=fb[6]=0
  if fa!=fb:meta.append(n)
 return {'added':added,'removed':removed,'payload_changed':changed,'metadata_changed_except_filesize':meta,'order_identical':[r['name'] for r in oldrows]==[r['name'] for r in newrows]}
def build(outdir):
 outdir.mkdir(parents=True,exist_ok=True)
 for p,key in [(OLD/'usb-cascade-repair.img','old_image'),(OLD/'initramfs-kcap.cpio','old_cpio'),(OLD/'kernel.Image','kernel'),(OLD/'dtb-v3e.dtb','dtb'),(OLD/'cmdline.txt','cmdline'),(R/'out/modules/qcom_iommu_util.ko','new_util'),(R/'out/modules/iommu-logger.ko','new_logger')]:
  if shaf(p)!=EXPECTED[key]:raise RuntimeError(f'{p} pin mismatch')
 rows=parse_newc((OLD/'initramfs-kcap.cpio').read_bytes())
 byname={r['name']:r for r in rows}
 if sha(byname['modules/qcom_iommu_util.ko']['payload'])!=EXPECTED['old_util'] or sha(byname['modules/iommu-logger.ko']['payload'])!=EXPECTED['old_logger']:raise RuntimeError('old packaged module pin mismatch')
 replacement={'modules/qcom_iommu_util.ko':(R/'out/modules/qcom_iommu_util.ko').read_bytes(),'modules/iommu-logger.ko':(R/'out/modules/iommu-logger.ko').read_bytes()}
 out=[]
 for r in rows:
  if r['name'] in replacement:out.append(newc_entry(r['name'],replacement[r['name']],r['fields']))
  else:out.append(r['raw'])
 cpio=b''.join(out);newrows=parse_newc(cpio);gz=gzip.compress(cpio,compresslevel=9,mtime=0)
 (outdir/'initramfs-kcap.cpio').write_bytes(cpio);(outdir/'initramfs-kcap.cpio.gz').write_bytes(gz)
 for name in ('kernel.Image','dtb-v3e.dtb','cmdline.txt','pack_boot.py','init_kexecfull','init_kexecfull.c','modules.dep'):
  shutil.copy2(OLD/name,outdir/name)
 cmdline=(outdir/'cmdline.txt').read_text().strip()
 subprocess.run([sys.executable,str(outdir/'pack_boot.py'),str(outdir/'usb-cascade-repair.img'),str(outdir/'kernel.Image'),str(outdir/'initramfs-kcap.cpio.gz'),str(outdir/'dtb-v3e.dtb'),cmdline],check=True,stdout=subprocess.DEVNULL)
 image=(outdir/'usb-cascade-repair.img').read_bytes();boot=read_bootv2(image)
 if boot['kernel_sha256']!=EXPECTED['kernel'] or boot['dtb_sha256']!=EXPECTED['dtb'] or boot['cmdline_sha256']!=EXPECTED['cmdline']:raise RuntimeError('boot readback pin failure')
 (outdir/'bootv2-readback.json').write_text(json.dumps(boot,indent=2,sort_keys=True)+'\n')
 diff=logical_compare(rows,newrows);diff['order_identical']= [r['name'] for r in rows]==[r['name'] for r in newrows]
 diff.update({'old_cpio_sha256':EXPECTED['old_cpio'],'new_cpio_sha256':sha(cpio),'new_cpio_gzip_sha256':sha(gz),'image_sha256':sha(image),'modules_dep_changed':False,'modules_dep_explanation':'modules.dep is byte-identical because the replacement modules have the same filenames and the same secure_buffer dependency; no dependency-list edit was needed'})
 (outdir/'newc-readback-diff-vs-stagea.json').write_text(json.dumps(diff,indent=2,sort_keys=True)+'\n')
 mods={r['name']:r['payload'] for r in newrows if r['name'].startswith('modules/') and r['name'].endswith('.ko')}
 if len(mods)!=34 or diff['payload_changed']!=['modules/iommu-logger.ko','modules/qcom_iommu_util.ko'] or diff['added'] or diff['removed'] or diff['metadata_changed_except_filesize'] or not diff['order_identical']:raise RuntimeError('newc logical diff failure '+json.dumps(diff,sort_keys=True))
 return {'image':sha(image),'cpio':sha(cpio),'gz':sha(gz),'diff':diff}
def main():
 one=build(R/'candidate');two=build(R/'candidate-repro')
 repro=(R/'candidate/usb-cascade-repair.img').read_bytes()==(R/'candidate-repro/usb-cascade-repair.img').read_bytes()
 subprocess.run([sys.executable,str(R/'builder/audit_module_abi.py'),str(R/'candidate/initramfs-kcap.cpio.gz'),'--kernel-image',str(R/'candidate/kernel.Image'),'--kernel-symvers',str(R/'source/kernel/kernel-Module.symvers'),'--peer-symvers',str(R/'source/kernel/peer-Module.symvers'),'--report',str(R/'candidate/module-abi-audit.json')],check=True,stdout=subprocess.DEVNULL)
 abi=json.loads((R/'candidate/module-abi-audit.json').read_text())
 subprocess.run([sys.executable,str(R/'builder/audit_load_order.py')],check=True,cwd=R,stdout=subprocess.DEVNULL)
 closure=json.loads((R/'evidence/module-load-order-closure.json').read_text())
 prov={'image_sha256':one['image'],'candidate_cpio_sha256':one['cpio'],'candidate_cpio_gzip_sha256':one['gz'],'package_rebuild_byte_identical':repro,'module_count':34,'abi':{'all_import_crcs_match':abi['all_import_crcs_match'],'total_imports':abi['total_imports'],'kernel_imports_checked':abi['kernel_imports_checked'],'peer_imports_checked':abi['peer_imports_checked'],'mismatches':abi['mismatches'],'untracked_imports':abi['untracked_imports'],'module_layout_crc':abi['module_layout_crc']},'closure_result':closure['result'],'newc_diff':one['diff'],'kernel_sha256':EXPECTED['kernel'],'dtb_sha256':EXPECTED['dtb'],'cmdline_sha256':EXPECTED['cmdline'],'device_operations_performed':False}
 (R/'candidate/build-provenance.json').write_text(json.dumps(prov,indent=2,sort_keys=True)+'\n')
 print(json.dumps(prov,indent=2,sort_keys=True))
 return 0 if repro and abi['all_import_crcs_match'] and closure['result']=='PASS' else 1
if __name__=='__main__':raise SystemExit(main())
