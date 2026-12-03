#!/usr/bin/env python3
"""Pack the E5BQ audio-PD timing/diagnostic payload onto the frozen E5BP image."""
import json
from pathlib import Path
import runpy
import subprocess
import sys

HERE=Path(__file__).resolve().parent
BASE=HERE.parent/'review-e5bp-apr-wiretruth-20261203'
BASE_IMAGE='E5BP-kona-apr-wiretruth.img'
BASE_SHA='79144d37456659ab85c3ab5f742c40224eb70002b7f7256b6829970f4e19fca7'
IMAGE='E5BQ-kona-audio-pd.img'
MODULE='frpc-adsprpc.ko'
HELPER=b'fx3-drm-test'
E5BP=runpy.run_path(str(BASE/'pack.py'))
BUILD=E5BP['BUILD']; E5BI=E5BP['E5BI']; GATE=BUILD['GATE']; TOOLS=BUILD['TOOLS']; K=BUILD['K']; SHA=BUILD['digest']

def verify_abi(work, old_bytes, module):
    old=work/'e5bp-frpc-adsprpc.ko'; old.write_bytes(old_bytes)
    new_bytes=module.read_bytes()
    before,after=(GATE['modinfo'](x) for x in (old_bytes,new_bytes))
    old_scm,new_scm=before.pop('scmversion',[]),after.pop('scmversion',[])
    before.pop('parm',[]); after.pop('parm',[]); before.pop('parmtype',[]); after.pop('parmtype',[])
    if before!=after or after['vermagic']!=[E5BI['VERMAGIC']]: raise ValueError('frpc metadata drift')
    if GATE['symbols'](old)!=GATE['symbols'](module): raise ValueError('frpc export ABI changed')
    oldi,newi=({r[-1] for r in GATE['nm'](p,'-u')} for p in (old,module))
    if oldi!=newi: raise ValueError(f'frpc import delta old-only={sorted(oldi-newi)} new-only={sorted(newi-oldi)}')
    oldc,newc=(dict(GATE['versions'](x)) for x in (old_bytes,new_bytes))
    if oldc!=newc: raise ValueError('frpc import CRC changed')
    for marker in (b'FX3E5BQ pg_wait_enter',b'FX3E5BQ pg_wait_done',b'FX3E5BQ channel_open_enter',b'FX3E5BQ channel_open_done',b'FX3E5BQ static_init_done',b'FX3E5BQ servloc_nonfatal'):
        if marker not in new_bytes: raise ValueError(f'missing marker {marker!r}')
    lines=[f'frpc-adsprpc.ko vermagic={E5BI["VERMAGIC"]}',f'scmversion {old_scm} -> {new_scm}',f'__versions {len(oldc)} -> {len(newc)}','PASS exports, imports and import CRCs match E5BP exactly',f'frpc E5BP {SHA(old_bytes)}',f'frpc E5BQ {SHA(new_bytes)}']
    (HERE/'module-abi.txt').write_text('\n'.join(lines)+'\n')

def validate_existing():
    work=HERE/'work'
    baseline=BUILD['checked'](BASE/BASE_IMAGE,BASE_SHA)
    before=BUILD['unpack'](baseline)
    image=HERE/IMAGE
    packed=image.read_bytes(); after=BUILD['unpack'](packed)
    header=bytearray(packed[:4096]); header[16:20]=baseline[16:20]
    if after['kernel']!=before['kernel'] or after['dtb']!=before['dtb'] or header!=baseline[:4096]:
        raise ValueError('existing image has unexpected kernel/DTB/header delta')
    members=BUILD['blob_map'](before['ramdisk'])
    mkey=BUILD['path_key'](MODULE); module=HERE/'modules'/MODULE; helper=work/HELPER.decode()
    replacements={mkey:module,HELPER:helper}
    verify_abi(work,members[mkey],module)
    nrecords,nmodules=E5BI['verify_cpio'](before['ramdisk'],after['ramdisk'],replacements)
    print(f'existing image validated: {nrecords} records, {nmodules} modules, replacements exactly frpc-adsprpc.ko and fx3-drm-test')

def main():
    if '--verify' in sys.argv[1:]:
        validate_existing(); return
    work=HERE/'work'; logs=HERE/'logs'
    baseline=BUILD['checked'](BASE/BASE_IMAGE,BASE_SHA)
    before=BUILD['unpack'](baseline); kernel=K/'arch/arm64/boot/Image'
    if BUILD['checked'](kernel,BUILD['IMAGE_SHA'])!=before['kernel']: raise ValueError('kernel Image mismatch')
    members=BUILD['blob_map'](before['ramdisk'])
    mkey=BUILD['path_key'](MODULE); module=HERE/'modules'/MODULE; helper=work/HELPER.decode()
    verify_abi(work,members[mkey],module)
    hs=helper.read_bytes()
    if (work/'rebuilt-e5bk-helper').read_bytes()!=members[HELPER]: raise ValueError('E5BK/E5BP helper reproduction mismatch')
    if hs==members[HELPER] or b'FX3E5BQ watchdog reboot=RB_AUTOBOOT' not in hs or b'fx3-e5bq-diag.txt' not in hs or b'FX3SEL E5BQ' not in hs: raise ValueError('E5BQ helper invalid')
    if '#define START_FLOOR 6000' not in (HERE/'src/fx3-e5bq-start.c').read_text(): raise ValueError('helper source floor mismatch')
    replacements={mkey:module,HELPER:helper}
    base_cpio=work/'base.cpio.gz'; base_cpio.write_bytes(before['ramdisk'])
    spec=work/'spec.json'; spec.write_text(json.dumps({'replace':{k.decode():str(v) for k,v in replacements.items()},'add_template':mkey.decode()},indent=2)+'\n')
    ramdisk=work/'e5bq.cpio.gz'; ramdisk.unlink(missing_ok=True)
    BUILD['run_to_file'](['python3',TOOLS/'edit-initramfs.py',base_cpio,ramdisk,spec],logs/'ramdisk.log')
    dtb=work/'e5bq.dtb'; dtb.write_bytes(before['dtb'])
    cmdline=BUILD['cmdline_fields'](baseline); staged=work/IMAGE
    BUILD['run_to_file'](['python3',HERE.parent/'exp-boot1/pack_boot.py',staged,kernel,ramdisk,dtb,b''.join(cmdline).decode('ascii')],logs/'pack.log')
    packed=staged.read_bytes(); after=BUILD['unpack'](packed); header=bytearray(packed[:4096]); header[16:20]=baseline[16:20]
    if after!={**before,'ramdisk':ramdisk.read_bytes()} or header!=baseline[:4096] or len(packed)>=96*1024**2: raise ValueError('unexpected payload/header delta')
    nrecords,nmodules=E5BI['verify_cpio'](before['ramdisk'],after['ramdisk'],replacements)
    after_members=BUILD['blob_map'](after['ramdisk'])
    unchanged=sum(1 for p,b in members.items() if p not in replacements and p in after_members and after_members[p]==b)
    runner=work/'run-e5bq-8t.sh'; subprocess.run(['sh','-n',runner],check=True)
    if rb'\b' in runner.read_bytes(): raise ValueError('unsupported runner word-boundary escape')
    BUILD['run_to_file'](['python3',TOOLS/'offline-gate.py',K/'vmlinux',K/'modules.builtin',staged],HERE/'offline-gate.txt')
    image=HERE/IMAGE; staged.replace(image); digest=SHA(packed)
    lines=[f'image {digest} {len(packed)} bytes',f'E5BP input {BASE_SHA}',*(f'{n} {SHA(b)} {len(b)} bytes' for n,b in after.items()),f'CPIO {nrecords} records, {nmodules} modules, metadata and order preserved',f'CPIO replaced only {mkey.decode()} and {HELPER.decode()}',f'helper E5BP {SHA(members[HELPER])}',f'helper E5BQ {SHA(hs)}',f'PASS exact E5BP Image, DTB, command fields, qcom_apr/q6core and other {nmodules-1} modules ({unchanged} unchanged CPIO members)']
    (HERE/'payload-readback.txt').write_text('\n'.join(lines)+'\n')
    files=(image,dtb,ramdisk,module,helper,runner)
    (HERE/'SHA256SUMS').write_text(''.join(f'{SHA(p.read_bytes())}  {p.relative_to(HERE)}\n' for p in files))
    (HERE/'ALLOW_RUN').write_text('One reviewed temporary E5BQ audio-PD diagnostic boot on PEDM00/OP4E5D USB 7f95dee9.\n'+f'{digest}  {IMAGE}\n'+'Coordinator reviews STOP_ALL_TESTS and stock recovery before staging.\n')
    print('\n'.join(lines))
if __name__=='__main__': main()
