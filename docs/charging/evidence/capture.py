#!/usr/bin/env python3
"""Replay the offline Find X3 charging audit. Only --output and temporary files are written."""

import argparse
import gzip
import hashlib
import json
import re
import struct
import subprocess
import tarfile
import tempfile
import zlib
from pathlib import Path

def fdt_members(data):
    members = []
    offset = 0
    while offset < len(data):
        magic, size = struct.unpack_from('>2I', data, offset)
        if magic != 0xD00DFEED or size < 40 or offset + size > len(data):
            raise ValueError(f'Invalid FDT at offset {offset}')
        members.append({'offset_in_dtb': offset, 'bytes': size,
                        'sha256': hashlib.sha256(data[offset:offset + size]).hexdigest()})
        offset += size
    return members


def inspect_dtbo(entry, merge_record, input_record):
    overlay = entry.read_bytes()
    report = json.loads(merge_record.read_text())
    archived = next(item for item in json.loads(input_record.read_text())['files']
                    if item['name'] == 'dtbo.img')
    table = report['dtbo_table']
    spec = table['entry0']
    fields = (int(table['magic'], 16), table['total_size'], table['header_size'],
              table['entry_size'], table['entry_count'], table['entries_offset'],
              table['page_size'], table['version'], spec['dt_size'], spec['dt_offset'],
              spec['id'], spec['rev'], *spec['custom'])
    header = struct.pack('>16I', *fields)
    assert len(header) == spec['dt_offset'] and len(overlay) == spec['dt_size']
    logical = header + overlay
    assert len(logical) == table['total_size']
    partition = logical.ljust(archived['size'], b'\0')
    result = {'archive_partition_bytes': len(partition),
              'logical_image_bytes': len(logical),
              'logical_image_sha256': hashlib.sha256(logical).hexdigest(),
              'entry_sha256': hashlib.sha256(overlay).hexdigest(),
              'padded_partition_sha256': hashlib.sha256(partition).hexdigest()}
    assert result['entry_sha256'] == report['dtbo_entry_sha256']
    assert result['padded_partition_sha256'] == report['dtbo_img_sha256'] == archived['sha256']
    return result


def inspect_stock_tree(path):
    names = ('mp2650', 'rk826', 'da9313', 'bq27541', 'qpnp-smb5', 'qpnp,fg',
             'chgpump', 'usb-pdphy')
    fields = ('status', 'compatible', 'reg', 'qcom,vbatt_num',
              'qcom,vooc_project', 'qcom,batt_bq28z610')
    numeric_fields = {'reg', 'qcom,vbatt_num', 'qcom,vooc_project'}
    nodes = {}
    with tarfile.open(path) as archive:
        for member in archive.getmembers():
            if not member.isdir() or not any(k in member.name.rsplit('/', 1)[-1] for k in names):
                continue
            properties = {}
            for name in fields:
                try:
                    with archive.extractfile(member.name + '/' + name) as entry:
                        value = entry.read()
                except KeyError:
                    continue
                if not value:
                    properties[name] = True
                elif name in numeric_fields:
                    properties[name] = value.hex()
                else:
                    properties[name] = value.rstrip(b'\0').decode()
            nodes[member.name] = properties
    return nodes


def inspect_boot(images):
    stock_config = None
    output = {}
    for path in images:
        data = path.read_bytes()
        assert data[:8] == b'ANDROID!'
        le = lambda off: struct.unpack_from('<I',data,off)[0]
        page, version = le(36), le(40)
        assert version == 2
        signed = lambda blob: {'bytes':len(blob),'sha256':hashlib.sha256(blob).hexdigest()}
        kernel = data[page:page+le(8)]
        offset = page + sum((le(off)+page-1)//page*page for off in (8,16,24,1632))
        dtb = data[offset:offset+le(1648)]
        assert offset + len(dtb) <= len(data)
        whole = dict(boot=signed(data),kernel=signed(kernel),dtb=signed(dtb),dtb_offset=offset,header_version=version,page=page, first_kernel_bytes=kernel[:8].hex())
        if dtb:
            whole['fdt_members'] = fdt_members(dtb)
        payload = kernel
        if kernel.startswith(bytes.fromhex('02214c18')) or kernel.startswith(bytes.fromhex('04224d18')):
            res = subprocess.run(['lz4','-dc'],input=kernel,capture_output=True)
            whole['decompress'] = {'command':'lz4 -dc','returncode':res.returncode,'stderr':res.stderr.decode(errors='replace')}
            payload = res.stdout
        elif kernel.startswith(b'\x1f\x8b'):
            payload = gzip.decompress(kernel)
        for tag in [b'Linux version ']:
            pos = payload.find(tag)
            if pos >= 0: whole['banner']=payload[pos:payload.index(b'\0',pos)].decode(errors='replace')
        start, end = payload.find(b'IKCFG_ST'), payload.find(b'IKCFG_ED')
        if 0 <= start < end:
            conf=gzip.decompress(payload[start+8:end])
            whole['ikconfig'] = signed(conf)
            if path.name == 'stock-boot-sde11.img':
                stock_config = conf
            whole['ikconfig_charging']=[x for x in conf.decode().splitlines() if x.startswith(('CONFIG_OPLUS_','CONFIG_QPNP_','CONFIG_IKCONFIG','CONFIG_POWER_SUPPLY','CONFIG_EXTCON','CONFIG_USB_PD','CONFIG_QCOM_QPNP','CONFIG_I2C_QCOM')) and any(t in x for t in ('CHARG','CHG','USB','SMB','BATT','VOOC','FG_','QG','SHORT','GENI','PROJECT','IKCONFIG'))]
        else:
            whole['ikconfig'] = None
        output[str(path)]=whole
    return output, stock_config


def inspect_ramdisk(images, path1):
    output={}
    for path in images:
        data=path.read_bytes()
        page=struct.unpack_from('<I',data,36)[0]
        ks,rs=struct.unpack_from('<I4xI',data,8)
        start=page+(ks+page-1)//page*page
        ramdisk=data[start:start+rs]
        if ramdisk[:2]==b'\x1f\x8b':
            ramdisk=zlib.decompress(ramdisk,31)
        elif ramdisk[:4] in (bytes.fromhex('02214c18'),bytes.fromhex('04224d18')):
            ramdisk=subprocess.run(['lz4','-dc'],input=ramdisk,capture_output=True,check=True).stdout
        idx=0
        result={'total_module_records':0,'charging_modules':{},'charging_modules_load':{},'charging_modules_dep':{}}
        terms=('smb5','voter','bq28','chg','battery','extcon','geni','qmp','dwc3','pdphy','usbpd','snps','adc5','revid','qusb','spmi')
        while idx+110 <= len(ramdisk):
            assert ramdisk[idx:idx+6] in (b'070701',b'070702'), (idx,ramdisk[idx:idx+6])
            size=int(ramdisk[idx+54:idx+62],16)
            namesize=int(ramdisk[idx+94:idx+102],16)
            name=ramdisk[idx+110:idx+110+namesize-1].decode()
            pos=(idx+110+namesize+3)//4*4
            blob=ramdisk[pos:pos+size]
            idx=(pos+size+3)//4*4
            if name=='TRAILER!!!':
                break
            if name.endswith('.ko'):
                result['total_module_records']+=1
                if any(t in name.lower() for t in terms):
                    result['charging_modules'][name]=hashlib.sha256(blob).hexdigest()
                if 'smb5' in name and path.name.startswith('boot-integrated-28'):
                    result['smb5_cmp_path1'] = blob == path1.read_bytes()
                    with tempfile.NamedTemporaryFile(suffix='.ko') as tmp:
                        tmp.write(blob)
                        tmp.flush()
                        info = subprocess.run(['modinfo',tmp.name],text=True,capture_output=True,check=True).stdout
                    result['smb5_modinfo'] = '\n'.join(info.splitlines()[1:])
            for end,key in (('modules.load','charging_modules_load'),('modules.dep','charging_modules_dep')):
                if name.endswith(end):
                    result[key][name]=[x for x in blob.decode().splitlines() if any(t in x.lower() for t in terms)]
        output[str(path)]=result
    return output


def count_smb5(a, b, c, f):
    sources = {k: [p.read_text() for p in paths] for k, paths in {
        'A': [a/'qpnp-smb5.c', a/'smb5-lib.c'],
        'B': [b],
        'C': [c/'qpnp-smb5.c', c/'smb5-lib.c'],
    }.items()}
    out = {}
    for label, parts in sources.items():
        data = '\n'.join(parts)
        properties = {}
        for name, body in re.findall(r'enum power_supply_property\s+(\w+)\s*\[\s*\]\s*=\s*\{(.*?)\};', data, re.S):
            properties[name] = sorted(set(re.findall(r'POWER_SUPPLY_PROP_\w+', body)))
        irq = re.search(r'smb5_irqs\[\]\s*=\s*\{(.*?)\n\};', data, re.S)
        dt = sorted(set(re.findall(r'"((?:qcom|oplus),[^"\\\n\t ]+)"', data)))
        voters = sorted(set(re.findall(r'\b(?:create_votable|find_votable)\s*\(\s*"([^"]+)"', data)))
        includes = sorted(set(re.findall(r'^\s*#include\s+[<"]([^>"]+)[>"]', data, re.M)))
        symbols = sorted(set(re.findall(r'\b(oplus_[\w]+|usbpd_[\w]+|iio_[\w]+)\s*\(', data)))
        out[label] = dict(lines=[len(x.splitlines()) for x in parts], dt_string_literals=dt, irq_names=sorted(set(re.findall(r'\.name\s*=\s*"([^"]+)"', irq[1])) if irq else []), literal_votables=voters, symbol_call_or_definition_identifiers=symbols, property_arrays=properties, includes=includes)
    for left, right in (('A','B'), ('A','C'), ('B','C')):
        delta = {}
        for key in ('dt_string_literals', 'irq_names', 'literal_votables'):
            ls, rs = (set(out[i][key]) for i in (left,right))
            delta[key] = {'shared':len(ls & rs), 'left_only':sorted(ls-rs),'right_only':sorted(rs-ls)}
        lp, rp = (set().union(*(out[i]['property_arrays'].values())) for i in (left,right))
        delta['all_properties'] = {'shared':len(lp & rp),'left_only':sorted(lp-rp),'right_only':sorted(rp-lp)}
        out[left+'_'+right]=delta
    out['file_diffs'] = {}
    for ff in ('qpnp-smb5.c','smb5-lib.c','smb5-reg.h','smb5-lib.h'):
        for label,l,r in [('A_C',a/ff,c/ff),('C_PATH1',c/ff,f/ff)]:
            res = subprocess.run(['git','diff','--no-index','--numstat',str(l),str(r)],text=True,capture_output=True)
            if res.returncode not in (0,1): raise SystemExit(res.stderr)
            out['file_diffs'][label+'_'+ff] = res.stdout.strip().split('\t')[:2] if res.stdout.strip() else ['0','0']
    return out


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--workspace', type=Path, default=Path('/home/bruce/kernel_build'))
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    w = args.workspace
    a = Path('/home/bruce/android_kernel_oneplus_sm8250')
    c = w / 'oneplus11_a16/kernel_platform/msm-kernel'
    d = Path('/home/bruce/kernel_build_findx3pro/kernel/msm-5.4')
    s = w / '.kernel-sources/e5-src'
    build = w / '.kernel-sources/e5d9-v8-kernel-out'
    e = w / 'fx3_device_analysis'
    o = a / 'drivers/power/oplus'
    qb = 'drivers/power/supply/qcom'
    v = o / 'charger_ic/oplus_battery_msm8250.c'
    neon = e / 'review-charging-20261205'
    path1 = neon / 'impl/smb5-path1/src'
    quiesce = e / 'apid31-quiesce-v2-20261129'
    hsphy = e / 'hsphy-dpdm-smb5-20261129'
    sp = e / 'smb5-provider-candidate-20261129'
    old = e / 'stock-noise-baseline-20261203'
    eu = e / 'bringup-20261207'
    images = [e / 'stock-boot-sde11.img', eu / 'boot28/boot-integrated-28-enforcing.img']
    records = {}
    inputs = set()
    replay = ['python3', 'docs/charging/evidence/capture.py', '--workspace', str(w),
              '--output', str(args.output)]
    def run(key, *argv, expected=(0,)):
        cmd = list(map(str, argv))
        result = subprocess.run(cmd, text=True, capture_output=True)
        if result.returncode not in expected:
            raise SystemExit(f'{key}: {result.returncode}: {result.stderr}')
        records[key] = dict(argv=cmd, exit=result.returncode, stdout=result.stdout,
                            stderr=result.stderr)
    def lines(key, pattern, *paths, limit=75):
        inputs.update(paths)
        run(key, 'rg', '--color=never', '--max-columns', '320', '--max-columns-preview',
            '-n', '-m', str(limit), '-e', pattern, *paths, expected=(0,1))
    def excerpt(key, start, end, path):
        inputs.add(path)
        run(key, 'awk', f'NR >= {start} && NR <= {end} {{print NR ":" $0}}', path)
    def sha(key, paths):
        inputs.update(paths)
        run(key, 'sha256sum', *paths)
    for key, root in [('419', a), ('515_donor', c), ('54_donor', d)]:
        run('git_' + key, 'git', '-C', root, 'rev-parse', 'HEAD')
    run('git_latest_419_refs', 'git', '-C', a, 'for-each-ref', '--count=10',
        '--sort=-committerdate', '--format=%(committerdate:short) %(refname:short) %(objectname)',
        'refs/heads', 'refs/remotes')
    run('git_419_charging_clean', 'git', '-C', a, 'status', '--porcelain',
        '--', 'drivers/power', 'arch/arm64/configs', 'arch/arm64/boot/dts/vendor/20061')
    run('git_419_A_history', 'git', '-C', a, 'log', '-6', '--format=%h %s',
        '--', qb + '/qpnp-smb5.c', qb + '/smb5-lib.c')
    for p in (s / qb, s / 'drivers/power/oplus', s / 'include/linux/usb/usbpd.h'):
        run('missing_' + p.name, 'ls', '-ld', p, expected=(0,2))
    run('v1_symlinks', 'ls', '-ld', *(o/'v1'/f for f in ('oplus_charger.c','oplus_adapter.c',
        'oplus_vooc.c','oplus_gauge.c','charger_ic','gauge_ic','vooc_ic','adapter_ic','chargepump_ic')))
    excerpt('419_native_exclusion', 1, 29, a/qb/'Makefile')
    excerpt('419_config_reference', 465, 495, a/'arch/arm64/configs/vendor/kona-perf_defconfig')
    lines('419_top_flags', 'OPLUS_FEATURE_CHG_BASIC|BRAND_SHOW_FLAG|KBUILD_CFLAGS.*myfeature',
          a/'Makefile', a/'OplusKernelEnvConfig.mk', a/'drivers/power/Makefile')
    lines('419_oplus_kconfig', 'OPLUS_SM8250|OPLUS_CHARGER|OPLUS_CHG_V2|^.*source.*v1',
          o/'Kconfig', o/'v1/Kconfig', a/'drivers/power/Kconfig')
    excerpt('419_v1_selection', 1, 34, o/'Makefile')
    excerpt('419_v1_builtins', 301, 361, o/'v1/Makefile')
    excerpt('419_8250_objects', 278, 300, o/'charger_ic/Makefile')
    for group in ('gauge_ic','vooc_ic','adapter_ic','chargepump_ic'):
        excerpt('419_'+group+'_objects', 1, 35, o/group/'Makefile')
    lines('419_B_anchors', r'smb5_irqs\[|qcom,qpnp-smb5|^static .*smb5_.*(suspend|resume|shutdown|remove|probe|psy_init|parse_dt)|^static .*smb5_.*props\[|^.*usbpd_.*\(|^irqreturn_t .*irq_handler|^static .*smblib_.*(dpdm|votable|extcon)|^.*VBUS|batt_auth|oplus_configfs|^#include|chargerid_switch_gpio_init|usbtemp_dischg_action|_pd_setup\(|register_oplus_pdsvooc_svid|^static const struct dev_pm_ops',v,limit=225)
    excerpt('419_B_gate', 17164, 17210, v)
    excerpt('419_B_pm', 16857, 16936, v)
    excerpt('419_B_pdpump', 16710, 16765, v)
    lines('419_A_anchors', r'^static .*smb5_.*(irqs|probe|remove|shutdown|configure_typec|_props\[)|^irqreturn_t .*irq_handler|smblib_request_dpdm|smblib_notify_extcon|smblib_create_votables|^int smblib_set_prop_pd_active|qcom,qpnp-smb5',a/qb/'qpnp-smb5.c',a/qb/'smb5-lib.c',limit=90)
    lines('515_C_anchors', r'^static .*smb5_.*(irqs|probe|remove|shutdown|configure_typec|_props\[)|^irqreturn_t .*irq_handler|smblib_request_dpdm|smblib_notify_extcon|smblib_create_votables|^int smblib_set_prop_pd_active|qcom,pm8150-smb5|smb5_iio_init|smblib_.*connector_temp',c/qb/'qpnp-smb5.c',c/qb/'smb5-lib.c',limit=100)
    for name in ('qpnp-smb5.c','smb5-lib.c','smb5-reg.h','smb5-iio.c','smb5-lib.h','pmic-voter.c'):
        paths = [p/name for p in (c/qb,d/qb,path1,quiesce/'modules/qpnp-smb5',
                 hsphy/'source/input/evidence',a/qb) if (p/name).is_file()]
        sha('donor_' + name, paths)
        run('donor_candidate_delta_'+name,'git','diff','--no-index','--numstat', d/qb/name, path1/name,expected=(0,1))
    for name in ('qpnp-smb5.c','smb5-lib.c'):
        run('path1_'+name+'_diff','diff','-u',c/qb/name,path1/name,expected=(0,1))
    excerpt('build_path1', 1, 15, neon/'impl/smb5-path1/kbuild.log')
    excerpt('build_path1_object_list', 1, 10, path1/'Kbuild')
    excerpt('quiesce_v2', 10, 53, quiesce/'REBUILD.md')
    excerpt('old_HS_PHY', 18, 48, hsphy/'report/INHERITED_RUNTIME_EVIDENCE.md')
    excerpt('old_SMB5_provider', 5, 27, sp/'DEPENDENCY_AUDIT.md')
    excerpt('old_charging_plan', 65, 83, neon/'SOL-PLAN.md')
    excerpt('old_charging_report', 55, 68, neon/'impl/REPORT.md')
    excerpt('old_usb_loss', 12667, 12676, e/'PROGRESS.md')
    excerpt('old_neon2', 6, 35, neon/'runtime-20261205-neon2/FINDINGS.md')
    excerpt('old_neon3', 9, 38, neon/'runtime-20261206-neon3/FINDINGS.md')
    excerpt('old_neon1', 8, 20, neon/'runtime-20261205/FINDINGS.md')
    excerpt('boot28_live', 1, 23, eu/'boot28/live-boot28-verify.txt')
    excerpt('stock_runtime_id', 1, 6, old/'identity-stock.txt')
    lines('stock_runtime_signals', r'Linux version 4\.19\.325|mp2650_driver_probe.*success|bq27541_driver_probe success|da9313_driver_probe|QPNP SMB5 probed successfully|Type-C Source \(default\) connected|recv data:0x53|fw_path:fastchg/20061|Source.Capabilities|PS_RDY|PM: suspend (entry|exit)',
          old/'dmesg-stock.txt', old/'dmesg-stock-150s.txt', limit=30)
    excerpt('stock_usb', 1, 29, e/'exp-boot1/device-logs/stock-usb-speed-20261130.txt')
    overlay_record = hsphy/'source/input/mask-baseline/dtbo-merge-evidence.json'
    dtbo_inputs = e/'tlmm-reserved-ranges-20261129/source/input/INPUTS.json'
    excerpt('stock_overlay', 1, 48, overlay_record)
    excerpt('stock_overlay_partition_record', 150, 157, dtbo_inputs)
    run('frozen_stock_dtb_indices', 'rg', '-H', '-o',
        r'androidboot\.(dtb_idx|dtbo_idx)=[^[:space:]]+', e/'live/cmdline.txt')
    inputs.update((e/'live/cmdline.txt', e/'live/config.gz', e/'live/device-tree.tar'))
    lines('recent_fast_audit', r'^[-1-9#]|^\| \*\*',eu/'chg/FAST_CHARGE_AUDIT.md',limit=85)
    lines('recent_alternative', 'enable_svooc|fx3_fastchg.ko|default',eu/'fastchg-fix/FASTCHG_FIX_REPORT.md',limit=15)
    lines('boot28_effective_refs', 'smb5|pinctrl|dtb',eu/'boot28/validation.json')
    lines('stock_board', 'mp2650|da9313|bq28z610|rk826|vooc_project|vbatt_num|short_c|oppo,chgpump|usbtemp|stm8s|dischg|qcom,oplus-pps',
          a/'arch/arm64/boot/dts/vendor/20061/kona-mtp.dtsi')
    lines('e5_effective_dt', 'qcom,qpnp-smb5|qcom,pm8150-smb5|mp2650|da9313|bq28z610|rk826|oppo,chgpump|qpnp,fg|pd_active|qcom,usb-pdphy',
          e/'review-integrated-20261206/impl-wifi18/work/final-effective.dts',limit=45)
    core = [o/f for f in ('oplus_charger.c','oplus_gauge.c','oplus_vooc.c','oplus_adapter.c',
            'oplus_chg_core.c','oplus_chg_module.h','oplus_chg_module.lds','oplus_chg_ops_manager.c',
            'oplus_configfs.c','oplus_short.c','oplus_chg_track.c')]
    ics = [o/f for f in ('charger_ic/oplus_mp2650.c','charger_ic/oplus_da9313.c',
            'charger_ic/oplus_charge_pump.c','charger_ic/oplus_usbtemp.c','charger_ic/oplus_short_ic.c',
            'gauge_ic/oplus_bq27541.c','vooc_ic/oplus_rk826.c','vooc_ic/oplus_vooc_fw.c',
            'adapter_ic/oplus_stm.c')]
    lines('v1_dependency_anchors', r'^#include|struct (file_operations|proc_ops|i2c_driver)|^.*(DEFINE_SIMPLE_DEV_PM_OPS|SIMPLE_DEV_PM_OPS|wakeup_source_register|module_i2c_driver|timer_setup|oplus_gauge_init\(|oplus_vooc_init\(|oplus_adapter_init\(|oplus_chg_module_register\(|class_create\(|oplus_usbtemp_dischg_action|bq27541_get_battery_hmac|init_gauge_auth\(|fw_update_thread\(|oplus_chg_check_vbatt_is_good\(|oplus_chg_check_tbatt_is_good\()',
          *core,*ics,limit=65)
    configfs = o/'oplus_configfs.c'
    configs = {}
    for name, body in re.findall(r'struct device_attribute\s*\*oplus_(\w+)_attributes\[\]\s*=\s*\{(.*?)\};',
                                 configfs.read_text(), re.S):
        configs[name] = re.findall(r'&dev_attr_(\w+)',body)
    lines('stock_sysfs_source', r'device_attribute \*oplus_|device_create\(|class_create\(|DEVICE_ATTR.*(authenticate|otg|usb_status|mmi_charging|fast_charge|notify_code|battery_cc|ship_mode)',
          configfs,a/'drivers/power/supply/power_supply_sysfs.c',limit=32)
    lines('target_api_headers', r'struct proc_ops|PDE_DATA|proc_create_data|probe_new|\(\*remove\)|wakeup_source_register|timer_setup|del_timer_sync|cancel_delayed_work_sync|devm_extcon_dev_register|usb_role_switch_get\(|power_supply_get_by_name|power_supply_put\(|usb_types|EXPORT_SYMBOL_NS|MODULE_IMPORT_NS|verify_namespace_is_imported|check_version\(',
          *(s/'include/linux'/f for f in ('proc_fs.h','i2c.h','pm_wakeup.h','timer.h','workqueue.h',
                'extcon-provider.h','usb/role.h','power_supply.h','export.h','module.h')),s/'kernel/module.c',limit=18)
    lines('vendor_api_abi', r'POWER_SUPPLY_PROP_(AUTHENTICATE|CHARGE_ENABLED|INPUT_SUSPEND|SHIP_MODE)|usbpd_.*(svid|pdo|phandle)|EXPORT_SYMBOL.*(find_votable|create_votable|vote\b)|QTI_POWER_SUPPLY',
          a/'include/linux/power_supply.h', a/'include/linux/usb/usbpd.h', c/'include/linux/usb/usbpd.h',
          c/qb/'pmic-voter.c',c/'include/dt-bindings/iio/qti_power_supply_iio.h',limit=20)
    lines('target_exported', r'\t(module_layout|power_supply_get_by_name|power_supply_put|power_supply_get_property|devm_power_supply_register|iio_channel_get|iio_read_channel_processed|i2c_smbus_xfer|i2c_transfer|find_votable|vote|devm_usbpd_get_by_phandle|get_project|get_boot_mode)\t',build/'Module.symvers')
    lines('target_flags', 'CONFIG_(CFI|LTO|MODVERSIONS|POWER_SUPPLY|IIO=|USB_ROLE_SWITCH|EXTCON=|I2C=|I2C_QCOM_GENI|PSTORE|FTRACE|PM_SLEEP|MODULE_SIG)',build/'.config',e/'dist-kernel.config',limit=36)
    lines('namespace_helper_search', r'\bget_mainline_symbol_namespace\b', a/'include',c/'include',s/'include',c/'drivers/power',o,limit=12)
    original = w/'oneplus11_a16/kernel_platform/out/kona-thinlto/dist/qpnp-smb5-main.ko'
    rb = hsphy/'source/input/mask-baseline/stock-dtbo-entry0'
    sha('artifact_hashes', [*images, path1/'qpnp-smb5-main.ko', original, rb])
    run('path1_vermagic','modinfo','-F','vermagic',path1/'qpnp-smb5-main.ko')
    run('dist_vermagic','modinfo','-F','vermagic',original)
    run('active_release','cat',build/'include/config/kernel.release')
    run('deliverable_prior_tree','git','-C',w,'rev-parse','HEAD')
    docs_inputs = [e/'DEVICE_AUTHORIZATION.md', e/'MODULE_LAYOUT.md',
                   e/'stock-boot-sde11.sha256', e/'review-integrated-20261206/impl/manifest.json',
                   neon/'impl/validation.json', neon/'impl/smb5-path1/smb5-lib-path1.diff',
                   neon/'impl/smb5-bms-fallback.diff', *sorted((neon/'impl').glob('pack-charging-neon*.py')),
                   *sorted((neon/'impl').glob('fx3-bq28z610-bms*.diff')),
                   path1/'smb5-iio.c', c/qb/'smb5-iio.c',
                   o/'charger_ic/oplus_battery_msm8250.h']
    for p in (build/'include/config/kernel.release', *core, *ics, *docs_inputs, rb):
        inputs.add(p)
    records['stock_artifact_readback'] = {
        'argv':replay,'output':None,
        'note':'Android boot-v2 component hashing and kernel IKCONFIG in inspect_boot'}
    boot, stock_config = inspect_boot(images)
    if stock_config is None:
        raise SystemExit('Stock IKCONFIG missing')
    records['stock_artifact_readback']['output'] = boot
    archived_config = gzip.decompress((e/'live/config.gz').read_bytes())
    assert archived_config == stock_config
    records['stock_captured_config_comparison'] = {'argv': replay,
        'input': str(e/'live/config.gz'), 'matches_embedded_config': True,
        'sha256': hashlib.sha256(archived_config).hexdigest()}
    records['stock_runtime_dt'] = {'argv': replay, 'input': str(e/'live/device-tree.tar'),
        'output': inspect_stock_tree(e/'live/device-tree.tar')}
    records['stock_dtbo_readback'] = {'argv': replay,
        'output': inspect_dtbo(rb, overlay_record, dtbo_inputs)}
    records['boot_ramdisk_readback'] = {'argv':replay,'output':inspect_ramdisk(images,path1/'qpnp-smb5-main.ko')}
    records['smb5_metrics'] = {'argv':replay,'output':count_smb5(a/qb,v,c/qb,path1)}
    records['oplus_configfs_source_attribute_names'] = {'argv':replay,'source':str(configfs),'output':configs}
    sha('source_and_archive_input_hashes', sorted(p for p in inputs if p.is_file() and p not in images
                                                 and p.name != 'PROGRESS.md'))
    args.output.mkdir(parents=True, exist_ok=True)
    (args.output/'stock-155.config').write_bytes(stock_config)
    (args.output/'phase0-3.json').write_text(json.dumps(records, ensure_ascii=False, indent=2)+'\n')


if __name__ == '__main__':
    main()
