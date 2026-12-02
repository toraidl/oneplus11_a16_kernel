#!/usr/bin/env bash
# E5ar: E5aq + patched fx3-drm-test only (DISPLAY_ON via first backlight write).
set -euo pipefail
R=$(cd -- "$(dirname -- "$0")" && pwd)
F=$(dirname "$R")
Q=$F/review-e5aq-devin-build-20261202
P5=$F/review-e5ap-devin-build-20261202
A=$F/review-e5ar-esd-analysis-20261202/PATCHES
E=$F/review-e5t-dsi-build-20261202
B=$F/review-r47-qseecom-module-20261201
K=$F/review-r47m-qseecomd-20261202
PACK=$F/phase2-ufs-e4-20261130/tools/pack_boot.py
CMD=$F/review-dwc3-iommu-sol-20261201/r38-build/cmdline.txt
CC=/home/bruce/android-sdk/ndk/28.2.13676358/toolchains/llvm/prebuilt/linux-x86_64/bin/aarch64-linux-android35-clang
U=$F/review-e5af-drm-vblank-20261202
base_img=$Q/E5aq-cold-takeover.img
base=$Q/work/initramfs-e5aq.cpio.gz
image=$R/E5ar-helper-backlight.img
ramdisk=$R/work/initramfs-e5ar.cpio.gz
helper=$R/work/fx3-drm-test
L=$R/logs
export TMPDIR="$R/work/tmp" PYTHONDONTWRITEBYTECODE=1 LC_ALL=C
fail() { echo "GATE FAIL: $*" >&2; exit 1; }
mkdir -p "$L" "$R/work/tmp" "$R/src"
test ! -e "$image" && test ! -e "$ramdisk" || fail "output exists; refusing to overwrite"

# ---- Gate 1: inputs -------------------------------------------------------
sha256sum -c <<EOF_HASH | tee "$L/gate1-input-hashes.txt"
60541ea94eb01b337e3bbb43eabf807e8fa60e23457eb3287121df11b06f6b20  $base_img
c6837f45f33f0158d82ee61047eff5e9c585e7743b79c77c025cc58696824796  $base
8c0812509a4da3fdfbfd22a47d92e50975a75809a9b6b3adb6f6cbca6105ecd0  $Q/src/mdss-pll/mdss-pll.ko
45ab9c59a5c2ce5dc72381e0bca0d56107f9d3cb00c90ab38fbe0c16220cde22  $P5/src/display-drivers/msm/msm_drm.ko
dd866fe96ed273c77b425d9a8532295b1a0c1a88ef0b27260a6ec6713b5d8767  $P5/src/clocks/dispcc-sm8250.ko
129ed89e9a887a14c1e32f6f61373f999878d709b521875aa417cf0b72927a6c  $P5/work/fx3-drm-test
d8de2285dd9c883c304846e1251f714bc1f443f94fbd9ac45c8ec1374ef4263f  $P5/work/modules.options
464d37db88f9ee3440260df4feb0677e2d75732021abd42a26f193c8a3ca1a64  $A/fx3-drm-test.c.e5ap
464d37db88f9ee3440260df4feb0677e2d75732021abd42a26f193c8a3ca1a64  $F/review-e5ap-cold-takeover-fix-20261202/PATCHES/fx3-drm-test.c
54fb5b19fdaa489d4b56871e224ade34b54dfbfce38c5b4dfd56a07e0b80bcfc  $A/0001-helper-backlight-display-on.patch
8016b241839b6d16d2a80e6283c78d0f72961689680785d5e3091ef611ef6a4c  $A/fx3-drm-test.c
e1b813fd902f1cde815ce3f2371e150c5e46968bb15d09c3718194d7764dec56  $K/Image-r47m
8a3ff3f664879d1ae295af34782131ef33ad005ff90dc8b1d9e934ea19728d66  $E/dtb-e5s-display.dtb
7c6b20a43286f381bbb3f7cea218df958cb7999fddf484b065887ea69ce57827  $CMD
39f2523ea6bc136aab05ae2f2640ce2509f7e0400ad3ba0efa4878f4ed816de3  $K/r47m-sg.img
EOF_HASH
# The four E5ap/E5aq payloads inside the E5aq image are checked again by verify-members.py.

# ---- Gate 2: zero-fuzz patch on the pristine E5ap helper source ------------
mkdir -p "$R/patches"
cp "$A/0001-helper-backlight-display-on.patch" "$R/patches/"
cp "$F/review-e5ap-cold-takeover-fix-20261202/PATCHES/fx3-drm-test.c" "$R/src/fx3-drm-test.c"
patch --fuzz=0 -p1 -d "$R/src" <"$R/patches/0001-helper-backlight-display-on.patch" >"$L/patch-0001.log" 2>&1 || { cat "$L/patch-0001.log"; fail "patch"; }
if rg -i 'fuzz|offset|failed|reject' "$L/patch-0001.log"; then fail "patch not exact"; fi
cmp "$R/src/fx3-drm-test.c" "$A/fx3-drm-test.c" || fail "patched source != reviewed 8016b241"
diff -u "$F/review-e5ap-cold-takeover-fix-20261202/PATCHES/fx3-drm-test.c" "$R/src/fx3-drm-test.c" >"$L/applied-diff.txt" || true
sha256sum "$R/src/fx3-drm-test.c" >>"$L/patch-0001.log"

# ---- Gate 3: helper build, reproducibility, static audit ------------------
build() {
  echo "+ $CC -static -O2 -Wall -Wextra -Werror -I$U src/fx3-drm-test.c -o $1"
  "$CC" --version | head -1
  rc=0; "$CC" -static -O2 -Wall -Wextra -Werror -I"$U" "$R/src/fx3-drm-test.c" -o "$1" 2>&1 || rc=$?
  echo "rc=$rc"; file "$1"; sha256sum "$1"; return "$rc"
}
build "$helper" >"$R/helper-build.log" 2>&1 || { cat "$R/helper-build.log"; fail "helper build"; }
build "$R/work/tmp/fx3-drm-test.repro" >>"$R/helper-build.log" 2>&1 || fail "repro build"
{
  if rg -v '^\+ ' "$R/helper-build.log" | rg -i 'warning|error'; then fail "compiler diagnostics"; fi
  echo "compiler diagnostics: none (two builds)"
  cmp "$helper" "$R/work/tmp/fx3-drm-test.repro" || fail "not reproducible"
  echo "reproducible: byte-identical rebuild sha256=$(sha256sum "$helper" | cut -d' ' -f1)"
  file "$helper" | rg -q 'ARM aarch64.*statically linked' || fail "not static aarch64"
  file "$helper" | sed "s|$R/||"
  strings "$helper" >"$R/work/tmp/helper.strings"   # no pipe: rg -q + pipefail would SIGPIPE strings
  for s in '/sys/class/backlight/panel0-backlight/brightness' '/sys/class/backlight/panel0-backlight/actual_brightness' \
           '/sys/class/backlight/panel0-backlight/bl_power' 'backlight_on level=%d'; do
    rg -F -q "$s" "$R/work/tmp/helper.strings" || fail "string missing: $s"
    echo "strings: present -> $(rg -F -m1 "$s" "$R/work/tmp/helper.strings")"
  done
  src=$R/src/fx3-drm-test.c
  call=$(rg -n 'backlight_on\(\);' "$src" | rg -v 'static void' | cut -d: -f1)
  [ "$(echo "$call" | wc -l)" = 1 ] || fail "backlight_on() call count"
  prev=$(sed -n "$((call - 1))p" "$src")
  [ "$(echo "$prev" | tr -d '\t ')" = "if(match)" ] || fail "call not guarded by if (match)"
  echo "fx3-drm-test.c:$((call - 1)): $prev"; echo "fx3-drm-test.c:$call: $(sed -n "${call}p" "$src")"
  ret=$(sed -n "$((call + 1))p" "$src"); echo "fx3-drm-test.c:$((call + 1)): $ret"
  [ "$(echo "$ret" | tr -d '\t ')" = "returnmatch?0:2;" ] || fail "backlight_on is not immediately before return"
  post=$(rg -n 'mark\("post_commit_crtc' "$src" | cut -d: -f1); [ "$post" -lt "$call" ] || fail "order"
  echo "order: post_commit_crtc mark at line $post precedes backlight_on() at $call, then return"
  # ESD/debugfs guard: the patch must not touch it, and it must be byte-identical to E5ap.
  for fn in open_debugfs write_u32_dbg debugfs_guard; do
    a=$(awk "/^static [a-z]+ \**$fn\(/,/^}/" "$F/review-e5ap-cold-takeover-fix-20261202/PATCHES/fx3-drm-test.c" | sha256sum | cut -c1-16)
    b=$(awk "/^static [a-z]+ \**$fn\(/,/^}/" "$src" | sha256sum | cut -c1-16)
    [ "$a" = "$b" ] && [ "$a" != "$(printf '' | sha256sum | cut -c1-16)" ] || fail "$fn changed or missing"
    echo "guard function $fn identical to E5ap (body sha256 prefix $a)"
  done
  for pat in 'unshare\(CLONE_NEWNS\)' '"dri/0/debug/enable", 0' '"dri/0/debug/panic", 0' 'enable_back == 0 && panic_back == 0' '"FX3SEL E5AO t_ms='; do
    rg -n "$pat" "$src" | sed 's/^/fx3-drm-test.c:/' || fail "guard pattern $pat"
  done
  if rg -n '^[+-]' "$L/applied-diff.txt" | rg -v '^\d+:(\+\+\+|---)' | rg -i 'debug|unshare|mount|panic'; then fail "diff touches guard"; fi
  echo "applied diff touches no debugfs/unshare/mount/panic line"
} >"$R/helper-gate.txt" 2>&1 || { cat "$R/helper-gate.txt"; fail "gate 3"; }

# ---- Gate 4: one-member initramfs edit + strict delta + boot readback -----
printf '{\n  "replace": {\n    "fx3-drm-test": "%s"\n  },\n  "add_template": "fx3-early-adb"\n}\n' "$helper" >"$R/work/initramfs-spec.json"
python3 "$B/tools/edit-initramfs.py" "$base" "$ramdisk" "$R/work/initramfs-spec.json" >"$L/initramfs-edit.log"
rg -qx 'entries 94 -> 94; replaced 1, added 0' "$L/initramfs-edit.log" || fail "initramfs edit"
python3 "$PACK" "$image" "$K/Image-r47m" "$ramdisk" "$E/dtb-e5s-display.dtb" "$(cat "$CMD")" >"$L/pack.log"
python3 "$R/verify-members.py" "$base" "$base_img" "$image" "$B/tools" "$R" >"$R/strict-delta.txt"
python3 "$E/scripts/verify-boot.py" "$base_img" "$K/Image-r47m" "$base" \
  "$E/dtb-e5s-display.dtb" "$CMD" "$K/r47m-sg.img" >"$L/baseline-readback.txt"
{
  python3 "$E/scripts/verify-boot.py" "$image" "$K/Image-r47m" "$ramdisk" "$E/dtb-e5s-display.dtb" "$CMD" "$base_img"
  python3 - "$base_img" "$image" <<'PY'
import struct, sys
a, b = (open(p, "rb").read() for p in sys.argv[1:])
fa, fb = (struct.unpack_from("<10I", d, 8) for d in (a, b))
print(f"header size fields E5aq kernel={fa[0]} ramdisk={fa[2]} | E5ar kernel={fb[0]} ramdisk={fb[2]}")
assert fa[0] == fb[0], "kernel size changed"
assert len(a) == len(b), "image length changed"
print(f"image length identical ({len(a)} bytes); only the ramdisk size field/payload differ")
PY
  echo "verify-boot PASS"
} >"$R/payload-readback.txt"

# ---- Gate 5: whole-image ABI gates (unchanged module set) -----------------
python3 "$B/tools/offline-gate.py" "$B/kernel/vmlinux" "$B/kernel/modules.builtin" "$image" >"$R/offline-gate.txt"
rg -qx 'RESULT PASS' "$R/offline-gate.txt" || fail "offline-gate"
python3 "$B/tools/offline-gate.py" "$B/kernel/vmlinux" "$B/kernel/modules.builtin" "$base_img" >"$L/offline-gate-e5aq-baseline.txt"
diff <(rg -v '^vmlinux:' "$L/offline-gate-e5aq-baseline.txt") <(rg -v '^vmlinux:' "$R/offline-gate.txt") >"$L/offline-gate-diff-vs-e5aq.txt" \
  || fail "offline-gate output differs from E5aq"
echo "offline-gate output identical to E5aq baseline run" >>"$L/offline-gate-diff-vs-e5aq.txt"

# ---- Evidence --------------------------------------------------------------
{
  echo "# E5ar one-member delta manifest (E5aq -> E5ar)"
  printf 'member\told_sha256\tnew_sha256\told_size\tnew_size\tsource\n'
  rg '\treplaced\t' "$R/member-readback.tsv" | awk -F'\t' '{print $1"\t"$6"\t"$7"\t"$4"\t"$5"\tstatic NDK r28c build of review-e5ar-esd-analysis PATCHES/fx3-drm-test.c (8016b241) = E5ap helper 464d37db + 0001 54fb5b19"}'
} >"$R/delta-manifest.tsv"
(cd "$R" && sha256sum E5ar-helper-backlight.img work/initramfs-e5ar.cpio.gz work/fx3-drm-test src/fx3-drm-test.c) >"$R/SHA256SUMS"
cat "$R/SHA256SUMS"
echo "BUILD AND GATES PASS"
