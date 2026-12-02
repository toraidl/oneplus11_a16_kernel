#!/usr/bin/env bash
# E5ap gates 3-9 after stage.sh and the two VENDOR_KBUILD=1 module builds.
set -euo pipefail
R=$(cd -- "$(dirname -- "$0")" && pwd)
F=$(dirname "$R")
A=$F/review-e5al-legacy-setcrtc-20261202
E=$F/review-e5t-dsi-build-20261202
C=$F/review-r47msg-display-stagea-20261202
B=$F/review-r47-qseecom-module-20261201
K=$F/review-r47m-qseecomd-20261202
PACK=$F/phase2-ufs-e4-20261130/tools/pack_boot.py
CMD=$F/review-dwc3-iommu-sol-20261201/r38-build/cmdline.txt
LLVM=$(dirname "$F")/oneplus11_a16/kernel_platform/prebuilts/clang/host/linux-x86/clang-r450784e/bin
base=$A/work/initramfs-e5al.cpio.gz
base_img=$A/E5al-legacy-setcrtc.img
image=$R/E5ap-cold-takeover.img
ramdisk=$R/work/initramfs-e5ap.cpio.gz
drm=$R/src/display-drivers/msm/msm_drm.ko
dispcc=$R/src/clocks/dispcc-sm8250.ko
helper=$R/work/fx3-drm-test
L=$R/logs
export TMPDIR="$R/work/tmp" PYTHONDONTWRITEBYTECODE=1
fail() { echo "GATE FAIL: $*" >&2; exit 1; }

test ! -e "$image" && test ! -e "$ramdisk" || fail "output already exists; refusing to overwrite"
sha256sum -c <<EOF_HASH >"$L/pack-input-hashes.txt"
5c98f545f1775d0a38285d65eb8398a7ffe57eb06bd8c97955f8be478c042657  $base_img
b38a73039b3260a98f777acf984c798aefbeeed70ffc21f6911cd4c5958daf9b  $base
85991c6c4a54a289b7c6a2aa45549724bcc24246f1185636588748fb1627f83b  $C/dispcc-sm8250.ko
e1b813fd902f1cde815ce3f2371e150c5e46968bb15d09c3718194d7764dec56  $K/Image-r47m
8a3ff3f664879d1ae295af34782131ef33ad005ff90dc8b1d9e934ea19728d66  $E/dtb-e5s-display.dtb
7c6b20a43286f381bbb3f7cea218df958cb7999fddf484b065887ea69ce57827  $CMD
39f2523ea6bc136aab05ae2f2640ce2509f7e0400ad3ba0efa4878f4ed816de3  $K/r47m-sg.img
EOF_HASH
grep -qx 'rc=0' "$L/build-drm.rc" && grep -qx 'rc=0' "$L/build-clocks.rc" || fail "module build rc"
cmp "$E/work/vendor-out/.config" "$R/work/vendor-out/.config"
cmp "$E/work/vendor-out/Module.symvers" "$R/work/vendor-out/Module.symvers"
cmp "$B/kernel/Module.symvers" "$R/work/vendor-out/Module.symvers"

# ---- Gate 3: module build / MODPOST / vermagic / this_module / CRC --------
{
  for log in build-drm build-clocks; do
    n=$(rg -c 'scripts/mod/modpost ' "$L/$log.log")
    w=$(rg -c -i '(warning|error):|undefined!' "$L/$log.log" || true)
    echo "$log: modpost_invocations=$n warnings_or_errors=${w:-0}"
    [ "$n" = 1 ] && [ -z "$w" ] || fail "$log modpost/warnings"
  done
  kmagic=$(python3 -c "import runpy;g=runpy.run_path('$B/tools/offline-gate.py');print(g['builtin_param_prefixes']('$B/kernel/vmlinux')[2])")
  [ "$kmagic" = '5.15.197-o-g5f6c469e916c-dirty SMP preempt mod_unload modversions aarch64' ] || fail "kernel vermagic $kmagic"
  echo "kernel_vermagic=$kmagic"
  echo "kernel Module.symvers of_node_name_eq: $(rg -w 'of_node_name_eq' "$B/kernel/Module.symvers" | tr '\t' ' ')"
  rg -qw '^0x34f46cda\s+of_node_name_eq\s+vmlinux' "$B/kernel/Module.symvers" || fail "of_node_name_eq symvers"
  for m in "$drm" "$dispcc"; do
    b=$(basename "$m")
    echo "== $b sha256=$(sha256sum "$m" | cut -d' ' -f1)"
    modinfo "$m" | sed "s|$R/||"
    vm=$(modinfo -F vermagic "$m")
    [ "${vm#* }" = "${kmagic#* }" ] || fail "$b vermagic flags"
    echo "vermagic_flags_match_kernel=yes module_release=${vm%% *} kernel_release=${kmagic%% *}"
    "$LLVM/llvm-readelf" -SW "$m" | rg '\.gnu\.linkonce\.this_module' | sed 's/^ */section: /'
    "$LLVM/llvm-readelf" -sW "$m" | rg ' __this_module$' | sed 's/^ */symbol: /'
    tm=$(python3 -c "import runpy,sys;g=runpy.run_path('$B/tools/offline-gate.py');d=open('$m','rb').read();s=g['elf_sections'](d)['.gnu.linkonce.this_module'];print(s[5])")
    [ "$tm" = 960 ] || fail "$b this_module=$tm"
    echo "this_module_size=$tm"
    echo "module_layout_crc=$(python3 -c "import runpy;g=runpy.run_path('$B/tools/offline-gate.py');print('%#010x'%dict(g['versions'](open('$m','rb').read()))['module_layout'])")"
    echo "undefined_symbols=$("$LLVM/llvm-nm" --undefined-only "$m" | wc -l) versions=$(python3 -c "import runpy;g=runpy.run_path('$B/tools/offline-gate.py');print(len(g['versions'](open('$m','rb').read())))")"
  done
  modinfo -F parm "$drm" | rg -x 'fx3_cold_takeover:Quiesce the inherited Find X3 command route before KMS \(bool\)' || fail "parm"
  "$LLVM/llvm-nm" --undefined-only "$drm" | rg -w of_node_name_eq || fail "msm_drm does not import of_node_name_eq"
} >"$R/module-abi.txt" 2>&1 || { cat "$R/module-abi.txt"; fail "gate 3"; }
modinfo "$drm" >"$L/msm_drm.modinfo"
modinfo "$dispcc" >"$L/dispcc-sm8250.modinfo"

# ---- Gate 4: helper source guard + markers ---------------------------------
{
  grep -qx 'rc=0' <(rg -x 'rc=[0-9]+' "$L/build-helper.log") || fail "helper rc"
  if rg -v '^\+ ' "$L/build-helper.log" | rg -i 'warning|error'; then fail "helper warnings"; fi
  file "$helper" | rg -q 'ARM aarch64.*statically linked' || fail "helper not static aarch64"
  src=$R/patches/fx3-drm-test.c
  for pat in '"FX3SEL E5AO t_ms=' 'unshare\(CLONE_NEWNS\)' 'mount\("debugfs", "/fx3dbg"' \
             '"dri/0/debug/enable", 0' '"dri/0/debug/panic", 0' 'enable_back == 0 && panic_back == 0'; do
    rg -n "$pat" "$src" | sed "s|^|fx3-drm-test.c:|" || fail "helper source missing $pat"
  done
  if rg -n 'FX3SEL E5A[MN]' "$src"; then fail "stale E5AM/E5AN marker in helper"; fi
  strings "$helper" | rg 'FX3SEL E5AO|dri/0/debug/(enable|panic)|disp_cc_mdss_|dsi0_phy_pll_out_dsiclk|dsi0pll_vco_clk' | sort -u
  echo "helper_sha256=$(sha256sum "$helper" | cut -d' ' -f1)"
} >"$L/helper-gate.txt" 2>&1 || { cat "$L/helper-gate.txt"; fail "gate 4"; }
strings "$drm" | rg 'FX3SEL E5A' >"$L/msm_drm.markers.txt"
for m in boot_ctl boot_ctl_stopped boot_pll_on boot_link_dropped cold_takeover_ready cold_takeover_abort \
         intf_te_fallback 'missing tearcheck' kickoff_blocked cold_dsi_enable pps_first panel_reset \
         link_request stream_first fifo_first delayed_status; do
  rg -q "FX3SEL E5AO $m" "$L/msm_drm.markers.txt" || fail "msm_drm marker $m"
done
if rg 'FX3SEL E5AM' "$L/msm_drm.markers.txt"; then fail "stale E5AM marker in msm_drm"; fi

# ---- modules.options + initramfs spec --------------------------------------
python3 - "$R" "$B" "$base" <<'PY'
import gzip, hashlib, json, runpy, sys
from pathlib import Path
r, b, base = map(Path, sys.argv[1:])
entries = runpy.run_path(str(b / "tools/edit-initramfs.py"))["entries"]
files = {name: data for name, _, data, _ in entries(gzip.decompress(base.read_bytes()))}
key = b"lib/modules/5.15/modules.options"
assert hashlib.sha256(files[key]).hexdigest() == \
    "52228acca6224fe396a15799815234d8f22511bd639038afb9b51b4818af5f83"
append = (r / "patches/modules.options.append").read_bytes()
assert append == b"options msm_drm fx3_cold_takeover=1\n"
assert files[key].endswith(b"\n") and b"msm_drm" not in files[key]
(r / "work/modules.options").write_bytes(files[key] + append)
(r / "work/initramfs-spec.json").write_text(json.dumps({
    "replace": {
        key.decode(): str(r / "work/modules.options"),
        "lib/modules/5.15/msm_drm.ko": str(r / "src/display-drivers/msm/msm_drm.ko"),
        "lib/modules/5.15/dispcc-sm8250.ko": str(r / "src/clocks/dispcc-sm8250.ko"),
        "fx3-drm-test": str(r / "work/fx3-drm-test"),
    },
    "add_template": "fx3-early-adb",
}, indent=2) + "\n")
PY

python3 "$B/tools/edit-initramfs.py" "$base" "$ramdisk" "$R/work/initramfs-spec.json" >"$L/initramfs-edit.log"
rg -qx 'entries 94 -> 94; replaced 4, added 0' "$L/initramfs-edit.log" || fail "initramfs edit"
python3 "$PACK" "$image" "$K/Image-r47m" "$ramdisk" "$E/dtb-e5s-display.dtb" "$(cat "$CMD")" >"$L/pack.log"

# ---- Gate 5: strict newc delta ---------------------------------------------
python3 "$R/verify-members.py" "$base" "$base_img" "$image" "$B/tools" "$R" >"$R/strict-delta.txt"

# ---- Gate 6: boot v2 readback + six whole-image ABI gates ------------------
python3 "$E/scripts/verify-boot.py" "$base_img" "$K/Image-r47m" "$base" \
  "$E/dtb-e5s-display.dtb" "$CMD" "$K/r47m-sg.img" >"$L/baseline-readback.txt"
{
  python3 "$E/scripts/verify-boot.py" "$image" "$K/Image-r47m" "$ramdisk" \
    "$E/dtb-e5s-display.dtb" "$CMD" "$base_img"
  echo "verify-boot PASS"
} >"$R/payload-readback.txt"
python3 "$B/tools/offline-gate.py" "$B/kernel/vmlinux" "$B/kernel/modules.builtin" "$image" >"$R/offline-gate.txt"
rg -qx 'RESULT PASS' "$R/offline-gate.txt" || fail "offline-gate"
for g in 1 2 3 4 5 6; do rg -q "^GATE$g " "$R/offline-gate.txt" || fail "GATE$g missing"; done
rg -qx 'options msm_drm: fx3_cold_takeover=1' "$R/offline-gate.txt" || fail "option not seen by gate"
python3 "$R/verify-target-abi.py" "$base_img" "$image" "$B/tools" "$B/kernel/vmlinux" >"$L/target-abi.txt"

# ---- Gate 7: DISPCC flag-only comparison against Stage A -------------------
python3 "$R/verify-dispcc-flags.py" "$dispcc" "$C/dispcc-sm8250.ko" "$B/tools/offline-gate.py" >"$R/dispcc-comparison.txt"

# ---- Gate 9: evidence + checksums -----------------------------------------
{
  echo "# E5ap ABI evidence (text)"
  echo "## offline-gate.py (whole image)"; cat "$R/offline-gate.txt"
  echo "## target module ABI + packed dependency closure (verify-target-abi.py)"; cat "$L/target-abi.txt"
  echo "## module-abi.txt"; cat "$R/module-abi.txt"
  echo "## DISPCC delta summary"; rg 'PASS|flag changes|identical \.|modinfo identical|llvm-nm' "$R/dispcc-comparison.txt"
} >"$R/abi-evidence.txt"
{
  echo "# E5ap four-member delta manifest (E5al -> E5ap)"
  printf 'member\told_sha256\tnew_sha256\tnew_size\tsource\n'
  rg '\treplaced\t' "$R/member-readback.tsv" | awk -F'\t' '{print $1"\t"$6"\t"$7"\t"$5}' | while IFS=$'\t' read -r m o n s; do
    case "$m" in
      *msm_drm.ko) src="E5t display + 0001 + 0003";;
      *dispcc-sm8250.ko) src="Stage A clocks + 0002 (7 clocks)";;
      fx3-drm-test) src="static NDK r28c build of PATCHES/fx3-drm-test.c";;
      *modules.options) src="E5al modules.options + modules.options.append";;
    esac
    printf '%s\t%s\t%s\t%s\t%s\n' "$m" "$o" "$n" "$s" "$src"
  done
} >"$R/delta-manifest.tsv"
(cd "$R" && sha256sum E5ap-cold-takeover.img work/initramfs-e5ap.cpio.gz \
   src/display-drivers/msm/msm_drm.ko src/clocks/dispcc-sm8250.ko work/fx3-drm-test \
   work/modules.options) >"$R/SHA256SUMS"
cat "$R/SHA256SUMS"
echo "PACK AND GATES PASS"
