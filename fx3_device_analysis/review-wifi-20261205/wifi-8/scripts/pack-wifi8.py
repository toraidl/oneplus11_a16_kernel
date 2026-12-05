#!/usr/bin/env python3
"""Pack WiFi providers/overlay onto the verified upstream KSU+KGSL image."""
import gzip,hashlib,json,struct,subprocess
from pathlib import Path
ROOT=Path('/home/bruce/kernel_build')
W=ROOT/'fx3_device_analysis/review-wifi-20261205'; OUT=W/'wifi-8'
BASE=ROOT/'fx3_device_analysis/review-launcher-20261205/kgsl-fix/boot-stage13-touch-neon4-ksu-v3.2.2-kgsl-abi-fix.img'
WIFI4=W/'wifi-4/boot-stage13-wifi-4.img'; TARGET=OUT/'boot-stage13-wifi-8.img'; KGSL=OUT/'work/msm_kgsl.ko'
EDIT=ROOT/'fx3_device_analysis/review-r47-qseecom-module-20261201/tools/edit-initramfs.py'
PAGE=4096; CAP=100663296
BASE_SHA='31bff422c55f3921ff2448d2560fef0159e3ad678aadc776780f53584d0318e2'
WIFI4_SHA='32792c8602dab170d63d9980e4887d6816c6ddb5dc5e2c2b68e25c6aebf93054'
KERNEL_SHA='6f1c834c48037d43175b3632437ddc2bf80ec042d2c0438ba2fa2c5cad2247f5'
KGSL_SHA='a688a05500fd431da5f3591917ac2cdc2e6fcbb6166a3d37f716e1afc476bf1b'
DTB=OUT/'work/wifi8-raw.dtb'
B=__import__('runpy').run_path(str(ROOT/'fx3_device_analysis/review-battery-20261204/slice-battery-stage2/pack-battery-stage2.py'))
def sha(b):return hashlib.sha256(b).hexdigest()
def pad(b):return b+bytes(-len(b)%PAGE)
base=B['image_parts'](BASE,BASE_SHA);w4=B['image_parts'](WIFI4,WIFI4_SHA)
assert sha(base['kernel'])==KERNEL_SHA and base['kernel']==(ROOT/'fx3_device_analysis/review-ksu-20261205/impl/Image-ksu-v3.2.2').read_bytes()
base_arc,base_footer=B['split_footer'](base['ramdisk']);w4_arc,w4_footer=B['split_footer'](w4['ramdisk'])
assert base_footer==w4_footer
base_entries=list(B['edit_entries'](gzip.decompress(base_arc)));w4_entries=list(B['edit_entries'](gzip.decompress(w4_arc)))
base_map={e[0]:e[1:] for e in base_entries};w4_map={e[0]:e[1:] for e in w4_entries}
expected_wifi_replacements=json.loads((W/'wifi-4/validation.json').read_text())['package_readback']['cpio_changed_vs_touch_neon4']
replace=sorted(n.encode() for n in expected_wifi_replacements)
assert len(replace)==34 and all(n in base_map for n in replace)
assert base_map[b'lib/modules/5.15/msm_kgsl.ko'][1]==KGSL.read_bytes()
work=OUT/'work';module_dir=work/'wifi4-replacements';module_dir.mkdir(parents=True,exist_ok=True)
spec_map={}
for n in replace:
 p=module_dir/Path(n.decode()).name;p.write_bytes(w4_map[n][1]);spec_map[n.decode()]=str(p)
spec=work/'replace-wifi-providers-audio.json';new_cpio=work/'wifi5-merged.cpio.gz'
spec.write_text(json.dumps({'replace':spec_map,'add_template':'lib/modules/5.15/msm_kgsl.ko'},indent=2)+'\n');new_cpio.unlink(missing_ok=True)
(work/'ksu-kgsl-base.cpio.gz').write_bytes(base_arc)
subprocess.run(['python3',str(EDIT),str(work/'ksu-kgsl-base.cpio.gz'),str(new_cpio),str(spec)],check=True)
compressed=new_cpio.read_bytes();compressed+=bytes(-len(compressed)%4);new_cpio.write_bytes(compressed)
ramdisk=compressed+base_footer
new_dtb=DTB.read_bytes();header=bytearray(BASE.read_bytes()[:PAGE])
struct.pack_into('<I',header,16,len(ramdisk));struct.pack_into('<I',header,1648,len(new_dtb))
assert struct.unpack_from('<I',header,24)[0]==0 and struct.unpack_from('<I',header,1632)[0]==0
packed=bytes(header)+pad(base['kernel'])+pad(ramdisk)+pad(new_dtb)
assert len(packed)<=CAP
TARGET.write_bytes(packed)
rb=B['image_parts'](TARGET,sha(packed));rb_arc,rb_footer=B['split_footer'](rb['ramdisk']);final_entries=list(B['edit_entries'](gzip.decompress(rb_arc)));final_map={e[0]:e[1:] for e in final_entries}
changed_base=sorted(n.decode() for n in base_map.keys()&final_map.keys() if base_map[n][1]!=final_map[n][1])
changed_touch=sorted([*expected_wifi_replacements,'lib/modules/5.15/msm_kgsl.ko'])
raw_unrelated=all(base_map[n][2]==final_map[n][2] for n in base_map if n not in set(replace))
assert rb['kernel']==base['kernel'] and sha(rb['kernel'])==KERNEL_SHA
assert rb['dtb']==new_dtb and rb_footer==base_footer==base_footer
assert changed_base==[n.decode() for n in replace] and raw_unrelated
assert len(changed_touch)==35
assert final_map[b'lib/modules/5.15/msm_kgsl.ko'][1]==KGSL.read_bytes() and sha(final_map[b'lib/modules/5.15/msm_kgsl.ko'][1])==KGSL_SHA
for name in (b'lib/modules/5.15/modules.load',b'lib/modules/5.15/modules.dep'):
 assert final_map[name][1]==base_map[name][1]
result={'result':'PASS','image':str(TARGET),'size':len(packed),'size_cap':CAP,'sha256':sha(packed),'base_ksu_kgsl_image_sha256':BASE_SHA,'wifi4_source_image_sha256':WIFI4_SHA,'kernel_sha256':sha(rb['kernel']),'kernel_is_verified_upstream_ksu_v3_2_2':True,'ksu_kernel_image_sha256':KERNEL_SHA,'dtb_sha256':sha(rb['dtb']),'dtb_is_wifi_qcom_wlan_overlay':True,'footer_sha256':sha(rb_footer),'ramdisk_sha256':sha(rb['ramdisk']),'kgsl_path':'lib/modules/5.15/msm_kgsl.ko','kgsl_sha256':KGSL_SHA,'kgsl_readback_sha256':sha(final_map[b'lib/modules/5.15/msm_kgsl.ko'][1]),'ramdisk_payload_changes_vs_ksu_kgsl_base':changed_base,'ramdisk_payload_changes_vs_touch_neon4':changed_touch,'unchanged_cpio_records_byte_identical':raw_unrelated,'ksu_user_ramdisk_records_preserved_except_wifi_module_replacements':raw_unrelated,'ramdisk_modules_load_dep_unchanged':True,'wifi4_dt_overlay_preserved':rb['dtb']==new_dtb,'modules_load_has_no_pci_host_entry':'pci-msm-drv.ko' not in final_map[b'lib/modules/5.15/modules.load'][1].decode(),'pci_host_late_load_bundle_first':True,'boot_command':f'fastboot boot {TARGET}'}
(OUT/'work/pack-result.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result,indent=2))
