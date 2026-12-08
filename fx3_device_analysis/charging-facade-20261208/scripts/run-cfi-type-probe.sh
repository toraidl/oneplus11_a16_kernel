#!/usr/bin/env bash
set -euo pipefail
here=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)
out="$here/artifacts/cfi-probe"
mkdir -p "$out"
clangbin=/home/bruce/kernel_build/oneplus11_a16/kernel_platform/prebuilts/clang/host/linux-x86/clang-r450784e/bin
"$clangbin/clang" -x c -std=c11 -O2 -flto=thin -fsanitize=cfi \
	-fvisibility=default -fuse-ld=lld \
	-o "$out/cfi_type_probe" "$here/host-test/cfi_type_probe.c"
set +e
"$out/cfi_type_probe" >/dev/null 2>&1
typed_rc=$?
"$out/cfi_type_probe" erased >"$out/erased.stderr" 2>&1
erased_rc=$?
set -e
printf 'typed_rc=%d\nerased_rc=%d\n' "$typed_rc" "$erased_rc"
if test "$typed_rc" -eq 0 && test "$erased_rc" -ne 0; then
	echo 'CFI-TYPE-PROBE CONFIRMED: exact typed call succeeds; struct-pointer-to-void-pointer erased indirect call traps'
else
	echo 'CFI-TYPE-PROBE UNEXPECTED'
	exit 1
fi
