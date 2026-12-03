#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
export PYTHONDONTWRITEBYTECODE=1
sha256sum -c SHA256SUMS
grep -Fx "$(sha256sum E5D5-kona-display-ubwc.img)" ALLOW_RUN
bash -n build.sh
bash -n verify.sh
python3 -B verify.py > /dev/null
echo "E5D5 verify.sh: stored readback, gate, ALLOW_RUN and SHA256SUMS all match"
