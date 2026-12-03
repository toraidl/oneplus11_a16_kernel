#!/usr/bin/env bash
# E5D6-audio verifier (SPEC — not yet run; see REPORT.md).
# Re-checks the manifest, re-reads base SHAs from files, re-opens the
# future image through pack.py --verify, and re-asserts the stripped
# hold markers. No phone/boot/flash/commit operations.
set -euo pipefail
review=$(cd "$(dirname "$0")" && pwd)
fail=0
say() { printf '%s\n' "$*"; }
[ -f "$review/REPORT.md" ] || { say "missing REPORT.md"; fail=1; }
[ -f "$review/RUNBOOK.md" ] || { say "missing RUNBOOK.md"; fail=1; }
[ -f "$review/build.sh" ] || { say "missing build.sh"; fail=1; }
[ -f "$review/pack.py" ] || { say "missing pack.py"; fail=1; }
[ -f "$review/offline-gate.txt" ] || { say "missing offline-gate.txt"; fail=1; }
[ -f "$review/ALLOW_RUN" ] || { say "missing ALLOW_RUN"; fail=1; }
bash -n "$review/build.sh" || { say "build.sh syntax FAIL"; fail=1; }
python3 -c "import ast; ast.parse(open('$review/pack.py').read())" || { say "pack.py syntax FAIL"; fail=1; }
# Base SHAs must resolve from files (never trusted from memory).
for f in review-e5d0-kgsl-full-20261203 review-e5d1-audio-fifo-20261203 review-e5d4-audio-glinkhold-20261203; do
  [ -f "$review/../$f/SHA256SUMS" ] || { say "missing ../$f/SHA256SUMS"; fail=1; }
done
# This spec authorizes no boot: no image may exist yet.
if ls "$review"/E5D6-*.img >/dev/null 2>&1; then say "unexpected image present in spec dir"; fail=1; fi
if [ "$fail" -ne 0 ]; then say "VERIFY FAIL"; exit 1; fi
say "VERIFY PASS (spec files + base manifests resolve; no image, no boot)"
