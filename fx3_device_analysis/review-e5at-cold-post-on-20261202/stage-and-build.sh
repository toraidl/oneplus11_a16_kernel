#!/usr/bin/env bash
# E5at gate 1 (inputs) + staging of the E5ap msm_drm source (Neon 0001 + reglog 0003),
# an unpatched control build, then patch 0004 and the candidate build. VENDOR_KBUILD=1 recipe.
set -euo pipefail
R=$(cd -- "$(dirname -- "$0")" && pwd)
F=$(dirname "$R")
P5=$F/review-e5ap-devin-build-20261202
Q=$F/review-e5aq-devin-build-20261202
S=$F/review-e5as-backlight-wait-20261202
E=$F/review-e5t-dsi-build-20261202
B=$F/review-r47-qseecom-module-20261201
K=$F/review-r47m-qseecomd-20261202
CMD=$F/review-dwc3-iommu-sol-20261201/r38-build/cmdline.txt
A=$R/PATCHES
L=$R/logs
export TMPDIR="$R/work/tmp" LC_ALL=C
fail() { echo "GATE FAIL: $*" >&2; exit 1; }
mkdir -p "$L" "$R/work/tmp" "$R/work/control" "$R/patches"
test ! -e "$R/src/display-drivers" && test ! -e "$R/work/vendor-out" || fail "staging exists; refusing to overwrite"

# ---- Gate 1: inputs -------------------------------------------------------
sha256sum -c <<EOF_HASH | tee "$L/gate1-input-hashes.txt"
e63dafa425fb46e6a7809b85448f52549e3a926d2fe631896d9b5da4f62ce41e  $S/E5as-helper-backlight-wait.img
f59c5b6dcdf17ce17b03e47307410472b3a2644f065acd27ccbc0a3be755adfb  $S/work/initramfs-e5as.cpio.gz
746a6352c8dee404c8e4371bceaa14d5611590e83417f1e993e15732dff0a688  $S/work/fx3-drm-test
f4ef249ff60b8a855d6c12b225abdfd17c2c118fd5dd0bb95eaaab68c930393e  $S/src/fx3-drm-test.c
f4ef249ff60b8a855d6c12b225abdfd17c2c118fd5dd0bb95eaaab68c930393e  $A/fx3-drm-test.c.e5as
4b437785bbc1b6d7a38daa7ad46e64c250ad16aa21ffaa04a6d3393aaeb5335b  $A/fx3-drm-test.c
650ba82f50b7c12c2050e39f06f95cc484ddfeacdf7a96bcf5f54d4af39b247e  $A/0005-helper-backlight-wait-6000.patch
582d89227adaaaf34919ff91d7bbf86c530ce9cecf6ce8959c7b721ce79ad27b  $A/0004-msm-drm-cold-post-on-display-on.patch
45ab9c59a5c2ce5dc72381e0bca0d56107f9d3cb00c90ab38fbe0c16220cde22  $P5/src/display-drivers/msm/msm_drm.ko
74be962591ff96c6e42e058047a6e3a55d8cd014f54239a2ab3b0e1be5895f6e  $P5/patches/0001-msm-drm-quiesce-firmware-command-route.patch
4e8592172060137f14d91410482577bfc69d1f4ca8d366f1361af36cd7b900b8  $P5/patches/0003-sde-dbg-clear-reglog-global.patch
dd866fe96ed273c77b425d9a8532295b1a0c1a88ef0b27260a6ec6713b5d8767  $P5/src/clocks/dispcc-sm8250.ko
8c0812509a4da3fdfbfd22a47d92e50975a75809a9b6b3adb6f6cbca6105ecd0  $Q/src/mdss-pll/mdss-pll.ko
d8de2285dd9c883c304846e1251f714bc1f443f94fbd9ac45c8ec1374ef4263f  $P5/work/modules.options
e1b813fd902f1cde815ce3f2371e150c5e46968bb15d09c3718194d7764dec56  $K/Image-r47m
8a3ff3f664879d1ae295af34782131ef33ad005ff90dc8b1d9e934ea19728d66  $E/dtb-e5s-display.dtb
7c6b20a43286f381bbb3f7cea218df958cb7999fddf484b065887ea69ce57827  $CMD
39f2523ea6bc136aab05ae2f2640ce2509f7e0400ad3ba0efa4878f4ed816de3  $K/r47m-sg.img
EOF_HASH
cp "$A/0004-msm-drm-cold-post-on-display-on.patch" "$A/0005-helper-backlight-wait-6000.patch" "$R/patches/"

# ---- Stage: E5ap patched display source, stripped of build products ------
artifact='(\.o|\.ko|\.mod|\.mod\.c|\.order|\.symversions|\.a|\.o\.d|\.cmd|/Module\.symvers|\.lto\.o)$'
clean() { (cd "$R/src" && fd -I -H -t f . display-drivers | rg "$artifact" | xargs -r -d '\n' rm -f --);
          if (cd "$R/src" && fd -I -H -t f . display-drivers | rg -q "$artifact"); then fail "stale artifacts"; fi; }
cp -a "$P5/src/display-drivers" "$R/src/display-drivers"
clean
(cd "$R/src" && fd -I -H -t f . display-drivers | sort | xargs -d '\n' sha256sum) >"$L/staged-source.sha256"
rg ' display-drivers/' "$P5/logs/staged-source.sha256" >"$R/work/tmp/e5ap-display.sha256"
diff <(sort -k2 "$R/work/tmp/e5ap-display.sha256") <(sort -k2 "$L/staged-source.sha256") >"$L/staged-vs-e5ap.diff" \
  || fail "staged source differs from E5ap staged-source.sha256 (see logs/staged-vs-e5ap.diff)"
echo "staged display-drivers: $(wc -l <"$L/staged-source.sha256") files byte-identical to E5ap staged (0001+0003) source" | tee "$L/stage.txt"
for pat in 'fx3_cold_takeover' 'intf_te_fallback' 'boot_link_dropped' ; do
  rg -q "$pat" "$R/src/display-drivers/msm" || fail "0001 marker $pat missing"
done
rg -n 'sde_dbg_base_reglog = NULL|sde_dbg_base\.reglog = NULL' "$R/src/display-drivers/msm/sde_dbg.c" | head -3 >>"$L/stage.txt" || fail "0003 reglog clear missing"
cp -a --reflink=auto "$P5/work/vendor-out" "$R/work/vendor-out"
cmp "$E/work/vendor-out/.config" "$R/work/vendor-out/.config"
cmp "$E/work/vendor-out/Module.symvers" "$R/work/vendor-out/Module.symvers"
cmp "$B/kernel/Module.symvers" "$R/work/vendor-out/Module.symvers"
echo "vendor-out .config/Module.symvers identical to E5t and r47 kernel" | tee -a "$L/stage.txt"

build() {  # $1 = log name
  set +e
  ( cd "$R" && time VENDOR_KBUILD=1 bash "$R/build-drm.sh" drm ) >"$L/$1.log" 2>&1
  echo "rc=$?" >"$L/$1.rc"
  set -e
  grep -qx 'rc=0' "$L/$1.rc" || { tail -40 "$L/$1.log"; fail "$1"; }
}

# ---- Control build: unpatched E5ap source, same path and recipe ----------
build build-drm-control
cp "$R/src/display-drivers/msm/msm_drm.ko" "$R/work/control/msm_drm.ko"
sha256sum "$R/work/control/msm_drm.ko" | tee -a "$L/stage.txt"
clean

# ---- Patch 0004 (zero fuzz) and candidate build --------------------------
cp -a "$R/src/display-drivers" "$R/work/pristine-display-drivers"
patch --fuzz=0 -p1 -d "$R/src/display-drivers" <"$R/patches/0004-msm-drm-cold-post-on-display-on.patch" >"$L/patch-0004.log" 2>&1 \
  || { cat "$L/patch-0004.log"; fail "patch 0004"; }
if rg -i 'fuzz|offset|failed|reject' "$L/patch-0004.log"; then fail "patch 0004 not exact"; fi
if (cd "$R/src" && fd -I -H -t f -e rej . | rg -q .); then fail "rej"; fi
(cd "$R/work" && git diff --no-index pristine-display-drivers ../src/display-drivers || true) >"$L/applied-diff.txt"
[ "$(rg -c '^diff --git' "$L/applied-diff.txt")" = 1 ] || fail "patch touched more than one file"
sha256sum "$R/src/display-drivers/msm/dsi/dsi_display.c" | tee -a "$L/stage.txt"
build build-drm
sha256sum "$R/src/display-drivers/msm/msm_drm.ko" | tee -a "$L/stage.txt"
echo "STAGE AND BUILD PASS" | tee -a "$L/stage.txt"
