#!/usr/bin/env bash
# v2.9 offline gate: widened observer only. Source files, Image, DTB, bootconfig
# and all modules other than the observer are byte-identical to v2.8.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
cd "$here"
K=/tmp/e5d9-v8-kernel-out
CONFIG=/home/bruce/kernel_build/oneplus11_a16/kernel_platform/common/.config
KERNEL_SRC=/home/bruce/kernel_build/oneplus11_a16/kernel_platform/common
VMLINUX_SHA=e301aa127094b0c4226fb79b5f3b4f2b0b53b0bcda638233e6c4f88a5c48bb92
export PATH=/home/bruce/kernel_build/oneplus11_a16/kernel_platform/prebuilts/clang/host/linux-x86/clang-r450784e/bin:$PATH

bash -n providers/build.sh
bash -n tools/run-capture-validation-v27.sh
python3 -c "import ast; ast.parse(open('pack-combined-v29.py').read())"
python3 -c "import ast; ast.parse(open('tools/check-capture-validation-v27.py').read())"
[[ $(find ko -maxdepth 1 -name '*.ko' | wc -l) -eq 33 ]]
[[ $(sha256sum "$K/vmlinux" | cut -c1-64) == "$VMLINUX_SHA" ]]
rg -q '^CONFIG_KPROBES=y$' "$CONFIG"
rg -q '^CONFIG_KPROBE_EVENTS=y$' "$CONFIG"
rg -q '^CONFIG_KALLSYMS_ALL=y$' "$CONFIG"
nm -n "$K/vmlinux" | rg ' T of_device_alloc$' >/dev/null
nm -n "$K/vmlinux" | rg ' T device_add$' >/dev/null
nm -n "$K/vmlinux" | rg ' t really_probe$' >/dev/null
nm -n "$K/vmlinux" | rg ' T pinctrl_bind_pins$' >/dev/null
rg -q 'register_kretprobe.*EXPORT_SYMBOL_GPL' "$K/Module.symvers"
rg -q 'pinctrl_bind_pins\(dev\)' "$KERNEL_SRC/drivers/base/dd.c"
rg -q 'call_driver_probe\(dev, drv\)' "$KERNEL_SRC/drivers/base/dd.c"

# Observer build must be warning-free under -Werror with zero MODPOST errors.
! rg -q 'ERROR: modpost|undefined!' logs/build-observer-v29.log
rg -q 'MODPOST .*Module.symvers' logs/build-observer-v29.log
! rg -qi 'warning' logs/build-observer-v29.log
for f in ko/*.ko; do
  [[ $(modinfo -F vermagic "$f") == '5.15.197-o-g5f6c469e916c-dirty SMP preempt mod_unload modversions aarch64' ]]
done
[[ -z $(modinfo -F depends ko/fx3e5d8_observer.ko) ]]

# Observer filter is widened to all pinctrl children; of_device_alloc is armed.
rg -q '^#define FX3_TARGET_NAME "pinctrl"$' observer/fx3e5d8_observer.c
rg -q 'FX3_KRETPROBE\("of_device_alloc", fx3_alloc_entry, fx3_alloc_return\)' observer/fx3e5d8_observer.c
rg -q 'FX3_KRETPROBE\("device_add"' observer/fx3e5d8_observer.c
rg -q 'FX3_KRETPROBE\("really_probe"' observer/fx3e5d8_observer.c
rg -q 'FX3_KRETPROBE\("pinctrl_bind_pins"' observer/fx3e5d8_observer.c
for mark in 'kprobe_of_device_alloc_enter node=%s' 'kprobe_of_device_alloc_exit node=%s dev=%s' \
  'FX3E5D8 %s_enter name=%s' 'FX3E5D8 %s_exit name=%s rc=%ld' \
  'FX3E5D8 kprobe_register_failed symbol=%s rc=%d' 'FX3E5D8 observer_ready probes=%zu filter=%s'; do
  strings ko/fx3e5d8_observer.ko | rg -F "$mark" >/dev/null
done
strings ko/fx3e5d8_observer.ko | rg -F 'kprobe_pinctrl_bind_pins' >/dev/null
strings ko/fx3e5d8_observer.ko | rg -F 'kprobe_really_probe' >/dev/null
strings ko/fx3e5d8_observer.ko | rg -F 'kprobe_device_add' >/dev/null
strings ko/fx3e5d8_observer.ko | rg -F 'kprobe_of_device_alloc' >/dev/null

# Probe, q6core and pinctrl source markers must be unchanged from v2.8.
rg -q 'probe_entry\(%pOFn\)' work/source/asoc/codecs/msm-cdc-pinctrl.c
rg -q 'FX3E5D8 of_create_enter name=%pOFn' work/source/dsp/q6core.c
rg -q 'FX3E5D8 of_create_exit name=%pOFn dev=%d' work/source/dsp/q6core.c
for mark in lpi_gpio_read_enter lpi_gpio_read_exit lpi_gpio_write_enter lpi_gpio_write_exit; do
  rg -q "FX3E5D8 $mark" work/source/soc/pinctrl-lpi.c
done
diff <(cd "$here/work/source" && find . -type f -exec sha256sum {} + | sort) \
  <(cd "$here/../slice-combined-v2.8/work/source" && find . -type f -exec sha256sum {} + | sort)
diff <(cd "$here/work/source" && find . -type l -printf "%p -> %l\n" | sort) \
  <(cd "$here/../slice-combined-v2.8/work/source" && find . -type l -printf "%p -> %l\n" | sort)
diff -q "$here/tools/edit-initramfs-v2.py" "$here/../slice-combined-v2.8/tools/edit-initramfs-v2.py" >/dev/null

bash tools/run-capture-validation-v27.sh > logs/capture-gate-v29.log 2>&1
rg -q 'CAPTURE RETENTION GATE PASS' logs/capture-gate-v29.log
rg -q 'CAPTURE VALIDATION PASS' logs/capture-gate-v29.log
python3 pack-combined-v29.py --verify > logs/verify-script-v29.log 2>&1
rg -q '^VERIFY PASS$' logs/verify-script-v29.log
rg -q 'exactly one changed member: \[b.lib/modules/5.15/fx3e5d8_observer.ko.\]' logs/verify-script-v29.log
rg -q 'Image section is 94c4cc16 \(unchanged\)' logs/verify-script-v29.log
rg -q 'DTB section is 8f5378f8 \(unchanged\)' logs/verify-script-v29.log
(cd "$here/../slice-combined-v2.8" && sha256sum --strict -c SHA256SUMS) > logs/v28-preservation-gate.log 2>&1
rg -q '^boot.img: OK$' logs/v28-preservation-gate.log
sha256sum --strict -c SHA256SUMS
printf '%s\n' 'VERIFY PASS (v2.9 widened observer, observer build, source identity to v2.8, capture retention, packed identity, SHA256SUMS)'
