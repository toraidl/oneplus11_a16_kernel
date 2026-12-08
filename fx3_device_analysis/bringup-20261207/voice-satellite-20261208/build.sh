#!/bin/sh
# Build mhi_dev_satellite.ko against the deployed upstream/GKI 5.15 MHI host.
#
# The running kernel image/modules are built from .kernel-sources/e5-src into
# .kernel-sources/e5d9-v8-kernel-out (UTS release 5.15.197-o-g5f6c469e916c).
# The deployed mhi.ko has no Module.symvers of its own, so its 31 exported
# symbol CRCs were extracted from the module binary into mhi-from-ko.symvers.
set -eu

HERE=$(cd "$(dirname "$0")" && pwd)
SRC=/home/bruce/kernel_build/.kernel-sources/e5-src
OUT=/home/bruce/kernel_build/.kernel-sources/e5d9-v8-kernel-out
SYMVERS=/tmp/opencode/mhi-from-ko.symvers
CLANG_DIR=/home/bruce/ofox_14/prebuilts/clang/host/linux-x86/clang-r450784e/bin

export PATH="$CLANG_DIR:$PATH"

make -C "$SRC" M="$HERE" O="$OUT" ARCH=arm64 LLVM=1 LLVM_IAS=1 \
	KBUILD_EXTRA_SYMBOLS="$SYMVERS" modules

modinfo "$OUT/mhi_dev_satellite.ko" | grep -E 'vermagic|depends|name'
sha256sum "$OUT/mhi_dev_satellite.ko"
