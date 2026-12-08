#!/usr/bin/env bash
# Offline strict ELF/ABI verification for the hardware-closed gauge slice.
set -euo pipefail
here=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)
ko="$here/artifacts/module-scratch/fx3_oplus_gauge.ko"
symvers=/home/bruce/kernel_build/fx3_device_analysis/review-ksu-20261205/build-v3.2.2/out-ksu/Module.symvers
registry_symvers="$here/evidence/registry-Module.symvers"
config=/home/bruce/kernel_build/fx3_device_analysis/review-ksu-20261205/build-v3.2.2/out-ksu/.config
llvmbin=/home/bruce/kernel_build/oneplus11_a16/kernel_platform/prebuilts/clang/host/linux-x86/clang-r450784e/bin
ev="$here/evidence"
mkdir -p "$ev"
test -f "$ko"
test -f "$registry_symvers"

sha256sum "$ko" | tee "$ev/module-sha256.txt" >/dev/null
file "$ko" | tee "$ev/module-file.txt" >/dev/null
/usr/sbin/modinfo "$ko" | tee "$ev/module-modinfo.txt" >/dev/null
"$llvmbin/llvm-readelf" -h "$ko" > "$ev/module-readelf-header.txt"
"$llvmbin/llvm-readelf" -S "$ko" > "$ev/module-readelf-sections.txt"
"$llvmbin/llvm-nm" -a "$ko" > "$ev/module-nm-all.txt"
"$llvmbin/llvm-nm" -u "$ko" > "$ev/module-nm-undefined.txt"
"$llvmbin/llvm-objdump" -dr --no-show-raw-insn "$ko" > "$ev/module-objdump.txt"
/usr/sbin/modprobe --show-modversions "$ko" > "$ev/modprobe-show-modversions.txt"
/usr/sbin/modprobe --show-exports "$ko" > "$ev/module-exports.txt"

python3 - "$ko" "$symvers" "$registry_symvers" "$config" "$ev" <<'PY'
import pathlib,re,sys
ko,symvers_path,registry_path,config_path,ev=map(pathlib.Path,sys.argv[1:])
lines=[]; fail=[]
def ok(cond,msg):
    lines.append(('PASS ' if cond else 'FAIL ')+msg)
    if not cond: fail.append(msg)

def read_symvers(path):
    out={}
    for line in path.read_text().splitlines():
        p=line.split('\t')
        if len(p)>=4: out[p[1]]=p
    return out
kernel=read_symvers(symvers_path); registry=read_symvers(registry_path)
imports=[]
for line in (ev/'modprobe-show-modversions.txt').read_text().splitlines():
    p=line.split()
    if len(p)>=2: imports.append((p[0].lower(),p[1]))
ok(len(imports)==48,f'modversion import count is 48 (actual {len(imports)})')
ok(any(s=='module_layout' for _,s in imports),'module_layout import present')
missing=[]; mismatch=[]; namespaced=[]
for crc,name in imports:
    row=registry.get(name) or kernel.get(name)
    if row is None: missing.append(name); continue
    if row[0].lower()!=crc: mismatch.append((name,crc,row[0]))
    if len(row)>4 and row[4]: namespaced.append((name,row[4]))
ok(not missing,'every import exists in pinned kernel or rebuilt registry Module.symvers'+(' missing='+repr(missing) if missing else ''))
ok(not mismatch,'every import CRC exactly matches its authoritative Module.symvers'+(' mismatch='+repr(mismatch) if mismatch else ''))
ok(not namespaced,'all import namespaces are empty'+(' namespaced='+repr(namespaced) if namespaced else ''))
reg_imports=sorted(n for _,n in imports if n.startswith('fx3_provider_'))
ok(reg_imports==sorted(['fx3_provider_register','fx3_provider_publish','fx3_provider_acquire','fx3_provider_release','fx3_provider_unregister']),'registry imports are exactly the five lifecycle consumer functions (publish/register/acquire/release/unregister)')
with (ev/'module-crc-comparison.txt').open('w') as f:
    for crc,name in imports:
        row=registry.get(name) or kernel.get(name)
        source='registry' if name in registry else 'kernel'
        f.write(f'{name}\t{crc}\t{row[0].lower() if row else "MISSING"}\t{source}\n')

cfg=config_path.read_text()
for token,msg in [('CONFIG_MODVERSIONS=y','MODVERSIONS preserved'),('CONFIG_CFI_CLANG=y','CFI_CLANG preserved'),('CONFIG_LTO_CLANG_THIN=y','ThinLTO preserved')]: ok(token in cfg,msg)
mi=(ev/'module-modinfo.txt').read_text().splitlines()
fields={}
for line in mi:
    if ':' in line:
        k,v=line.split(':',1); fields.setdefault(k.strip(),[]).append(v.strip())
ok(fields.get('vermagic',[''])[0]=='5.15.197-o-g5f6c469e916c-dirty SMP preempt mod_unload modversions aarch64','vermagic exactly matches pinned release/options')
ok(fields.get('depends',[''])[0]=='fx3_provider_registry','module depends only on fx3_provider_registry')
ok(not any(k in fields for k in ('alias','firmware','softdep')),'no aliases, firmware tags, or softdeps')
exports=[]
for line in (ev/'module-exports.txt').read_text().splitlines():
    p=line.split()
    if len(p)>=2: exports.append(p[1])
expected=['fx3_gauge_api_bind','fx3_gauge_api_get_telemetry','fx3_gauge_api_unbind','oplus_gauge_init','zy0603_check_rc_sfr','zy0603_reset_rc_sfr']
ok(sorted(exports)==expected,'exports exactly typed API trio plus preserved legacy gauge registration/RC-SFR symbols')
undef=[]
for line in (ev/'module-nm-undefined.txt').read_text().splitlines():
    m=re.search(r'\bU\s+(\S+)$',line)
    if m: undef.append(m.group(1))
bad=[x for x in undef if x in {'i2c_add_driver','i2c_del_driver','of_platform_populate','platform_driver_register'}]
ok(not bad,'no driver-registration imports present'+(' bad='+repr(bad) if bad else ''))
ok('i2c_smbus_read_byte_data' in undef,'compile-visible passive I2C helpers remain only behind unreachable/unbound gauge state')
modnm=(ev/'module-nm-all.txt').read_text()
ok(' i2c_driver' not in modnm and ' of_device_id' not in modnm,'no i2c_driver or of_device_id symbols in ELF')
objdump=(ev/'module-objdump.txt').read_text()
ok('__cfi_check' in modnm and '__cfi_slowpath_diag' in ''.join((ev/'module-nm-undefined.txt').read_text()),'CFI check/slowpath symbols present')
kbuild=(ev/'kbuild.log').read_text()
ok('-flto=thin' in kbuild and '-fsanitize=cfi' in kbuild,'compile commands contain ThinLTO and CFI flags')
ok('fx3_oplus_gauge.lto.o' in kbuild,'module link uses ThinLTO object')
ok('ERROR: modpost' not in kbuild and 'undefined!' not in kbuild,'strict modpost completed without unresolved-symbol errors')
header=(ev/'module-readelf-header.txt').read_text()
ok('Class:                             ELF64' in header and 'Machine:                           AArch64' in header and 'REL (Relocatable file)' in header,'ELF is AArch64 relocatable module')
out='\n'.join(lines)+'\n'
(ev/'module-verify-checks.txt').write_text(out)
print(out,end='')
if fail: raise SystemExit('verification failed: '+repr(fail))
PY
