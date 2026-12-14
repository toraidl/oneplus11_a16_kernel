#!/usr/bin/env bash
set -euo pipefail

REPO=/home/bruce/kernel_build
WORK="$REPO/sm8250_ksu_lkm"
KSU_REPO="$WORK/upstream/KernelSU"
KSU_SRC="$KSU_REPO/kernel"
KSRC="$REPO/fx3_device_analysis/review-ksu-20261205/build-v3.2.2/e5-src"
KDIR_FROZEN="$REPO/fx3_device_analysis/review-ksu-20261205/build-v3.2.2/out-control"
KDIR_WORK="$WORK/kdir-control"
SYMVERS="$REPO/fx3_device_analysis/review-ksu-20261205/impl/vmlinux.symvers-control-noksu"
CLANGBIN="$REPO/oneplus11_a16/kernel_platform/prebuilts/clang/host/linux-x86/clang-r450784e/bin"
OUT="$WORK/out"

EXPECTED_SYMVERS_SHA256="88cb4810380895c5a796989f415fb3b92b47ffbbcd042e1326de07ea73d351c3"

export PATH="$CLANGBIN:$PATH"
mkdir -p "$OUT"

echo "=== [1/7] Verify frozen inputs ==="
test -d "$KDIR_FROZEN"
test -d "$KSRC"
test -f "$SYMVERS"
test -d "$KSU_SRC"

printf '%s  %s\n' "$EXPECTED_SYMVERS_SHA256" "$SYMVERS" | sha256sum -c -
test "$(git -C "$KSU_REPO" rev-parse --is-shallow-repository)" = "false"
test -z "$(git -C "$KSU_REPO" status --porcelain)"

# Snapshot frozen KDIR state (must remain completely untouched)
KDIR_BEFORE_FILE="$OUT/.kdir_state_before.txt"
KDIR_AFTER_FILE="$OUT/.kdir_state_after.txt"
find "$KDIR_FROZEN" -printf '%T@ %s %p\n' | sort > "$KDIR_BEFORE_FILE"

echo "=== [2/7] Toolchain & upstream identity ==="
clang --version | head -n 2
ld.lld --version | head -n 1
echo "KernelSU HEAD: $(git -C "$KSU_REPO" rev-parse HEAD) ($(git -C "$KSU_REPO" describe --tags --exact-match 2>/dev/null || echo detached))"
echo "KernelSU commit count: $(git -C "$KSU_REPO" rev-list --count HEAD)"
echo "Target KDIR release: $(cat "$KDIR_FROZEN/include/config/kernel.release")"

echo "=== [3/7] Materialize read-only symlink KDIR overlay + generate scripts/module.lds ==="
# out-control was built with `make Image` only, so it lacks Module.symvers and scripts/module.lds.
# Never write into frozen out-control; construct a lightweight symlink overlay in sm8250_ksu_lkm/kdir-control.
rm -rf "$KDIR_WORK"
mkdir -p "$KDIR_WORK/scripts"
shopt -s dotglob nullglob
for item in "$KDIR_FROZEN"/*; do
  base="$(basename "$item")"
  if [ "$base" = "scripts" ] || [ "$base" = "Module.symvers" ]; then
    continue
  fi
  ln -s "$item" "$KDIR_WORK/$base"
done
ln -s "$SYMVERS" "$KDIR_WORK/Module.symvers"

for sitem in "$KDIR_FROZEN/scripts"/*; do
  sbase="$(basename "$sitem")"
  if [ "$sbase" = "module.lds" ]; then
    continue
  fi
  ln -s "$sitem" "$KDIR_WORK/scripts/$sbase"
done
shopt -u dotglob nullglob

# Preprocess scripts/module.lds from e5-src using out-control's generated headers (preserves CFI .text.__cfi_check layout)
CLANG_RESOURCE_INC="$(clang -print-file-name=include)"
clang -E \
  -nostdinc -isystem "$CLANG_RESOURCE_INC" \
  -I"$KSRC/arch/arm64/include" \
  -I"$KDIR_FROZEN/arch/arm64/include/generated" \
  -I"$KSRC/include" \
  -I"$KDIR_FROZEN/include" \
  -I"$KSRC/arch/arm64/include/uapi" \
  -I"$KDIR_FROZEN/arch/arm64/include/generated/uapi" \
  -I"$KSRC/include/uapi" \
  -I"$KDIR_FROZEN/include/generated/uapi" \
  -include "$KSRC/include/linux/compiler-version.h" \
  -include "$KSRC/include/linux/kconfig.h" \
  -D__KERNEL__ --target=aarch64-linux-gnu -fintegrated-as -mlittle-endian \
  -P -Uarm64 -D__ASSEMBLY__ -DLINKER_SCRIPT \
  -o "$KDIR_WORK/scripts/module.lds" \
  "$KSRC/scripts/module.lds.S"
grep -q '\.text\.__cfi_check' "$KDIR_WORK/scripts/module.lds"
echo "Generated $KDIR_WORK/scripts/module.lds ($(wc -c < "$KDIR_WORK/scripts/module.lds") bytes, .text.__cfi_check verified)"

echo "=== [4/7] Clean previous external module artifacts (inside KSU_SRC only) ==="
make -C "$KDIR_WORK" M="$KSU_SRC" \
  ARCH=arm64 LLVM=1 LLVM_IAS=1 CROSS_COMPILE=aarch64-linux-gnu- \
  clean

echo "=== [5/7] Out-of-tree build CONFIG_KSU=m (Strict CFI + ThinLTO inherited from out-control) ==="
# Note: KBUILD_MODPOST_WARN=1 allows intentionally unexported kernel symbols that ksuinit
# resolves at early boot from /proc/kallsyms; Gate G-LKM-1 audits every symbol against System.map.
make -C "$KDIR_WORK" M="$KSU_SRC" \
  ARCH=arm64 LLVM=1 LLVM_IAS=1 CROSS_COMPILE=aarch64-linux-gnu- \
  CONFIG_KSU=m \
  KBUILD_MODPOST_WARN=1 \
  -j"$(nproc)" modules 2>&1 | tee "$OUT/build.log"

test -f "$KSU_SRC/kernelsu.ko"

echo "=== [6/7] Stage raw & debug-stripped kernelsu.ko ==="
cp -f "$KSU_SRC/kernelsu.ko" "$OUT/kernelsu.ko"
cp -f "$KSU_SRC/kernelsu.ko" "$OUT/kernelsu.stripped.ko"
llvm-strip --strip-debug "$OUT/kernelsu.stripped.ko"

(
  cd "$OUT"
  sha256sum kernelsu.ko kernelsu.stripped.ko > SHA256SUMS.ko
)
cat "$OUT/SHA256SUMS.ko"
ls -lh "$OUT/kernelsu.ko" "$OUT/kernelsu.stripped.ko"

echo "=== [7/7] Assert frozen KDIR remained unmodified ==="
find "$KDIR_FROZEN" -printf '%T@ %s %p\n' | sort > "$KDIR_AFTER_FILE"
if ! cmp -s "$KDIR_BEFORE_FILE" "$KDIR_AFTER_FILE"; then
  echo "ERROR: Frozen KDIR ($KDIR_FROZEN) was modified during build!" >&2
  diff -u "$KDIR_BEFORE_FILE" "$KDIR_AFTER_FILE" | head -n 40 >&2 || true
  exit 1
fi
rm -f "$KDIR_BEFORE_FILE" "$KDIR_AFTER_FILE"
echo "PASS: Frozen KDIR untouched."
