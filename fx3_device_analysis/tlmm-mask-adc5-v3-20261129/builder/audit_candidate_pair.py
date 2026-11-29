#!/usr/bin/env python3
"""Read-only final audit of the two mask-baseline-derived candidate packages."""
import hashlib, importlib.util, json
from pathlib import Path
TASK=Path(__file__).resolve().parents[1]
BUILD=TASK/'builder'
spec=importlib.util.spec_from_file_location('candidate_builder',BUILD/'build_candidate_pair.py')
b=importlib.util.module_from_spec(spec);spec.loader.exec_module(b)
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def recs(p):return {r['name']:r for r in b.parse_newc(p.read_bytes())}
base=TASK/'source/input/mask-baseline';a=TASK/'candidates/arm-a-smb5-consumer';c=TASK/'candidates/arm-b-provider-only'
assert sha(base/'usb-cascade-repair.img')==b.BASE_EXPECTED['usb-cascade-repair.img']
assert sha(base/'kernel.Image')==b.BASE_EXPECTED['kernel.Image']
assert sha(base/'dtb-v3e.dtb')==b.BASE_EXPECTED['dtb-v3e.dtb']
assert sha(base/'cmdline.txt')==b.BASE_EXPECTED['cmdline.txt']
proof=json.loads((base/'dtbo-merge-evidence.json').read_text())
assert proof['overlay_preserved_candidate_mask'] and proof['gpio_reserve_cells_candidate_after_overlay']==[28,4,40,4]
assert proof['effective_candidate_after_stock_overlay_sha256']==sha(base/'candidate-effective-base-plus-stock-dtbo.dtb')
basec=recs(base/'initramfs-kcap.cpio'); ar=recs(a/'initramfs-kcap.cpio'); cr=recs(c/'initramfs-kcap.cpio')
assert set(ar)==set(cr)
pair=[n for n in sorted(ar) if ar[n]['payload']!=cr[n]['payload'] or ar[n]['fields']!=cr[n]['fields']]
assert pair==['init']
changes=[n for n in sorted(set(basec)|set(ar)) if n not in basec or n not in ar or basec[n]['payload']!=ar[n]['payload'] or basec[n]['fields']!=ar[n]['fields']]
assert set(changes)=={'init','modules/modules.dep','modules/rtc-pm8xxx.ko','modules/qcom-vadc-common.ko','modules/qcom-spmi-adc5.ko','modules/qpnp-smb5-main.ko'},changes
for out in (a,c):
 assert sha(out/'kernel.Image')==b.BASE_EXPECTED['kernel.Image']
 assert sha(out/'dtb-v3e.dtb')==b.BASE_EXPECTED['dtb-v3e.dtb']
 assert (out/'cmdline.txt').read_bytes()==(base/'cmdline.txt').read_bytes()
 audit=json.loads((out/'module-abi-audit.json').read_text())
 assert audit['all_import_crcs_match'] and not audit['mismatches'] and not audit['untracked_imports']
 assert (audit['total_imports'],audit['kernel_imports_checked'],audit['peer_imports_checked'])==(1261,1203,58)
 modules=[n for n in ar if n.startswith('modules/') and n.endswith('.ko')]
 assert len(modules)==28
 img=(out/'usb-cascade-repair.img').read_bytes()
 br=b.verify_boot(img,(out/'kernel.Image').read_bytes(),(out/'initramfs-kcap.cpio.gz').read_bytes(),(out/'dtb-v3e.dtb').read_bytes(),(out/'cmdline.txt').read_bytes().rstrip(b'\n'))
 assert br['component_readback']=='PASS'
 src=(out/'init_kexecfull.c').read_text()
 assert 'fx3_diag_real_direction_first=0 fx3_diag_real_direction_last=1000000' in src
 assert 'fx3_diag_force_input_first=0 fx3_diag_force_input_last=-1' in src
 assert 'fx3_diag_skip_direction=-1' in src and 'fx3_diag_skip_range_first=0 fx3_diag_skip_range_last=-1' in src
 assert 'fx3_diag_real_direction_last=22' not in src and 'fx3_diag_force_input_first=23' not in src and 'fx3_diag_force_input_last=45' not in src
 assert 'source=sysfs gpio-reserved-ranges_hex=' in src and '/sys/firmware/devicetree/base/soc/pinctrl@f000000/gpio-reserved-ranges' in src
 for cond in ('prop_has_token(pc,pn,"qcom,spmi-pmic")','prop_be32(reg)==0x3100','prop_be32(sid)==2','OF_FULLNAME=/soc/qcom,spmi@c440000/qcom,pm8150b@2/vadc@3100','driver_link_bound','DRIVER=qcom-spmi-adc5'):
  assert cond in src,cond
 assert 'required_channels_reference=' in src and 'ADC5-CHANNEL-REFERENCE-STATIC' in src
 live_block=src[src.index('static void diag_rtc_adc(void)'):src.index('static void diag_tlmm_reserved_ranges_live(void)')]
 assert live_block.index('smb5_io_channel_names=') < live_block.index('if(adc){')
 assert live_block.index('required_channels_reference=') < live_block.index('if(adc){')
 assert 'FX3DIAG: ADC5-DT-METADATA source=' not in src
 if out==a:assert src.count('loadrep("/modules/qpnp-smb5-main.ko");')==1
 else:assert 'PROVIDER_ONLY smb5_load=0' in src and 'loadrep("/modules/qpnp-smb5-main.ko");' not in src
 for row in (out/'SHA256SUMS.txt').read_text().splitlines():
  digest,rel=row.split('  ',1);assert sha(out/rel)==digest,(out,rel)
print(json.dumps({'baseline_image_sha256':sha(base/'usb-cascade-repair.img'),'baseline_to_arm_a_exact_delta':changes,'paired_cpio_difference':pair,'arm_a_image_sha256':sha(a/'usb-cascade-repair.img'),'arm_b_image_sha256':sha(c/'usb-cascade-repair.img'),'module_count':28,'imports':1261,'bootv2_component_readback':'PASS','dtbo_mask_readback':'PASS','strict_sid2_adc_gate':'PASS','provider_only_vs_single_smb5_load':'PASS','candidate_manifests':'PASS'},indent=2))
