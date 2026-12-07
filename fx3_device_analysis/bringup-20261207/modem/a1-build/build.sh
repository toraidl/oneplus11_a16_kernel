#!/usr/bin/env bash
# FX3 SDX55M Milestone A1 out-of-tree build (qcom_esoc.ko + fx3_esoc_subsys_shim.ko).
# Host-only.  No adb, no device access.
set -euo pipefail
A=/home/bruce/kernel_build/fx3_device_analysis/bringup-20261207/modem/a1-build
E=/home/bruce/kernel_build/.kernel-sources/e5-src
O=/tmp/e5d9-v8-kernel-out
K=/home/bruce/kernel_build/fx3_device_analysis/review-ksu-20261205/build-v3.2.2/out-ksu/vmlinux.symvers
SYM=/home/bruce/kernel_build/fx3_device_analysis/bringup-20261207/all-exports.symvers
CLANG=/home/bruce/kernel_build/oneplus11_a16/kernel_platform/prebuilts/clang/host/linux-x86/clang-r450784e/bin
export PATH="$CLANG:$PATH"
VERMAGIC='5.15.197-o-g5f6c469e916c-dirty SMP preempt mod_unload modversions aarch64'
MK=(make -C "$E" O="$O" ARCH=arm64 LLVM=1 LLVM_IAS=1 CROSS_COMPILE=aarch64-linux-gnu-)

test "$(cat "$O/include/config/kernel.release")" = 5.15.197-o-g5f6c469e916c-dirty
clang --version | head -1 > "$A/logs/compiler-version.txt"
sha256sum "$K" "$SYM" "$O/Module.symvers" "$O/.config" > "$A/logs/inputs.sha256"

build() { # $1=dir $2=log  rest=extra make args
	local d=$1 log=$2; shift 2
	"${MK[@]}" M="$d" clean >/dev/null
	"${MK[@]}" M="$d" "$@" modules 2>&1 | tee "$A/logs/$log"
	! grep -E '(^|[^a-z])(warning|error):' "$A/logs/$log" | grep -v '^make' || {
		echo "build $d produced warnings/errors" >&2; exit 1; }
}

build "$A/qcom_esoc" build-qcom_esoc.log KBUILD_EXTRA_SYMBOLS="$SYM"
build "$A/fx3_esoc_subsys_shim" build-shim.log KBUILD_EXTRA_SYMBOLS="$SYM"

for ko in "$A/qcom_esoc/qcom_esoc.ko" "$A/fx3_esoc_subsys_shim/fx3_esoc_subsys_shim.ko"; do
	test "$(modinfo -F vermagic "$ko")" = "$VERMAGIC"
	modprobe --show-modversions "$ko" | grep -qE '^0x0222dd63[[:space:]]+module_layout$'
done
mkdir -p "$A/out"
cp "$A/qcom_esoc/qcom_esoc.ko" "$A/fx3_esoc_subsys_shim/fx3_esoc_subsys_shim.ko" "$A/out/"
(cd "$A/out" && sha256sum *.ko > SHA256SUMS)
cat "$A/out/SHA256SUMS"
