#!/usr/bin/env python3
"""Offline E4f H2 gate using QEMU and an isolated raw-file block backend."""
import argparse, hashlib, json, os, shutil, subprocess, sys, time
from pathlib import Path

ROOT=Path(__file__).resolve().parents[2]
GATE=Path(__file__).resolve().parent
KERNEL=ROOT/'fx3_device_analysis/phase2-ufs-e4-20261130/candidate/kernel.Image'
WRAPPER=ROOT/'fx3_device_analysis/host-exec-gate-20261201/build/fixed-init.from-boot-image'
PARSER=ROOT/'fx3_device_analysis/phase2-ufs-e4f-reserve5-20261130/tools/parse_reserve5_log.py'
DIFF=ROOT/'fx3_device_analysis/phase2-ufs-e4f-reserve5-20261130/tools/check_reserve5_diff.py'
QEMU=Path(os.environ.get('QEMU_SYSTEM_AARCH64','/tmp/opencode/qemu-user-dl/sysroot/usr/bin/qemu-system-aarch64'))
CLANG=Path(os.environ.get('CLANG',str(ROOT/'oneplus11_a16/kernel_platform/prebuilts/clang/host/linux-x86/clang-r450784e/bin/clang')))
TAIL_OFF=62*1024*1024
TAIL_LEN=2*1024*1024


def sha256(p):
    h=hashlib.sha256()
    with open(p,'rb') as f:
        for b in iter(lambda:f.read(1024*1024),b''): h.update(b)
    return h.hexdigest()

def run(cmd, *, logfile=None, timeout=None, env=None):
    if logfile:
        with open(logfile,'wb') as out:
            try:
                p=subprocess.run(cmd,stdout=out,stderr=subprocess.STDOUT,timeout=timeout,env=env)
                return p.returncode
            except subprocess.TimeoutExpired:
                return 124
    return subprocess.run(cmd,check=False,timeout=timeout,env=env).returncode

def make_raw(path, size, tail_sentinel=True):
    with open(path,'wb') as f:
        full=size//(1024*1024)
        for i in range(full):
            off=i*1024*1024
            val=0xA5 if tail_sentinel and off>=TAIL_OFF else 0x5A
            f.write(bytes([val])*(1024*1024))
        rem=size%(1024*1024)
        if rem:
            val=0xA5 if tail_sentinel and size-rem>=TAIL_OFF else 0x5A
            f.write(bytes([val])*rem)

def build_initrd(case, part_line, stock):
    initrd=case/'initramfs.cpio.gz'
    cmd=[sys.executable,str(GATE/'build_h2_initramfs.py'),
      '--bootstrap',str(GATE/'build/h2-bootstrap'), '--wrapper',str(WRAPPER),
      '--stock',str(stock),'--partitions',f'\nmajor minor  #blocks  name\n{part_line}\n','--output',str(initrd)]
    rc=run(cmd,logfile=case/'initramfs-build.log')
    if rc: raise RuntimeError(f'initramfs build rc={rc}: {case}')
    return initrd

def qemu_cmd(initrd,disk,blkdebug_mode=None):
    cmd=[str(QEMU),'-M','virt','-cpu','cortex-a57','-m','1024','-smp','1','-nodefaults',
      '-serial','stdio','-monitor','none','-display','none','-no-reboot',
      '-kernel',str(KERNEL),'-initrd',str(initrd),'-append','console=ttyAMA0 rdinit=/init panic=-1 loglevel=7 printk.devkmsg=on',
      '-device','qemu-xhci,id=xhci']
    if blkdebug_mode:
        qbd={"driver":"blkdebug","node-name":"disk","image":{"driver":"raw","file":{"driver":"file","filename":str(disk)}},
          "inject-error":[{"event":"pwritev","errno":5,"once":(blkdebug_mode=='once'),"immediately":True}]}
        cmd.extend(['-blockdev',json.dumps(qbd,separators=(',',':'))])
        drive='disk'
    else:
        cmd.extend(['-drive',f'if=none,id=disk,format=raw,file={disk}'])
        drive='disk'
    cmd.extend(['-device',f'usb-storage,drive={drive},bus=xhci.0'])
    return cmd

def run_case(name,*,part_line,blocks,size=64*1024*1024,ring=False,timeout=12,blkdebug=False):
    case=GATE/'cases'/name
    case.mkdir(parents=True,exist_ok=True)
    stock=GATE/('build/h2-stock-ring' if ring else 'build/h2-stock-normal')
    disk=case/'disk.raw'; pre=case/'pre.raw'
    make_raw(pre,size,tail_sentinel=(size>=TAIL_OFF+TAIL_LEN))
    shutil.copyfile(pre,disk)
    initrd=build_initrd(case,part_line,stock)
    if blkdebug:
        inject={"driver":"blkdebug","node-name":"disk",
          "image":{"driver":"raw","file":{"driver":"file","filename":str(disk)}},
          "inject-error":[{"event":"pwritev","errno":5,"once":(blkdebug=='once'),"immediately":True}]}
        (case/'blkdebug-qapi.json').write_text(json.dumps(inject,indent=2)+'\n')
    env=os.environ.copy(); env['TMPDIR']=str(case)
    qemu_libs=[str(Path('/tmp/opencode/qemu-user-dl/sysroot/usr/lib/x86_64-linux-gnu')),str(Path('/tmp/opencode/qemu-user-dl/sysroot/lib/x86_64-linux-gnu'))]
    env['LD_LIBRARY_PATH']=':'.join(qemu_libs+[env.get('LD_LIBRARY_PATH','')]).rstrip(':')
    started=time.monotonic()
    argv=qemu_cmd(initrd,disk,blkdebug)
    (case/'qemu.argv.json').write_text(json.dumps(argv,indent=2)+'\n')
    rc=run(argv,logfile=case/'serial.log',timeout=timeout,env=env)
    elapsed=time.monotonic()-started
    (case/'qemu.rc').write_text(f'{rc}\n')
    (case/'qemu.elapsed_s').write_text(f'{elapsed:.3f}\n')
    disk_hash=sha256(disk); pre_hash=sha256(pre)
    size_post=disk.stat().st_size
    result={"name":name,"qemu_rc":rc,"qemu_elapsed_s":round(elapsed,3),"pre_sha256":pre_hash,
      "post_sha256":disk_hash,"pre_size":size,"post_size":size_post,
      "fake_proc_line":part_line.strip(),"backend":"QEMU USB mass storage -> SCSI disk (virtio-blk absent in E4 kernel)",
      "expected_blkdebug":blkdebug}
    serial=(case/'serial.log').read_text(errors='replace')
    result['serial_tokens']={k:(k in serial) for k in ('H2_BOOTSTRAP_NO_PROC_MOUNT','FX3E4: LOGGER_ARMED','LOGGER_READY','SDF17_SEEN','RESV5_OPEN_OK','RESV5_GEOMETRY','H2_RING_PRODUCER_DONE','RESV5_PWRITE_BLOCK','RESV5_PWRITE_SHORT','RESV5_FSYNC_BLOCK','DISK_RING_WRAP')}
    result['serial_tokens']['RESV5_OPEN']=('EV=RESV5_OPEN ERR=' in serial)
    if size==64*1024*1024:
        diffcmd=[sys.executable,str(DIFF),str(pre),str(disk),'--report',str(case/'diff.json')]
        drc=run(diffcmd,logfile=case/'diff.stdout')
        diff=json.loads((case/'diff.json').read_text())
        result['diff_rc']=drc
        result['diff']={k:diff.get(k) for k in ('valid','outside_tail_identical','tail_changed','tail_change_bytes','tail_change_ranges','before_tail_sha256_pre','before_tail_sha256_post','after_tail_sha256_pre','after_tail_sha256_post','tail_sha256_pre','tail_sha256_post')}
        if diff.get('tail_changed'):
            parseout=case/'parsed'
            prc=run([sys.executable,str(PARSER),str(disk),'--outdir',str(parseout)],logfile=case/'parser.stdout')
            result['parser_rc']=prc
        else:
            result['parser_skipped']='expected zero-write case; unchanged tail is the primary assertion'
        if diff.get('tail_changed') and (parseout/'reserve5-parse-report.json').exists():
            try:
                parsed=json.loads((parseout/'reserve5-parse-report.json').read_text())
                h=parsed['header']; l=parsed['loss_summary']; b=parsed['block_summary']
                result['parse']={"valid":parsed['valid'],"header_magic":h['magic'],"blocks_written":h['blocks_written'],
                  "head":h['head'],"lost_count":l['lost_count'],"seq_gap_count":l['seq_gap_count'],
                  "seq_gap_missing_records":l['seq_gap_missing_records'],"boot_magic":h['boot_magic_hex'],
                  "header_crc_ok":h['crc_ok'],"valid_current_blocks":b['current_boot_blocks'],
                  "block_errors":parsed['block_errors'][:8],"block_error_count":len(parsed['block_errors']),"errors":parsed['errors'][:8],"error_count":len(parsed['errors'])}
                texts=(parseout/'reserve5-records.jsonl').read_text(errors='replace')
                result['parse']['has_logger_ready']='LOGGER_READY' in texts
                result['parse']['has_resv5_open_ok']='RESV5_OPEN_OK' in texts
                result['parse']['has_disk_ring_wrap']='DISK_RING_WRAP' in texts
                result['parse']['has_logger_armed']='FX3E4: LOGGER_ARMED' in texts
                result['serial_tokens'].update({k:(result['serial_tokens'].get(k,False) or result['parse'][v]) for k,v in {'LOGGER_READY':'has_logger_ready','RESV5_OPEN_OK':'has_resv5_open_ok','DISK_RING_WRAP':'has_disk_ring_wrap','FX3E4: LOGGER_ARMED':'has_logger_armed'}.items()})
            except Exception as e:
                result['parse_error']=repr(e)
        elif diff.get('tail_changed'):
            result['parser_error_output']=(case/'parser.stdout').read_text(errors='replace')
    else:
        result['whole_file_unchanged']=(pre_hash==disk_hash)
    (case/'result.json').write_text(json.dumps(result,indent=2,sort_keys=True)+'\n')
    return result

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('--case',default='all',help='comma-separated: normal,fake-low,wrong-major,wrong-minor,wrong-name,actual-under64,ring-wrap-no-rate-limit,blkdebug-eio-persistent or all')
    a=ap.parse_args()
    GATE.joinpath('build').mkdir(parents=True,exist_ok=True)
    GATE.joinpath('cases').mkdir(parents=True,exist_ok=True)
    GATE.joinpath('tmp').mkdir(parents=True,exist_ok=True)
    for tool in (QEMU,CLANG,KERNEL,WRAPPER,PARSER,DIFF):
        if not tool.exists(): raise SystemExit(f'missing prerequisite: {tool}')
    for src,out,extra in ((GATE/'h2_bootstrap.c',GATE/'build/h2-bootstrap',[]),
                          (GATE/'h2_stock_fixture.c',GATE/'build/h2-stock-normal',[]),
                          (GATE/'h2_stock_fixture.c',GATE/'build/h2-stock-ring',['-DH2_RING_MODE'])):
        cmd=[str(CLANG),'--target=aarch64-linux-android21','-nostdlib','-static','-fuse-ld=lld','-O2','-fno-builtin',*extra,'-o',str(out),str(src)]
        build_env=os.environ.copy(); build_env['TMPDIR']=str(GATE/'tmp')
        rc=run(cmd,logfile=GATE/'build'/f'{out.name}.build.log',env=build_env)
        if rc: raise SystemExit(f'clang failed rc={rc}: {out}')
    cases={
      'normal':dict(part_line='8 0 65536 sdf17',blocks=65536),
      'fake-low':dict(part_line='8 0 32768 sdf17',blocks=32768),
      'wrong-major':dict(part_line='240 0 65536 sdf17',blocks=65536),
      'wrong-minor':dict(part_line='8 17 65536 sdf17',blocks=65536),
      'wrong-name':dict(part_line='8 0 65536 sdf18',blocks=65536),
      'actual-under64':dict(part_line='8 0 65536 sdf17',blocks=65536,size=32*1024*1024),
      'ring-wrap-no-rate-limit':dict(part_line='8 0 65536 sdf17',blocks=65536,ring=True,timeout=90),
      'blkdebug-eio-persistent':dict(part_line='8 0 65536 sdf17',blocks=65536,timeout=30,blkdebug='persistent'),
    }
    names=list(cases) if a.case=='all' else a.case.split(',')
    unknown=set(names)-set(cases)
    if unknown: raise SystemExit('unknown case(s): '+','.join(sorted(unknown)))
    results=[]
    for name in names:
        print(f'RUN {name}',flush=True)
        try:
            r=run_case(name,**cases[name]); results.append(r)
            print(f"DONE {name} rc={r['qemu_rc']} markers={r['serial_tokens']} post_sha256={r['post_sha256']}",flush=True)
            if 'parse' in r: print('PARSE '+json.dumps(r['parse'],sort_keys=True),flush=True)
            elif 'parser_skipped' in r: print('PARSER '+r['parser_skipped'],flush=True)
            if name=='fake-low': print('FAKE_LOW_WRAPPER_ACCEPTED='+str(r['serial_tokens']['RESV5_OPEN_OK']),flush=True)
        except Exception as e:
            print(f'ERROR {name}: {e}',flush=True)
            results.append({'name':name,'error':repr(e)})
    (GATE/'results.json').write_text(json.dumps(results,indent=2,sort_keys=True)+'\n')
    return 0
if __name__=='__main__': raise SystemExit(main())
