#!/usr/bin/env bash
# Stage-1 camera external-module build (heavy integration).
# Spec: fx3_device_analysis/review-camera-20261204/CAMERA-STAGE1-EXEC-PLAN.md section 2.
# Offline only. Builds camera.ko and camcc-sm8250.ko against the pinned
# E5 GKI external-module tree /tmp/e5d9-v8-kernel-out (release
# 5.15.197-o-g5f6c469e916c-dirty), mirroring the E5D9 GPU producer
# invocation (A/build-modules.sh). No phone, no commits, no DT edits.
set -euo pipefail
cd -- "$(dirname -- "$0")"

WORK="$PWD"
ROOT=/home/bruce/kernel_build
PLATFORM="$ROOT/oneplus11_a16/kernel_platform"
KS="$PLATFORM/msm-kernel"
OUT=/tmp/e5d9-v8-kernel-out
CAM="$WORK/camera-kernel"
CAMCC_SRC="$WORK/camcc"

SYMVERS_ROOT="$ROOT/fx3_device_analysis/review-r47-qseecom-module-20261201"
E5BT="$ROOT/fx3_device_analysis/review-e5bt-kgsl-securefix-20261203"
PEER_SYMVERS="$SYMVERS_ROOT/qcom-scm.Module.symvers $SYMVERS_ROOT/qseecom.Module.symvers $WORK/provider-peers.symvers $E5BT/work/secure-buffer/Module.symvers"

export PATH="$PLATFORM/prebuilts/clang/host/linux-x86/clang-r450784e/bin:$PATH"
export ARCH=arm64 LLVM=1 LLVM_IAS=1 CROSS_COMPILE=aarch64-linux-gnu-

test "$(cat "$OUT/include/config/kernel.release")" = 5.15.197-o-g5f6c469e916c-dirty
case "$(sha256sum "$OUT/vmlinux" | cut -d' ' -f1)" in
  e301aa127094b0c4*) ;;
  *) echo "pinned vmlinux drift" >&2; exit 1;;
esac

echo "=== camera: generated header ==="
make -C "$CAM" cam_generated_h

echo "=== camera: external-module build ==="
make -C "$OUT" -j12 M="$CAM" CAMERA_KERNEL_ROOT="$CAM" KERNEL_ROOT="$KS" \
  MODNAME=camera CONFIG_ARCH_KONA=y BOARD_PLATFORM=kona CAMERA_KONA_E5=1 \
  KBUILD_EXTRA_SYMBOLS="$PEER_SYMVERS" modules 2>&1 | tee "$WORK/logs/camera-build.log"

test -s "$CAM/camera.ko"
test "$(wc -l < "$CAM/modules.order")" -eq 1
rg -n '(^|/)camera\.ko$' "$CAM/modules.order"
test "$(modinfo -F name "$CAM/camera.ko")" = camera
test "$(modinfo -F vermagic "$CAM/camera.ko")" = \
  '5.15.197-o-g5f6c469e916c-dirty SMP preempt mod_unload modversions aarch64'
modinfo -F depends "$CAM/camera.ko"
modprobe --show-modversions "$CAM/camera.ko" || true

echo "=== camcc: external-module build ==="
make -C "$OUT" -j12 M="$CAMCC_SRC" KERNEL_ROOT="$KS" \
  KBUILD_EXTRA_SYMBOLS="$PEER_SYMVERS" modules 2>&1 | tee "$WORK/logs/camcc-build.log"
test -s "$CAMCC_SRC/camcc-sm8250.ko"
modinfo -F alias "$CAMCC_SRC/camcc-sm8250.ko" | grep -F qcom,camcc-kona-v2
test "$(modinfo -F vermagic "$CAMCC_SRC/camcc-sm8250.ko")" = \
  "$(modinfo -F vermagic "$CAM/camera.ko")"

echo "=== staging ELFs ==="
cp "$CAM/camera.ko" "$WORK/elf/camera.ko"
cp "$CAMCC_SRC/camcc-sm8250.ko" "$WORK/elf/camcc-sm8250.ko"
sha256sum "$WORK"/elf/*.ko | tee "$WORK/elf/SHA256SUMS"

echo "BUILD-MODULES DONE"
