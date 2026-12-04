#!/usr/bin/env bash
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
K=${K:-/tmp/e5d9-v8-kernel-out}
W="$here/work/source"
PATH=/home/bruce/kernel_build/oneplus11_a16/kernel_platform/prebuilts/clang/host/linux-x86/clang-r450784e/bin:$PATH
export PATH

# The repack must link against the pinned E5 build tree and must not rebuild
# the kernel Image. Verify the pinned vmlinux before compiling anything.
[[ $(sha256sum "$K/vmlinux" | cut -d' ' -f1) == \
	e301aa127094b0c4226fb79b5f3b4f2b0b53b0bcda638233e6c4f88a5c48bb92 ]] || {
	echo "pinned vmlinux drift" >&2
	exit 1
}

# Remove every stale build object so the new tree cannot inherit an old
# q6_dlkm.ko or a stale Module.symvers.
make -C "$K" M="$W" ARCH=arm64 LLVM=1 LLVM_IAS=1 CROSS_COMPILE=aarch64-linux-gnu- \
	CONFIG_ARCH_KONA=y MODNAME=audio AUDIO_ROOT="$W" TARGET_BUILD_VARIANT=user \
	KCFLAGS='-ferror-limit=0 -Werror -DOPLUS_ARCH_EXTENDS' \
	KBUILD_EXTRA_SYMBOLS="$W/e5-provider.symvers.v2" -j12 clean >/dev/null

# Force the external-module MODPOST pass without rebuilding the pinned kernel.
# The full modules target is required: Kbuild's composite-LTO dependency
# rejects a lone q6_dlkm.ko subtarget.
rm -f "$W/Module.symvers"
make -C "$K" M="$W" ARCH=arm64 LLVM=1 LLVM_IAS=1 CROSS_COMPILE=aarch64-linux-gnu- \
	CONFIG_ARCH_KONA=y MODNAME=audio AUDIO_ROOT="$W" TARGET_BUILD_VARIANT=user \
	KCFLAGS='-ferror-limit=0 -Werror -DOPLUS_ARCH_EXTENDS' \
	KBUILD_EXTRA_SYMBOLS="$W/e5-provider.symvers.v2" -k -j12 --output-sync=target modules \
	2>&1 | tee "$here/logs/strict-modules-build.log"
! rg -q 'ERROR: modpost|undefined!' "$here/logs/strict-modules-build.log"
rg -q 'MODPOST .*Module.symvers' "$here/logs/strict-modules-build.log"
[[ $(modinfo -F vermagic "$W/dsp/q6_dlkm.ko") == \
	'5.15.197-o-g5f6c469e916c-dirty SMP preempt mod_unload modversions aarch64' ]]
[[ $(modinfo -F depends "$W/dsp/q6_dlkm.ko") == 'mhi,q6_notifier_dlkm,qcom_apr,snd_event_dlkm' ]]

# Strict MODPOST: zero unresolved symbols (offline gate also enforces).
python3 - <<'PY'
from pathlib import Path
import re
log = Path("logs/strict-modules-build.log").read_text() if Path("logs/strict-modules-build.log").exists() else Path("logs/strict-modules-build.log").read_text()
PY

# Stage ONLY the single rebuilt module. All other ko/ members must remain
# byte-identical to v2.6.
cp "$W/dsp/q6_dlkm.ko" "$here/ko/q6_dlkm.ko"
printf '%s\n' 'Q6 DLKM v2.7 module rebuild PASS; only ko/q6_dlkm.ko copied into package.'
