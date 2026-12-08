#!/usr/bin/env bash
set -euo pipefail

script_dir=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
here=$(cd -- "${1:-$script_dir}" && pwd)
root=$(git -C "$script_dir" rev-parse --show-toplevel)
bringup="$root/fx3_device_analysis/bringup-20261207"
kernel_src="$root/oneplus11_a16/kernel_platform/msm-kernel"
kernel_out="$root/.kernel-sources/e5d9-v8-kernel-out"
clang_bin="$root/oneplus11_a16/kernel_platform/prebuilts/clang/host/linux-x86/clang-r450784e/bin"
work=$(mktemp -d "${TMPDIR:-/tmp}/fx3-display-switch.XXXXXX")
trap 'rm -rf -- "$work"' EXIT
build_src="$work/display-drivers"

cp -a "$bringup/adfr-oplus-fix/work/ref-baseline" "$build_src"
patches=(
    "$bringup/adfr-oplus-fix/patches/0004-display-oplus-adfr-config.patch"
    "$bringup/adfr-oplus-fix/patches/0005-kona-5.15-adfr-build-and-pinctrl-fixes.patch"
    "$bringup/boot38-brightness/patches/0006-brightness-fallback.patch"
    "$bringup/boot38-brightness/patches/0007-adfr-pre-switch-dms.patch"
    "/home/bruce/kernel_build/fx3_device_analysis/bringup-20261207/display-60hz-garble/patches/0010-dms-fps-idle-and-te1-fix.patch"
    "$here/0012-s6e3hc3-resolution-switch-guard.patch"
    "$here/0014-s6e3hc3-seamless-switch.patch"
    "$bringup/display-lp1-deadlock-20261208/0001-drain-sde-event-worker-outside-rc-lock.patch"
    "$bringup/display-lp1-deadlock-20261208/0002-skip-stale-sde-idle-work-during-autorefresh.patch"
    "$here/0001-dsi-cmd-mode-no-async-soft-reset-and-throttle-underflow.patch"
    "$here/0002-dsi-fix-s6e3hc3-seamless-fallback-clk-phy-balance.patch"
    "$here/0003-dsi-propagate-dma-cmd-timeout-to-abort-cmd-set.patch"
)
for delta in "${patches[@]}"; do
    patch --batch --forward --fuzz=0 -d "$build_src" -p1 -i "$delta"
done

export PATH="$clang_bin:$PATH"
export ARCH=arm64 LLVM=1 LLVM_IAS=1 CROSS_COMPILE=aarch64-linux-gnu-
if ! make -C "$kernel_src" -j"${JOBS:-8}" V=1 M="$build_src/msm" \
    KBUILD_EXTRA_SYMBOLS="$bringup/all-exports.symvers" CONFIG_ARCH_KONA=y \
    CONFIG_CFI_CLANG=y CONFIG_LTO_CLANG_THIN=y \
    DISPLAY_ROOT="$build_src" KERNEL_SRC="$kernel_src" \
    O="$kernel_out" modules >"$here/build.log" 2>&1; then
    tail -60 "$here/build.log" >&2
    exit 1
fi

llvm-strip --strip-debug -o "$work/msm_drm.ko" "$build_src/msm/msm_drm.ko"
mv -- "$work/msm_drm.ko" "$here/msm_drm.ko"
