#!/usr/bin/env bash
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
(cd "$here" && sha256sum --strict -c SHA256SUMS)
bash -n "$here/build-consumers-v2.sh"
bash -n "$here/providers/build.sh"
python3 -c "import ast; ast.parse(open('$here/pack-combined.py').read())"
[ "$(find "$here/ko" -maxdepth 1 -name '*.ko' | wc -l)" -eq 32 ]
rg -q 'MODPOST .*Module.symvers' "$here/logs/strict-modules-build.log"
! rg -q 'ERROR: modpost|undefined!' "$here/logs/strict-modules-build.log"
rg -q 'GATE4 .*crc_mismatch=0 unresolved=0' "$here/logs/offline-gate-final.log"
rg -q 'GATE5 unresolved_undefined=0 provider_not_in_dep_closure=0 load_order_errors=0' "$here/logs/offline-gate-final.log"
rg -q '^RESULT PASS$' "$here/logs/offline-gate-final.log"
python3 "$here/pack-combined.py" --verify > "$here/logs/pack-verify-rerun.log" 2>&1
rg -q 'VERIFY PASS' "$here/logs/pack-verify-rerun.log"
printf '%s\n' 'VERIFY PASS (hashes, strict MODPOST, offline gates, packed readback)'
