#!/usr/bin/env python3
"""Final offline consistency verification for the register-contract candidate."""
import hashlib,json,re
from pathlib import Path
T=Path(__file__).resolve().parents[1]
IMAGE='7216c140777dc936578ae273212bfad5446f17611a01990081eeaf2134084db9'
def shaf(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def main():
    errors=[]
    sums={}
    for line in (T/'SHA256SUMS.txt').read_text().splitlines():
        h,path=line.split(None,1);sums[path]=h
        p=T/path
        if not p.exists() or shaf(p)!=h:errors.append('checksum mismatch '+path)
    required=['REPORT.md','REVIEW_BEFORE_BOOT.md','DEVICE_COMMANDS.txt','COMMANDS.md','MANIFEST.json','candidate/usb-cascade-repair.img','candidate/dtb-v3e.dtb','candidate/initramfs-kcap.cpio','evidence/dt-contract-validation.json','evidence/semantic-diff-vs-3ff6.json','evidence/regcontract-analysis.json','evidence/register-semantics.tsv','evidence/driver-contract-facts.json','evidence/init-preservation-audit.json','fixtures/host-selfcheck.json','builder/reviewed_run.py']
    for r in required:
        if not (T/r).exists():errors.append('missing '+r)
    if shaf(T/'candidate/usb-cascade-repair.img')!=IMAGE:errors.append('image pin mismatch')
    wrapper=(T/'builder/reviewed_run.py').read_text()
    if IMAGE not in wrapper or 'usbfix-ssphy-reg-contract-repair-reviewed-20261129' not in wrapper:errors.append('wrapper pin/tag mismatch')
    for path,key in [('fixtures/host-selfcheck.json','fixture_count'),('candidate/module-dependency-closure.json','module_count')]:
        d=json.loads((T/path).read_text())
        if (key=='fixture_count' and d[key]!=46) or (key=='module_count' and d[key]!=32):errors.append(path+' count mismatch')
    for path in ['evidence/dt-contract-validation.json','evidence/semantic-diff-vs-3ff6.json','evidence/regcontract-analysis.json','evidence/driver-contract-facts.json']:
        if json.loads((T/path).read_text()).get('result')!='PASS':errors.append(path+' not PASS')
    abi=json.loads((T/'candidate/module-abi-audit.json').read_text())
    if not abi['all_import_crcs_match'] or abi['mismatches'] or abi['untracked_imports']:errors.append('ABI audit not clean')
    cpio=json.loads((T/'candidate/cpio-entry-diff-summary.json').read_text())
    if cpio['logical_changed_paths']!=['init'] or not cpio['module_set_byte_identical'] or not cpio['modules_dep_byte_identical']:errors.append('CPIO diff is not init-only')
    boot=json.loads((T/'candidate/bootv2-readback.json').read_text())
    if boot['cmdline_sha256']!='91fce6a370f0f8d4cba3a7685c3db05a90fae7554498a9d4e19c3024914b1e27' or boot['kernel_sha256']!='0ff4cfba48ec933b9aa5683a3ccd0240e0f1640ea1cd1c544fc261e29448de0d':errors.append('kernel/cmdline readback changed')
    out={'result':'PASS' if not errors else 'FAIL','errors':errors,'image_sha256':IMAGE,'device_operations_performed':False,'wrapper_executed':'--help only'}
    (T/'evidence/final-static-check.json').write_text(json.dumps(out,indent=2,sort_keys=True)+'\n')
    print(json.dumps(out))
    raise SystemExit(bool(errors))
if __name__=='__main__':main()
