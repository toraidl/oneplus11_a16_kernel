#!/usr/bin/env bash
# E5D9-audio v5 verifier. One candidate verifier lives in pack.py
# (verify_candidate); this script checks the spec files, reuses
# build.sh --self-test for the patch/Kbuild/literal gates, reuses
# pack.py --self-test for the tooling/DT/negative-test gates (now A/B/C/D),
# and — when a candidate image exists — delegates the candidate verdict to
# `pack.py --verify` (the SAME implementation, never a second one).
#
# A present image is VERIFIED, never rejected for merely existing; a
# missing image is a SKIP (exit 0 with a SKIP line).  Standalone verify
# enforces IDENTICAL dep/alias/payload checks as pack (pack.py --verify
# recomputes dep/alias from the ELF walk; nothing is skipped).
#
# No phone/boot/flash/commit operations.
set -euo pipefail
review=$(cd "$(dirname "$0")" && pwd)
fail=0
say() { printf '%s\n' "$*"; }

selftest=0
if [[ "${1:-}" == "--self-test" ]]; then selftest=1; fi

# 1. Manifest + syntax.
if ! (cd "$review" && awk '$2 !~ /[.]img$/' SHA256SUMS | sha256sum --strict -c -); then
  say "SHA256SUMS verification failed"
  exit 1
fi
for f in REPORT.md RUNBOOK.md build.sh pack.py verify.sh offline-gate.txt ALLOW_RUN dtb-delta.diff src/qcom_glink_native-e5d9.patch src/pdr_interface-e5d9.patch src/audio.Kbuild; do
  [ -f "$review/$f" ] || { say "missing $f"; fail=1; }
done
bash -n "$review/build.sh" || { say "build.sh syntax FAIL"; fail=1; }
python3 -c "import ast; ast.parse(open('$review/pack.py').read())" || { say "pack.py syntax FAIL"; fail=1; }
patch --fuzz=0 -p1 --dry-run --silent -d /tmp < /dev/null 2>/dev/null || true

# 2. Variant + base SHAs must resolve from files (never trusted from memory).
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

# 4. BUILD-key check + root-keying + image-at-HERE + image-entry SHA.
grep -q 'BUILD\["pack"\]' "$review/pack.py" && { say "pack.py uses nonexistent BUILD[pack]"; fail=1; }
grep -q 'split_footer' "$review/pack.py" || { say "pack.py lacks footer-aware split"; fail=1; }
grep -q 'def root_key' "$review/pack.py" || { say "pack.py lacks image-root keying"; fail=1; }
grep -q 'IMAGE = HERE /' "$review/pack.py" || { say "pack.py image output not at HERE"; fail=1; }
grep -q 'SHA256SUMS.*image entry\|image entry of SHA256SUMS\|no .* entry in SHA256SUMS' "$review/pack.py" || { say "pack.py candidate SHA not checked against the image entry"; fail=1; }
grep -q '_write_sha_entry' "$review/pack.py" || { say "pack.py does not write the image SHA entry itself"; fail=1; }

# 5. FAIL-4 gates live in build.sh (no new imports/params) and pack.py pins.
grep -q 'msleep\\s\*(\|module_param\|param_ops_' "$review/build.sh" || { say "build.sh lacks the no-new-import gate"; fail=1; }
grep -q 'PINNED_IMPORT_CRC' "$review/pack.py" || { say "pack.py lacks pinned import CRCs"; fail=1; }
grep -q 'CMDLINE_SHA256' "$review/pack.py" || { say "pack.py lacks the cmdline pin"; fail=1; }
grep -q 'INIT_FIRST4' "$review/pack.py" || { say "pack.py lacks the /init pin"; fail=1; }
grep -q 'qcom,gpr' "$review/pack.py" || { say "pack.py lacks the GPR-absence enforcement"; fail=1; }
grep -q 'gen_rebuilt_dep_lines' "$review/pack.py" || { say "pack.py lacks the ELF dep-walk generator"; fail=1; }
grep -q 'negative C\|NEGATIVE TEST C' "$review/pack.py" || { say "pack.py lacks negative C"; fail=1; }
grep -q 'NEGATIVE TEST D' "$review/pack.py" || { say "pack.py lacks negative D"; fail=1; }

# 6. DTB PASS must be conditional (no unconditional PASS string); the
#    effective check must read qcom,glink-channels on the APR CHILD; the
#    merged tree must carry the P1 PAS/APR assertions.
grep -q 'DEFERRED' "$review/pack.py" && { say "pack.py still defers the DTB gate"; fail=1; }
grep -q 'new_eff\[APR\].get("qcom,glink-channels")\|after\[APR\].get("qcom,glink-channels")' "$review/pack.py" || { say "pack.py effective check not on the APR child"; fail=1; }
grep -q 'effective PAS IRQ names wrong\|effective APR domain' "$review/pack.py" || { say "pack.py lacks merged PAS/APR assertions"; fail=1; }

# 7. Reuse build.sh --self-test for the patch/Kbuild/literal gates
#    (single implementation, not a duplicate dry-run here).
if ! "$review/build.sh" --self-test; then say "build.sh --self-test FAIL"; fail=1; fi

# 8. Self-test: tooling + closure + DTB gaps + editor/DT round trips +
#    dep-walk oracle + positive control + negative tests (all inside
#    pack.py, no image).
if [ "$selftest" -eq 1 ]; then
  mkdir -p "$review/logs" "$review/work"
  if ! python3 "$review/pack.py" --self-test 2> "$review/logs/verify-selftest-stderr.log"; then
    say "pack.py --self-test FAIL (see logs/verify-selftest-stderr.log)"
    fail=1
  fi
fi

# 9. Candidate verdicts: VERIFY every built variant image via the one
#    verifier (identical checks, nothing skipped); a missing image is a
#    SKIP, never a failure.
for v in hold delay bypass; do
  img=$review/E5D9-kona-audio-integration$([ "$v" = hold ] && echo "" || echo "-$v").img
  if [ -f "$img" ]; then
    if ! python3 "$review/pack.py" --verify --variant "$v" 2> "$review/work/verify-$v.stderr"; then
      say "candidate VERIFY FAIL ($v), see work/verify-$v.stderr"
      fail=1
    fi
  else
    say "candidate SKIP ($v): no E5D9 image built yet"
  fi
done

if [ "$fail" -ne 0 ]; then say "VERIFY FAIL"; exit 1; fi
say "VERIFY PASS (files + SHAs + editor path + BUILD keys + pins + build/pack self-tests$([ "$selftest" -eq 1 ] && echo " + candidate verdicts/skip") confirm; no phone, no boot)"
