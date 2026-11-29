#!/bin/sh
# Reviewable reproduction recipe for the private bounded builds. Not executed by this name in this form;
# the exact executed per-build wrapper is scripts/build-kernel.sh and logs are in logs/.
set -eu
TASK=/home/bruce/kernel_build/fx3_device_analysis/usb-phy-core-private-build-20261129
COMMON=/home/bruce/kernel_build/oneplus11_a16/kernel_platform/common
GITDIR=/home/bruce/kernel_build/oneplus11_a16/.repo/projects/kernel_platform/common.git
# Expected source inputs pinned by evidence/private-source-key-hashes.txt; verify before copying.
sha256sum -c "$TASK/evidence/private-source-key-hashes.txt"
test ! -e "$TASK/builds/src-baseline"
test ! -e "$TASK/builds/src-patched"
mkdir -p "$TASK/builds/src-baseline"
(cd "$COMMON" && GIT_OPTIONAL_LOCKS=0 git ls-files -z) > "$TASK/evidence/source-files.nul"
printf '%s\0' arch/arm64/configs/consolidate_defconfig >> "$TASK/evidence/source-files.nul"
(cd "$COMMON" && tar --null --no-recursion -T "$TASK/evidence/source-files.nul" -cf -) | tar -C "$TASK/builds/src-baseline" -xf -
ln -s "$GITDIR" "$TASK/builds/src-baseline/.git"
cp -a "$TASK/builds/src-baseline" "$TASK/builds/src-patched"
# Repair only private relative symlink resolution as documented in evidence/private-symlink-resolution.txt.
for tree in src-baseline src-patched; do
  S="$TASK/builds/$tree"
  rm -f "$S/kernel/oplus_cpu" "$S/drivers/soc/oplus/storage" "$S/android/abi_gki_aarch64_oplus_internal"
  ln -s /home/bruce/kernel_build/oneplus11_a16/vendor/oplus/kernel/cpu "$S/kernel/oplus_cpu"
  ln -s /home/bruce/kernel_build/oneplus11_a16/vendor/oplus/kernel/storage "$S/drivers/soc/oplus/storage"
  ln -s /home/bruce/kernel_build/oneplus11_a16/kernel_platform/oplus/config/abi_gki_aarch64_oplus_internal "$S/android/abi_gki_aarch64_oplus_internal"
done
(cd "$TASK/builds/src-patched" && patch -p1 < "$TASK/patches/0002-usb-phy-capability-aware-charger-cables.patch")
for tree in src-baseline src-patched; do
  cp "$TASK/frozen/exact-vmlinux-ikconfig.txt" "$TASK/builds/$tree/.config"
done
# Run the exact logged olddefconfig command in each tree, verify zero diff, then execute
# scripts/build-kernel.sh once per tree. Never substitute gki_defconfig or polluted common/.config.
