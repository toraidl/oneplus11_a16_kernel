#!/usr/bin/env bash
set -euo pipefail

review=$(cd "$(dirname "$0")" && pwd)
analysis=$(dirname "$review")
workspace=$(dirname "$analysis")
platform=$workspace/oneplus11_a16/kernel_platform
kernel=$platform/msm-kernel
base=$analysis/review-e5bq-audio-pd-20261203
out=$review/work/vendor-out
audio=$review/work/audio-build
qrtr=$review/work/qrtr-build
mode=${1:---full}
case "$mode" in
    --full|--without-qrtr) ;;
    *) printf 'usage: %s [--full|--without-qrtr]\n' "$0" >&2; exit 2 ;;
esac
mkdir -p "$review/logs" "$review/modules" "$audio" "$qrtr" "$review/work/tmp"
(cd "$workspace" && sha256sum -c "$review/src/build-inputs.sha256")
if [[ ! -d $out ]]; then
    cp -a --reflink=auto "$base/work/vendor-out" "$out"
fi
export TMPDIR="$review/work/tmp"
export PATH="$platform/prebuilts/clang/host/linux-x86/clang-r450784e/bin:$platform/prebuilts/kernel-build-tools/linux-x86/bin:$PATH"
common=(O="$out" ARCH=arm64 LLVM=1 LLVM_IAS=1 CROSS_COMPILE=aarch64-linux-gnu-)

cp "$base/work/module-build/"{adsprpc,adsprpc_rpmsg,adsprpc_compat}.c "$audio/"
cp "$kernel/drivers/rpmsg/"qcom_glink_{native,ssr,memshare}.c "$audio/"
cp "$kernel/drivers/soc/qcom/pdr_interface.c" "$audio/"
for source in adsprpc qcom_glink_native pdr_interface; do
    patch --fuzz=0 -d "$audio" -p1 < "$review/src/$source.patch"
done
cp "$review/src/audio.Kbuild" "$audio/Kbuild"
peers=$base/work/module-build/peer.Module.symvers
awk '$3 != "qcom_glink" && $3 != "pdr_interface"' "$peers" > "$audio/peer.Module.symvers"
make -C "$kernel" "${common[@]}" M="$audio" \
    KBUILD_EXTRA_SYMBOLS="$audio/peer.Module.symvers" -j4 modules \
    2>&1 | tee "$review/logs/audio-build.log"
cp "$audio/"{qcom_glink,pdr_interface,frpc-adsprpc}.ko "$review/modules/"

if [[ $mode == --full ]]; then
    cp "$kernel/net/qrtr/"{af_qrtr,ns,smd}.c "$kernel/net/qrtr/qrtr.h" "$qrtr/"
    patch --fuzz=0 -d "$qrtr" -p1 < "$review/src/smd.patch"
    cp "$review/src/qrtr.Kbuild" "$qrtr/Kbuild"
    make -C "$kernel" "${common[@]}" M="$qrtr" KBUILD_EXTRA_SYMBOLS="$peers" -j4 modules \
        2>&1 | tee "$review/logs/qrtr-build.log"
    cp "$qrtr/"{qrtr,qrtr-smd}.ko "$review/modules/"
fi

for path in .config Module.symvers include/config/kernel.release include/generated/autoconf.h; do
    cmp "$base/work/vendor-out/$path" "$out/$path"
done
