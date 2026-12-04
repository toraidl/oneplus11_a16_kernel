#!/usr/bin/env bash
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
cd "$here"

bash -n build-q6-pdr-v2.3.sh
bash -n providers/build.sh
python3 -c "import ast; ast.parse(open('pack-combined.py').read())"
[[ $(find ko -maxdepth 1 -name '*.ko' | wc -l) -eq 32 ]]
rg -q 'MODPOST .*Module.symvers' logs/strict-modules-build.log
! rg -q 'ERROR: modpost|undefined!' logs/strict-modules-build.log
[[ $(modinfo -F vermagic ko/q6_pdr_dlkm.ko) == '5.15.197-o-g5f6c469e916c-dirty SMP preempt mod_unload modversions aarch64' ]]
[[ $(modinfo -F depends ko/q6_pdr_dlkm.ko) == 'pdr_interface' ]]
strings ko/q6_pdr_dlkm.ko > logs/q6-pdr-module-strings.txt
rg -q 'FX3E5D9 pdr_uninit_ignored service=%s state=0x%x' logs/q6-pdr-module-strings.txt
# The v2.2 final-copy step must not be reused: only the PDR module is staged.
rg -q 'cp "\$W/dsp/q6_pdr_dlkm.ko" "\$here/ko/q6_pdr_dlkm.ko"' build-q6-pdr-v2.3.sh
! rg -q 'cp "\$W/dsp/q6_dlkm.ko"' build-q6-pdr-v2.3.sh
python3 - <<'PY'
from pathlib import Path
import hashlib
old = Path('../slice-combined-v2.2/ko')
new = Path('ko')
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
before = {p.name: sha(p) for p in old.glob('*.ko')}
after = {p.name: sha(p) for p in new.glob('*.ko')}
assert before.keys() == after.keys()
assert {name for name in before if before[name] != after[name]} == {'q6_pdr_dlkm.ko'}
print('v2.2 module delta: q6_pdr_dlkm.ko only')
PY

python3 pack-combined.py --verify > logs/verify-script.log 2>&1
rg -q '^VERIFY PASS$' logs/verify-script.log
rg -q 'DT V2 PASS: raw \+ overlay, 9 APR services, UBWC 0x40000000' logs/verify-script.log
rg -q 'RESULT PASS' logs/offline-gate-final.log
rg -q 'offline-gate.py .*RESULT PASS|offline-gate.py on the ramdisk.*RESULT PASS' logs/verify-script.log
rg -q 'ramdisk delta vs v2.2: .*exactly one changed \(lib/modules/5.15/q6_pdr_dlkm.ko\)' logs/verify-script.log
rg -q 'package module delta vs v2.2: q6_pdr_dlkm.ko only' logs/verify-script.log

sha256sum --strict -c SHA256SUMS
printf '%s\n' 'VERIFY PASS (v2.3 single-module delta, Image identity, DT raw+overlay, bootconfig, modules, offline gate, packed readback, hashes)'
