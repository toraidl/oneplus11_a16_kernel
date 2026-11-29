#!/usr/bin/env python3
"""Generate, compile and run the host sysfs fixture for the exact SCM post-load gate."""
from __future__ import annotations
import hashlib,json,re,shutil,subprocess
from pathlib import Path

TASK=Path(__file__).resolve().parents[1]
FIX=TASK/'host-fixture'
INIT=TASK/'candidate/init_kexecfull.c'
HARNESS=FIX/'gate_harness.c'
BIN=FIX/'gate_harness'
ROOTS=FIX/'fixture-roots'
LOG=FIX/'gate-fixture-output.log'
RESULTS=FIX/'gate-fixture-results.json'

EXTRACT=[
 'num2str','addstr','exists','readprop','read_text_value','read_link_value','str_eq',
 'scm_exact_generic_compat','scm_bool_true','scm_bool_false',
 'scm_platform_scan','scm_module_params_valid','scm_postload_gate'
]

def extract_function(text:str,name:str)->str:
    m=re.search(r'(?m)^static\s+(?:int|void|long)\s+'+re.escape(name)+r'\s*\(',text)
    if not m:raise RuntimeError('function not found: '+name)
    start=m.start();brace=text.index('{',m.end());depth=0;i=brace
    in_str=False;esc=False
    while i<len(text):
        ch=text[i]
        if in_str:
            if esc:esc=False
            elif ch=='\\':esc=True
            elif ch=='"':in_str=False
        else:
            if ch=='"':in_str=True
            elif ch=='{':depth+=1
            elif ch=='}':
                depth-=1
                if depth==0:return text[start:i+1]
        i+=1
    raise RuntimeError('unterminated function: '+name)

def write_text(path:Path,data:str|bytes):
    path.parent.mkdir(parents=True,exist_ok=True)
    if isinstance(data,str):path.write_text(data)
    else:path.write_bytes(data)

def make_case(name:str,download:str|None, dq:str|None, kp:str|None, devices:int=1, bound:bool=True):
    root=ROOTS/name/'root'
    if root.parent.exists():shutil.rmtree(root.parent)
    params=root/'sys/module/qcom_scm/parameters'
    params.mkdir(parents=True)
    if download is not None:write_text(params/'download_mode',download)
    if dq is not None:write_text(params/'diag_skip_dload_query',dq)
    if kp is not None:write_text(params/'diag_skip_kexec_poweroff_actions',kp)
    dt=root/'sys/firmware/devicetree/base/firmware/qcom_scm'
    dt.mkdir(parents=True)
    write_text(dt/'compatible',b'qcom,scm\0')
    drvdir=root/'sys/bus/platform/drivers/qcom_scm'
    drvdir.mkdir(parents=True)
    for idx in range(devices):
        devname='qcom-scm-platform' if idx==0 else f'qcom-scm-platform-{idx}'
        dev=root/'sys/bus/platform/devices'/devname
        dev.mkdir(parents=True)
        (dev/'of_node').symlink_to('../../../../firmware/devicetree/base/firmware/qcom_scm')
        if bound:(dev/'driver').symlink_to('../../drivers/qcom_scm')
    noise=root/'sys/bus/platform/devices/noise-device/of_node'
    noise.mkdir(parents=True)
    write_text(noise/'compatible',b'qcom,not-scm\0')
    return root

CASES={
 'a_realistic_absent_download_mode':dict(download=None,dq='Y\n',kp='Y\n',devices=1,bound=True,expect=1),
 'b_download_mode_N':dict(download='N\n',dq='Y\n',kp='Y\n',devices=1,bound=True,expect=1),
 'c_download_mode_Y':dict(download='Y\n',dq='Y\n',kp='Y\n',devices=1,bound=True,expect=0),
 'd_diag_skip_dload_query_N':dict(download=None,dq='N\n',kp='Y\n',devices=1,bound=True,expect=0),
 'e_kexec_poweroff_param_absent':dict(download=None,dq='Y\n',kp=None,devices=1,bound=True,expect=0),
 'f_device_unbound':dict(download=None,dq='Y\n',kp='Y\n',devices=1,bound=False,expect=0),
 'g_two_matching_devices':dict(download=None,dq='Y\n',kp='Y\n',devices=2,bound=True,expect=0),
 'h_download_mode_empty':dict(download='',dq='Y\n',kp='Y\n',devices=1,bound=True,expect=0),
}

def generate_harness(source:str):
    funcs=[]
    for name in EXTRACT:
        funcs.append('/* exact extracted function: '+name+' */\n'+extract_function(source,name))
    prelude=r'''#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <sys/syscall.h>
#include <sys/types.h>
#include <unistd.h>

typedef unsigned long u64;
#ifndef AT_FDCWD
#define AT_FDCWD (-100)
#endif
#ifndef O_RDONLY
#define O_RDONLY 0
#endif
enum { HOST_SYS_GETDENTS64 = SYS_getdents64 };
#undef SYS_mount
#undef SYS_openat
#undef SYS_close
#undef SYS_read
#undef SYS_write
#undef SYS_getdents64
#undef SYS_readlinkat
#undef SYS_nanosleep
#undef SYS_finit_module
#define SYS_mount 40
#define SYS_openat 56
#define SYS_close 57
#define SYS_read 63
#define SYS_write 64
#define SYS_getdents64 61
#define SYS_readlinkat 78
#define SYS_nanosleep 101
#define SYS_finit_module 273

static const char *fixture_root;
static char db[4096];

static const char *fixture_path(const char *path,char *buf,size_t cap){
    if(!strcmp(path,"/sys")||!strncmp(path,"/sys/",5)){
        snprintf(buf,cap,"%s%s",fixture_root,path);
        return buf;
    }
    return path;
}

static long sc3(long n,long a,long b,long c){
    if(n==SYS_read)return read((int)a,(void *)b,(size_t)c);
    if(n==SYS_write)return write((int)a,(const void *)b,(size_t)c);
    if(n==SYS_close)return close((int)a);
    if(n==SYS_getdents64)return syscall(HOST_SYS_GETDENTS64,(int)a,(void *)b,(size_t)c);
    errno=ENOSYS;return -ENOSYS;
}

static long sc4(long n,long a,long b,long c,long d){
    char relocated[4096];
    if(n==SYS_openat)return openat((int)a,fixture_path((const char *)b,relocated,sizeof(relocated)),(int)c,(mode_t)d);
    if(n==SYS_readlinkat)return readlinkat((int)a,fixture_path((const char *)b,relocated,sizeof(relocated)),(char *)c,(size_t)d);
    errno=ENOSYS;return -ENOSYS;
}

static void nsleep(int s){(void)s;}
static void klog(const char *m){fputs(m,stdout);}
'''
    main=r'''
int main(int argc,char **argv){
    int rc;
    if(argc!=2){fprintf(stderr,"usage: %s FIXTURE_ROOT\n",argv[0]);return 2;}
    fixture_root=argv[1];
    rc=scm_postload_gate();
    printf("GATE-RESULT rc=%d\n",rc);
    return rc?0:1;
}
'''
    HARNESS.write_text(prelude+'\n'+'\n\n'.join(funcs)+'\n'+main)

def main():
    FIX.mkdir(exist_ok=True)
    source=INIT.read_text()
    generate_harness(source)
    compile_cmd=['cc','-std=gnu11','-O2','-Wall','-Wextra','-Wno-misleading-indentation','-o',str(BIN),str(HARNESS)]
    cp=subprocess.run(compile_cmd,capture_output=True,text=True)
    if cp.returncode:
        (FIX/'gate-fixture-compile.log').write_text(cp.stdout+cp.stderr)
        raise RuntimeError('harness compile failed; see gate-fixture-compile.log')
    (FIX/'gate-fixture-compile.log').write_text('$ '+' '.join(compile_cmd)+'\n'+cp.stdout+cp.stderr)
    rows=[];log=[]
    for name,cfg in CASES.items():
        root=make_case(name,cfg['download'],cfg['dq'],cfg['kp'],cfg['devices'],cfg['bound'])
        r=subprocess.run([str(BIN),str(root)],capture_output=True,text=True)
        out=r.stdout+r.stderr
        log.append(f'===== {name} =====\n$ {BIN} {root}\nexit={r.returncode}\n{out}')
        m=re.search(r'GATE-RESULT rc=([01])',out)
        actual=int(m.group(1)) if m else None
        params=[x for x in out.splitlines() if 'SCM-MODULE-PARAMS' in x]
        post=[x for x in out.splitlines() if 'SCM-POSTLOAD-GATE' in x]
        rows.append({'case':name,'expected':cfg['expect'],'actual':actual,'exit_code':r.returncode,'pass':actual==cfg['expect'],'module_params_log':params[-1] if params else None,'postload_log':post[-1] if post else None,'fixture_root':str(root)})
    ok=all(x['pass'] for x in rows) and len(rows)==8
    absent=rows[0]['module_params_log'] or ''
    absent_ok=('download_mode=<absent:perm0>' in absent and 'download_mode_false_basis=probe_rejects_skip_query_with_download_mode' in absent)
    report={'result':'PASS' if ok and absent_ok else 'FAIL','exact_function_source_sha256':hashlib.sha256(INIT.read_bytes()).hexdigest(),'extracted_functions':EXTRACT,'cases':rows,'absent_download_mode_log_contract_ok':absent_ok,'nsleep':'stubbed no-op in host harness','path_redirection':'openat/readlinkat redirect absolute /sys prefix to each fixture root'}
    RESULTS.write_text(json.dumps(report,indent=2,sort_keys=True)+'\n')
    LOG.write_text('\n'.join(log)+'\n')
    print(json.dumps(report,indent=2,sort_keys=True))
    if report['result']!='PASS':raise SystemExit(1)
if __name__=='__main__':main()
