#!/usr/bin/env bash
set -euo pipefail
R=$(cd -- "$(dirname -- "$0")" && pwd -P)
B=/home/bruce/kernel_build/fx3_device_analysis
K=/home/bruce/kernel_build/oneplus11_a16/kernel_platform
F=$B/usb-phy-core-private-build-20261129/frozen/critical-artifacts
BASE=$B/usb-phy-core-private-build-20261129/builds/src-baseline
V=$K/msm-kernel
P=$B/iommu-cma-provider-stage-a-20261129/source/kernel/peer-Module.symvers
mkdir -p "$R/logs" "$R/tmp" "$R/kernel" "$R/modules/vendor-include"
export TMPDIR="$R/tmp" PYTHONDONTWRITEBYTECODE=1 CCACHE_DISABLE=1
printf '%s  %s\n' \
  b728e000817dc26692a2a6f2dd69fbd8104a47e83cbbcd764f29a23dd79ea90f "$BASE/Module.symvers" \
  2fd02f997518680e6bb585bb2f04d22d438e38e14a8dda4abfac7b2225d01a1a "$BASE/.config" \
  8d05d7468729dbc47466405bed77e94f088495c974ecfc6a5ef17e21c749dfe0d "$F/vmlinux" \
  925ddca2c4bde9d8c9b1e902e74e3119194cc33036a1dfe2164204394b1512ae "$P" | sha256sum -c
rsync -a --safe-links --exclude=/.git --exclude=/certs/signing_key.pem --exclude=/vmlinux "$BASE/" "$R/kernel/"
cp --reflink=auto "$F/vmlinux" "$R/kernel/vmlinux"
cmp "$F/Module.symvers" "$R/kernel/Module.symvers"
cmp "$F/include_generated_utsrelease.h" "$R/kernel/include/generated/utsrelease.h"
for f in qcom-iommu-util.c qcom-dma-iommu-generic.c io-pgtable-fast.c dma-mapping-fast.c qcom-io-pgtable-arm.c qcom-io-pgtable-alloc.c iommu-logger.c qcom-dma-iommu-generic.h qcom-io-pgtable-alloc.h io-pgtable-arm.h iommu-logger.h; do
  cp "$V/drivers/iommu/$f" "$R/modules/$f"
done
for f in linux/dma-mapping-fast.h linux/qcom-iommu-util.h linux/qcom-io-pgtable.h linux/qcom-dma-mapping.h linux/io-pgtable-fast.h soc/qcom/secure_buffer.h; do
  test ! -e "$R/kernel/include/$f"
  install -D -m 0644 "$V/include/$f" "$R/modules/vendor-include/$f"
done
awk -F '\t' '$1=="0x398b9914" && $2=="hyp_assign_phys" && $3=="drivers/soc/qcom/secure_buffer" { print; n++ } END { if (n != 1) exit 1 }' "$P" > "$R/modules/secure-buffer.symvers"
git --no-optional-locks -C "$V" rev-parse HEAD > "$R/logs/vendor-source-revision.txt"
printf -- '-g%s\n' "$(cut -c1-12 "$R/logs/vendor-source-revision.txt")" > "$R/modules/.scmversion"
export PATH="$K/prebuilts/clang/host/linux-x86/clang-r450784e/bin:$PATH"
make -C "$R/kernel" M="$R/modules" ARCH=arm64 LLVM=1 LLVM_IAS=1 CROSS_COMPILE=aarch64-linux-gnu- KBUILD_EXTRA_SYMBOLS="$R/modules/secure-buffer.symvers" -j6 V=1 modules 2>&1 | tee "$R/logs/kbuild.log"
