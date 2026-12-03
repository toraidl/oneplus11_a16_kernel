#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
export PYTHONDONTWRITEBYTECODE=1
sha256sum -c SHA256SUMS
grep -Fx "$(sha256sum E5C4-kona-audio-pdmapper.img)" ALLOW_RUN
bash -n build.sh
bash -n verify.sh
sh -n run-e5c4-8t.sh
shellcheck -s bash build.sh verify.sh run-e5c4-8t.sh
python3 pack.py --verify
