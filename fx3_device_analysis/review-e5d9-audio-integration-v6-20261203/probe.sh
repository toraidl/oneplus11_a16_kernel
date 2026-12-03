#!/usr/bin/env bash
# Keep failures and intermediate objects in a fresh scratch tree.
set -euo pipefail

review=$(cd -- "$(dirname -- "$0")" && pwd)
analysis=$(dirname "$review")
platform=$(dirname "$analysis")/oneplus11_a16/kernel_platform
v5=$analysis/review-e5d9-audio-integration-v5-20261203
vendor=/home/bruce/oplus_kernel_sm8250/android_kernel_modules_and_devicetree_oppo_sm8250-oppo-sm8250_u_14.0.0_oppo_find_x3/vendor

case ${1:-} in
    baseline|single-owner) mode=$1 ;;
    *) echo "usage: $0 baseline|single-owner" >&2; exit 2 ;;
esac

scratch=$(mktemp -d /tmp/e5d9-oppo-probe.XXXXXX)
out=$scratch/vendor-out
audio=$scratch/$mode
mkdir "$out"
printf 'Scratch and build log: %s\n' "$scratch"
rsync -a --exclude='/certs/' --exclude='*.pem' --exclude='*.key' --exclude='*.p12' \
    "$v5/work/dlkm-probe/vendor-out/" "$out/"
cp -a "$vendor/qcom/opensource/audio-kernel" "$audio"

cat > "$audio/Kbuild" <<'EOF'
obj-y := dsp/ dsp/codecs/ soc/ asoc/ asoc/codecs/ asoc/codecs/bolero/ asoc/codecs/wcd938x/
EOF
if [[ $mode == baseline ]]; then
    echo 'obj-y += ipc/' >> "$audio/Kbuild"
else
    cp -a "$vendor/oplus/kernel_4.19/audio" "$audio/oppo"
    echo 'obj-y += oppo/driver/ oppo/codecs/max989xx/ oppo/codecs/tfa98xx-v6/ oppo/codecs/ak4376/' \
        >> "$audio/Kbuild"
fi

export PATH="$platform/prebuilts/clang/host/linux-x86/clang-r450784e/bin:$platform/prebuilts/kernel-build-tools/linux-x86/bin:$PATH"
export LC_ALL=C
{
    (
        cd "$out"
        sha256sum -c <<'EOF'
1be9c51b559fc69d0110954ddebfc6e0996b2ea74f973a3754538c4d16212ec1  .config
b728e000817dc26692a2a6f2dd69fbd8104a47e83cbbcd764f29a23dd79ea90f  Module.symvers
EOF
    )
    sha256sum "$out/.config" "$out/Module.symvers"
    clang --version
    cat "$audio/Kbuild"
    set -x
    rc=0
    make -C "$platform/msm-kernel" O="$out" M="$audio" ARCH=arm64 LLVM=1 LLVM_IAS=1 \
        CROSS_COMPILE=aarch64-linux-gnu- MODNAME=audio AUDIO_ROOT="$audio" \
        TARGET_BUILD_VARIANT=user 'KCFLAGS=-ferror-limit=0 -DOPLUS_ARCH_EXTENDS' \
        -k -j10 --output-sync=target modules || rc=$?
    set +x
    printf 'make_exit=%s\n' "$rc"
    exit "$rc"
} > "$scratch/$mode.log" 2>&1
