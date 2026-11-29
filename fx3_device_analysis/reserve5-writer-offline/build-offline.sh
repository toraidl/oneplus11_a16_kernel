#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd -- "$ROOT/../.." && pwd)"
KERNEL_SRC="$ROOT/build/kernel-source"
MODULE_SRC="$ROOT/source"
CLANG_BIN="$REPO_ROOT/oneplus11_a16/kernel_platform/prebuilts/clang/host/linux-x86/clang-r450784e/bin"
FROZEN_CONFIG="$ROOT/evidence/frozen-Image.config"
FROZEN_SYMVERS="$ROOT/evidence/frozen-image.Module.symvers"
MSM_SYMVERS="$ROOT/evidence/msm-peer.Module.symvers"
PEER_EXTRA_SYMVERS="$ROOT/evidence/msm-peer-modules-only.Module.symvers"
EXPECTED_IMAGE_SHA256=0ff4cfba48ec933b9aa5683a3ccd0240e0f1640ea1cd1c544fc261e29448de0d

for required in "$KERNEL_SRC/Makefile" "$MODULE_SRC/Makefile" "$FROZEN_CONFIG" "$FROZEN_SYMVERS" "$MSM_SYMVERS" "$CLANG_BIN/clang" "$CLANG_BIN/ld.lld"; do
	if [[ ! -e "$required" ]]; then
		echo "missing offline build input: $required" >&2
		exit 2
	fi
done

actual_image_sha256="$(sha256sum "$ROOT/evidence/frozen-Image" | cut -d' ' -f1)"
if [[ "$actual_image_sha256" != "$EXPECTED_IMAGE_SHA256" ]]; then
	echo "frozen Image hash mismatch: $actual_image_sha256" >&2
	exit 2
fi

# Refresh only the private source copy from the embedded config and its matched
# Module.symvers. No source checkout or shared output path is used by this script.
cp "$FROZEN_CONFIG" "$KERNEL_SRC/.config"
cp "$FROZEN_SYMVERS" "$KERNEL_SRC/Module.symvers"
python3 "$ROOT/build/prepare_symvers.py" \
	--kernel "$FROZEN_SYMVERS" --peer "$MSM_SYMVERS" \
	--extra-out "$PEER_EXTRA_SYMVERS" \
	--manifest-out "$ROOT/evidence/symvers-source-manifest.json"
export PATH="$CLANG_BIN:$PATH"

make -C "$KERNEL_SRC" ARCH=arm64 LLVM=1 olddefconfig
make -C "$KERNEL_SRC" ARCH=arm64 LLVM=1 syncconfig
make -C "$KERNEL_SRC" M="$MODULE_SRC" ARCH=arm64 LLVM=1 \
	KBUILD_EXTRA_SYMBOLS="$PEER_EXTRA_SYMVERS" modules
