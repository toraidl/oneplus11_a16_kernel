#!/usr/bin/env bash
# Offline strict ELF/ABI verification for the hardware-free charging facade.
set -euo pipefail
here=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)
core="$here/artifacts/module-scratch/fx3_charging_facade.ko"
link="$here/artifacts/module-scratch/fx3_charging_facade_gauge_link.ko"
facade_symvers="$here/artifacts/module-scratch/Module.symvers"
symvers=/home/bruce/kernel_build/fx3_device_analysis/review-ksu-20261205/build-v3.2.2/out-ksu/Module.symvers
registry_symvers="$here/evidence/registry-Module.symvers"
gauge_symvers="$here/evidence/gauge-Module.symvers"
config=/home/bruce/kernel_build/fx3_device_analysis/review-ksu-20261205/build-v3.2.2/out-ksu/.config
llvmbin=/home/bruce/kernel_build/oneplus11_a16/kernel_platform/prebuilts/clang/host/linux-x86/clang-r450784e/bin
ev="$here/evidence"
mkdir -p "$ev"
test -f "$core"; test -f "$link"; test -f "$registry_symvers"; test -f "$gauge_symvers"

sha256sum "$core" "$link" | tee "$ev/module-sha256.txt" >/dev/null
file "$core" "$link" | tee "$ev/module-file.txt" >/dev/null
/usr/sbin/modinfo "$core" > "$ev/facade-modinfo.txt"
/usr/sbin/modinfo "$link" > "$ev/link-modinfo.txt"
cat "$ev/facade-modinfo.txt" "$ev/link-modinfo.txt" > "$ev/module-modinfo.txt"
"$llvmbin/llvm-readelf" -h "$core" > "$ev/facade-readelf-header.txt"
"$llvmbin/llvm-readelf" -h "$link" > "$ev/link-readelf-header.txt"
cat "$ev/facade-readelf-header.txt" "$ev/link-readelf-header.txt" > "$ev/module-readelf-header.txt"
"$llvmbin/llvm-readelf" -S "$core" > "$ev/facade-readelf-sections.txt"
"$llvmbin/llvm-readelf" -S "$link" > "$ev/link-readelf-sections.txt"
cat "$ev/facade-readelf-sections.txt" "$ev/link-readelf-sections.txt" > "$ev/module-readelf-sections.txt"
"$llvmbin/llvm-nm" -a "$core" > "$ev/facade-nm-all.txt"
"$llvmbin/llvm-nm" -a "$link" > "$ev/link-nm-all.txt"
cat "$ev/facade-nm-all.txt" "$ev/link-nm-all.txt" > "$ev/module-nm-all.txt"
"$llvmbin/llvm-nm" -u "$core" > "$ev/facade-nm-undefined.txt"
"$llvmbin/llvm-nm" -u "$link" > "$ev/link-nm-undefined.txt"
cat "$ev/facade-nm-undefined.txt" "$ev/link-nm-undefined.txt" > "$ev/module-nm-undefined.txt"
"$llvmbin/llvm-objdump" -dr --no-show-raw-insn "$core" > "$ev/facade-objdump.txt"
"$llvmbin/llvm-objdump" -dr --no-show-raw-insn "$link" > "$ev/link-objdump.txt"
cat "$ev/facade-objdump.txt" "$ev/link-objdump.txt" > "$ev/module-objdump.txt"
"$llvmbin/llvm-objdump" -dr --no-show-raw-insn "$here/artifacts/gauge-scratch/fx3_oplus_gauge.ko" > "$ev/peer-gauge-objdump.txt"
"$llvmbin/llvm-nm" -a "$here/artifacts/gauge-scratch/fx3_oplus_gauge.ko" > "$ev/peer-gauge-nm-all.txt"
/usr/sbin/modprobe --show-modversions "$core" > "$ev/facade-modversions.txt"
/usr/sbin/modprobe --show-modversions "$link" > "$ev/link-modversions.txt"
cat "$ev/facade-modversions.txt" "$ev/link-modversions.txt" > "$ev/modprobe-show-modversions.txt"
/usr/sbin/modprobe --show-exports "$core" > "$ev/facade-exports.txt"
: > "$ev/link-exports.txt"
/usr/sbin/modprobe --show-exports "$link" > "$ev/link-exports.txt" 2>/dev/null || true
cat "$ev/facade-exports.txt" "$ev/link-exports.txt" > "$ev/module-exports.txt"

python3 - "$core" "$link" "$symvers" "$registry_symvers" "$gauge_symvers" "$facade_symvers" "$config" "$ev" <<'PY'
import pathlib,re,sys
core,link,symvers_path,registry_path,gauge_path,facade_path,config_path,ev=map(pathlib.Path,sys.argv[1:])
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
gauge=read_symvers(gauge_path); facade=read_symvers(facade_path)

def imports(path):
    rows=[]
    for line in path.read_text().splitlines():
        p=line.split()
        if len(p)>=2: rows.append((p[0].lower(),p[1]))
    return rows
core_imports=imports(ev/'facade-modversions.txt')
link_imports=imports(ev/'link-modversions.txt')
ok(len(core_imports)==14,f'facade core modversion import count is 14 (actual {len(core_imports)})')
ok(len(link_imports)==4,f'gauge link modversion import count is 4 (actual {len(link_imports)})')
ok(any(s=='module_layout' for _,s in core_imports),'facade core module_layout import present')
ok(any(s=='module_layout' for _,s in link_imports),'gauge link module_layout import present')

def check_imports(rows,label,extra):
    missing=[]; mismatch=[]; namespaced=[]; comp=[]
    databases=[('facade',facade),('gauge',gauge),('registry',registry),('kernel',kernel)] if extra else [('gauge',gauge),('registry',registry),('kernel',kernel)]
    for crc,name in rows:
        row=None; source='missing'
        for dbname,db in databases:
            if name in db:
                row=db[name]; source=dbname; break
        if row is None:
            missing.append(name); comp.append((name,crc,'MISSING',source)); continue
        actual=row[0].lower()
        if actual!=crc: mismatch.append((name,crc,actual))
        if len(row)>4 and row[4]: namespaced.append((name,row[4]))
        comp.append((name,crc,actual,source))
    ok(not missing,f'{label}: every import exists in pinned kernel/peer Module.symvers'+(' missing='+repr(missing) if missing else ''))
    ok(not mismatch,f'{label}: every import CRC exactly matches authoritative peer/kernel CRC'+(' mismatch='+repr(mismatch) if mismatch else ''))
    ok(not namespaced,f'{label}: all import namespaces are empty'+(' namespaced='+repr(namespaced) if namespaced else ''))
    return comp
core_comp=check_imports(core_imports,'facade core',False)
link_comp=check_imports(link_imports,'gauge link',True)
with (ev/'module-crc-comparison.txt').open('w') as f:
    f.write('# facade core\n')
    for row in core_comp: f.write('\t'.join(row)+'\n')
    f.write('# gauge link\n')
    for row in link_comp: f.write('\t'.join(row)+'\n')

reg_imports=sorted(n for _,n in core_imports if n.startswith('fx3_provider_'))
ok(reg_imports==sorted(['fx3_provider_register','fx3_provider_publish','fx3_provider_unregister']),'facade core registry imports are exactly register/publish/unregister')
gauge_imports=sorted(n for _,n in core_imports if n.startswith('fx3_gauge_api_'))
ok(gauge_imports==sorted(['fx3_gauge_api_bind','fx3_gauge_api_unbind']),'facade core gauge imports are exactly bind/unbind')
link_facade_imports=sorted(n for _,n in link_imports if n.startswith('fx3_charging_facade_'))
ok(link_facade_imports==sorted(['fx3_charging_facade_activate','fx3_charging_facade_deactivate']),'gauge link facade imports are exactly activate/deactivate')

cfg=config_path.read_text()
for token,msg in [('CONFIG_MODVERSIONS=y','MODVERSIONS preserved'),('CONFIG_CFI_CLANG=y','CFI_CLANG preserved'),('CONFIG_LTO_CLANG_THIN=y','ThinLTO preserved')]: ok(token in cfg,msg)
for token in ['CONFIG_MODULE_SIG=y','CONFIG_MODULE_SIG_ALL=y']:
    ok(token in cfg,f'authoritative signing policy retains {token}')
ok('# CONFIG_MODULE_SIG_FORCE is not set' in cfg or 'CONFIG_MODULE_SIG_FORCE' not in cfg,'CONFIG_MODULE_SIG_FORCE remains unset')

def modinfo_fields(path):
    fields={}
    for line in path.read_text().splitlines():
        if ':' in line:
            k,v=line.split(':',1); fields.setdefault(k.strip(),[]).append(v.strip())
    return fields
cf=modinfo_fields(ev/'facade-modinfo.txt'); lf=modinfo_fields(ev/'link-modinfo.txt')
ver='5.15.197-o-g5f6c469e916c-dirty SMP preempt mod_unload modversions aarch64'
ok(cf.get('vermagic',[''])[0]==ver,'facade core vermagic exactly matches pinned release/options')
ok(lf.get('vermagic',[''])[0]==ver,'gauge link vermagic exactly matches pinned release/options')
ok(cf.get('depends',[''])[0]=='fx3_provider_registry,fx3_oplus_gauge','facade core depends exactly on registry and gauge API')
ok(lf.get('depends',[''])[0]=='fx3_charging_facade','gauge link depends exactly on facade core')
ok(not any(k in cf for k in ('alias','firmware','softdep')),'facade core has no aliases, firmware tags, or softdeps')
ok(not any(k in lf for k in ('alias','firmware','softdep')),'gauge link has no aliases, firmware tags, or softdeps')
ok(cf.get('license',[''])[0]=='GPL v2' and lf.get('license',[''])[0]=='GPL v2','both modules carry GPL v2 license')

def exports(path):
    rows=[]
    for line in path.read_text().splitlines():
        p=line.split()
        if len(p)>=2: rows.append(p[1])
    return rows
core_exports=exports(ev/'facade-exports.txt')
link_exports=exports(ev/'link-exports.txt')
expected=['fx3_charging_facade_activate','fx3_charging_facade_clear_facts','fx3_charging_facade_deactivate','fx3_charging_facade_get_telemetry','fx3_charging_facade_provision_auth_readiness','fx3_charging_facade_provision_charge_state','fx3_charging_facade_provision_fastcharge_state','fx3_charging_facade_provision_platform_state','fx3_charging_facade_provision_telemetry','fx3_charging_facade_read_track_event','fx3_charging_facade_track_stats']
ok(sorted(core_exports)==expected,'facade core exports exactly the typed provisioning/lifecycle API')
ok(link_exports==[],'gauge link exports no symbols')

def undef(path):
    out=[]
    for line in path.read_text().splitlines():
        m=re.search(r'\bU\s+(\S+)$',line)
        if m: out.append(m.group(1))
    return sorted(out)
cu=undef(ev/'facade-nm-undefined.txt'); lu=undef(ev/'link-nm-undefined.txt')
expected_cu=sorted(['__stack_chk_fail','__ubsan_handle_cfi_check_fail_abort','fx3_gauge_api_bind','fx3_gauge_api_unbind','fx3_provider_publish','fx3_provider_register','fx3_provider_unregister','jiffies','jiffies_to_msecs','memcpy','memset','mutex_lock','mutex_unlock'])
expected_lu=sorted(['__ubsan_handle_cfi_check_fail_abort','fx3_charging_facade_activate','fx3_charging_facade_deactivate'])
ok(cu==expected_cu,'facade core undefined runtime imports are only core kernel memory/locking/time plus typed lifecycle peers')
ok(lu==expected_lu,'gauge link undefined runtime imports are only CFI plus facade lifecycle operations')
forbidden=['i2c_add_driver','i2c_del_driver','of_platform_populate','platform_driver_register','regmap_read','regmap_write','gpio_request','power_supply_register','spi_register_driver','usb_register']
bad=[x for x in cu+lu if x in forbidden]
ok(not bad,'no hardware probe, bus, power-supply, GPIO, or register-access imports'+(' bad='+repr(bad) if bad else ''))
modnm=(ev/'module-nm-all.txt').read_text()
ok(' i2c_driver' not in modnm and ' of_device_id' not in modnm and ' platform_driver' not in modnm,'no I2C/OF/platform driver-match symbols in either ELF')

ok('__cfi_check' in modnm and '__ubsan_handle_cfi_check_fail_abort' in (ev/'module-nm-undefined.txt').read_text(),'facade/link CFI check and failure symbols present')
peernm=(ev/'peer-gauge-nm-all.txt').read_text(); peerobj=(ev/'peer-gauge-objdump.txt').read_text()
ok('__cfi_check' in peernm and '__cfi_slowpath_diag' in peernm,'rebuilt gauge peer has CFI check/slowpath symbols')
ok('R_AARCH64_CALL26\t__cfi_slowpath_diag' in peerobj and 'blr' in peerobj,'rebuilt gauge peer typed indirect callbacks are preceded by CFI slowpath checks')
kbuild=(ev/'kbuild.log').read_text()
ok('-flto=thin' in kbuild and '-fsanitize=cfi' in kbuild and '-fsanitize-cfi-cross-dso' in kbuild,'compile commands contain ThinLTO, CFI and cross-DSO CFI flags')
ok('fx3_charging_facade.lto.o' in kbuild and 'fx3_charging_facade_gauge_link.lto.o' in kbuild,'both module links use ThinLTO objects')
ok('ERROR: modpost' not in kbuild and 'undefined!' not in kbuild,'strict modpost completed without unresolved-symbol errors')
ok('-i '+str(registry_path) in kbuild and '-i '+str(gauge_path) in kbuild,'strict modpost consumed real registry and gauge peer Module.symvers')
header=(ev/'module-readelf-header.txt').read_text()
ok(header.count('Class:                             ELF64')==2 and header.count('Machine:                           AArch64')==2 and header.count('REL (Relocatable file)')==2,'both ELF outputs are AArch64 relocatable modules')
out='\n'.join(lines)+'\n'
(ev/'module-verify-checks.txt').write_text(out)
print(out,end='')
if fail: raise SystemExit('verification failed: '+repr(fail))
PY
