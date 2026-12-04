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

test "$(cat "$OUT/include/config/kernel.release")" = "$EXPECTED_RELEASE"
test "$(sha256sum "$OUT/vmlinux" | cut -d' ' -f1)" = "$VMLINUX_SHA"
test "$(sha256sum "$OUT/Module.symvers" | cut -d' ' -f1)" = "$SYMVERS_SHA"
test "$(sha256sum "$OUT/.config" | cut -d' ' -f1)" = "$CONFIG_SHA"
mkdir -p "$HERE/logs" "$HERE/ko"

clean_module() {
  make -C "$OUT" M="$1" clean >/dev/null
}

for module_dir in \
  "$HERE/work/buildvariant" \
  "$HERE/work/oplusboot" \
  "$HERE/work/smem" \
  "$HERE/work/panel-event-notifier" \
  "$HERE/work/oplus-project" \
  "$HERE/work/fw-update" \
  "$HERE/work/fingerprint" \
  "$HERE/work/powerkey" \
  "$HERE/work/touchpanel-v2" \
  "$HERE/work/touchpanel-v2/touch_custom"; do
  clean_module "$module_dir"
done

build_module() {
  local log_name=$1
  shift
  make -C "$OUT" -j12 "$@" modules 2>&1 | tee "$HERE/logs/$log_name"
}

build_module buildvariant-build.log M="$HERE/work/buildvariant"
build_module oplusboot-build.log M="$HERE/work/oplusboot"
build_module smem-build.log M="$HERE/work/smem"
build_module panel-event-notifier-build.log M="$HERE/work/panel-event-notifier"

PROJECT_SYMBOLS="$HERE/work/smem/Module.symvers $HERE/work/buildvariant/Module.symvers $HERE/work/oplusboot/Module.symvers"
build_module oplus-project-build.log M="$HERE/work/oplus-project" KBUILD_EXTRA_SYMBOLS="$PROJECT_SYMBOLS"

PROJECT_FW_SYMBOLS="$PROJECT_SYMBOLS $HERE/work/oplus-project/Module.symvers"
build_module fw-update-build.log M="$HERE/work/fw-update" KBUILD_EXTRA_SYMBOLS="$PROJECT_FW_SYMBOLS"
build_module fingerprint-build.log M="$HERE/work/fingerprint" KBUILD_EXTRA_SYMBOLS="$HERE/work/panel-event-notifier/Module.symvers"
build_module powerkey-build.log M="$HERE/work/powerkey" CONFIG_INPUT_QPNP_POWER_ON=m

TOUCH_CUSTOM_SYMBOLS="$PROJECT_FW_SYMBOLS $HERE/work/fw-update/Module.symvers $HERE/work/panel-event-notifier/Module.symvers"
build_module touch-custom-build.log M="$HERE/work/touchpanel-v2/touch_custom" KBUILD_EXTRA_SYMBOLS="$TOUCH_CUSTOM_SYMBOLS"

TOUCH_SYMBOLS="$TOUCH_CUSTOM_SYMBOLS $HERE/work/touchpanel-v2/touch_custom/Module.symvers $HERE/work/fingerprint/Module.symvers $HERE/work/reference-modules/device_info.Module.symvers $HERE/work/reference-modules/boot_mode.Module.symvers"
build_module touchpanel-build.log M="$HERE/work/touchpanel-v2" KBUILD_EXTRA_SYMBOLS="$TOUCH_SYMBOLS" CONFIG_TOUCHPANEL_OPLUS=m CONFIG_TOUCHPANEL_SYNAPTICS=m CONFIG_TOUCHPANEL_SYNAPTICS_TCM_ONCELL=m

rm -f "$HERE"/ko/*.ko
cp "$HERE/work/smem/smem.ko" "$HERE/ko/"
cp "$HERE/work/buildvariant/buildvariant.ko" "$HERE/ko/"
cp "$HERE/work/oplusboot/oplusboot.ko" "$HERE/ko/"
cp "$HERE/work/oplus-project/oplus_project.ko" "$HERE/ko/"
cp "$HERE/work/fw-update/oplus_bsp_fw_update.ko" "$HERE/ko/"
cp "$HERE/work/panel-event-notifier/panel_event_notifier.ko" "$HERE/ko/"
cp "$HERE/work/fingerprint/fingerprint_spi.ko" "$HERE/ko/"
cp "$HERE/work/touchpanel-v2/touch_custom/oplus_bsp_tp_custom.ko" "$HERE/ko/"
cp "$HERE/work/touchpanel-v2/oplus_bsp_tp_comon.ko" "$HERE/ko/"
cp "$HERE/work/touchpanel-v2/Synaptics/oplus_bsp_tp_syna_comnon.ko" "$HERE/ko/"
cp "$HERE/work/touchpanel-v2/Synaptics/Syna_tcm_oncell/oplus_bsp_tp_tcm_oncell.ko" "$HERE/ko/"
cp "$HERE/work/powerkey/qpnp-power-on.ko" "$HERE/ko/"

for ko in "$HERE"/ko/*.ko; do
  test "$(modinfo -F vermagic "$ko")" = "$EXPECTED"
done
test "$(find "$HERE/ko" -maxdepth 1 -type f -name '*.ko' | wc -l)" -eq 12
test "$(sha256sum "$OUT/vmlinux" | cut -d' ' -f1)" = "$VMLINUX_SHA"
test "$(sha256sum "$OUT/Module.symvers" | cut -d' ' -f1)" = "$SYMVERS_SHA"
test "$(sha256sum "$OUT/.config" | cut -d' ' -f1)" = "$CONFIG_SHA"
sha256sum "$HERE"/ko/*.ko > "$HERE/logs/ko-sha256.txt"
printf 'BUILDS PASS: 12 modules; exact vermagic; pinned kernel outputs unchanged\n'
