#!/usr/bin/env bash
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
cd "$here"
K=/tmp/e5d9-v8-kernel-out
CONFIG=/home/bruce/kernel_build/oneplus11_a16/kernel_platform/common/.config
KERNEL_SRC=/home/bruce/kernel_build/oneplus11_a16/kernel_platform/common
export PATH=/home/bruce/kernel_build/oneplus11_a16/kernel_platform/prebuilts/clang/host/linux-x86/clang-r450784e/bin:$PATH

bash -n providers/build.sh
bash -n tools/run-capture-validation-v27.sh
python3 -c "import ast; ast.parse(open('pack-combined-v28.py').read())"
python3 -c "import ast; ast.parse(open('tools/check-capture-validation-v27.py').read())"
[[ $(find ko -maxdepth 1 -name '*.ko' | wc -l) -eq 33 ]]
rg -q '^CONFIG_KPROBES=y$' "$CONFIG"
rg -q '^CONFIG_KPROBE_EVENTS=y$' "$CONFIG"
rg -q '^CONFIG_KALLSYMS_ALL=y$' "$CONFIG"
nm -n "$K/vmlinux" | rg ' T device_add$' >/dev/null
nm -n "$K/vmlinux" | rg ' t really_probe$' >/dev/null
nm -n "$K/vmlinux" | rg ' T pinctrl_bind_pins$' >/dev/null
rg -q 'register_kretprobe.*EXPORT_SYMBOL_GPL' "$K/Module.symvers"
rg -q 'pinctrl_bind_pins\(dev\)' "$KERNEL_SRC/drivers/base/dd.c"
rg -q 'call_driver_probe\(dev, drv\)' "$KERNEL_SRC/drivers/base/dd.c"
rg -q 'CONFIG_KPROBES=y' kprobe-config-proof.txt
rg -q 'really_probe' kprobe-config-proof.txt
rg -q 'device_add' kprobe-config-proof.txt
rg -q 'pinctrl_bind_pins' kprobe-config-proof.txt

! rg -q 'ERROR: modpost|undefined!' build-modules-v28.log build-modules-three-v28.log build-observer-v28.log
rg -q 'MODPOST .*Module.symvers' build-modules-v28.log
rg -q 'MODPOST .*Module.symvers' build-observer-v28.log
for f in ko/*.ko; do
  [[ $(modinfo -F vermagic "$f") == '5.15.197-o-g5f6c469e916c-dirty SMP preempt mod_unload modversions aarch64' ]]
done
[[ -z $(modinfo -F depends ko/fx3e5d8_observer.ko) ]]
rg -q 'probe_entry\(%pOFn\)' work/source/asoc/codecs/msm-cdc-pinctrl.c
python3 - <<'PY'
import re
from pathlib import Path

source = Path("work/source/asoc/codecs/msm-cdc-pinctrl.c").read_text()
expected = {
    "probe_entry", "after_alloc", "before_pinctrl_get", "after_pinctrl_get",
    "after_lookup_active", "after_lookup_sleep", "after_lookup_alt_active",
    "before_select_sleep", "after_select_sleep", "after_chip_wakeup_block",
    "after_tlmm_block", "after_rst_block", "probe_exit_rc",
}
actual = set(re.findall(r'"FX3E5D8 ([A-Za-z0-9_]+)', source))
assert actual == expected, f"probe marker tags differ: {actual ^ expected}"
ordered = (
    '"FX3E5D8 after_alloc',
    '"FX3E5D8 before_pinctrl_get',
    '"FX3E5D8 after_pinctrl_get(value)=',
    '"FX3E5D8 after_lookup_active(value)=',
    '"FX3E5D8 after_lookup_sleep(value)=',
    '"FX3E5D8 after_lookup_alt_active(value)=',
    '"FX3E5D8 before_select_sleep',
    '"FX3E5D8 after_select_sleep rc=',
    '"FX3E5D8 after_chip_wakeup_block',
    '"FX3E5D8 after_tlmm_block',
    '"FX3E5D8 after_rst_block',
    '"FX3E5D8 probe_exit_rc=%d\\n", 0',
)
positions = [source.index(marker) for marker in ordered]
assert positions == sorted(positions), "probe marker order changed"
entry = source.index('"FX3E5D8 probe_entry(%pOFn)')
alloc_fail = source.index('"FX3E5D8 probe_exit_rc=%d\\n", -ENOMEM')
assert entry < alloc_fail < positions[0], "allocation-failure marker branch changed"
assert positions[-1] < source.index('"FX3E5D8 probe_exit_rc=%d\\n", ret')
print("probe marker source order: PASS")
PY
rg -q 'FX3E5D8 of_create_enter name=%pOFn' work/source/dsp/q6core.c
rg -q 'FX3E5D8 of_create_exit name=%pOFn dev=%d' work/source/dsp/q6core.c
for mark in lpi_gpio_read_enter lpi_gpio_read_exit lpi_gpio_write_enter lpi_gpio_write_exit; do
  rg -q "FX3E5D8 $mark" work/source/soc/pinctrl-lpi.c
done
for mark in 'FX3E5D8 %s_enter name=%s' 'FX3E5D8 %s_exit name=%s rc=%ld' \
  kprobe_pinctrl_bind_pins kprobe_really_probe kprobe_device_add; do
  strings ko/fx3e5d8_observer.ko | rg -F "$mark" >/dev/null
done
strings ko/fx3e5d8_observer.ko | rg -F 'FX3E5D8 observer_ready' >/dev/null

bash tools/run-capture-validation-v27.sh > logs/capture-gate-v28.log 2>&1
rg -q 'CAPTURE RETENTION GATE PASS' logs/capture-gate-v28.log
rg -q 'CAPTURE VALIDATION PASS' logs/capture-gate-v28.log
python3 pack-combined-v28.py --verify > logs/verify-script-v28.log 2>&1
rg -q '^VERIFY PASS$' logs/verify-script-v28.log
rg -q 'ramdisk delta vs v2.7: exact six-member change set' logs/verify-script-v28.log
rg -q 'package module delta vs v2.7: exactly three marker-only module replacements plus the new observer' logs/verify-script-v28.log
rg -q 'CFI IDs 0xa6ff7d7aa39faa30/0xd0150f4c9621c42a present' logs/verify-script-v28.log
rg -q 'RESULT PASS' logs/offline-gate-final.log
(cd "$here/../slice-combined-v2.7" && sha256sum --strict -c SHA256SUMS) \
  > logs/v27-preservation-gate.log 2>&1
rg -q '^boot.img: OK$' logs/v27-preservation-gate.log
sha256sum --strict -c SHA256SUMS
printf '%s\n' 'VERIFY PASS (v2.8 markers, kprobes, CFI, ABI, capture retention, packed identity, offline gate, SHA256SUMS)'
