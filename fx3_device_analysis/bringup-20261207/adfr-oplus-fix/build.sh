#!/usr/bin/env bash
set -euo pipefail

ROOT=/home/bruce/kernel_build
IMPL="$ROOT/fx3_device_analysis/bringup-20261207/adfr-oplus-fix"
WORK="$IMPL/work"
SOURCE_BASE="$ROOT/fx3_device_analysis/review-e5at-cold-post-on-20261202/src/display-drivers"
E5BH_PATCH="$ROOT/fx3_device_analysis/review-e5bh-display-diag-dbv-20261203/patches/0001-msm-drm-e5bh-display-diag-and-s6e3hc3-dbv.patch"
KERNEL_SRC="$ROOT/oneplus11_a16/kernel_platform/msm-kernel"
KERNEL_OUT="$ROOT/.kernel-sources/e5d9-v8-kernel-out"
CLANG_BIN="$ROOT/oneplus11_a16/kernel_platform/prebuilts/clang/host/linux-x86/clang-r450784e/bin"
EXPORTS="$ROOT/fx3_device_analysis/bringup-20261207/all-exports.symvers"
BUILD_SRC="$WORK/build-source/display-drivers"
MOD_SRC="$BUILD_SRC/msm"

mkdir -p "$WORK" "$IMPL/out" "$IMPL/patches"
rm -rf "$WORK/build-source"
mkdir -p "$WORK/build-source"
cp -a "$SOURCE_BASE" "$BUILD_SRC"

# The E5AT source snapshot contains prior build output. Remove generated files
# so every baseline and candidate object is compiled by this pinned build.
find "$BUILD_SRC" -type f \( \
  -name '*.o' -o -name '*.ko' -o -name '*.lto.o' -o -name '*.mod' -o \
  -name '*.mod.c' -o -name '*.mod.o' -o -name '*.o.symversions' -o \
  -name '*.cmd' -o -name '*.d' -o -name '*.usyms' -o \
  -name 'Module.symvers' -o -name 'modules.order' \
\) -delete

# Preserve the E5BH diagnostics, cold-takeover state and S6E3HC3 DBV fix.
sed -E \
  -e '/^diff -ruN /d' \
  -e 's#^--- /home/bruce/kernel_build/fx3_device_analysis/review-e5av-hwc-first-commit-20261202/src/display-drivers/#--- #' \
  -e 's#^\+\+\+ /home/bruce/kernel_build/fx3_device_analysis/review-e5bh-display-diag-dbv-20261203/work/display-drivers/#+++ #' \
  "$E5BH_PATCH" > "$WORK/e5bh-preserved-baseline.patch"
(cd "$BUILD_SRC" && patch --fuzz=0 -p0 < "$WORK/e5bh-preserved-baseline.patch")

export PATH="$CLANG_BIN:$PATH"
export ARCH=arm64 LLVM=1 LLVM_IAS=1 CROSS_COMPILE=aarch64-linux-gnu-

build_module() {
  local label=$1
  make -C "$KERNEL_SRC" -j8 V=1 M="$MOD_SRC" \
    KBUILD_EXTRA_SYMBOLS="$EXPORTS" CONFIG_ARCH_KONA=y \
    CONFIG_CFI_CLANG=y CONFIG_LTO_CLANG_THIN=y \
    DISPLAY_ROOT="$BUILD_SRC" KERNEL_SRC="$KERNEL_SRC" \
    O="$KERNEL_OUT" modules > "$WORK/$label-build.log" 2>&1 || {
      local rc=$?
      printf 'build_%s_rc=%s\n' "$label" "$rc" >&2
      tail -n 60 "$WORK/$label-build.log" >&2
      return "$rc"
    }
}

# Inspect the exact boot-19d module before rebuilding its source lineage.
python3 - "$ROOT" "$WORK/msm_drm.boot19-baseline.ko" <<'PY'
import gzip
import runpy
import sys
from pathlib import Path

root = Path(sys.argv[1])
out = Path(sys.argv[2])
pack = root / 'fx3_device_analysis/bringup-20261207/boot19/pack-boot19.py'
image = root / 'fx3_device_analysis/bringup-20261207/boot19/boot-integrated-19-bringup.img'
helpers = runpy.run_path(str(pack))
parts = helpers['boot_parts'](image.read_bytes())
compressed, _footer = helpers['split_footer'](parts['ramdisk'])
entries = helpers['parse_cpio'](gzip.decompress(compressed))
matches = [entry for entry in entries if entry[0] == b'lib/modules/5.15/msm_drm.ko']
if len(matches) != 1:
    raise SystemExit(f'expected one active msm_drm.ko, found {len(matches)}')
out.write_bytes(matches[0][2])
print(f'boot19_baseline_bytes={out.stat().st_size}')
PY

# Rebuild the preserved E5AT+E5BH source before applying this change set.
build_module baseline
cp "$MOD_SRC/msm_drm.ko" "$WORK/msm_drm.reproduced-baseline.ko"
cp "$MOD_SRC/Module.symvers" "$WORK/baseline.Module.symvers"
cp "$WORK/msm_drm.reproduced-baseline.ko" "$WORK/msm_drm.reproduced-baseline.stripped.ko"
llvm-strip --strip-debug "$WORK/msm_drm.reproduced-baseline.stripped.ko"

# The current running module is preserved byte-for-byte above. This build uses
# the pinned E5D9 output release, then applies the requested display changes.
(cd "$BUILD_SRC" && patch --fuzz=0 -p1 < "$IMPL/patches/0001-display-default-and-first-frame.patch")
(cd "$BUILD_SRC" && patch --fuzz=0 -p1 < "$IMPL/patches/0002-cont-splash-seamless-handoff.patch")
(cd "$BUILD_SRC" && patch --fuzz=0 -p1 < "$IMPL/patches/0003-esd-panel-dead-recovery-fix.patch")

# Enable the in-tree OPlus display/ADFR implementation and carry the kona/5.15
# build and pinctrl fixes required by this external module build.
(cd "$BUILD_SRC" && patch --fuzz=0 -p1 < "$IMPL/patches/0004-display-oplus-adfr-config.patch")
(cd "$BUILD_SRC" && patch --fuzz=0 -p1 < "$IMPL/patches/0005-kona-5.15-adfr-build-and-pinctrl-fixes.patch")

build_module candidate
cp "$MOD_SRC/msm_drm.ko" "$WORK/msm_drm.candidate-unstripped.ko"
cp "$MOD_SRC/Module.symvers" "$WORK/candidate.Module.symvers"
cp "$MOD_SRC/msm_drm.ko" "$IMPL/out/msm_drm.ko"
cp "$WORK/candidate-build.log" "$IMPL/build.log"
llvm-strip --strip-debug "$IMPL/out/msm_drm.ko"

python3 "$IMPL/verify.py"
