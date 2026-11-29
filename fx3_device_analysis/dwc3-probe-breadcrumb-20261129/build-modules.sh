#!/usr/bin/env bash
set -euo pipefail
R=$(cd -- "$(dirname -- "$0")" && pwd -P)
B=/home/bruce/kernel_build/fx3_device_analysis
K=/home/bruce/kernel_build/oneplus11_a16/kernel_platform
F=$B/usb-phy-core-private-build-20261129/frozen/critical-artifacts
BASE=$B/usb-phy-core-private-build-20261129/builds/src-baseline
V=$K/msm-kernel
P=$B/iommu-cma-provider-stage-a-r1-20261129/source/kernel/peer-Module.symvers
mkdir -p "$R/logs" "$R/tmp" "$R/kernel" "$R/modules/vendor-include" "$R/out"
export TMPDIR="$R/tmp" PYTHONDONTWRITEBYTECODE=1 CCACHE_DISABLE=1
printf '%s  %s\n' \
  b728e000817dc26692a2a6f2dd69fbd8104a47e83cbbcd764f29a23dd79ea90f "$BASE/Module.symvers" \
  2fd02f997518680e6bb585bb2f04d22d438e38e14a8dda4abfac7b2225d01a1a "$BASE/.config" \
  8d05d7468729dbc47466405bed77e94f088495c974ecfc6a5ef17e21c749dfe0 "$F/vmlinux" \
  925ddca2c4bde9d8c9b1e902e74e3119194cc33036a1dfe2164204394b1512ae "$P" \
  bf3fd2209c44bf8fdb36d86e7daf541856645ee619ca4863221f24abf22b096d "$R/patch/dwc3-msm-gdsc-only.patch" \
  753558499e9c27db0253633a4ccb64ab77ce91d31cae8d74611e23388d0ed5d0 "$R/patch/dwc3-msm-probe-breadcrumb.patch" | sha256sum -c
if [ ! -e "$R/kernel/.breadcrumb-copy-complete" ]; then
  if [ -n "$(find "$R/kernel" -mindepth 1 -maxdepth 1 -print -quit 2>/dev/null)" ]; then
    echo "refusing to reuse incomplete/non-empty kernel copy: $R/kernel" >&2
    exit 2
  fi
  rsync -a --safe-links --exclude=/.git --exclude=/certs/signing_key.pem --exclude=/vmlinux "$BASE/" "$R/kernel/"
  cp "$F/vmlinux" "$R/kernel/vmlinux"
  cmp "$F/Module.symvers" "$R/kernel/Module.symvers"
  cmp "$F/include_generated_utsrelease.h" "$R/kernel/include/generated/utsrelease.h"
  touch "$R/kernel/.breadcrumb-copy-complete"
fi
# Materialize the patched source by applying the delivered patches, not by copying
# a pre-generated patched file. The breadcrumb patch is intentionally additive on
# top of the gdsc-only patch.
patch --no-backup-if-mismatch -o "$R/modules/dwc3-msm-core.gdsc.c" \
  "$V/drivers/usb/dwc3/dwc3-msm-core.c" < "$R/patch/dwc3-msm-gdsc-only.patch" \
  > "$R/logs/patch-apply.log" 2>&1
patch --no-backup-if-mismatch -o "$R/modules/dwc3-msm-core.c" \
  "$R/modules/dwc3-msm-core.gdsc.c" < "$R/patch/dwc3-msm-probe-breadcrumb.patch" \
  >> "$R/logs/patch-apply.log" 2>&1
printf '%s  %s\n' \
  1aa8c0cff678bcc12a03ec02fd6ff2d254add46e248f4f7514f330989c7b8d17 "$R/modules/dwc3-msm-core.gdsc.c" \
  a0afecf705464e0e9aea9a6192694ebbe9bafba232bf34132914b7e96338be48 "$R/modules/dwc3-msm-core.c" | sha256sum -c
cp "$V/drivers/usb/dwc3/debug_ipc.c" "$R/modules/debug_ipc.c"
cp "$V/drivers/usb/dwc3/dwc3-msm-ops.c" "$R/modules/dwc3-msm-ops.c"
cp "$V/drivers/usb/dwc3/debug-ipc.h" "$R/modules/debug-ipc.h"
for f in linux/usb/dwc3-msm.h linux/usb/redriver.h linux/soc/qcom/wcd939x-i2c.h linux/clk/qcom.h linux/ipc_logging.h; do
  test ! -e "$R/kernel/include/$f"
  install -D -m 0644 "$V/include/$f" "$R/modules/vendor-include/$f"
done
cat > "$R/modules/Kbuild" <<'EOF'
obj-m := dwc3-msm.o
dwc3-msm-y := dwc3-msm-core.o debug_ipc.o dwc3-msm-ops.o
ccflags-y := -I$(src)/vendor-include -I$(srctree)/drivers/usb/dwc3 -I$(srctree)/drivers/usb/host -DCONFIG_USB_DWC3_MSM_MODULE=1 -DCONFIG_USB_REDRIVER_MODULE=1 -DCONFIG_IPC_LOGGING_MODULE=1 -DOPLUS_FEATURE_CHG_BASIC
EOF
# Peer symbols are limited to the exact non-kernel imports used by the dist
# dwc3-msm module, keeping the versioned ABI surface explicit and auditable.
awk -F '\t' '
  $2=="ipc_log_context_create" || $2=="ipc_log_context_destroy" ||
  $2=="ipc_log_string" || $2=="qcom_clk_set_flags" ||
  $2=="usb_get_redriver_by_phandle" || $2=="usb_put_redriver" ||
  $2=="usb_redriver_gadget_pullup_enter" || $2=="usb_redriver_gadget_pullup_exit" ||
  $2=="usb_redriver_get_orientation" || $2=="usb_redriver_host_powercycle" ||
  $2=="usb_redriver_notify_connect" || $2=="usb_redriver_notify_disconnect" ||
  $2=="usb_redriver_release_lanes" { print; n++ }
  END { if (n != 13) exit 1 }' "$P" > "$R/modules/dwc3-peer.symvers"
git --no-optional-locks -C "$V" rev-parse HEAD > "$R/logs/vendor-source-revision.txt"
printf -- '-g%s\n' "$(cut -c1-12 "$R/logs/vendor-source-revision.txt")" > "$R/modules/.scmversion"
export PATH="$K/prebuilts/clang/host/linux-x86/clang-r450784e/bin:$PATH"
make -C "$R/kernel" M="$R/modules" ARCH=arm64 LLVM=1 LLVM_IAS=1 CROSS_COMPILE=aarch64-linux-gnu- KBUILD_EXTRA_SYMBOLS="$R/modules/dwc3-peer.symvers" -j6 V=1 modules 2>&1 | tee "$R/logs/kbuild.log"
cp "$R/modules/dwc3-msm.ko" "$R/out/dwc3-msm.ko"
