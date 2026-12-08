#!/usr/bin/env bash
set -euo pipefail

here=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)
src=/home/bruce/kernel_build/fx3_device_analysis/review-ksu-20261205/build-v3.2.2/e5-src
out=/home/bruce/kernel_build/fx3_device_analysis/review-ksu-20261205/build-v3.2.2/out-ksu
clangbin=/home/bruce/kernel_build/oneplus11_a16/kernel_platform/prebuilts/clang/host/linux-x86/clang-r450784e/bin
scratch="$here/artifacts/module-scratch"
registry_scratch="$here/artifacts/registry-scratch"
registry_source=/home/bruce/kernel_build/fx3_device_analysis/charging-provider-registry-20261208/module

record_output_hashes() {
	sha256sum "$out/arch/arm64/boot/Image" "$out/.config" "$out/Module.symvers" \
		> "$here/evidence/input-hashes-after.txt"
}
trap record_output_hashes EXIT

{
	sha256sum "$out/arch/arm64/boot/Image" "$out/.config" "$out/Module.symvers"
	printf 'kernel_release='
	cat "$out/include/config/kernel.release"
} > "$here/evidence/input-identities.txt"
grep -q '^6f1c834c48037d43175b3632437ddc2bf80ec042d2c0438ba2fa2c5cad2247f5 ' "$here/evidence/input-identities.txt"
grep -q '^b845bd3f76719b789027cbc75c4044914adc1ed0c684841c66c52982823f6d01 ' "$here/evidence/input-identities.txt"
grep -q '^88cb4810380895c5a796989f415fb3b92b47ffbbcd042e1326de07ea73d351c3 ' "$here/evidence/input-identities.txt"
grep -q '^kernel_release=5.15.197-o-g5f6c469e916c-dirty$' "$here/evidence/input-identities.txt"

mkdir -p "$scratch" "$registry_scratch"
cp -p "$here/module/Makefile" "$here/module"/*.c "$here/module"/*.h "$scratch/"
cp -p "$here/module/oplus_gauge.c" "$here/module/oplus_gauge.h" \
	"$here/module/oplus_charger.h" "$here/module/oplus_chg_symbol.h" \
	"$here/module/oplus_vooc.h" "$here/module/oplus_debug_info.h" \
	"$here/module/oplus_pps.h" "$here/module/oplus_ufcs.h" \
	"$here/module/oplus_chg_track.h" "$scratch/"
cp -pr "$here/module/charger_ic" "$here/module/voocphy" \
	"$here/module/gauge_ic" "$here/module/include" "$scratch/"
cp -p "$registry_source/Makefile" "$registry_source/fx3_provider_registry.c" \
	"$registry_source/fx3_provider_registry.h" "$registry_scratch/"

export PATH="$clangbin:$PATH"
{
	clang --version | sed -n '1,2p'
	ld.lld --version | sed -n '1,2p'
	printf '\n+ building pinned provider registry Module.symvers for this external consumer\n'
	bwrap --ro-bind / / --dev /dev --proc /proc --tmpfs /tmp \
		--bind "$here" "$here" --setenv PATH "$PATH" \
		/usr/bin/make -C "$src" O="$out" M="$registry_scratch" \
		ARCH=arm64 LLVM=1 LLVM_IAS=1 CROSS_COMPILE=aarch64-linux-gnu- V=1 modules
	cp "$registry_scratch/Module.symvers" "$here/evidence/registry-Module.symvers"
	printf '\n+ building gauge slice with strict modpost and registry symbols\n'
	bwrap --ro-bind / / --dev /dev --proc /proc --tmpfs /tmp \
		--bind "$here" "$here" --setenv PATH "$PATH" \
		/usr/bin/make -C "$src" O="$out" M="$scratch" \
		KBUILD_EXTRA_SYMBOLS="$here/evidence/registry-Module.symvers" \
		ARCH=arm64 LLVM=1 LLVM_IAS=1 CROSS_COMPILE=aarch64-linux-gnu- V=1 modules
} > "$here/evidence/kbuild.log" 2>&1
