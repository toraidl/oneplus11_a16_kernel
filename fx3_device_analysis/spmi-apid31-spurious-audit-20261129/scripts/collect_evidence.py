#!/usr/bin/env python3
"""Offline evidence collector for spurious SPMI apid31 audit.
Reads only exp-boot1/device-logs and source trees; writes only in this audit dir.
"""
from pathlib import Path
import json, hashlib, re, os, sys

AUDIT=Path('/home/bruce/kernel_build/fx3_device_analysis/spmi-apid31-spurious-audit-20261129')
BASE=Path('/home/bruce/kernel_build/fx3_device_analysis/exp-boot1/device-logs')
RAW=AUDIT/'raw-evidence'
SCR=AUDIT/'scratch'
RAW.mkdir(exist_ok=True)
SCR.mkdir(exist_ok=True)

def sha256_file(p):
    h=hashlib.sha256()
    with p.open('rb') as f:
        for chunk in iter(lambda:f.read(1024*1024),b''): h.update(chunk)
    return h.hexdigest()

def line_records(buf, base_off=0):
    start=0
    while True:
        end=buf.find(b'\n',start)
        if end<0: break
        yield base_off+start, buf[start:end].decode('utf8','replace')
        start=end+1

def slot_bytes(raw, slot):
    start=0x401000+slot*0x200000
    return start, raw[start:start+0x200000]

runs={
 'scm-r1':'usbfix-scm-readiness-s0r1-reviewed-20261129',
 'arm-a':'usbfix-phy-core-arm-a-unpatched-reviewed-20261129',
 'arm-b':'usbfix-phy-core-arm-b-patched-reviewed-20261129',
}
pairs={
 'scm-r1':[(1515,3),(1516,4)],
 'arm-a':[(1517,5),(1518,6)],
 'arm-b':[(1519,7),(1520,0)],
}
patterns=[
 ('linux_version','Linux version'),
 ('cmdline','Kernel command line:'),
 ('bootcount','Now kernel boot count'),
 ('run_init','Run /init as init process'),
 ('init_argc','KernelSU: /init argc:'),
 ('init_first_stage','init: init first stage started!'),
 ('ffs_registered','file system registered'),
 ('read_descriptors','read descriptors'),
 ('read_strings','read strings'),
 ('fx3roops','fx3roops:'),
 ('spurious','spurious spmi irq'),
 ('warning','WARNING: CPU:'),
 ('cleanup_apid31','cleanup_irq apid=31'),
 ('cleanup_apid36','cleanup_irq apid=36'),
]
summary={}
with (RAW/'reserve5-key-lines.txt').open('w') as out:
    for key,d in runs.items():
        data=(BASE/d/'oplusreserve5-post.raw').read_bytes()
        summary[key]={}
        out.write(f'## {key} {d} oplusreserve5-post.raw\n')
        for bc,slot in pairs[key]:
            start,sb=slot_bytes(data,slot)
            lines=list(line_records(sb,start))
            summary[key][str(bc)]={'slot':slot,'slot_start':hex(start),'matches':{}}
            out.write(f'### bootcount {bc} slot {slot} slot_start={hex(start)}\n')
            for name,needle in patterns:
                nb=needle.encode()
                matches=[]
                for off,line in lines:
                    if nb.lower() in line.lower().encode():
                        # only first several examples; all spurious/cleanup lines are important
                        matches.append((off,line))
                summary[key][str(bc)]['matches'][name]=[
                    {'offset':hex(o),'line':l} for o,l in matches[:20]
                ]
                for off,line in matches[:20]:
                    out.write(f'{name} @{hex(off)}: {line}\n')
            out.write('\n')

# Extract Arm B warning and cleanup contexts with absolute offsets.
bdata=(BASE/runs['arm-b']/'oplusreserve5-post.raw').read_bytes()
with (RAW/'armb-slot7-spurious-context.txt').open('w') as out:
    for center,label in [(0x1206c20,'spurious-warning'),(0x1209400,'early-cleanup-apid31-36'),(0x122e0a0,'later-cleanup-apid31')]:
        beg=max(0,center-500); end=center+1800
        out.write(f'## {label} bytes {hex(beg)}..{hex(end)}\n')
        for off,line in line_records(bdata[beg:end],beg):
            out.write(f'@{hex(off)}: {line}\n')
        out.write('\n')

# FFS/raw diagnostic selected lines with byte offsets in ffs-capture.bin.
ffs_terms=[
 'PMIC arbiter version','pmic_arb_wait_for_done','PDPHY-DT-LIVE','PDPHY-IRQ-ACTION',
 'pmic_arb 560988197','pmic_arb 561053733','pmic_arb 561119269','pmic_arb 561184805',
 'pmic_arb 561250341','pmic_arb 561315877','pmic_arb 561381413',
 'SMB5-WAIT','SMB5 BOUND','PDPHY-WAIT','PDPHY BOUND','SSPHY-WAIT','SSPHY-PLATFORM',
 'msm-usb-ssphy-qmp','extcon','usbpd usbpd0: Type-C','kexec_file_load','kexec_core: Starting new kernel',
 'diagnostic: skipping SDI and SPMI halt','ufs_phy_gdsc: disabling','usb30_prim_gdsc: disabling',
 'pm8150b_charger: smblib_get_prop_batt_capacity','pm8150b_charger: smblib_get_batt_current_now',
 'qcom,qpnp-smb5 c440000.qcom,spmi:qcom,pm8150b@2:qcom,qpnp-smb5'
]
with (RAW/'ffs-pmic-irq-kexec-lines.txt').open('w') as out:
    for key,d in runs.items():
        p=BASE/d/'ffs-capture.bin'
        b=p.read_bytes()
        lines=list(line_records(b,0))
        out.write(f'## {key} {d} ffs-capture.bin\n')
        seen=set()
        for off,line in lines:
            if any(t in line for t in ffs_terms):
                # cap repeated noise but retain both early/final diagnostic groups
                iden=(line[:90],off//0x10000)
                if iden in seen: continue
                seen.add(iden)
                out.write(f'@{hex(off)}: {line}\n')
        out.write('\n')

# Scan every regular file under device-logs for exact phrase, chunked, count and first offsets.
phrase=b'spurious spmi irq'
scan=[]
for p in sorted(BASE.rglob('*')):
    if not p.is_file():
        continue
    count=0; positions=[]; carry=b''; posbase=0
    with p.open('rb') as f:
        while True:
            chunk=f.read(1024*1024)
            if not chunk: break
            data=carry+chunk
            start=0
            while True:
                i=data.find(phrase,start)
                if i<0: break
                absPos=posbase-len(carry)+i
                count+=1
                if len(positions)<32: positions.append(absPos)
                start=i+1
            carry=data[-len(phrase)+1:] if len(data)>=len(phrase)-1 else data
            posbase += len(chunk)
    if count:
        scan.append({'file':str(p.relative_to(BASE)),'size':p.stat().st_size,'count':count,'first_offsets':[hex(x) for x in positions]})
(SCR/'spurious-scan.json').write_text(json.dumps(scan,indent=2))
with (RAW/'spurious-scan.tsv').open('w') as out:
    out.write('file\tsize\tcount\tfirst_offsets\n')
    for x in scan:
        out.write(f"{x['file']}\t{x['size']}\t{x['count']}\t{','.join(x['first_offsets'])}\n")

# Reader identity verification, reusing copied artifacts and independently hashing them.
identity={}
for name in ['armb-rkernel','armb-rinitrd','armb-init','armb-modules.dep']:
    p=RAW/name
    if p.exists(): identity[name]={'size':p.stat().st_size,'sha256':sha256_file(p)}
rk=RAW/'armb-rkernel'
if rk.exists():
    b=rk.read_bytes()
    for needle in [b'Linux version',b'4.19.325-perf+',b'#155']:
        i=b.find(needle)
        identity['rkernel_'+needle.decode('utf8','replace').replace(' ','_')+'_offset']=hex(i) if i>=0 else None
    i=b.find(b'Linux version')
    if i>=0:
        end=b.find(b'\x00',i)
        if end<0 or end-i>1000: end=i+500
        identity['rkernel_linux_version_string']=b[i:end].decode('utf8','replace')
(SCR/'evidence-summary.json').write_text(json.dumps({'reserve5':summary,'reader_identity':identity,'spurious_scan_file_count':len(scan),'spurious_scan_total_occurrences':sum(x['count'] for x in scan)},indent=2))
print(json.dumps({'scan_files':len(scan),'scan_occurrences':sum(x['count'] for x in scan),'outputs':'raw-evidence/raw evidence + scratch summaries written'},indent=2))
