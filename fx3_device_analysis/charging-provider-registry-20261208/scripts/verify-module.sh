#!/usr/bin/env bash
# Offline ELF/ABI verification for the externally built registry module.
set -euo pipefail
here=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)
scratch="$here/artifacts/module-scratch"
ko="$scratch/fx3_provider_registry.ko"
symvers=/home/bruce/kernel_build/fx3_device_analysis/review-ksu-20261205/build-v3.2.2/out-ksu/Module.symvers
config=/home/bruce/kernel_build/fx3_device_analysis/review-ksu-20261205/build-v3.2.2/out-ksu/.config
llvmbin=/home/bruce/kernel_build/oneplus11_a16/kernel_platform/prebuilts/clang/host/linux-x86/clang-r450784e/bin
ev="$here/evidence"
mkdir -p "$ev"
test -f "$ko"

sha256sum "$ko" | tee "$ev/module-sha256.txt"
file "$ko" | tee "$ev/module-file.txt"
/usr/sbin/modinfo "$ko" | tee "$ev/module-modinfo.txt"
"$llvmbin/llvm-readelf" -h "$ko" > "$ev/module-readelf-header.txt"
"$llvmbin/llvm-readelf" -S "$ko" > "$ev/module-readelf-sections.txt"
"$llvmbin/llvm-nm" -a "$ko" > "$ev/module-nm-all.txt"
"$llvmbin/llvm-nm" -u "$ko" > "$ev/module-nm-undefined.txt"
"$llvmbin/llvm-objdump" -dr --no-show-raw-insn "$ko" > "$ev/module-objdump.txt"
/usr/sbin/modprobe --show-modversions "$ko" > "$ev/module-imports.raw"
/usr/sbin/modprobe --show-exports "$ko" > "$ev/module-exports.raw"

python3 - "$ko" "$symvers" "$config" "$ev" <<'PY'
import pathlib
import re
import sys

ko, symvers, config, ev = map(pathlib.Path, sys.argv[1:])
fail=[]
def ok(cond,msg):
    if cond:
        lines.append('PASS '+msg)
    else:
        lines.append('FAIL '+msg)
        fail.append(msg)

lines=[]
imports=[]
for line in (ev/'module-imports.raw').read_text().splitlines():
    parts=line.split()
    if len(parts)>=2:
        imports.append((parts[0],parts[1]))
ok(len(imports)>0,'module has modversion imports')
ok(any(s=='module_layout' for _,s in imports),'module_layout import is present')

symlines={}
for line in symvers.read_text().splitlines():
    parts=line.split('\t')
    if len(parts)>=4:
        symlines[parts[1]]=parts
missing=[]
mismatch=[]
namespaced=[]
for crc,name in imports:
    row=symlines.get(name)
    if row is None:
        missing.append(name)
        continue
    if row[0].lower()!=crc.lower():
        mismatch.append((name,crc,row[0]))
    if len(row)>4 and row[4]:
        namespaced.append((name,row[4]))
ok(not missing,'every import symbol exists in authoritative out-ksu Module.symvers'+(' missing='+repr(missing) if missing else ''))
ok(not mismatch,'every import CRC exactly matches authoritative out-ksu Module.symvers'+(' mismatch='+repr(mismatch) if mismatch else ''))
ok(not namespaced,'all import namespace fields are empty'+(' namespaced='+repr(namespaced) if namespaced else ''))
config_text=config.read_text()
ok('CONFIG_MODVERSIONS=y' in config_text,'authoritative config preserves MODVERSIONS')
ok('CONFIG_CFI_CLANG=y' in config_text,'authoritative config preserves CFI_CLANG')
ok('CONFIG_LTO_CLANG_THIN=y' in config_text,'authoritative config preserves ThinLTO')
ok('CONFIG_MODULE_SIG=y' in config_text and 'CONFIG_MODULE_SIG_ALL=y' in config_text and '# CONFIG_MODULE_SIG_FORCE is not set' in config_text,'authoritative signing policy preserved (SIG_ALL, sha1 config, not forced)')
ok('CONFIG_MODULE_USE_SYMBOL_NAMESPACES' not in config_text,'symbol namespace config absent in authoritative config; no namespace fallback used')

modinfo=(ev/'module-modinfo.txt').read_text().splitlines()
fields={}
for line in modinfo:
    if ':' in line:
        k,v=line.split(':',1); fields.setdefault(k.strip(),[]).append(v.strip())
ver=fields.get('vermagic',[''])[0]
ok(ver=='5.15.197-o-g5f6c469e916c-dirty SMP preempt mod_unload modversions aarch64','vermagic exactly matches boot-28 authoritative release/options')
ok(fields.get('license',[''])[0]=='GPL','module license is GPL')
ok(fields.get('depends',[''])[0]=='','module dependency list is empty')
ok(not any(k in fields for k in ('alias','firmware','softdep')),'modinfo has no hardware aliases, firmware tags, or softdeps')

undef=[]
for line in (ev/'module-nm-undefined.txt').read_text().splitlines():
    parts=line.split()
    if len(parts)>=2 and parts[-2]=='U': undef.append(parts[-1])
    elif parts and parts[0]=='U': undef.append(parts[-1])
# llvm-nm format here is spaces then U NAME.
undef=[]
for line in (ev/'module-nm-undefined.txt').read_text().splitlines():
    m=re.search(r'\bU\s+(\S+)$',line)
    if m: undef.append(m.group(1))
allowed={'__cfi_slowpath_diag','__init_swait_queue_head','__mutex_init','__ubsan_handle_cfi_check_fail_abort','complete','kfree','kmalloc_caches','kmem_cache_alloc_trace','module_put','mutex_lock','mutex_unlock','try_module_get','wait_for_completion'}
extra=sorted(set(undef)-allowed)
ok(not extra,'undefined imports are limited to core locking/memory/module/completion/CFI/UBSAN symbols'+(' extra='+repr(extra) if extra else ''))
ok(len(undef)==len(allowed),'undefined import count matches pinned whitelist')
import_names={n for _,n in imports}
ok(set(undef).issubset(import_names),'every undefined runtime symbol carries a modversion import')

exports=[]
for line in (ev/'module-exports.raw').read_text().splitlines():
    p=line.split()
    if len(p)>=2: exports.append(p[1])
expected=['fx3_provider_acquire','fx3_provider_check_ready','fx3_provider_publish','fx3_provider_register','fx3_provider_release','fx3_provider_unregister']
ok(sorted(exports)==expected,'exports are exactly the six registry API functions; no fallback or hardware exports')

nm=(ev/'module-nm-all.txt').read_text()
objdump=(ev/'module-objdump.txt').read_text()
ok(re.search(r'^0+0 T __cfi_check$',nm,re.M) is not None,'module contains generated __cfi_check')
ok('U __cfi_slowpath_diag' in (ev/'module-nm-undefined.txt').read_text(),'module imports CFI slowpath diagnostic')
cfi_calls=len(re.findall(r'R_AARCH64_CALL26\s+__cfi_slowpath_diag',objdump))
blr=len(re.findall(r'\n\s*[0-9a-f]+:\s+blr\tx',objdump))
ok(cfi_calls>=2 and blr>=2,f'indirect readiness calls carry CFI checks (slowpath call sites={cfi_calls}, indirect blr sites={blr})')

kbuild=(ev/'kbuild.log').read_text()
ok('-flto=thin' in kbuild and '-fsanitize=cfi' in kbuild,'compile command contains ThinLTO and CFI flags')
ok('fx3_provider_registry.lto.o' in kbuild,'module link uses ThinLTO object')
ok('KBUILD_EXTRA_SYMBOLS' not in kbuild,'no extra/fallback symbol database used')
ok('ERROR: modpost' not in kbuild and 'undefined!' not in kbuild,'strict modpost completed without unresolved-symbol errors')
ok(' -i Module.symvers ' in kbuild or '-i Module.symvers' in kbuild,'modpost consumed authoritative output Module.symvers')

header=(ev/'module-readelf-header.txt').read_text()
ok('Class:                             ELF64' in header and 'Machine:                           AArch64' in header,'ELF is 64-bit AArch64')
ok('REL (Relocatable file)' in header,'ELF is a relocatable kernel module')
text=(ev/'module-file.txt').read_text()
ok('ARM aarch64' in text and 'relocatable' in text,'file(1) confirms ARM aarch64 relocatable module')

out='\n'.join(lines)+'\n'
(ev/'module-verify-checks.txt').write_text(out)
print(out,end='')
if fail:
    raise SystemExit('verification failed: '+repr(fail))
PY
printf 'signature_marker=' > "$ev/module-signature.txt"
if grep -a -q '~Module signature appended~' "$ko"; then
  printf 'present\n' >> "$ev/module-signature.txt"
else
  printf 'absent (Kbuild signs external modules at modules_install; authoritative policy is SIG_ALL sha1, FORCE unset; no key copied or handled)\n' >> "$ev/module-signature.txt"
fi
cat "$ev/module-signature.txt"
