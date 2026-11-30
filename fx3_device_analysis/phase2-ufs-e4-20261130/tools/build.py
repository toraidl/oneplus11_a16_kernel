#!/usr/bin/env python3
"""Offline E4 stock first-stage boot-image builder.

Writes only inside phase2-ufs-e4-20261130.  No device access, no mounting,
no flashing, no git operation.
"""
import gzip
import hashlib
import json
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
TASK = HERE.parent
OUT = TASK / 'candidate'
EV = OUT / 'evidence'
LOG = OUT / 'logs'
TMP = TASK / 'tmp'
INPUTS = TASK / 'inputs'
A = TASK.parent
STOCK_RD = A / 'boot-unpack/ramdisk'
FS = A / 'phase2-ufs-firststage-20261130/candidate'
CF = A / 'phase2-ufs-clockfix-20261130/candidate'
KERNEL_SRC = FS / 'kernel.Image'
DTB_SRC = CF / 'dtb-v3e-clockfix.dtb'
CMDLINE_SRC = FS / 'cmdline.txt'
CPIO_SRC = FS / 'initramfs-kcap.cpio'

EXPECTED = {
    'stock_ramdisk_gz': '9a1c9875e9d90678be053c5638713fbbd702324dec002694a87fc74de345631a',
    'firststage_cpio': 'a284878885f08ebb25ec2997c021adfa84f0011c5a7fb17baff526eb60f8a7b7',
    'kernel': '5e97d120678e6f38fb65c334d1e3a7866d92d9263ad7c48401ad4b8c763aebf4',
    'clockfix_dtb': '76686b73d53d0820764db9fabea657c5cf82be22fa9be2ab33d65176d200a07b',
    'base_cmdline': '91fce6a370f0f8d4cba3a7685c3db05a90fae7554498a9d4e19c3024914b1e27',
}

# qcom-scm is deliberately first: Android libmodprobe canonicalizes qcom-scm
# to qcom_scm and applies qcom-scm.* kernel-cmdline module options.  The rest
# follows the proven custom-init platform order as closely as possible while
# moving the UFS host/phy tail to the end as required for E4.  Entries use the
# .ko spelling also used by stock Android modules.load files.
MODULE_LOAD_ORDER = [
    'qcom-scm.ko',
    'qcom_ipc_logging.ko', 'regmap-spmi.ko', 'spmi-pmic-arb.ko',
    'qti-regmap-debugfs.ko', 'qcom-spmi-pmic.ko', 'rtc-pm8xxx.ko',
    'qcom-vadc-common.ko', 'qcom-spmi-adc5.ko', 'pinctrl-spmi-gpio.ko',
    'qcom_hwspinlock.ko', 'smem.ko', 'cmd-db.ko', 'qcom_rpmh.ko',
    'clk-rpmh.ko', 'gdsc-regulator.ko', 'rpmh-regulator.ko', 'clk-qcom.ko',
    'secure_buffer.ko', 'iommu-logger.ko', 'qcom_iommu_util.ko', 'arm_smmu.ko',
    'gcc-sm8250.ko', 'qcom-pdc.ko', 'socinfo.ko', 'icc-debug.ko',
    'icc-bcm-voter.ko', 'icc-rpmh.ko', 'qnoc-qos.ko', 'qnoc-kona.ko',
    'pinctrl-msm.ko', 'pinctrl-kona.ko', 'phy-msm-snps-hs.ko',
    'qpnp-smb5-main.ko', 'usbpd.ko', 'qpnp-pdphy.ko',
    'phy-msm-ssusb-qmp.ko', 'phy-generic.ko', 'redriver.ko', 'eud.ko',
    'dwc3-msm.ko',
    'device_info.ko', 'minidump.ko', 'crypto-qti-tz.ko',
    'crypto-qti-common.ko', 'ufshcd-crypto-qti.ko',
    'phy-qcom-ufs.ko', 'phy-qcom-ufs-qmp-v4.ko',
    'phy-qcom-ufs-qmp-v4-kona.ko', 'ufs_qcom.ko',
]

ANDROID_TOKENS = [
    'androidboot.hardware=qcom',
    'androidboot.console=ttyMSM0',
    'androidboot.vbmeta.device_state=unlocked',
    'androidboot.verifiedbootstate=orange',
    'androidboot.boot_devices=soc/1d84000.ufshc',
    'androidboot.bootdevice=1d84000.ufshc',
    'androidboot.fstab_suffix=default',
    'androidboot.mode=normal',
    'androidboot.enable_dm_verity=1',
    'androidboot.secboot=enabled',
    'androidboot.rpmb_enable=true',
    'androidboot.serialno=7f95dee9',
    'androidboot.dtbo_idx=0',
    'androidboot.dtb_idx=0',
    'ignore_loglevel',
    'qcom-scm.download_mode=0',
    'qcom-scm.diag_skip_dload_query=1',
    'qcom-scm.diag_skip_kexec_poweroff_actions=1',
]

TOKEN_EXPLANATIONS = {
    'androidboot.hardware=qcom': 'Android init 用它选择 /fstab.qcom；stock 实机值也是 qcom。',
    'androidboot.console=ttyMSM0': '声明 Android console 设备，与基础 cmdline 的 console=ttyMSM0,115200n8 对应。',
    'androidboot.vbmeta.device_state=unlocked': '向 Android fs_mgr/libavb 传递同机当前解锁状态，避免把设备误当 locked。',
    'androidboot.verifiedbootstate=orange': '与 unlocked 状态一致的 verified-boot 状态；stock 实机 5.15 cmdline 已观察到 orange。',
    'androidboot.boot_devices=soc/1d84000.ufshc': 'first-stage DeviceHandler 只为该平台设备建立 /dev/block/by-name/*；指向 UFS host。',
    'androidboot.bootdevice=1d84000.ufshc': 'bootloader 兼容字段，标识根存储控制器；stock bootargs 中存在同类字段。',
    'androidboot.fstab_suffix=default': '复现 stock 行为：先尝试 /fstab.default，不存在后按 hardware=qcom 回落 /fstab.qcom。',
    'androidboot.mode=normal': '声明正常 Android 启动而非 recovery/charger 模式。',
    'androidboot.enable_dm_verity=1': '保留 stock Android dm-verity 语义；不关闭验证、不改 vbmeta。',
    'androidboot.secboot=enabled': '传递 Qualcomm secure-boot 状态，匹配 stock bootloader 参数。',
    'androidboot.rpmb_enable=true': '声明 RPMB 可用，匹配 stock bootloader/Android 属性输入。',
    'androidboot.serialno=7f95dee9': '目标设备序列号，复现 bootloader 注入的 Android 属性。',
    'androidboot.dtbo_idx=0': 'stock dtbo 只有索引 0 的 overlay；声明所选 DTBO。',
    'androidboot.dtb_idx=0': '声明所选 DTB 索引；本镜像使用唯一 clockfix DTB。',
    'ignore_loglevel': '保留 first-stage/kernel 全部日志输出，便于失败分类；基础 cmdline 已有。',
    'qcom-scm.download_mode=0': 'qcom-scm 模块参数：禁止下载模式，复现自定义 init 已验证参数。',
    'qcom-scm.diag_skip_dload_query=1': 'qcom-scm 模块参数：跳过 dload 查询，避免 kexec/复位诊断副作用。',
    'qcom-scm.diag_skip_kexec_poweroff_actions=1': 'qcom-scm 模块参数：跳过 kexec/poweroff 动作，复现已验证诊断规避。',
}


def sha_bytes(b):
    return hashlib.sha256(b).hexdigest()


def sha_file(p):
    return sha_bytes(Path(p).read_bytes())


def must(cond, msg):
    if not cond:
        raise SystemExit('FAIL: ' + msg)


def parse_newc(data):
    rows = []
    off = 0
    while off + 110 <= len(data):
        h = data[off:off + 110]
        must(h[:6] == b'070701', f'bad newc magic at {off}')
        f = [int(h[6 + i * 8:14 + i * 8], 16) for i in range(13)]
        namesize, size = f[11], f[6]
        no = off + 110
        name = data[no:no + namesize - 1].decode()
        fo = (no + namesize + 3) & ~3
        end = fo + size
        rows.append({'name': name, 'fields': f, 'data': data[fo:end], 'trailer': name == 'TRAILER!!!'})
        if rows[-1]['trailer']:
            break
        off = (end + 3) & ~3
    return rows


def entry(name, data, mode, ino, nlink=1):
    # newc fields: ino, mode, uid, gid, nlink, mtime, filesize,
    # devmajor, devminor, rdevmajor, rdevminor, namesize, check
    return {
        'name': name,
        'fields': [ino, mode, 0, 0, nlink, 0, len(data), 0, 0, 0, 0, len(name.encode()) + 1, 0],
        'data': data,
        'trailer': False,
    }


def write_newc(rows):
    out = bytearray()
    for r in rows:
        if r['trailer']:
            f = [0, 0, 0, 0, 1, 0, 0, 0, 0, 0, 0, len('TRAILER!!!') + 1, 0]
            data = b''
            name = b'TRAILER!!!\0'
        else:
            f = list(r['fields'])
            data = r['data']
            name = r['name'].encode() + b'\0'
            f[6] = len(data)
            f[11] = len(name)
        out += b'070701' + b''.join(f'{x:08x}'.encode() for x in f) + name
        out += b'\0' * ((4 - (110 + len(name)) % 4) % 4)
        out += data
        out += b'\0' * ((4 - len(data) % 4) % 4)
    out += b'\0' * ((512 - len(out) % 512) % 512)
    return bytes(out)


def extract_modules(cpio_bytes):
    mods = {}
    for r in parse_newc(cpio_bytes):
        if r['name'].startswith('modules/') and r['name'].endswith('.ko'):
            mods[Path(r['name']).name] = r['data']
    return mods


def build_cmdline():
    base = CMDLINE_SRC.read_text().strip()
    tokens = base.split()
    added = []
    for tok in ANDROID_TOKENS:
        if tok not in tokens:
            tokens.append(tok)
            added.append(tok)
    line = ' '.join(tokens)
    must(len(line.encode('ascii')) <= 1535, f'cmdline too long {len(line)}')
    forbidden = [t for t in tokens if t.startswith('video=') or t.startswith('msm_rtb.') or 'display' in t]
    must(not forbidden, 'vendor display parameter leaked: ' + ','.join(forbidden))
    return line, added, base


def main():
    for d in [OUT, EV, LOG, TMP, INPUTS]:
        d.mkdir(parents=True, exist_ok=True)

    pins = [
        ('stock_ramdisk_gz', STOCK_RD), ('firststage_cpio', CPIO_SRC),
        ('kernel', KERNEL_SRC), ('clockfix_dtb', DTB_SRC), ('base_cmdline', CMDLINE_SRC),
    ]
    pin_results = {}
    for key, path in pins:
        must(path.exists(), f'missing input {path}')
        got = sha_file(path)
        pin_results[key] = {'path': str(path), 'sha256': got, 'expected': EXPECTED[key], 'ok': got == EXPECTED[key]}
        must(got == EXPECTED[key], f'{key} hash mismatch {got}')

    stock_gz = STOCK_RD.read_bytes()
    stock_cpio = gzip.decompress(stock_gz)
    stock_rows = parse_newc(stock_cpio)
    must(stock_rows and stock_rows[-1]['trailer'], 'stock ramdisk missing newc trailer')
    stock_content_rows = stock_rows[:-1]

    cpio_src_bytes = CPIO_SRC.read_bytes()
    modules = extract_modules(cpio_src_bytes)
    must('fx3kmsg.ko' not in modules, 'fx3kmsg unexpectedly present in source cpio')
    must(len(modules) == 50, f'expected the audited source closure to contain 50 non-fx3kmsg modules, got {len(modules)}')
    missing = [m for m in MODULE_LOAD_ORDER if m not in modules]
    extra = sorted(set(modules) - set(MODULE_LOAD_ORDER))
    must(not missing, 'modules missing from source: ' + ','.join(missing))
    must(not extra, 'unlisted source modules: ' + ','.join(extra))

    cmdline, added_tokens, base_cmdline = build_cmdline()
    (OUT / 'cmdline.txt').write_text(cmdline)

    # Save small input references used by rebuild/audit.  The 107 MiB module
    # source cpio is intentionally not duplicated; its hash is pinned above.
    (INPUTS / 'stock-ramdisk.gz').write_bytes(stock_gz)
    (INPUTS / 'cmdline.base.txt').write_text(base_cmdline)

    # Stage a depmod root.  Files are copied in modules.load order so even the
    # host filesystem traversal order is deterministic for this build pipeline.
    stage = TMP / 'depmod-root'
    shutil.rmtree(stage, ignore_errors=True)
    moddir = stage / 'lib/modules/5.15'
    moddir.mkdir(parents=True)
    for name in MODULE_LOAD_ORDER:
        (moddir / name).write_bytes(modules[name])
    dep = subprocess.run(['depmod', '-b', str(stage), '5.15'], capture_output=True, text=True)
    (LOG / 'depmod.log').write_text('$ depmod -b tmp/depmod-root 5.15\n' + dep.stdout + dep.stderr)
    must(dep.returncode == 0, 'depmod failed; see candidate/logs/depmod.log')

    modules_load = ('\n'.join(MODULE_LOAD_ORDER) + '\n').encode()
    dep_files = {}
    for name in ['modules.dep', 'modules.alias', 'modules.softdep']:
        p = moddir / name
        must(p.exists(), f'depmod did not generate {name}')
        dep_files[name] = p.read_bytes()
    (OUT / 'modules.load').write_bytes(modules_load)
    for name, data in dep_files.items():
        (OUT / name).write_bytes(data)

    # Construct the stock-first-stage ramdisk: every stock entry and metadata
    # remains untouched; only deterministic /lib entries are appended before
    # the newc trailer.  New entries are root:root, mtime 0.
    maxino = max(r['fields'][0] for r in stock_content_rows)
    ino = maxino + 1
    appended = []

    def add(name, data, mode, nlink=1):
        nonlocal ino
        r = entry(name, data, mode, ino, nlink)
        ino += 1
        appended.append(r)

    add('lib', b'', 0o40755, 2)
    add('lib/modules', b'', 0o40755, 2)
    add('lib/modules/5.15', b'', 0o40755, 2)
    for name in MODULE_LOAD_ORDER:
        add('lib/modules/5.15/' + name, modules[name], 0o100644)
    for name, data in [('modules.load', modules_load), ('modules.dep', dep_files['modules.dep']),
                       ('modules.alias', dep_files['modules.alias']), ('modules.softdep', dep_files['modules.softdep'])]:
        add('lib/modules/5.15/' + name, data, 0o100644)

    rows = stock_content_rows + appended + [{'name': 'TRAILER!!!', 'fields': [], 'data': b'', 'trailer': True}]
    new_cpio = write_newc(rows)
    new_gz = gzip.compress(new_cpio, compresslevel=9, mtime=0)
    (OUT / 'initramfs-stock-e4.cpio').write_bytes(new_cpio)
    (OUT / 'initramfs-stock-e4.cpio.gz').write_bytes(new_gz)

    shutil.copyfile(KERNEL_SRC, OUT / 'kernel.Image')
    shutil.copyfile(DTB_SRC, OUT / 'dtb-v3e-clockfix.dtb')

    image = OUT / 'phase2-ufs-e4.img'
    pack = subprocess.run([sys.executable, str(HERE / 'pack_boot.py'), str(image),
                           str(OUT / 'kernel.Image'), str(OUT / 'initramfs-stock-e4.cpio.gz'),
                           str(OUT / 'dtb-v3e-clockfix.dtb'), cmdline], capture_output=True, text=True)
    (LOG / 'pack_boot.log').write_text(pack.stdout + pack.stderr)
    must(pack.returncode == 0, 'pack_boot failed; see candidate/logs/pack_boot.log')

    stock_hashes = {}
    for r in stock_content_rows:
        if r['name'] in ['init', 'fstab.qcom', 'oplus.fstab', 'avb/q-gsi.avbpubkey', 'avb/r-gsi.avbpubkey', 'avb/s-gsi.avbpubkey']:
            stock_hashes[r['name']] = sha_bytes(r['data'])

    provenance = {
        'package': 'phase2-ufs-e4-stock-firststage',
        'device_operations_performed': False,
        'git_committed': False,
        'input_pins': pin_results,
        'module_source': str(CPIO_SRC),
        'module_count_source_non_fx3kmsg': len(modules),
        'delegated_count_discrepancy': {
            'delegated_expected': 49,
            'actual_non_fx3kmsg_source_count': 50,
            'resolution': 'build uses every non-fx3kmsg module in the pinned firststage cpio; no arbitrary module was dropped',
        },
        'fx3kmsg_present': False,
        'modules_load_count': len(MODULE_LOAD_ORDER),
        'modules_load_first': MODULE_LOAD_ORDER[0],
        'modules_load_last4': MODULE_LOAD_ORDER[-4:],
        'stock_payload_hashes': stock_hashes,
        'cmdline': {
            'text': cmdline,
            'length_bytes': len(cmdline.encode('ascii')),
            'sha256': sha_file(OUT / 'cmdline.txt'),
            'base_sha256': EXPECTED['base_cmdline'],
            'tokens_added_because_absent': added_tokens,
            'tokens_already_present_in_base': sorted(set(ANDROID_TOKENS) - set(added_tokens)),
            'explanations': TOKEN_EXPLANATIONS,
            'vendor_display_parameters_present': False,
        },
        'artifacts': {
            'kernel_Image_sha256': sha_file(OUT / 'kernel.Image'),
            'dtb_sha256': sha_file(OUT / 'dtb-v3e-clockfix.dtb'),
            'initramfs_cpio_sha256': sha_bytes(new_cpio),
            'initramfs_cpio_gz_sha256': sha_bytes(new_gz),
            'modules_load_sha256': sha_file(OUT / 'modules.load'),
            'modules_dep_sha256': sha_file(OUT / 'modules.dep'),
            'modules_alias_sha256': sha_file(OUT / 'modules.alias'),
            'modules_softdep_sha256': sha_file(OUT / 'modules.softdep'),
            'boot_image_sha256': sha_file(image),
            'boot_image_size': image.stat().st_size,
        },
    }
    (OUT / 'build-provenance.json').write_text(json.dumps(provenance, indent=2, sort_keys=True) + '\n')
    print(json.dumps(provenance['artifacts'], indent=2, sort_keys=True))


if __name__ == '__main__':
    main()
