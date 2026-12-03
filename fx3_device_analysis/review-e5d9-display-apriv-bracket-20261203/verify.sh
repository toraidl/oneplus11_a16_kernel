#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
export PYTHONDONTWRITEBYTECODE=1
sha256sum -c SHA256SUMS
grep -Fx "$(sha256sum E5D9-kona-display-apriv-bracket.img)" ALLOW_RUN
bash -n build.sh
bash -n build-modules.sh
bash -n verify.sh
python3 -B verify.py > /dev/null
echo "E5D9 verify.sh: stored readback, gate, ALLOW_RUN and SHA256SUMS all match"
