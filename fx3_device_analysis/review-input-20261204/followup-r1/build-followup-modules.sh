#!/usr/bin/env bash
set -euo pipefail
HERE=$(cd -- "$(dirname -- "$0")" && pwd)
ROOT=/home/bruce/kernel_build
PLATFORM="$ROOT/oneplus11_a16/kernel_platform"
OUT=/tmp/e5d9-v8-kernel-out
EXPECTED='5.15.197-o-g5f6c469e916c-dirty SMP preempt mod_unload modversions aarch64'
EXPECTED_RELEASE=${EXPECTED%% *}
VMLINUX_SHA=e301aa127094b0c4226fb79b5f3b4f2b0b53b0bcda638233e6c4f88a5c48bb92
SYMVERS_SHA=b728e000817dc26692a2a6f2dd69fbd8104a47e83cbbcd764f29a23dd79ea90f
CONFIG_SHA=e9e5fa7ba91b2a11b97036abf80f2b63a2411530a979386fa349b76e93eb8786
export PATH="$PLATFORM/prebuilts/clang/host/linux-x86/clang-r450784e/bin:$PATH"
export ARCH=arm64 LLVM=1 LLVM_IAS=1 CROSS_COMPILE=aarch64-linux-gnu-

check_pins() {
  test "$(cat "$OUT/include/config/kernel.release")" = "$EXPECTED_RELEASE"
  test "$(sha256sum "$OUT/vmlinux" | cut -d' ' -f1)" = "$VMLINUX_SHA"
  test "$(sha256sum "$OUT/Module.symvers" | cut -d' ' -f1)" = "$SYMVERS_SHA"
  test "$(sha256sum "$OUT/.config" | cut -d' ' -f1)" = "$CONFIG_SHA"
}
check_pins
mkdir -p "$HERE/logs" "$HERE/ko"
rm -f "$HERE/ko"/*.ko
cp "$HERE/../ko"/*.ko "$HERE/ko/"

PROJECT="$HERE/work/oplus-project"
GENI="$HERE/work/i2c-geni"
PROJECT_SYMBOLS="$HERE/work/closure-symvers/smem/Module.symvers:$HERE/work/closure-symvers/buildvariant/Module.symvers:$HERE/work/closure-symvers/oplusboot/Module.symvers"

make -C "$OUT" M="$PROJECT" clean >/dev/null
make -C "$OUT" M="$GENI" clean >/dev/null
make -C "$OUT" -j12 M="$PROJECT" KBUILD_EXTRA_SYMBOLS="$(printf '%s' "$PROJECT_SYMBOLS" | tr ':' ' ')" modules 2>&1 | tee "$HERE/logs/oplus-project-build.log"
make -C "$OUT" -j12 M="$GENI" modules 2>&1 | tee "$HERE/logs/i2c-qcom-geni-build.log"

cp "$PROJECT/oplus_project.ko" "$HERE/ko/oplus_project.ko"
cp "$GENI/i2c-qcom-geni.ko" "$HERE/ko/i2c-qcom-geni.ko"
modinfo -F alias "$HERE/ko/i2c-qcom-geni.ko" > "$HERE/logs/i2c-qcom-geni-aliases.txt"
grep -Fq 'qcom,i2c-geni' "$HERE/logs/i2c-qcom-geni-aliases.txt"
for ko in "$HERE"/ko/*.ko; do
  test "$(modinfo -F vermagic "$ko")" = "$EXPECTED"
done
test "$(find "$HERE/ko" -maxdepth 1 -type f -name '*.ko' | wc -l)" -eq 13
check_pins
sha256sum "$HERE"/ko/*.ko > "$HERE/logs/ko-sha256.txt"
modinfo -F vermagic "$HERE/ko/i2c-qcom-geni.ko" > "$HERE/logs/i2c-qcom-geni-vermagic.txt"
nm -u "$HERE/ko/i2c-qcom-geni.ko" > "$HERE/logs/i2c-qcom-geni-nm-u.txt"
printf 'BUILDS PASS: refreshed oplus_project and GENI I2C; 13 modules exact vermagic; pinned output hashes unchanged\n'
