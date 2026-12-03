#!/usr/bin/env bash
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
cd "$here"

bash -n build-consumers-v2.sh
bash -n providers/build.sh
python3 -c "import ast; ast.parse(open('pack-combined.py').read())"
[[ $(find ko -maxdepth 1 -name '*.ko' | wc -l) -eq 32 ]]
rg -q 'MODPOST .*Module.symvers' logs/strict-modules-build.log
! rg -q 'ERROR: modpost|undefined!' logs/strict-modules-build.log

python3 pack-combined.py --verify > logs/verify-script.log 2>&1
rg -q '^VERIFY PASS$' logs/verify-script.log
rg -q 'DT V2 PASS: raw \+ overlay, 9 APR services, UBWC 0x40000000' logs/verify-script.log
rg -q 'RESULT PASS' logs/offline-gate-final.log
rg -q 'offline-gate.py .*RESULT PASS|offline-gate.py on the ramdisk.*RESULT PASS' logs/verify-script.log

sha256sum --strict -c SHA256SUMS
printf '%s\n' 'VERIFY PASS (Image identity, DT raw+overlay, bootconfig, modules, offline gate, packed readback, hashes)'
