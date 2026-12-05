#!/usr/bin/env bash
# Reproduce the isolated upstream KernelSU v3.2.2 control/KSU Image builds.
# Offline only.  This script refuses to reuse an existing work directory and
# never touches .kernel-sources/e5-src, oneplus11_a16/kernel_platform/common,
# devices, adb/fastboot, or git commits.
set -euo pipefail
repo=/home/bruce/kernel_build
base=$repo/.kernel-sources/e5-src
work=$repo/fx3_device_analysis/review-ksu-20261205/build-v3.2.2
src=$work/e5-src
control=$work/out-control
out=$work/out-ksu
clangbin=$repo/oneplus11_a16/kernel_platform/prebuilts/clang/host/linux-x86/clang-r450784e/bin
pin=45910a5dff1ecf275d7f1f3d5bf774af073d915b

test ! -e "$work"
printf '%s  %s\n' \
  c64f82f99ab3632425696ecd05cb28cbe0e8937e87d3fa947ea2cbc982cca5ce "$base/arch/arm64/boot/Image" \
  ca6e9ec878b736d0933127b86116f2dc804c1e3235f0980a613d2b48c23c8d70 "$base/.config" \
  88cb4810380895c5a796989f415fb3b92b47ffbbcd042e1326de07ea73d351c3 "$base/vmlinux.symvers" | sha256sum -c -
"$base/scripts/extract-ikconfig" "$base/arch/arm64/boot/Image" > "$work.ikconfig.tmp"
cmp "$base/.config" "$work.ikconfig.tmp"
rm -f "$work.ikconfig.tmp"
sha256sum /home/bruce/kernel_build/fx3_device_analysis/exp-boot1/out/stock-boot-fdt.dtb
sha256sum /home/bruce/kernel_build/oneplus11_a16/kernel_platform/out/kona-thinlto/gki_kernel/common/abi_symbollist.raw

export PATH="$clangbin:$PATH"
clang --version
ld.lld --version
mkdir -p "$work" "$control" "$out"
cp -a --reflink=auto "$base" "$src"
make -C "$src" ARCH=arm64 LLVM=1 LLVM_IAS=1 CROSS_COMPILE=aarch64-linux-gnu- mrproper > "$work/mrproper.log" 2>&1
cp -p "$base/.scmversion" "$src/.scmversion"

git clone --no-checkout https://github.com/tiann/KernelSU.git "$src/KernelSU" > "$work/git-clone.log" 2>&1
git -C "$src/KernelSU" checkout --detach "$pin" >> "$work/git-clone.log" 2>&1
test "$(git -C "$src/KernelSU" rev-parse 'v3.2.2^{commit}')" = "$pin"
test "$(git -C "$src/KernelSU" rev-parse --is-shallow-repository)" = false
test -z "$(git -C "$src/KernelSU" status --porcelain)"
test "$(git -C "$src/KernelSU" rev-list --count HEAD)" = 2425
test ! -e "$src/drivers/kernelsu" && test ! -L "$src/drivers/kernelsu"
ln -s ../KernelSU/kernel "$src/drivers/kernelsu"
cp -p "$src/drivers/Kconfig" "$work/drivers.Kconfig.before"
cp -p "$src/drivers/Makefile" "$work/drivers.Makefile.before"
python3 - <<'PY'
from pathlib import Path
src=Path('/home/bruce/kernel_build/fx3_device_analysis/review-ksu-20261205/build-v3.2.2/e5-src')
kc=src/'drivers/Kconfig'
text=kc.read_text()
needle='source "drivers/most/Kconfig"\nendmenu\n'
if needle not in text:
    raise SystemExit('drivers/Kconfig insertion anchor not found')
kc.write_text(text.replace(needle,'source "drivers/most/Kconfig"\n\nsource "drivers/kernelsu/Kconfig"\nendmenu\n',1))
mk=src/'drivers/Makefile'
text=mk.read_text()
if not text.endswith('\n'):
    text += '\n'
mk.write_text(text + 'obj-$(CONFIG_KSU)\t\t\t+= kernelsu/\n')
PY
{
  diff -u "$work/drivers.Kconfig.before" "$src/drivers/Kconfig" || true
  diff -u "$work/drivers.Makefile.before" "$src/drivers/Makefile" || true
} | tee "$work/integration-two-file.diff"

export KBUILD_BUILD_USER=bruce KBUILD_BUILD_HOST=bruce-GEM12
export KBUILD_BUILD_VERSION=18 KBUILD_BUILD_TIMESTAMP='Sat Dec 5 11:53:06 CST 2026'
kmake=(make -C "$src" ARCH=arm64 LLVM=1 LLVM_IAS=1 CROSS_COMPILE=aarch64-linux-gnu-)
kmake_ksu=(make -C "$src" ARCH=arm64 LLVM=1 LLVM_IAS=1 CROSS_COMPILE=aarch64-linux-gnu- KCFLAGS="-I$src/drivers/kernelsu/include")
for build_out in "$control" "$out"; do
    cp "$base/.config" "$build_out/.config"
done
"$src/scripts/config" --file "$control/.config" -d KSU
"$src/scripts/config" --file "$out/.config" -e KSU -d KSU_DEBUG -d KSU_DISABLE_MANAGER -d KSU_DISABLE_POLICY
"${kmake[@]}" O="$control" olddefconfig > "$work/olddefconfig-control.log" 2>&1
"${kmake[@]}" O="$out" olddefconfig > "$work/olddefconfig-ksu.log" 2>&1
"$src/scripts/diffconfig" "$base/.config" "$control/.config" > "$work/config-base-to-control.diff" 2>&1 || true
"$src/scripts/diffconfig" "$control/.config" "$out/.config" > "$work/config-control-to-ksu.diff" 2>&1 || true
"${kmake[@]}" O="$control" -j12 Image 2>&1 | tee "$work/build-control.log"
"${kmake_ksu[@]}" O="$out" -j12 Image 2>&1 | tee "$work/build-ksu.log"

printf 'control release: '; cat "$control/include/config/kernel.release"
printf 'ksu release: '; cat "$out/include/config/kernel.release"
sha256sum "$control/arch/arm64/boot/Image" "$out/arch/arm64/boot/Image" \
  "$control/vmlinux.symvers" "$out/vmlinux.symvers"
