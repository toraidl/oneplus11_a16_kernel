#!/usr/bin/env bash
# FX3 SDX55M modem-fix out-of-tree build (host only, no device access).
# Builds the ESOC control link + the 4.19 SSR ABI shim against the pinned
# boot-27 kernel output tree.
set -euo pipefail
F=/home/bruce/kernel_build/fx3_device_analysis/bringup-20261207/modem-fix
R=/home/bruce/kernel_build
E=$R/.kernel-sources/e5-src
O=$R/.kernel-sources/e5d9-v8-kernel-out
SYM=$R/fx3_device_analysis/bringup-20261207/all-exports.symvers
CLANG=$R/oneplus11_a16/kernel_platform/prebuilts/clang/host/linux-x86/clang-r450784e/bin
export PATH="$CLANG:$PATH"
VERMAGIC='5.15.197-o-g5f6c469e916c-dirty SMP preempt mod_unload modversions aarch64'
MK=(make -C "$E" O="$O" ARCH=arm64 LLVM=1 LLVM_IAS=1 CROSS_COMPILE=aarch64-linux-gnu-)

test "$(cat "$O/include/config/kernel.release")" = 5.15.197-o-g5f6c469e916c-dirty
clang --version | head -1 > "$F/logs/compiler-version.txt"
sha256sum "$SYM" "$O/Module.symvers" "$O/vmlinux.symvers" "$O/.config" > "$F/logs/inputs.sha256"

build() { # $1=dir $2=log  rest=extra make args
	local d=$1 log=$2; shift 2
	"${MK[@]}" M="$d" clean >/dev/null
	"${MK[@]}" M="$d" "$@" modules 2>&1 | tee "$F/logs/$log"
	! grep -E '(^|[^a-z])(warning|error):' "$F/logs/$log" | grep -v '^make' || {
		echo "build $d produced warnings/errors" >&2; exit 1; }
}

build "$F/src/qcom_esoc" build-qcom_esoc.log KBUILD_EXTRA_SYMBOLS="$SYM"
build "$F/src/fx3_esoc_subsys_shim" build-fx3_esoc_subsys_shim.log KBUILD_EXTRA_SYMBOLS="$SYM"

cp "$F/src/qcom_esoc/qcom_esoc.ko" "$F/src/fx3_esoc_subsys_shim/fx3_esoc_subsys_shim.ko" "$F/out/"
for ko in "$F/out/"*.ko; do
	test "$(modinfo -F vermagic "$ko")" = "$VERMAGIC"
	modprobe --show-modversions "$ko" | grep -qE '^0x0222dd63[[:space:]]+module_layout$'
done
(cd "$F/out" && sha256sum *.ko | tee "$F/logs/out.sha256")
