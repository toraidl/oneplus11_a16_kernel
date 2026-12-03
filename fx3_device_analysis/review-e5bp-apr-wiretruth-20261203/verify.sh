#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
sha256sum -c SHA256SUMS
grep -Fx "$(sha256sum E5BP-kona-apr-wiretruth.img)" ALLOW_RUN
shellcheck -s bash work/run-e5bp-8t.sh build.sh verify.sh
python3 pack.py --verify
grep -Fx 'RESULT PASS' offline-gate.txt
