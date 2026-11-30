#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
OUT="$ROOT/fx3_device_analysis/host-exec-gate-20261201"
PHASE="$ROOT/fx3_device_analysis/phase2-ufs-e4f-reserve5-20261130"
IMAGE="$PHASE/candidate/phase2-ufs-e4f.img"
CLANG="${CLANG:-$ROOT/oneplus11_a16/kernel_platform/prebuilts/clang/host/linux-x86/clang-r450784e/bin/clang}"
OLD_COMMIT=dacbe127b
OLD_PATH=fx3_device_analysis/phase2-ufs-e4f-reserve5-20261130/source/init_e4f.c
FLAGS=(--target=aarch64-linux-android21 -nostdlib -static -fuse-ld=lld
  -Wl,-e,_start -Wl,--build-id=none -Wl,-z,max-page-size=4096
  -fno-builtin -fno-stack-protector -fno-pic -fno-PIE -O2)

mkdir -p "$OUT/inputs" "$OUT/build" "$OUT/logs"
python3 "$OUT/extract_final_wrapper.py" "$IMAGE" "$OUT/build/fixed-init.from-boot-image" \
  | tee "$OUT/logs/extract-final-wrapper.log"
git -C "$ROOT" show "$OLD_COMMIT:$OLD_PATH" > "$OUT/inputs/init_e4f-old.c"
"$CLANG" "${FLAGS[@]}" "$OUT/inputs/init_e4f-old.c" -o "$OUT/build/old-init"
"$CLANG" "${FLAGS[@]}" "$OUT/src/fake_stock_init.c" -o "$OUT/build/fake-init.stock"
"$CLANG" "${FLAGS[@]}" "$OUT/src/boot_init.c" -o "$OUT/build/boot-init"
gcc -O2 -Wall -Wextra -Werror "$OUT/src/seccomp_exec.c" -o "$OUT/build/seccomp_exec"

for kind in fixed red; do
  if [[ "$kind" == fixed ]]; then wrapper="$OUT/build/fixed-init.from-boot-image"; else wrapper="$OUT/build/old-init"; fi
  if [[ "$kind" == fixed ]]; then prefix=fixed; else prefix=red; fi
  for mode in open closed partial; do
    python3 "$OUT/build_initramfs.py" --wrapper "$wrapper" \
      --fake-stock "$OUT/build/fake-init.stock" --boot-init "$OUT/build/boot-init" \
      --fd-mode "$mode" --kmsg regular \
      --output "$OUT/build/$prefix-$mode.cpio.gz" > "$OUT/logs/$prefix-$mode-build.json"
  done
done
for kind in fixed; do
  for km in absent unopenable; do
    python3 "$OUT/build_initramfs.py" --wrapper "$OUT/build/fixed-init.from-boot-image" \
      --fake-stock "$OUT/build/fake-init.stock" --boot-init "$OUT/build/boot-init" \
      --fd-mode open --kmsg "$km" --output "$OUT/build/fixed-kmsg-$km.cpio.gz" \
      > "$OUT/logs/fixed-kmsg-$km-build.json"
  done
done
for ack in delay drop hold-fcntl eintr dup3 clock-hold; do
  python3 "$OUT/build_initramfs.py" --wrapper "$OUT/build/fixed-init.from-boot-image" \
    --fake-stock "$OUT/build/fake-init.stock" --boot-init "$OUT/build/boot-init" \
    --fd-mode open --kmsg regular --ack-mode "$ack" \
    --output "$OUT/build/fixed-ack-$ack.cpio.gz" \
    > "$OUT/logs/fixed-ack-$ack-build.json"
done
python3 "$OUT/build_initramfs.py" --wrapper "$OUT/build/fixed-init.from-boot-image" \
  --fake-stock "$OUT/build/fake-init.stock" --boot-init "$OUT/build/boot-init" \
  --fd-mode open --kmsg regular --null unopenable \
  --output "$OUT/build/fixed-null-unopenable.cpio.gz" \
  > "$OUT/logs/fixed-null-unopenable-build.json"

{
  sha256sum "$IMAGE" "$OUT/build/fixed-init.from-boot-image" "$OUT/build/old-init" \
    "$OUT/build/fake-init.stock" "$OUT/build/boot-init" "$OUT/build/seccomp_exec"
  stat -c '%n %s bytes' "$IMAGE" "$OUT/build/fixed-init.from-boot-image" \
    "$OUT/build/old-init" "$OUT/build/fake-init.stock" "$OUT/build/boot-init" \
    "$OUT/build/seccomp_exec"
} > "$OUT/logs/prepared-hashes.txt"
cat "$OUT/logs/prepared-hashes.txt"
printf 'PREPARED_ONLY: QEMU runtime not invoked by build_gate.sh\n'
