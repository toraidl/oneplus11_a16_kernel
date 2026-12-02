#!/usr/bin/env bash
set -euo pipefail
D=$(cd -- "$(dirname -- "$0")" && pwd)
F=$(dirname "$D")
E=$F/review-e5t-dsi-build-20261202
C=$F/review-r47msg-display-stagea-20261202
source_out=$E/work/vendor-out

mkdir -p "$D/src" "$D/work/tmp"
mkdir "$D/src/clocks"
cp "$C/src/clocks/"{Kbuild,dispcc-sm8250.c,gpucc-sm8250.c} "$D/src/clocks/"
cp -a --reflink=auto "$source_out" "$D/work/vendor-out"
cmp "$D/dispcc-kona-release-dsi0-handoff-votes.patch" \
  "$F/review-e5ai-devin-opus-20261202/0001-dispcc-sm8250-do-not-hold-dsi0-link-branches.patch"
patch --fuzz=0 -p1 -d "$D/src" <"$D/dispcc-kona-release-dsi0-handoff-votes.patch" >"$D/patch.log"

cmp "$source_out/.config" "$D/work/vendor-out/.config"
cmp "$source_out/Module.symvers" "$D/work/vendor-out/Module.symvers"
VENDOR_KBUILD=1 TMPDIR="$D/work/tmp" bash "$D/build-drm.sh" clocks >"$D/build-clocks.log" 2>&1
cmp "$source_out/.config" "$D/work/vendor-out/.config"
cmp "$source_out/Module.symvers" "$D/work/vendor-out/Module.symvers"
cp "$D/src/clocks/dispcc-sm8250.ko" "$D/dispcc-sm8250.ko"
sha256sum "$D/dispcc-sm8250.ko"
