#!/usr/bin/env python3
"""Build phase2-ufs-e2.img from the pinned UFS firststage/clockfix artifacts.

Host-only offline build.  The clockfix image supplies the DTB reference, while
firststage supplies kernel/cmdline/initramfs/init source.  The only functional
change is a read-only UFS partition-header probe inserted into init.  No device
operation is performed by this script.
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
FS = A / 'phase2-ufs-firststage-20261130' / 'candidate'
CF = A / 'phase2-ufs-clockfix-20261130' / 'candidate'
CLANG = '/home/bruce/kernel_build/oneplus11_a16/kernel_platform/prebuilts/clang/host/linux-x86/clang-r450784e/bin/clang'

EXPECTED = {
    'firststage_image': 'b05aa1fd15c1e8040c946533dae900a10b178aecfde8ee346ac644d54ab89859',
    'firststage_cpio': 'a284878885f08ebb25ec2997c021adfa84f0011c5a7fb17baff526eb60f8a7b7',
    'firststage_init_source': 'e0665c5607a7617e3df50ecc77adc4c7dbc29a1b583437ef6ac2ddc161ff07f6',
    'clockfix_image': 'c501ac046fc191f35dcc15865d1530641ce478cf20bbbf62e3c14e34a9c9cd25',
    'clockfix_dtb': '76686b73d53d0820764db9fabea657c5cf82be22fa9be2ab33d65176d200a07b',
    'kernel': '5e97d120678e6f38fb65c334d1e3a7866d92d9263ad7c48401ad4b8c763aebf4',
    'cmdline': '91fce6a370f0f8d4cba3a7685c3db05a90fae7554498a9d4e19c3024914b1e27',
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


E2_HELPER = r'''
/* UFS E2/E3 partition-header observability.  This helper is read-only with
 * respect to every block device: it reads only sysfs major:minor numbers,
 * creates temporary block nodes inside the initramfs /dev, opens them
 * O_RDONLY, reads at most the first 8192 bytes, closes and unlinks the nodes.
 * It never mounts, formats, opens for write, or writes to a block device. */
#ifndef SYS_mknodat
#define SYS_mknodat 33
#endif
#ifndef SYS_unlinkat
#define SYS_unlinkat 35
#endif
#define FX3E2_BLK_NODE_MODE 060600
#define FX3E2_READ_LEN 8192

static int ufs_e2_addhex(char *out,int p,int cap,const unsigned char *buf,long off,int len)
{
	const char *hex="0123456789abcdef";
	int i;
	for(i=0;i<len&&p<cap-2;i++){
		unsigned char c=buf[off+i];
		out[p++]=hex[c>>4];
		out[p++]=hex[c&15];
	}
	out[p]=0;
	return p;
}

static int ufs_e2_addascii(char *out,int p,int cap,const unsigned char *buf,long off,int len)
{
	int i;
	for(i=0;i<len&&p<cap-1;i++){
		unsigned char c=buf[off+i];
		out[p++]=(c>=32&&c<127)?(char)c:'.';
	}
	out[p]=0;
	return p;
}

static long ufs_e2_encode_dev(long major,long minor)
{
	return ((major&0xfff)<<8)|(minor&0xff)|((minor&0xfff00)<<12);
}

static int ufs_e2_parse_devtxt(const char *s,long n,long *maj,long *min)
{
	long a=0,b=0;
	int i=0,start;
	if(n<=0)return -1;
	while(i<n&&s[i]>='0'&&s[i]<='9'){a=a*10+s[i]-'0';i++;}
	if(i==0||i>=n||s[i]!=':')return -2;
	i++;
	start=i;
	while(i<n&&s[i]>='0'&&s[i]<='9'){b=b*10+s[i]-'0';i++;}
	if(i==start)return -3;
	*maj=a;
	*min=b;
	return 0;
}

static int ufs_e2_target_spec(const char *role,int *off,unsigned char *exp,int *len,const char **field)
{
	if(str_eq(role,"metadata")){
		*off=1024+56;exp[0]=0x53;exp[1]=0xef;*len=2;*field="ext4_magic@1080";return 1;
	}
	if(str_eq(role,"super")){
		*off=4096;exp[0]=0x67;exp[1]=0x44;exp[2]=0x6c;exp[3]=0x61;*len=4;*field="lp_geometry_magic@4096";return 1;
	}
	if(str_eq(role,"boot")){
		*off=0;exp[0]='A';exp[1]='N';exp[2]='D';exp[3]='R';exp[4]='O';exp[5]='I';exp[6]='D';exp[7]='!';*len=8;*field="android_boot_magic@0";return 1;
	}
	if(str_eq(role,"vbmeta_system")||str_eq(role,"vbmeta_vendor")||str_eq(role,"vbmeta")){
		*off=0;exp[0]='A';exp[1]='V';exp[2]='B';exp[3]='0';*len=4;*field="avb_magic@0";return 1;
	}
	if(str_eq(role,"dtbo")){
		*off=0;exp[0]=0xd7;exp[1]=0xb7;exp[2]=0xab;exp[3]=0x1e;*len=4;*field="dtbo_table_magic@0";return 1;
	}
	return 0;
}

static void ufs_e2_probe_one(const char *name,const char *role)
{
	char syspath[128],devtxt[64],node[128],line[1024],nb[32];
	static unsigned char buf[FX3E2_READ_LEN];
	unsigned char exp[8]={0,0,0,0,0,0,0,0};
	const char *field="unknown_magic";
	const char *result="UNREAD";
	long fd,n=-999,maj=-1,min=-1,mkrc=-999,openfd=-999,unlinkrc=-999,devread=-999;
	int p,q,parseok=0,specok,off=0,mlen=0,valid=0,enough=0,i,m0len;

	p=addstr(syspath,0,sizeof(syspath),"/sys/class/block/");
	p=addstr(syspath,p,sizeof(syspath),name);
	p=addstr(syspath,p,sizeof(syspath),"/dev");
	fd=sc4(SYS_openat,AT_FDCWD,(long)syspath,O_RDONLY,0);
	if(fd>=0){
		devread=sc3(SYS_read,fd,(long)devtxt,sizeof(devtxt)-1);
		sc3(SYS_close,fd,0,0);
		if(devread>0){
			devtxt[devread]=0;
			parseok=ufs_e2_parse_devtxt(devtxt,devread,&maj,&min)==0;
		}
	}else devread=fd;

	if(parseok){
		p=addstr(node,0,sizeof(node),"/dev/fx3e2-");
		p=addstr(node,p,sizeof(node),name);
		sc3(SYS_unlinkat,AT_FDCWD,(long)node,0);
		mkrc=sc4(SYS_mknodat,AT_FDCWD,(long)node,FX3E2_BLK_NODE_MODE,ufs_e2_encode_dev(maj,min));
		if(mkrc>=0){
			openfd=sc4(SYS_openat,AT_FDCWD,(long)node,O_RDONLY,0);
			if(openfd>=0){
				long got=0,rr;
				while(got<FX3E2_READ_LEN){
					rr=sc3(SYS_read,openfd,(long)(buf+got),FX3E2_READ_LEN-got);
					if(rr<=0){if(got==0)got=rr;break;}
					got+=rr;
				}
				n=got;
				sc3(SYS_close,openfd,0,0);
			}
			unlinkrc=sc3(SYS_unlinkat,AT_FDCWD,(long)node,0);
		}
	}

	specok=ufs_e2_target_spec(role,&off,exp,&mlen,&field);
	if(specok&&n>=off+mlen){
		enough=1;
		valid=1;
		for(i=0;i<mlen;i++)if(buf[off+i]!=exp[i])valid=0;
	}
	if(valid)result="PASS";
	else if(enough)result="MISMATCH";
	else if(n>=0)result="SHORT_READ";

	line[0]=0;
	p=addstr(line,0,sizeof(line),"FX3UFS-E2: name=");
	p=addstr(line,p,sizeof(line),name);
	p=addstr(line,p,sizeof(line)," role=");
	p=addstr(line,p,sizeof(line),role);
	p=addstr(line,p,sizeof(line)," major_minor=");
	if(parseok){
		num2str(maj,nb);p=addstr(line,p,sizeof(line),nb);
		p=addstr(line,p,sizeof(line),":");
		num2str(min,nb);p=addstr(line,p,sizeof(line),nb);
	}else p=addstr(line,p,sizeof(line),"unknown");
	p=addstr(line,p,sizeof(line)," sysfs_dev_rc=");
	num2str(devread,nb);p=addstr(line,p,sizeof(line),nb);
	p=addstr(line,p,sizeof(line)," mknod_rc=");
	num2str(mkrc,nb);p=addstr(line,p,sizeof(line),nb);
	p=addstr(line,p,sizeof(line)," open_fd=");
	num2str(openfd,nb);p=addstr(line,p,sizeof(line),nb);
	p=addstr(line,p,sizeof(line)," read_bytes=");
	num2str(n,nb);p=addstr(line,p,sizeof(line),nb);
	p=addstr(line,p,sizeof(line)," unlink_rc=");
	num2str(unlinkrc,nb);p=addstr(line,p,sizeof(line),nb);
	p=addstr(line,p,sizeof(line)," first16=");
	if(n>=16)p=ufs_e2_addhex(line,p,sizeof(line),buf,0,16);
	else p=addstr(line,p,sizeof(line),"<unavailable>");
	m0len=n>=8?8:(n>0?(int)n:0);
	p=addstr(line,p,sizeof(line)," magic0_hex=");
	if(m0len)p=ufs_e2_addhex(line,p,sizeof(line),buf,0,m0len);
	else p=addstr(line,p,sizeof(line),"<unavailable>");
	p=addstr(line,p,sizeof(line)," magic0_ascii=");
	if(m0len)p=ufs_e2_addascii(line,p,sizeof(line),buf,0,m0len);
	else p=addstr(line,p,sizeof(line),"<unavailable>");
	if(specok){
		p=addstr(line,p,sizeof(line)," ");
		p=addstr(line,p,sizeof(line),field);
		p=addstr(line,p,sizeof(line),"=");
		p=addstr(line,p,sizeof(line),valid?"OK":(enough?"MISMATCH":"UNREAD"));
		p=addstr(line,p,sizeof(line)," expect_hex=");
		p=ufs_e2_addhex(line,p,sizeof(line),exp,0,mlen);
		p=addstr(line,p,sizeof(line)," actual_hex=");
		if(enough)p=ufs_e2_addhex(line,p,sizeof(line),buf,off,mlen);
		else p=addstr(line,p,sizeof(line),"<unavailable>");
	}
	p=addstr(line,p,sizeof(line)," result=");
	p=addstr(line,p,sizeof(line),result);
	p=addstr(line,p,sizeof(line)," readonly=1 mount=0 format=0\n");
	klog(line);
}

static void phase2_ufs_e2_probe(void)
{
	static const char *names[7]={"sda7","sda10","sde11","sde16","sde17","sde18","sde19"};
	static const char *roles[7]={"metadata","super","boot","vbmeta_system","vbmeta_vendor","vbmeta","dtbo"};
	char line[256],nb[24];
	int retry,ready=0,p,i;
	for(retry=0;retry<21;retry++){
		if(exists("/sys/class/block/sda10/dev")){ready=1;break;}
		if(retry<20)nsleep(1);
	}
	line[0]=0;
	p=addstr(line,0,sizeof(line),"FX3UFS-E2: sda10_wait result=");
	p=addstr(line,p,sizeof(line),ready?"OBSERVED":"TIMEOUT");
	p=addstr(line,p,sizeof(line)," wait_limit_s=20 elapsed_max_s=");
	num2str(ready?retry:10,nb);
	p=addstr(line,p,sizeof(line),nb);
	p=addstr(line,p,sizeof(line)," nonfatal=1\n");
	klog(line);
	for(i=0;i<7;i++)ufs_e2_probe_one(names[i],roles[i]);
}

'''

E2_SEQUENCE = r'''	phase2_ufs_probe_wait();
	klog("FX3UFS-E2: begin probe=partition-headers readonly=1 mount=0 format=0 max_wait_s=20\n");
	phase2_ufs_e2_probe();
	klog("FX3UFS-E2: end probe=partition-headers result=nonblocking\n");
'''


def transform_init(src):
    must('FX3UFS: begin chain=core9' in src, 'UFS firststage chain missing')
    must('phase2_ufs_probe_wait();' in src, 'UFS firststage wait missing')
    must('configure_acm_gadget();' in src and 'ffs.adb' in src, 'ADB/ACM base logic missing')
    helper_anchor = 'void _start(void){\n'
    must(src.count(helper_anchor) == 1, '_start anchor')
    src = src.replace(helper_anchor, E2_HELPER + helper_anchor, 1)
    seq_anchor = '\tphase2_ufs_probe_wait();\n'
    must(src.count(seq_anchor) == 1, 'probe wait insertion anchor')
    src = src.replace(seq_anchor, E2_SEQUENCE, 1)

    for tok in [
        'FX3UFS-E2: begin probe=partition-headers',
        'FX3UFS-E2: name=', 'FX3E2_READ_LEN 8192', 'SYS_mknodat',
        '/sys/class/block/sda10/dev', 'wait_limit_s=20',
        'ext4_magic@1080', 'lp_geometry_magic@4096', 'avb_magic@0',
        'android_boot_magic@0', 'dtbo_table_magic@0',
        'FX3UFS: begin chain=core9', 'configure_acm_gadget();',
        'loadrep("/modules/dwc3-msm.ko");', 'gadget_pullup=real',
        'fallback=configfs-acm'
    ]:
        must(tok in src, 'missing init token ' + tok)
    helper = src[src.index('/* UFS E2/E3 partition-header observability.'):src.index('void _start(void){')]
    must('SYS_mount' not in helper and 'SYS_write' not in helper, 'write/mount primitive in E2 helper')
    must('O_RDONLY' in helper and 'SYS_unlinkat' in helper, 'E2 helper readonly/unlink primitive missing')
    return src


def verify_input_pins():
    pins = [
        ('firststage_image', FS / 'phase2-ufs-firststage.img'),
        ('firststage_cpio', FS / 'initramfs-kcap.cpio'),
        ('firststage_init_source', FS / 'init_kexecfull.c'),
        ('clockfix_image', CF / 'phase2-ufs-clockfix.img'),
        ('clockfix_dtb', CF / 'dtb-v3e-clockfix.dtb'),
        ('kernel', FS / 'kernel.Image'),
        ('cmdline', FS / 'cmdline.txt'),
    ]
    for k, p in pins:
        must(p.exists(), f'missing {p}')
        must(sha(p) == EXPECTED[k], f'{k} hash {sha(p)} != {EXPECTED[k]}')


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    LOG.mkdir(parents=True, exist_ok=True)
    (OUT / 'evidence').mkdir(parents=True, exist_ok=True)
    (TASK / 'tmp').mkdir(exist_ok=True)
    verify_input_pins()

    fssrc = (FS / 'init_kexecfull.c').read_text()
    src = transform_init(fssrc)
    init_c = OUT / 'init_kexecfull.c'
    init = OUT / 'init_kexecfull'
    init_c.write_text(src)
    diff = ''.join(difflib.unified_diff(
        fssrc.splitlines(True), src.splitlines(True),
        fromfile='ufs-firststage/init_kexecfull.c', tofile='ufs-e2/init_kexecfull.c'))
    (OUT / 'init-diff-vs-firststage.patch').write_text(diff)
    compile_init(init_c, init)

    rows = parse_newc((FS / 'initramfs-kcap.cpio').read_bytes())
    ir = [r for r in rows if r['name'] == 'init']
    must(len(ir) == 1, 'init entry')
    ir[0]['data'] = init.read_bytes()

    mods = sorted(r['name'] for r in rows if r['name'].startswith('modules/') and r['name'].endswith('.ko'))
    must(len(mods) == 50, f'module count {len(mods)}')
    must('modules/boot_mode.ko' not in mods and 'modules/dwc3-no-pullup.ko' not in mods, 'excluded module in firststage base')

    cpio = newc(rows)
    gz = gzip.compress(cpio, compresslevel=9, mtime=0)
    (OUT / 'initramfs-kcap.cpio').write_bytes(cpio)
    (OUT / 'initramfs-kcap.cpio.gz').write_bytes(gz)
    (OUT / 'kernel.Image').write_bytes((FS / 'kernel.Image').read_bytes())
    (OUT / 'dtb-v3e-clockfix.dtb').write_bytes((CF / 'dtb-v3e-clockfix.dtb').read_bytes())
    (OUT / 'cmdline.txt').write_bytes((FS / 'cmdline.txt').read_bytes())
    for dep in ['modules.dep', 'modules.dep.root']:
        (OUT / dep).write_bytes((FS / dep).read_bytes())

    image = OUT / 'phase2-ufs-e2.img'
    cmdline = (OUT / 'cmdline.txt').read_text().strip()
    r = subprocess.run([
        sys.executable, str(TASK / 'tools/pack_boot.py'), str(image),
        str(OUT / 'kernel.Image'), str(OUT / 'initramfs-kcap.cpio.gz'),
        str(OUT / 'dtb-v3e-clockfix.dtb'), cmdline
    ], capture_output=True, text=True)
    (LOG / 'pack_boot.log').write_text(r.stdout + r.stderr)
    must(r.returncode == 0, 'pack_boot failed')

    prov = {
        'package': 'msm-dwc3-phase2-ufs-e2',
        'device_operations_performed': False,
        'git_committed': False,
        'base': EXPECTED,
        'kernel_image_sha256': sha(OUT / 'kernel.Image'),
        'dtb_sha256': sha(OUT / 'dtb-v3e-clockfix.dtb'),
        'cmdline_sha256': sha(OUT / 'cmdline.txt'),
        'init_source_sha256': sha(init_c),
        'init_binary_sha256': sha(init),
        'initramfs_cpio_sha256': shb(cpio),
        'initramfs_cpio_gz_sha256': sha(OUT / 'initramfs-kcap.cpio.gz'),
        'boot_image_sha256': sha(image),
        'boot_image_size': image.stat().st_size,
        'module_count': len(mods),
        'module_bytes_source': 'firststage cpio, unchanged',
        'init_delta': [
            'insert read-only UFS E2/E3 partition-header helper before _start',
            'after the existing bounded UFS probe wait, poll /sys/class/block/sda10/dev for at most 10 seconds',
            'for sda7/sda10/sde11/sde16/sde17/sde18/sde19 create temporary block nodes only in initramfs /dev, open O_RDONLY, read at most 8192 bytes, close and unlink',
            'print compact FX3UFS-E2 lines with first16 and target magic status; never gate ADB/ACM/kexec/stock behavior',
        ],
        'target_partitions': {
            'sda7': {'role': 'metadata', 'expected': 'ext4 magic bytes 53ef at absolute offset 1080 (1024+56)'},
            'sda10': {'role': 'super', 'expected': 'LP geometry magic bytes 67444c61 (little-endian 0x616c4467) at offset 4096'},
            'sde11': {'role': 'boot', 'expected': 'ANDROID! at offset 0'},
            'sde16': {'role': 'vbmeta_system', 'expected': 'AVB0 at offset 0'},
            'sde17': {'role': 'vbmeta_vendor', 'expected': 'AVB0 at offset 0'},
            'sde18': {'role': 'vbmeta', 'expected': 'AVB0 at offset 0'},
            'sde19': {'role': 'dtbo', 'expected': 'DT table magic bytes d7b7ab1e at offset 0'},
        },
        'safety': {
            'block_device_writes': 'none',
            'mounts_added': 'none',
            'format_added': 'none',
            'open_mode': 'O_RDONLY',
            'temporary_nodes_scope': 'initramfs /dev only, unlinked after use',
        },
    }
    (OUT / 'build-provenance.json').write_text(json.dumps(prov, indent=2, sort_keys=True) + '\n')
    print(json.dumps(prov, indent=2, sort_keys=True))


if __name__ == '__main__':
    main()
