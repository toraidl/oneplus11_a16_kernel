#!/usr/bin/env bash
# Candidate verifier for the combined E5D9 display + v8 audio boot.img. Offline only: no phone, boot or flash.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
fail=0
say() { printf '%s\n' "$*"; }

(cd "$here" && sha256sum --strict -c SHA256SUMS) || { say "SHA256SUMS verification failed"; exit 1; }
for f in COMBINED-REPORT.md pack-combined.py build-consumers.sh providers/build.sh providers/mhi.c \
         providers/boot_mode.c providers/touchpanel_common_driver.c boot.img boot.img.sha256 payload-readback.txt \
         logs/offline-gate-final.log; do
  [ -f "$here/$f" ] || { say "missing $f"; fail=1; }
done
bash -n "$here/build-consumers.sh" && bash -n "$here/providers/build.sh" || { say "shell syntax FAIL"; fail=1; }
python3 -c "import ast,sys; ast.parse(open('$here/pack-combined.py').read())" || { say "pack-combined.py syntax FAIL"; fail=1; }
[ "$(sha256sum "$here/boot.img" | cut -d' ' -f1)" = "$(cut -d' ' -f1 "$here/boot.img.sha256")" ] || { say "boot.img SHA mismatch"; fail=1; }
[ "$(ls "$here/ko"/*.ko | wc -l)" -eq 32 ] || { say "ko/ must hold 29 audio + 3 provider modules"; fail=1; }
python3 "$here/pack-combined.py" --verify 2>/dev/null | tail -3 || fail=1
if [ "$fail" -ne 0 ]; then say "VERIFY FAIL"; exit 1; fi
say "VERIFY PASS (files + SHAs + packed readback + offline ABI gate; no phone, no boot)"
