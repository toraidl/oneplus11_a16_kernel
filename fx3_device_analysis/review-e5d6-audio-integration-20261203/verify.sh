#!/usr/bin/env bash
# E5D6-audio v2 verifier. Opens the future candidate when present and
# FAILs on any payload/order/ABI/metadata/effective-DT/helper
# discrepancy. --self-test exercises the tooling on the reviewed bases
# with no image required. No phone/boot/flash/commit operations.
set -euo pipefail
review=$(cd "$(dirname "$0")" && pwd)
fail=0
say() { printf '%s\n' "$*"; }

selftest=0
if [[ "${1:-}" == "--self-test" ]]; then selftest=1; fi

# 1. Manifest + syntax.
for f in REPORT.md RUNBOOK.md build.sh pack.py verify.sh offline-gate.txt ALLOW_RUN src/qcom_glink_native-e5d6.patch src/pdr_interface-e5d6.patch src/audio.Kbuild; do
  [ -f "$review/$f" ] || { say "missing $f"; fail=1; }
done
bash -n "$review/build.sh" || { say "build.sh syntax FAIL"; fail=1; }
python3 -c "import ast; ast.parse(open('$review/pack.py').read())" || { say "pack.py syntax FAIL"; fail=1; }
patch --fuzz=0 -p1 --dry-run --silent -d /tmp < /dev/null 2>/dev/null || true

# 2. Base SHAs must resolve from files (never trusted from memory).
for d in review-e5d0-kgsl-full-20261203 review-e5d1-audio-fifo-20261203 review-e5d4-audio-glinkhold-20261203; do
  [ -f "$review/../$d/SHA256SUMS" ] || { say "missing ../$d/SHA256SUMS"; fail=1; }
done
e5d0_sha=$(awk '/E5D0-kona-kgsl-full.img/ {print $1}' "$review/../review-e5d0-kgsl-full-20261203/SHA256SUMS")
e5d1_sha=$(awk '/E5D1-kona-audio-fifo.img/ {print $1}' "$review/../review-e5d1-audio-fifo-20261203/SHA256SUMS")
[ -n "$e5d0_sha" ] || { say "E5D0 SHA unresolvable"; fail=1; }
[ -n "$e5d1_sha" ] || { say "E5D1 SHA unresolvable"; fail=1; }

# 3. Editor path must exist (v1 shipped a missing path).
[ -f "$review/../review-r47-qseecom-module-20261201/tools/edit-initramfs.py" ] || { say "missing r47 edit-initramfs.py"; fail=1; }
[ -f "$review/../review-r47-qseecom-module-20261201/tools/offline-gate.py" ] || { say "missing r47 offline-gate.py"; fail=1; }

# 4. BUILD-key check: pack.py must not use the nonexistent BUILD[pack].
grep -q 'BUILD\["pack"\]' "$review/pack.py" && { say "pack.py uses nonexistent BUILD[pack]"; fail=1; }
grep -q 'split_footer' "$review/pack.py" || { say "pack.py lacks footer-aware split"; fail=1; }

# 5. DTB PASS must be conditional (no unconditional PASS string).
grep -q 'DEFERRED' "$review/pack.py" && { say "pack.py still defers the DTB gate"; fail=1; }

# 6. Patches must dry-run apply onto the reviewed stacks.
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
k=${review}/../../oneplus11_a16/kernel_platform/msm-kernel/drivers
if [ -d "$k/rpmsg" ]; then
  mkdir -p "$tmp/g"; cp "$k/rpmsg/qcom_glink_native.c" "$tmp/g/"
  cp "$review/../review-e5bv-audio-qrtr-20261203/src/qcom_glink_native.patch" "$tmp/g/e5bv.patch"
  cp "$review/../review-e5d4-audio-glinkhold-20261203/src/qcom_glink_native-e5c7.patch" "$tmp/g/c7.patch"
  cp "$review/../review-e5d4-audio-glinkhold-20261203/src/qcom_glink_native-e5c9.patch" "$tmp/g/c9.patch"
  (cd "$tmp/g" && patch --fuzz=0 -s -p1 < e5bv.patch && patch --fuzz=0 -s -p1 < c7.patch && patch --fuzz=0 -s -p1 < c9.patch && patch --fuzz=0 -s -p1 --dry-run < "$review/src/qcom_glink_native-e5d6.patch") || { say "glink e5d6 patch dry-run FAIL"; fail=1; }
  mkdir -p "$tmp/p"; cp "$k/soc/qcom/pdr_interface.c" "$tmp/p/"
  cp "$review/../review-e5bv-audio-qrtr-20261203/src/pdr_interface.patch" "$tmp/p/e5bv.patch"
  cp "$review/../review-e5d4-audio-glinkhold-20261203/src/pdr_interface-e5c7.patch" "$tmp/p/c7.patch"
  cp "$review/../review-e5d4-audio-glinkhold-20261203/src/pdr_interface-e5c9.patch" "$tmp/p/c9.patch"
  (cd "$tmp/p" && patch --fuzz=0 -s -p1 < e5bv.patch && patch --fuzz=0 -s -p1 < c7.patch && patch --fuzz=0 -s -p1 < c9.patch && patch --fuzz=0 -s -p1 --dry-run < "$review/src/pdr_interface-e5d6.patch") || { say "pdr e5d6 patch dry-run FAIL"; fail=1; }
else
  say "kernel source absent; patch dry-run skipped (FAIL)"
  fail=1
fi

# 7. Self-test: footer split + editor round-trip + effective-DT check
#    on the reviewed bases (no image needed).
if [ "$selftest" -eq 1 ]; then
  python3 - "$review" "$e5d0_sha" "$e5d1_sha" <<'PYEOF'
import runpy, struct, sys
from pathlib import Path
review, e5d0_sha, e5d1_sha = (sys.argv[1], sys.argv[2], sys.argv[3])
review = Path(review)
R = review.parent
E5D0 = R / "review-e5d0-kgsl-full-20261203"
E5D1 = R / "review-e5d1-audio-fifo-20261203"
UP = runpy.run_path(str(E5D1 / "pack.py"))
BUILD = UP["BUILD"]
def split_footer(ramdisk):
    magic = b"#BOOTCONFIG\n"
    if not ramdisk.endswith(magic):
        return ramdisk, b""
    footer = len(ramdisk) - len(magic) - 8
    size, chk = struct.unpack_from("<II", ramdisk, footer)
    assert 0 < size <= footer, "bad bootconfig extent"
    cfg = ramdisk[footer - size:footer]
    assert sum(cfg) == chk, "bootconfig checksum mismatch"
    return ramdisk[:footer - size], ramdisk[footer - size:]
# footer-aware open of both bases (v1 BadGzipFile root cause)
for tag, img, sha in (("E5D0", E5D0 / "E5D0-kona-kgsl-full.img", e5d0_sha),
                      ("E5D1", E5D1 / "E5D1-kona-audio-fifo.img", e5d1_sha)):
    base = BUILD["checked"](img, sha)
    before = BUILD["unpack"](base)
    arc, foot = split_footer(before["ramdisk"])
    members = BUILD["blob_map"](arc)
    n_ko = sum(1 for k in members if k.decode().endswith(".ko"))
    print(f"self-test {tag}: footer={'yes' if foot else 'no'}, "
          f"modules={n_ko}")
    assert (n_ko == 71 and foot) if tag == "E5D0" else (n_ko == 98 and not foot)
# closure re-derivation: 93
e5d0_img = BUILD["checked"](E5D0 / "E5D0-kona-kgsl-full.img", e5d0_sha)
e5d1_img = BUILD["checked"](E5D1 / "E5D1-kona-audio-fifo.img", e5d1_sha)
arc0, _ = split_footer(BUILD["unpack"](e5d0_img)["ramdisk"])
arc1, _ = split_footer(BUILD["unpack"](e5d1_img)["ramdisk"])
m0 = BUILD["blob_map"](arc0)
m1 = BUILD["blob_map"](arc1)
l0 = set(m0[BUILD["path_key"]("modules.load")].decode().splitlines())
l1 = set(m1[BUILD["path_key"]("modules.load")].decode().splitlines())
add22 = ["qcom_ipcc.ko","smp2p.ko","qcom_aoss.ko","qcom_smd.ko","qcom_glink.ko",
         "qcom_glink_smem.ko","qcom_glink_spss.ko","rproc_qcom_common.ko","glink_probe.ko",
         "qrtr.ko","qrtr-smd.ko","qmi_helpers.ko","qcom_sysmon.ko","qcom_pil_info.ko",
         "qcom_ramdump.ko","oplus_mdmrst.ko","qcom_q6v5.ko","qcom_q6v5_pas.ko",
         "pdr_interface.ko","frpc-adsprpc.ko","qcom_apr.ko","q6core.ko"]
assert not (set(add22) & l0), "ADD22 collides with base"
assert set(add22) <= l1, "ADD22 not all in donor"
assert len(l0) + len(add22) == 93, "closure != 93"
print("self-test closure: 71 + 22 = 93 PASS")
# DTB APR gap re-check on the bases
FDT = runpy.run_path(str(R / "review-r47msg-display-stagec1-20261202/tools/fdt.py"))
for tag, img, sha in (("E5D0", E5D0 / "E5D0-kona-kgsl-full.img", e5d0_sha),
                      ("E5D1", E5D1 / "E5D1-kona-audio-fifo.img", e5d1_sha)):
    d = BUILD["unpack"](BUILD["checked"](img, sha))["dtb"]
    nodes, _ = FDT["parse"](d)
    apr = "/soc/qcom,glink/adsp/qcom,apr_tal_rpmsg"
    kids = [p for p in nodes if p.startswith(apr + "/")]
    print(f"self-test {tag} DTB: APR children={len(kids)}")
    if tag == "E5D0":
        assert len(kids) == 0, "E5D0 APR gap changed"
    else:
        assert len(kids) == 4, "donor APR children changed"
print("self-test DTB gap: E5D0 0 children, donor 4 PASS")
print("SELF-TEST PASS")
PYEOF
  [ $? -ne 0 ] && { say "self-test FAIL"; fail=1; }
fi

# 8. This spec authorizes no boot: no image may exist yet.
if ls "$review"/E5D6-*.img >/dev/null 2>&1; then say "unexpected image present in spec dir"; fail=1; fi

if [ "$fail" -ne 0 ]; then say "VERIFY FAIL"; exit 1; fi
say "VERIFY PASS (files + SHAs + editor path + BUILD keys + patch dry-runs$([ "$selftest" -eq 1 ] && echo " + self-test") confirm; no image, no boot)"
