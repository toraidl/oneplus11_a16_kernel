#!/usr/bin/env python3
"""Read the archived boot-28 GENI owners and reconstruct the selected stock-overlay DT."""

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

W = Path('/home/bruce/kernel_build')
E = W / 'fx3_device_analysis'
ROOT = E / 'bringup-20261207'
OVERLAY = E / 'hsphy-dpdm-smb5-20261129/source/input/mask-baseline/stock-dtbo-entry0'
HOST = W / '.kernel-sources/e5d9-v8-kernel-out'
KSU = E / 'review-ksu-20261205/build-v3.2.2'
RAMDISK = 'lib/modules/5.15/'
GENI_MODULE = RAMDISK + 'i2c-qcom-geni.ko'
NEEDED = ('status', 'compatible', 'reg', 'interrupts', 'interrupt-parent', 'interrupt-names',
          'clocks', 'clock-names', 'clock-frequency', 'dmas', 'dma-names', 'power-domains',
          'interconnects', 'interconnect-names', 'pinctrl-names', 'pinctrl-0', 'pinctrl-1',
          'qcom,wrapper-core', 'qcom,batt_bq28z610')
CLIENTS = {'888000': ('rk826_fastcg@0a', 'bq27541-battery@55', 'da9313-divider@68'),
           '994000': ('mp2650-charger@5c', 'chgpump-charger@19')}
REPLAY = 'python3 docs/charging/evidence/capture-boot28-geni.py'


def sha(data):
    return hashlib.sha256(data).hexdigest()


def align(size, boundary):
    return (size + boundary - 1) & ~(boundary - 1)


def boot_parts(data):
    assert data.startswith(b'ANDROID!')
    u32 = lambda off: struct.unpack_from('<I', data, off)[0]
    page = u32(36)
    assert u32(40) == 2
    ramdisk = page + align(u32(8), page)
    dtb = ramdisk + sum(align(u32(off), page) for off in (16, 24, 1632))
    return data[page:page + u32(8)], data[ramdisk:ramdisk + u32(16)], data[dtb:dtb + u32(1648)]


def ramdisk_subset(packed):
    data = zlib.decompress(packed, 31)
    offset = 0
    wanted = {GENI_MODULE, RAMDISK + 'modules.load', RAMDISK + 'modules.dep'}
    found = {}
    while offset + 110 <= len(data):
        if data[offset:offset+6] not in (b'070701', b'070702'):
            raise ValueError(f'invalid newc at byte {offset}')
        size = int(data[offset+54:offset+62], 16)
        namesize = int(data[offset+94:offset+102], 16)
        name = data[offset+110:offset+110+namesize-1].decode()
        start = align(offset + 110 + namesize, 4)
        offset = align(start + size, 4)
        if name == 'TRAILER!!!':
            break
        if name in wanted:
            assert name not in found
            found[name] = data[start:start+size]
    assert found.keys() == wanted
    return found


def fdt_tree(data):
    magic, _, offset, string_start = struct.unpack_from('>4I', data)
    assert magic == 0xD00DFEED
    nodes, path = {}, []
    while True:
        token = struct.unpack_from('>I', data, offset)[0]
        offset += 4
        if token == 1:
            end = data.index(0, offset)
            path.append(data[offset:end].decode())
            nodes['/'.join(path) or '/'] = {}
            offset = align(end + 1, 4)
        elif token == 2:
            path.pop()
        elif token == 3:
            length, name_index = struct.unpack_from('>2I', data, offset)
            start = string_start + name_index
            name = data[start:data.index(0, start)].decode()
            nodes['/'.join(path) or '/'][name] = data[offset+8:offset+8+length]
            offset = align(offset + 8 + length, 4)
        elif token == 9:
            assert not path
            return nodes
        elif token != 4:
            raise ValueError(f'unknown FDT token {token}')


def stock_tree(path):
    nodes = {}
    with tarfile.open(path) as archive:
        for entry in archive.getmembers():
            name = entry.name.removeprefix('base').rstrip('/')
            if entry.isdir():
                nodes[name or '/'] = {}
            elif entry.isfile() and name.rsplit('/', 1)[-1] in (
                    *NEEDED, 'phandle', '#clock-cells', '#dma-cells', '#power-domain-cells',
                    '#interconnect-cells', '#interrupt-cells'):
                parent, prop = name.rsplit('/', 1)
                with archive.extractfile(entry) as stream:
                    nodes.setdefault(parent or '/', {})[prop] = stream.read()
    return nodes


def cells(data):
    return [f'0x{x:x}' for x in struct.unpack(f'>{len(data)//4}I', data)]


def providers(data, field, nodes, handles):
    size_field = {'clocks': '#clock-cells', 'dmas': '#dma-cells', 'power-domains': '#power-domain-cells',
                  'interconnects': '#interconnect-cells'}.get(field)
    parsed = cells(data)
    refs = []
    while parsed:
        handle, *parsed = parsed
        provider = handles.get(handle)
        size_raw = nodes.get(provider, {}).get(size_field) if size_field else None
        size = int.from_bytes(size_raw) if size_raw is not None else 0
        if provider is None or (size_field and size_raw is None) or size > len(parsed):
            refs.append({'phandle': handle, 'unresolved': parsed})
            break
        args, parsed = parsed[:size], parsed[size:]
        status = nodes[provider].get('status', b'implicit-okay').rstrip(b'\0').decode()
        refs.append({'node': provider, 'status': status, 'args': args})
    return refs


def node_details(nodes, path, handles, fields):
    props = nodes.get(path)
    if props is None:
        return None
    result = {}
    for key in fields:
        value = props.get(key)
        if value is None:
            result[key] = None
        elif not value:
            result[key] = True
        elif key in ('status', 'compatible', 'clock-names', 'dma-names', 'pinctrl-names',
                     'interrupt-names', 'interconnect-names'):
            result[key] = value.rstrip(b'\0').decode().split('\0')
        elif key in ('clocks', 'dmas', 'power-domains', 'interconnects', 'pinctrl-0',
                     'pinctrl-1', 'interrupt-parent', 'qcom,wrapper-core'):
            result[key] = providers(value, key, nodes, handles)
        else:
            result[key] = cells(value)
    parent = path
    while parent in nodes and result.get('interrupt-parent') is None:
        irq_parent = nodes[parent].get('interrupt-parent')
        if irq_parent is not None:
            result['interrupt-parent'] = providers(irq_parent, 'interrupt-parent', nodes, handles)
            break
        if parent == '/':
            break
        parent = parent.rsplit('/', 1)[0] or '/'
    return result


def buses(nodes):
    handles = {cells(props['phandle'])[0]: path for path, props in nodes.items() if 'phandle' in props}
    result = {}
    for address, children in CLIENTS.items():
        parent = f'/soc/i2c@{address}'
        result[parent] = {
            'controller': node_details(nodes, parent, handles, NEEDED[:-1]),
            'clients': {name: node_details(nodes, f'{parent}/{name}', handles,
                                          ('status', 'compatible', 'reg', 'qcom,batt_bq28z610'))
                        for name in children},
        }
    return result


def invoke(*argv):
    call = subprocess.run(argv, text=True, capture_output=True, check=True)
    return {'argv': list(map(str, argv)), 'stdout': call.stdout, 'stderr': call.stderr,
            'exit': call.returncode}


def main():
    boot_path = ROOT / 'boot28/boot-integrated-28-enforcing.img'
    boot = boot_path.read_bytes()
    kernel, ramdisk, dtb = boot_parts(boot)
    archived_kernel = boot_parts((ROOT/'boot19/boot-integrated-19-bringup.img').read_bytes())[0]
    config = gzip.decompress(kernel[kernel.index(b'IKCFG_ST')+8:kernel.index(b'IKCFG_ED')])
    config_pattern = rb'^(?:CONFIG_I2C_QCOM_GENI=.*|# CONFIG_I2C_QCOM_GENI is not set)$'
    config_selection = lambda blob: re.search(config_pattern, blob, re.M)[0].decode()
    entries = ramdisk_subset(ramdisk)
    extracted = entries[GENI_MODULE]
    same_cohort = E/'review-hans-20261205/build/cohort/lib__modules__5.15__i2c-qcom-geni.ko'
    profile = {'replay': REPLAY, 'boot28_path': str(boot_path), 'boot28_sha256': sha(boot),
               'kernel_sha256': sha(kernel), 'same_kernel_as_boot19': kernel == archived_kernel,
               'embedded_config_sha256': sha(config), 'embedded_config': config_selection(config),
               'out_config': config_selection((HOST/'.config').read_bytes()),
               'dist_config': config_selection((E/'dist-kernel.config').read_bytes()),
               'module_path': GENI_MODULE, 'module_sha256': sha(extracted),
               'in_modules_load': b'i2c-qcom-geni.ko' in entries[RAMDISK+'modules.load'].splitlines(),
               'in_modules_dep': bool(re.search(rb'(?m)^i2c-qcom-geni\.ko:', entries[RAMDISK+'modules.dep'])),
               'identical_cohort_file': str(same_cohort), 'cmp_cohort': extracted == same_cohort.read_bytes(),
               'modinfo': invoke('modinfo', same_cohort), 'compiler': invoke('readelf', '-p', '.comment', same_cohort)}
    exact = KSU/'out-ksu'
    inputs = [exact/'arch/arm64/boot/Image', exact/'.config', exact/'Module.symvers',
              HOST/'Module.symvers', HOST/'.config',
              KSU/'e5-src/drivers/i2c/busses/i2c-qcom-geni.c',
              W/'.kernel-sources/e5-src/drivers/i2c/busses/i2c-qcom-geni.c',
              ROOT/'boot19/live-verify-boot19b.txt', ROOT/'boot28/live-boot28-verify.txt',
              ROOT/'chg/live-chg-recon.txt', ROOT/'fastchg-fix/live-fastchg-test.txt']
    assert sha(inputs[0].read_bytes()) == profile['kernel_sha256']
    assert inputs[1].read_bytes() == config
    profile['supporting_inputs'] = invoke('sha256sum', *inputs)
    profile['exact_kernel_output'] = str(exact)
    profile['live_boot19b_binding_excerpt'] = invoke(
        'rg', '-n', r'5\.15\.197|994000\.i2c/driver', ROOT/'boot19/live-verify-boot19b.txt')
    profile['live_boot18_bms_link'] = invoke(
        'rg', '-n', 'bms ->', ROOT/'chg/live-chg-recon.txt')
    profile['live_later_probe_excerpt'] = invoke(
        'rg', '-n', r'fx3-(da9313|mp2650|rk826).*probed',
        ROOT/'fastchg-fix/live-fastchg-test.txt')
    source = invoke('readelf', '-p', '.debug_str', same_cohort)
    source['retained_stdout_pattern'] = 'review-input-20261204/work/i2c-geni'
    source['stdout'] = '\n'.join(line for line in source['stdout'].splitlines()
                                 if source['retained_stdout_pattern'] in line)
    profile['dwarf_build_paths'] = source
    stock_path = E/'live/device-tree.tar'
    profile['stock_dt'] = {'path': str(stock_path), 'tar_sha256': sha(stock_path.read_bytes()),
                           'topology': buses(stock_tree(stock_path))}
    with tempfile.TemporaryDirectory(prefix='fx3-boot28-geni-') as scratch:
        base = Path(scratch)/'base.dtb'
        effective = Path(scratch)/'effective.dtb'
        base.write_bytes(dtb)
        profile['boot28_packaged_dt'] = {'sha256': sha(dtb), 'topology': buses(fdt_tree(dtb))}
        command = invoke(HOST/'scripts/dtc/fdtoverlay', '-i', base, '-o', effective, OVERLAY)
        merged = effective.read_bytes()
        profile['boot28_with_stock_entry0'] = {'sha256': sha(merged),
            'overlay': str(OVERLAY), 'overlay_sha256': sha(OVERLAY.read_bytes()),
            'command': command, 'topology': buses(fdt_tree(merged))}
    print(json.dumps(profile, indent=2))


if __name__ == '__main__':
    main()
