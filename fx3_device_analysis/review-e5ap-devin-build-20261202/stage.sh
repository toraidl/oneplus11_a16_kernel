#!/usr/bin/env bash
# E5ap gate 1 (input hashes) and gate 2 (pristine staging + zero-fuzz apply).
set -euo pipefail
R=$(cd -- "$(dirname -- "$0")" && pwd)
F=$(dirname "$R")
A=$F/review-e5al-legacy-setcrtc-20261202
E=$F/review-e5t-dsi-build-20261202
C=$F/review-r47msg-display-stagea-20261202
K=$F/review-r47m-qseecomd-20261202
P=$F/review-e5ap-cold-takeover-fix-20261202/PATCHES
CMD=$F/review-dwc3-iommu-sol-20261201/r38-build/cmdline.txt
L=$R/logs

sha256sum -c <<EOF_HASH | tee "$L/gate1-input-hashes.txt"
5c98f545f1775d0a38285d65eb8398a7ffe57eb06bd8c97955f8be478c042657  $A/E5al-legacy-setcrtc.img
b38a73039b3260a98f777acf984c798aefbeeed70ffc21f6911cd4c5958daf9b  $A/work/initramfs-e5al.cpio.gz
cda298eef83b537fe06a02d6b10853bd06c7051e08a7830eccdd236850c9ba7c  $E/msm_drm.ko
85991c6c4a54a289b7c6a2aa45549724bcc24246f1185636588748fb1627f83b  $C/dispcc-sm8250.ko
e1b813fd902f1cde815ce3f2371e150c5e46968bb15d09c3718194d7764dec56  $K/Image-r47m
8a3ff3f664879d1ae295af34782131ef33ad005ff90dc8b1d9e934ea19728d66  $E/dtb-e5s-display.dtb
7c6b20a43286f381bbb3f7cea218df958cb7999fddf484b065887ea69ce57827  $CMD
39f2523ea6bc136aab05ae2f2640ce2509f7e0400ad3ba0efa4878f4ed816de3  $K/r47m-sg.img
74be962591ff96c6e42e058047a6e3a55d8cd014f54239a2ab3b0e1be5895f6e  $P/0001-msm-drm-quiesce-firmware-command-route.patch
592718e6a5d7f8e1fa1de1a4266b760a19132671387678f6ed44d4deded4c783  $P/0002-dispcc-kona-release-dsi0-handoff-votes.patch
4e8592172060137f14d91410482577bfc69d1f4ca8d366f1361af36cd7b900b8  $P/0003-sde-dbg-clear-reglog-global.patch
464d37db88f9ee3440260df4feb0677e2d75732021abd42a26f193c8a3ca1a64  $P/fx3-drm-test.c
d50edfa1f4f2d3bf83164d2876a863016dd8bcc2736af117cc183773fe722a3e  $P/modules.options.append
365f7c2740f4d0b0fb5e8caae889afc4e2e7a6c98408297b08a7830abaa00a9b  $E/src/display-drivers/msm/sde_dbg.c
833d14b333d009635954daa1004a4dc8f61808b1cfd1c2cd5c6f52586e0af663  $E/src/display-drivers/msm/sde/sde_rm.c
ad8be199bc735065984e6f0798cf7878f21737ca4ff1c77aaeb263756a74a022  $E/src/display-drivers/msm/dsi/dsi_display.c
8c99821fadc286b11f7274f0ca68e6e7c884a583be694379d9e843698c7e3049  $C/src/clocks/dispcc-sm8250.c
EOF_HASH

# Keep a pinned local copy of the reviewed patch set.
mkdir -p "$R/patches"
cp "$P"/* "$R/patches/"
(cd "$R/patches" && sha256sum -- * >"$L/patches.sha256")

test ! -e "$R/src/display-drivers" && test ! -e "$R/src/clocks" && test ! -e "$R/work/vendor-out"
mkdir -p "$R/src/clocks" "$R/pristine"
cp -a "$E/src/display-drivers" "$R/src/display-drivers"
cp "$C/src/clocks/"{Kbuild,dispcc-sm8250.c,gpucc-sm8250.c} "$R/src/clocks/"
cp -a --reflink=auto "$E/work/vendor-out" "$R/work/vendor-out"

# Remove stale Kbuild products copied with the E5t tree (sources stay intact).
artifact='(\.o|\.ko|\.mod|\.mod\.c|\.order|\.symversions|\.a|\.o\.d|\.cmd|/Module\.symvers)$'
(cd "$R/src" && fd -I -H -t f . display-drivers | rg "$artifact" | sort) >"$L/stale-artifacts-removed.txt"
(cd "$R/src" && xargs -r -d '\n' rm -f -- <"$L/stale-artifacts-removed.txt")
if (cd "$R/src" && fd -I -H -t f . display-drivers clocks | rg -q "$artifact"); then echo "stale artifacts remain"; exit 1; fi
echo "removed $(wc -l <"$L/stale-artifacts-removed.txt") stale build products" | tee -a "$L/stage.txt"

# Pristine copies (post-clean, pre-patch) for diffstat.
cp -a "$R/src/display-drivers" "$R/pristine/display-drivers"
cp -a "$R/src/clocks" "$R/pristine/clocks"
(cd "$R/pristine" && fd -I -H -t f . | sort | xargs -d '\n' sha256sum) >"$L/pristine-source.sha256"

set +e
patch --fuzz=0 -p1 -d "$R/src/display-drivers" <"$R/patches/0001-msm-drm-quiesce-firmware-command-route.patch" >"$L/patch-0001.log" 2>&1
r1=$?
patch --fuzz=0 -p1 -d "$R/src/display-drivers" <"$R/patches/0003-sde-dbg-clear-reglog-global.patch" >"$L/patch-0003.log" 2>&1
r3=$?
patch --fuzz=0 -p1 -d "$R/src" <"$R/patches/0002-dispcc-kona-release-dsi0-handoff-votes.patch" >"$L/patch-0002.log" 2>&1
r2=$?
set -e
printf 'patch-0001 rc=%d\npatch-0003 rc=%d\npatch-0002 rc=%d\n' "$r1" "$r3" "$r2" | tee -a "$L/stage.txt"
test "$r1" = 0 && test "$r2" = 0 && test "$r3" = 0
if rg -i 'fuzz|offset|hunk.*(failed|ignored)|reject' "$L"/patch-000?.log; then echo "patch not exact"; exit 1; fi
# E5t already carries msm/dsi/dsi_display.c.orig from its own history; only new ones fail.
(cd "$R/pristine" && fd -I -H -t f -e rej -e orig . | sort) >"$L/preexisting-orig-rej.txt"
if ! diff <(cd "$R/src" && fd -I -H -t f -e rej -e orig . | sort) "$L/preexisting-orig-rej.txt"; then echo "new rej/orig from patch"; exit 1; fi

(cd "$R/src" && fd -I -H -t f . | sort | xargs -d '\n' sha256sum) >"$L/staged-source.sha256"
(cd "$R" && git diff --no-index --stat=200 pristine src || true) >"$L/applied-diffstat.txt"
(cd "$R" && git diff --no-index --numstat pristine src || true) >>"$L/applied-diffstat.txt"
cmp "$E/work/vendor-out/.config" "$R/work/vendor-out/.config"
cmp "$E/work/vendor-out/Module.symvers" "$R/work/vendor-out/Module.symvers"
sha256sum "$R/work/vendor-out/.config" "$R/work/vendor-out/Module.symvers" \
  "$F/review-r47-qseecom-module-20261201/kernel/Module.symvers" | tee -a "$L/stage.txt"
echo "STAGE PASS" | tee -a "$L/stage.txt"
