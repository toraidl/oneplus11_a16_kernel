#!/usr/bin/env bash
# FX3 SDX55M modem bring-up: rebuild every module in out/ from scratch.
#
# Host-only.  No adb, no fastboot, no device access, no source edits outside
# this directory.  Uses the pinned boot-27 kernel output tree and the same
# clang/LLD (r450784e) the running Image was built with.
set -euo pipefail

F=/home/bruce/kernel_build/fx3_device_analysis/bringup-20261207/modem-fix
R=/home/bruce/kernel_build
E=$R/.kernel-sources/e5-src
O=$R/.kernel-sources/e5d9-v8-kernel-out
SYM_ALL=$R/fx3_device_analysis/bringup-20261207/all-exports.symvers
PCIE_SYM=$R/fx3_device_analysis/review-wifi-20261205/wifi-8/work/pci-msm/Module.symvers
CLANG=$R/oneplus11_a16/kernel_platform/prebuilts/clang/host/linux-x86/clang-r450784e/bin
export PATH="$CLANG:$PATH"
VERMAGIC='5.15.197-o-g5f6c469e916c-dirty SMP preempt mod_unload modversions aarch64'
MK=(make -C "$E" O="$O" ARCH=arm64 LLVM=1 LLVM_IAS=1 CROSS_COMPILE=aarch64-linux-gnu-)

mkdir -p "$F/out" "$F/logs" "$F/work/pci-generic" "$F/work/uci" "$F/work/shim/include/linux"

test "$(cat "$O/include/config/kernel.release")" = 5.15.197-o-g5f6c469e916c-dirty
clang --version | head -1 > "$F/logs/compiler-version.txt"
sha256sum "$SYM_ALL" "$O/Module.symvers" "$O/vmlinux.symvers" "$O/.config" \
	> "$F/logs/inputs.sha256"

# 0. Device-tree -> C tables (boot-27 DTB qcom,mhi@0 node)
if [ ! -s "$F/work/mhi0.dts" ]; then
	echo "missing $F/work/mhi0.dts (extract qcom,mhi@0 from the boot-27 DTB)" >&2
	exit 1
fi
python3 "$F/tools/generate_sdx55m_mhi_tables.py" "$F/work/mhi0.dts" \
	> "$F/work/sdx55m-tables.c"

# 1. ESOC control link + 4.19 SSR ABI shim (additive, no ABI change)
bash "$F/src/build.sh" | tail -3

# 2. Upstream-ABI MHI PCI controller for 17cb:0306 with the SDX55M tables
python3 "$F/tools/patch_upstream_pci_generic.py" \
	"$E/drivers/bus/mhi/host/pci_generic.c" "$F/work/sdx55m-tables.c" \
	"$F/work/pci-generic/pci_generic.c"
cat > "$F/work/pci-generic/Kbuild" <<'EOF'
obj-m += mhi_pci_generic.o
mhi_pci_generic-y := pci_generic.o
EOF
"${MK[@]}" M="$F/work/pci-generic" clean >/dev/null
"${MK[@]}" M="$F/work/pci-generic" KBUILD_EXTRA_SYMBOLS="$SYM_ALL" modules \
	2>&1 | tee "$F/logs/build-mhi_pci_generic.log"
! grep -E '(^|[^a-z])(warning|error):' "$F/logs/build-mhi_pci_generic.log" \
	| grep -v '^make'

# 3. MHI UCI ported to the upstream client ABI (SAHARA/EFS/QMI pipes)
python3 "$F/tools/patch_msm_mhi_uci.py" \
	"$R/oneplus11_a16/kernel_platform/msm-kernel/drivers/bus/mhi/devices/mhi_uci.c" \
	"$F/work/uci/mhi_uci.c"
cat > "$F/work/uci/Kbuild" <<'EOF'
obj-m += mhi_dev_uci.o
mhi_dev_uci-y := mhi_uci.o
ccflags-y += -I$(src)/../shim/include
EOF
"${MK[@]}" M="$F/work/uci" clean >/dev/null
"${MK[@]}" M="$F/work/uci" KBUILD_EXTRA_SYMBOLS="$SYM_ALL" modules \
	2>&1 | tee "$F/logs/build-mhi_dev_uci.log"
! grep -E '(^|[^a-z])(warning|error):' "$F/logs/build-mhi_dev_uci.log" | grep -v '^make'

# 4. Collect, validate, hash
cp "$F/work/pci-generic/mhi_pci_generic.ko" "$F/work/uci/mhi_dev_uci.ko" "$F/out/"
for ko in "$F/out/"*.ko; do
	test "$(modinfo -F vermagic "$ko")" = "$VERMAGIC"
done
python3 "$F/tools/validate_fix_modules.py" | tee "$F/logs/modvalidation.txt"
(cd "$F" && sha256sum MODEM_FIX_REPORT.md patches/* out/*.ko \
	tools/*.py tools/*.sh src/build.sh work/sdx55m-tables.c work/mhi0.dts \
	logs/modvalidation.txt logs/compiler-version.txt logs/inputs.sha256 \
	> /tmp/fx3-modem-fix.sums && mv /tmp/fx3-modem-fix.sums SHA256SUMS)
(cd "$F" && sha256sum -c SHA256SUMS)
