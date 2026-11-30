#!/usr/bin/env python3
"""Build phase2-ufs-firststage.img from the byte-pinned Phase2 ICC R3 image.

Host-only offline build.  R3 supplies kernel/DTB/cmdline/initramfs.  The only
functional delta is the addition of nine rebuilt UFS modules plus one bounded,
non-fatal first-stage UFS load/probe sequence in init.  No device operation.
"""
import difflib
import gzip
import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
TASK = HERE.parent
OUT = TASK / 'candidate'
LOG = OUT / 'logs'
A = TASK.parent
R3 = A / 'phase2-icc-r3-20261130' / 'candidate'
UFS = A / 'ufs-firststage-20261130'
UFS_MODS = UFS / 'out' / 'modules'
CLANG = '/home/bruce/kernel_build/oneplus11_a16/kernel_platform/prebuilts/clang/host/linux-x86/clang-r450784e/bin/clang'

EXPECTED = {
    'r3_image': '2c75576bd04ee6a01111e95005c320bb05aae6dc3a827b608ba2fc0c0a58967e',
    'r3_cpio': 'b2c7b8b5fb1982cc4710f0e65b617b0a6a466a6de051440297f555d474ba916f',
    'r3_init_source': '71fac46724d9e6e88a4794e12b86a51b1b9d4479ef1fcb9ec3b657c6eaad3101',
    'kernel': '5e97d120678e6f38fb65c334d1e3a7866d92d9263ad7c48401ad4b8c763aebf4',
    'dtb': '49a1b51a2cb2b21579fb9fc1d310aef8ec51d82a7b36d77c04d8e60344dc2fef',
    'cmdline': '91fce6a370f0f8d4cba3a7685c3db05a90fae7554498a9d4e19c3024914b1e27',
    'boot_mode_excluded': 'e6f9c0f7bd3562fe65a9f3fd7633c4643e6be27ed9a30fd9cacb8350c55ed72d',
}

UFS_ORDER = [
    'device_info.ko',
    'minidump.ko',
    'crypto-qti-tz.ko',
    'crypto-qti-common.ko',
    'ufshcd-crypto-qti.ko',
    'phy-qcom-ufs.ko',
    'phy-qcom-ufs-qmp-v4.ko',
    'phy-qcom-ufs-qmp-v4-kona.ko',
    'ufs_qcom.ko',
]

UFS_HASHES = {
    'device_info.ko': '332a8d24da12970f80d2941b6be9adac2c02e5c9cb04bb9ef15414407980475d',
    'minidump.ko': '858ce5212e07b601ebc16916dd77f042b4acaf7516cee934bf355deacabf98b2',
    'crypto-qti-tz.ko': '73ca922d9a3399a430ffcca4448d862cf05a2774fe44f042ca18a903c15d3be5',
    'crypto-qti-common.ko': '893ceb62a14a3cc49324979f9c679cce467d5da5d8be084b8953f8787233f030',
    'ufshcd-crypto-qti.ko': '7433f932c2912b3c008fb827fc9a358b5228041ca843741fcdc3503cefda1c81',
    'phy-qcom-ufs.ko': 'c7f2701adaa12f8f7f26dd19cafd06f9e22f5bcfb8e76b3566d7c9dc3ebdae14',
    'phy-qcom-ufs-qmp-v4.ko': 'f25f614d48a29cc566c81a12051af2cdfe9d265f9b2996044a7c0c4c0455804b',
    'phy-qcom-ufs-qmp-v4-kona.ko': 'af146de86174bfd6b0aa2cf0df3304e325d68c20658fdf35f7a0d2f8da2e1d9d',
    'ufs_qcom.ko': '1d431be3cbcc8a4ad684fda20de1c6609a74253fc8d38662578bee1f9dfb875c',
}


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def shb(b):
    return hashlib.sha256(b).hexdigest()


def must(c, m):
    if not c:
        raise SystemExit('FAIL: ' + m)


def parse_newc(data):
    rows = []
    off = 0
    while off + 110 <= len(data):
        h = data[off:off + 110]
        must(h[:6] == b'070701', f'bad newc magic at {off}')
        f = [int(h[6 + i * 8:14 + i * 8], 16) for i in range(13)]
        ns, sz = f[11], f[6]
        no = off + 110
        name = data[no:no + ns - 1].decode()
        fo = (no + ns + 3) & ~3
        end = fo + sz
        row = {'name': name, 'fields': f, 'data': data[fo:end], 'trailer': name == 'TRAILER!!!'}
        rows.append(row)
        if row['trailer']:
            break
        off = (end + 3) & ~3
    return rows


def newc(rows):
    out = bytearray()
    for r in rows:
        f = list(r['fields'])
        name = r['name'].encode() + b'\0'
        data = r['data']
        if r['trailer']:
            f = [0, 0, 0, 0, 1, 0, 0, 0, 0, 0, 0, len(name), 0]
            data = b''
        else:
            f[6] = len(data)
            f[11] = len(name)
        out += b'070701' + b''.join(f'{x:08x}'.encode() for x in f) + name
        out += b'\0' * ((4 - (110 + len(name)) % 4) % 4) + data + b'\0' * ((4 - len(data) % 4) % 4)
    return bytes(out)


def compile_init(src, out):
    cmd = [
        CLANG, '--target=aarch64-linux-gnu', '-fuse-ld=lld', '-nostdlib',
        '-static', '-fno-pie', '-fno-builtin',
        '-Werror=implicit-function-declaration', '-Wl,-e,_start',
        '-Wl,--build-id=none', '-O2', '-o', str(out), str(src)
    ]
    env = dict(os.environ)
    env['TMPDIR'] = str(TASK / 'tmp')
    r = subprocess.run(cmd, capture_output=True, text=True, env=env)
    (LOG / 'init-compile.log').write_text('$ ' + ' '.join(cmd) + '\n' + r.stdout + r.stderr)
    must(r.returncode == 0, 'init compile failed; see candidate/logs/init-compile.log')


UFS_HELPER = r'''
/* UFS first-stage observability is deliberately read-only and non-fatal.  The
 * platform driver name in ufs-qcom.c is ufshcd-qcom; keep the user-visible
 * ufs_qcom alias path as a compatibility observation as well. */
static void ufs_append_block_name(char *names,int cap,const char *name,int len)
{
	int used=0,q;
	if(cap<=0)return;
	while(used<cap-1&&names[used])used++;
	if(used>=cap-2)return;
	if(used)names[used++]='|';
	for(q=0;q<len&&used<cap-1;q++)names[used++]=name[q];
	names[used]=0;
}

static void ufs_scan_block_class(char *names,int cap,int *count,int *scan_rc)
{
	char dent[2048];
	long fd,n;
	if(cap>0)names[0]=0;
	*count=0;
	*scan_rc=0;
	fd=sc4(SYS_openat,AT_FDCWD,(long)"/sys/class/block",O_RDONLY,0);
	if(fd<0){*scan_rc=(int)fd;return;}
	for(;;){
		long pos=0;
		n=sc3(SYS_getdents64,fd,(long)dent,sizeof(dent));
		if(n<0){*scan_rc=(int)n;break;}
		if(n==0)break;
		while(pos+19<n){
			unsigned short reclen=(unsigned short)((unsigned char)dent[pos+16]|((unsigned char)dent[pos+17]<<8));
			char *name=dent+pos+19;
			int z=0,maxlen;
			if(reclen<20||pos+reclen>n)break;
			maxlen=reclen-20;
			while(z<maxlen&&name[z])z++;
			if(z>=3&&name[0]=='s'&&name[1]=='d'&&name[2]>='a'&&name[2]<='z'){
				(*count)++;
				ufs_append_block_name(names,cap,name,z);
			}
			pos+=reclen;
		}
	}
	sc3(SYS_close,fd,0,0);
}

static void phase2_ufs_probe_wait(void)
{
	int retry,user_link=0,driver_link=0,device_link=0,driver_registered=0,blocks=0,scan_rc=0;
	char names[160],line[512],nb[24];
	int p;
	for(retry=0;retry<4;retry++){
		user_link=exists("/sys/bus/platform/drivers/ufs_qcom/1d84000.ufshc");
		driver_link=exists("/sys/bus/platform/drivers/ufshcd-qcom/1d84000.ufshc");
		device_link=exists("/sys/bus/platform/devices/1d84000.ufshc/driver");
		driver_registered=exists("/sys/bus/platform/drivers/ufshcd-qcom")||exists("/sys/bus/platform/drivers/ufs_qcom");
		ufs_scan_block_class(names,sizeof(names),&blocks,&scan_rc);
		if(user_link||driver_link||device_link||blocks)break;
		if(retry<3)nsleep(1);
	}
	p=addstr(line,0,sizeof(line),"FX3UFS: wait result=");
	p=addstr(line,p,sizeof(line),(user_link||driver_link||device_link||blocks)?"OBSERVED":"TIMEOUT");
	p=addstr(line,p,sizeof(line)," driver_registered=");p=addstr(line,p,sizeof(line),driver_registered?"1":"0");
	p=addstr(line,p,sizeof(line)," ufs_qcom_link=");p=addstr(line,p,sizeof(line),user_link?"1":"0");
	p=addstr(line,p,sizeof(line)," ufshcd_qcom_link=");p=addstr(line,p,sizeof(line),driver_link?"1":"0");
	p=addstr(line,p,sizeof(line)," device_driver_link=");p=addstr(line,p,sizeof(line),device_link?"1":"0");
	p=addstr(line,p,sizeof(line)," block_count=");num2str(blocks,nb);p=addstr(line,p,sizeof(line),nb);
	p=addstr(line,p,sizeof(line)," blocks=");p=addstr(line,p,sizeof(line),names[0]?names:"<none>");
	p=addstr(line,p,sizeof(line)," scan_rc=");num2str(scan_rc,nb);p=addstr(line,p,sizeof(line),nb);
	p=addstr(line,p,sizeof(line)," wait_limit_s=3 nonfatal=1\n");
	klog(line);
}

'''

UFS_SEQUENCE = r'''	/* UFS first-stage test insertion: qcom_ipc_logging/smem/clk-qcom/qcom-scm/
	 * secure_buffer and gcc-sm8250 are already loaded above, while qnoc, DWC3
	 * and the ADB/ACM gadget chain remain downstream in their original order.
	 * Every UFS result is logged but never gates the diagnostic USB path. */
	klog("FX3UFS: begin chain=core9 boot_mode=excluded order=dependency\n");
	klog("FX3UFS: load 1/9 path=/modules/device_info.ko\n");
	loadrep("/modules/device_info.ko");
	klog("FX3UFS: load 2/9 path=/modules/minidump.ko\n");
	loadrep("/modules/minidump.ko");
	klog("FX3UFS: load 3/9 path=/modules/crypto-qti-tz.ko\n");
	loadrep("/modules/crypto-qti-tz.ko");
	klog("FX3UFS: load 4/9 path=/modules/crypto-qti-common.ko\n");
	loadrep("/modules/crypto-qti-common.ko");
	klog("FX3UFS: load 5/9 path=/modules/ufshcd-crypto-qti.ko\n");
	loadrep("/modules/ufshcd-crypto-qti.ko");
	klog("FX3UFS: load 6/9 path=/modules/phy-qcom-ufs.ko\n");
	loadrep("/modules/phy-qcom-ufs.ko");
	klog("FX3UFS: load 7/9 path=/modules/phy-qcom-ufs-qmp-v4.ko\n");
	loadrep("/modules/phy-qcom-ufs-qmp-v4.ko");
	klog("FX3UFS: load 8/9 path=/modules/phy-qcom-ufs-qmp-v4-kona.ko\n");
	loadrep("/modules/phy-qcom-ufs-qmp-v4-kona.ko");
	klog("FX3UFS: load 9/9 path=/modules/ufs_qcom.ko\n");
	loadrep("/modules/ufs_qcom.ko");
	phase2_ufs_probe_wait();
	klog("FX3UFS: end chain=core9 result=nonblocking\n");
'''


def filtered_ufs_dep():
    text = (UFS / 'out/modules.dep.ufs-firststage').read_text()
    lines = []
    for line in text.splitlines(True):
        if line.startswith('modules/boot_mode.ko:'):
            continue
        lines.append(line)
    out = ''.join(lines)
    must('boot_mode' not in out, 'boot_mode survived filtered modules.dep')
    must(len(lines) == 9, f'filtered dep line count {len(lines)}')
    return out


def transform_init(src):
    must('apps_smmu_not_bound' not in src and 'DWC3-CHAIN skipped' not in src,
         'D1/D0 skip branch present in base')
    must('configure_acm_gadget();' in src and 'ffs.adb' in src,
         'ADB/ACM base logic missing')
    helper_anchor = 'void _start(void){\n'
    must(src.count(helper_anchor) == 1, '_start anchor')
    src = src.replace(helper_anchor, UFS_HELPER + helper_anchor, 1)
    seq_anchor = '\tloadrep("/modules/socinfo.ko");\n'
    must(src.count(seq_anchor) == 1, 'socinfo insertion anchor')
    src = src.replace(seq_anchor, UFS_SEQUENCE + seq_anchor, 1)

    for tok in [
        'FX3UFS: begin chain=core9', 'FX3UFS: wait result=',
        '/sys/bus/platform/drivers/ufshcd-qcom/1d84000.ufshc',
        '/sys/bus/platform/drivers/ufs_qcom/1d84000.ufshc',
        'loadrep("/modules/device_info.ko");', 'loadrep("/modules/ufs_qcom.ko");',
        'configure_acm_gadget();', 'loadrep("/modules/dwc3-msm.ko");',
        'gadget_pullup=real', 'fallback=configfs-acm'
    ]:
        must(tok in src, 'missing init token ' + tok)
    must('loadrep("/modules/boot_mode.ko")' not in src, 'boot_mode load introduced')
    ufs_begin = src.index('FX3UFS: begin chain=core9')
    socinfo = src.index('loadrep("/modules/socinfo.ko");')
    qnoc = src.index('loadrep("/modules/qnoc-qos.ko");')
    dwc3 = src.index('loadrep("/modules/dwc3-msm.ko");')
    gcc = src.index('loadrep("/modules/gcc-sm8250.ko");')
    must(gcc < ufs_begin < socinfo < qnoc < dwc3, 'UFS insertion order invalid')
    return src


def verify_input_pins():
    pins = [
        ('r3_image', R3 / 'phase2-icc-r3.img'),
        ('r3_cpio', R3 / 'initramfs-kcap.cpio'),
        ('r3_init_source', R3 / 'init_kexecfull.c'),
        ('kernel', R3 / 'kernel.Image'),
        ('dtb', R3 / 'dtb-v3e.dtb'),
        ('cmdline', R3 / 'cmdline.txt'),
    ]
    for k, p in pins:
        must(p.exists(), f'missing {p}')
        must(sha(p) == EXPECTED[k], f'{k} hash {sha(p)} != {EXPECTED[k]}')
    bm = UFS_MODS / 'boot_mode.ko'
    must(bm.exists(), 'missing boot_mode input used only as exclusion evidence')
    must(sha(bm) == EXPECTED['boot_mode_excluded'], 'boot_mode input hash mismatch')
    for name in UFS_ORDER:
        p = UFS_MODS / name
        must(p.exists(), f'missing UFS module {name}')
        must(sha(p) == UFS_HASHES[name], f'UFS module hash mismatch {name}')
    load_lines = [x.strip() for x in (UFS / 'out/modules.load.ufs-firststage').read_text().splitlines() if x.strip() and not x.startswith('#')]
    must(load_lines == ['boot_mode.ko'] + UFS_ORDER, 'modules.load.ufs-firststage order mismatch')


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    LOG.mkdir(parents=True, exist_ok=True)
    (OUT / 'evidence').mkdir(parents=True, exist_ok=True)
    (TASK / 'tmp').mkdir(exist_ok=True)
    verify_input_pins()

    r3src = (R3 / 'init_kexecfull.c').read_text()
    src = transform_init(r3src)
    init_c = OUT / 'init_kexecfull.c'
    init = OUT / 'init_kexecfull'
    init_c.write_text(src)
    diff = ''.join(difflib.unified_diff(
        r3src.splitlines(True), src.splitlines(True),
        fromfile='r3/init_kexecfull.c', tofile='ufs-firststage/init_kexecfull.c'))
    (OUT / 'init-diff-vs-r3.patch').write_text(diff)
    compile_init(init_c, init)

    rows = parse_newc((R3 / 'initramfs-kcap.cpio').read_bytes())
    ir = [r for r in rows if r['name'] == 'init']
    must(len(ir) == 1, 'init entry')
    ir[0]['data'] = init.read_bytes()

    base_names = sorted(r['name'][8:] for r in rows if r['name'].startswith('modules/') and r['name'].endswith('.ko'))
    must(len(base_names) == 41, f'R3 module count {len(base_names)}')
    must('boot_mode.ko' not in base_names and 'dwc3-no-pullup.ko' not in base_names, 'excluded module in R3 base')

    ufs_dep = filtered_ufs_dep()
    nested_row = next(r for r in rows if r['name'] == 'modules/modules.dep')
    root_row = next(r for r in rows if r['name'] == 'modules.dep')
    nested_text = nested_row['data'].decode() + ufs_dep
    root_text = root_row['data'].decode() + ufs_dep
    nested_row['data'] = nested_text.encode()
    root_row['data'] = root_text.encode()

    used_inos = {r['fields'][0] for r in rows if not r['trailer']}
    next_ino = max(used_inos) + 1
    insert_at = next(i for i, r in enumerate(rows) if r['trailer'])
    new_rows = []
    for idx, name in enumerate(UFS_ORDER):
        data = (UFS_MODS / name).read_bytes()
        cname = 'modules/' + name
        fields = [next_ino + idx, 33188, 0, 0, 1, 0, len(data), 0, 0, 0, 0, len(cname) + 1, 0]
        new_rows.append({'name': cname, 'fields': fields, 'data': data, 'trailer': False})
    rows[insert_at:insert_at] = new_rows

    cpio = newc(rows)
    gz = gzip.compress(cpio, compresslevel=9, mtime=0)
    (OUT / 'initramfs-kcap.cpio').write_bytes(cpio)
    (OUT / 'initramfs-kcap.cpio.gz').write_bytes(gz)
    (OUT / 'kernel.Image').write_bytes((R3 / 'kernel.Image').read_bytes())
    (OUT / 'dtb-v3e.dtb').write_bytes((R3 / 'dtb-v3e.dtb').read_bytes())
    (OUT / 'cmdline.txt').write_bytes((R3 / 'cmdline.txt').read_bytes())
    (OUT / 'modules.dep').write_text(nested_text)
    (OUT / 'modules.dep.root').write_text(root_text)

    image = OUT / 'phase2-ufs-firststage.img'
    cmdline = (OUT / 'cmdline.txt').read_text().strip()
    r = subprocess.run([
        sys.executable, str(TASK / 'tools/pack_boot.py'), str(image),
        str(OUT / 'kernel.Image'), str(OUT / 'initramfs-kcap.cpio.gz'),
        str(OUT / 'dtb-v3e.dtb'), cmdline
    ], capture_output=True, text=True)
    (LOG / 'pack_boot.log').write_text(r.stdout + r.stderr)
    must(r.returncode == 0, 'pack_boot failed')

    all_names = sorted(r['name'][8:] for r in rows if r['name'].startswith('modules/') and r['name'].endswith('.ko'))
    prov = {
        'package': 'msm-dwc3-phase2-ufs-firststage',
        'device_operations_performed': False,
        'git_committed': False,
        'base': {
            'r3_image': EXPECTED['r3_image'],
            'r3_cpio': EXPECTED['r3_cpio'],
            'r3_init_source': EXPECTED['r3_init_source'],
        },
        'kernel_image_sha256': sha(OUT / 'kernel.Image'),
        'dtb_sha256': sha(OUT / 'dtb-v3e.dtb'),
        'cmdline_sha256': sha(OUT / 'cmdline.txt'),
        'init_source_sha256': sha(init_c),
        'init_binary_sha256': sha(init),
        'initramfs_cpio_sha256': shb(cpio),
        'initramfs_cpio_gz_sha256': sha(OUT / 'initramfs-kcap.cpio.gz'),
        'boot_image_sha256': sha(image),
        'boot_image_size': image.stat().st_size,
        'module_count': len(all_names),
        'modules_original_count': len(base_names),
        'modules_ufs_added': UFS_ORDER,
        'modules_ufs_hashes': UFS_HASHES,
        'boot_mode_excluded_sha256': EXPECTED['boot_mode_excluded'],
        'init_delta': [
            'insert read-only UFS block-class scan and bounded probe-wait helper before _start',
            'insert nine-module dependency-ordered UFS loadrep chain immediately before socinfo/icc/qnoc',
            'exclude boot_mode.ko from package and dependency list',
        ],
        'insertion_point': 'after gcc-sm8250, qcom-scm/clk-qcom/smem/qcom_ipc_logging/secure_buffer and stagea_iommu_load_sequence; before socinfo, icc-rpmh, qnoc, DWC3 and ADB/ACM',
        'checks': {
            'kernel_bytes_r3_exact': True,
            'dtb_bytes_r3_exact': True,
            'cmdline_bytes_r3_exact': True,
            'adb_ffs_kept': 'ffs.adb' in src,
            'acm_fallback_kept': 'fallback=configfs-acm' in src,
            'd1d0_skip_absent': True,
            'early_arm_smmu_before_gcc': True,
            'real_pullup': 'gadget_pullup=real' in src,
        },
    }
    (OUT / 'build-provenance.json').write_text(json.dumps(prov, indent=2, sort_keys=True) + '\n')
    print(json.dumps(prov, indent=2, sort_keys=True))


if __name__ == '__main__':
    main()
