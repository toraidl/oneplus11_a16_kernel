#!/usr/bin/env bash
set -eu
cd -- "$(dirname -- "$0")"
D=$PWD
F=$(dirname "$D")
B=$F/review-r47-qseecom-module-20261201
S=$F/review-r47m-qseecomd-20261202
P=$(dirname "$F")/oneplus11_a16/kernel_platform
dist=$P/out/kona-thinlto/dist
peers=$D/work/peers/lib/modules/5.15
modules=(dispcc-sm8250.ko gpucc-sm8250.ko msm_kgsl.ko)
if [[ -f msm_drm.ko ]]; then modules+=(msm_drm.ko); fi

echo '=== Input hashes ==='
sha256sum "$S/Image-r47m" "$B/kernel/arch/arm64/boot/Image" "$B/kernel/vmlinux" \
  "$B/kernel/Module.symvers" work/r38/.config work/vendor-out/.config work/vendor-out/Module.symvers \
  "$S/"{qcom-scm,qseecom,sg}.ko "$peers/"{qcom-scm,qseecom,sg,clk-qcom}.ko \
  "$dist/"{clk-qcom,dispcc-sm8250,gpucc-sm8250}.ko
echo '=== ELF and Kbuild metadata ==='
for module in "${modules[@]}" "$peers/sg.ko"; do
    printf '\n%s\n' "$module"
    LC_ALL=C readelf -h "$module" | awk '/Class:|Data:|Machine:|Type:/'
    readelf -Ws "$module" | awk '$8 == "__this_module" || $8 == "__cfi_check"'
    readelf -SW "$module" | rg '__versions|\.gnu.linkonce.this_module|\.BTF'
    modinfo -F alias "$module"
done
for command in src/clocks/.{dispcc,gpucc}-sm8250.o.cmd src/graphics-kernel/.kgsl.o.cmd src/display-drivers/msm/.msm_drv.o.cmd; do
    printf '\n%s\n' "$command"
    rg -o -- '-(flto=thin|fsanitize=cfi|fsanitize-cfi-cross-dso)' "$command" | sort -u
done
echo '=== Baseline import gate ==='
rc=0
python3 gate.py "${modules[@]}" || rc=$?
echo "baseline_gate_exit=$rc"
echo '=== Reference clock modules, original vendor build ==='
ref_rc=0
python3 gate.py "$dist/"{dispcc-sm8250,gpucc-sm8250}.ko || ref_rc=$?
echo "reference_gate_exit=$ref_rc"

echo '=== Proposed provider closure for DRM and KGSL (offline comparison) ==='
extra_modules=()
for mod in llcc-qcom mem_buf_dev msm_performance qcom-dcvs mdt_loader qcom_va_minidump qcom-pmu-lib sched-walt qcom_llcc_pmu qcom-cpufreq-hw msm_dma_iommu_mapping; do
    if [[ -f "$dist/$mod.ko" ]]; then
        extra_modules+=("$dist/$mod.ko")
    else
        echo "Absent donor module: $dist/$mod.ko"
    fi
done
closure_rc=0
python3 gate.py "${modules[@]}" "${extra_modules[@]}" || closure_rc=$?
echo "closure_gate_exit=$closure_rc"
exit "$rc"
