# Reproducible build record

## Kernel source and private Kbuild state

- Target driver source root: `/home/bruce/kernel_build/oneplus11_a16/kernel_platform/msm-kernel`, `drivers/iio/adc/qcom-spmi-adc5.c` SHA-256 `3ec9efdfd3237819f5e0fa3025543760d65226821a7cd01d0865e430318f1327`. It matches the already-recorded source snapshot in the existing SMB5 candidate and the exact source for the frozen Kona 5.15.197 build.
- The preexisting module from `out/kona-thinlto/dist/qcom-spmi-adc5.ko` is SHA-256 `8bebf56058c1daff65ce8c778061f44eb25308901649eb42b67e8b429fcf1365`; it exactly matches the existing candidate's original ADC5 payload. Its `vermagic` is `5.15.197-g8b939bbf6d30-dirty SMP preempt mod_unload modversions aarch64` and its module dependency is `qcom-vadc-common`.
- A complete copy of `out/kona-thinlto/msm-kernel/` (including `.config`, generated headers, scripts, Module.symvers and build output) is stored in `build/kbuild-out/`; this is the only Kbuild output used. Config has `CONFIG_QCOM_VADC_COMMON=m` and `CONFIG_QCOM_SPMI_ADC5=m`. Snapshot hashes: `.config` `1be9c51b559fc69d0110954ddebfc6e0996b2ea74f973a3754538c4d16212ec1`; generated `autoconf.h` `d7767d91f52d350b8a0932168df0b2769b62ce811bfee3abb6fb9cc60b51c4d5`; `kernel.release` `48f9e0551dea14aaf47fdbe995d374761ffb3a24c86eec46fbf7d98a515754d1`.
- The shared output Module.symvers stayed unchanged at SHA-256 `925ddca2c4bde9d8c9b1e902e74e3119194cc33036a1dfe2164204394b1512ae`; the task-private Kbuild copy has the same hash. Strict ABI audit inputs are the pinned common/kernel-first file SHA-256 `b728e000817dc26692a2a6f2dd69fbd8104a47e83cbbcd764f29a23dd79ea90f` and peer fallback SHA-256 `925ddca2c4bde9d8c9b1e902e74e3119194cc33036a1dfe2164204394b1512ae`.

## Exact reproduction commands

`build/rebuild.sh` performs these operations in order:

```sh
TASK=/home/bruce/kernel_build/fx3_device_analysis/adc5-channel-repair-20261129
KERNEL=/home/bruce/kernel_build/oneplus11_a16/kernel_platform/msm-kernel
CLANG=/home/bruce/kernel_build/oneplus11_a16/kernel_platform/prebuilts/clang/host/linux-x86/clang-r450784e/bin
PATH="$CLANG:$PATH" make -C "$KERNEL" O="$TASK/build/kbuild-out" M="$TASK/build/module" ARCH=arm64 LLVM=1 LLVM_IAS=1 modules
cp "$TASK/build/module/qcom-spmi-adc5.ko" "$TASK/source/input/additional-modules/qcom-spmi-adc5.ko"
python3 "$TASK/build/audit_channel_coverage.py"
python3 "$TASK/build/build_candidate.py" --force
python3 "$TASK/build/build_candidate.py" --provider-only --force
```

Kbuild used Android `clang-r450784e`, version `Android (8508608, based on r450784e) clang version 14.0.7` (LLVM 4c603efb0cca074e9238af8b4106c30add4418f6), ARCH=arm64, LLVM=1, LLVM_IAS=1. The init binary uses the same clang with `--target=aarch64-linux-gnu -fuse-ld=lld -nostdlib -static -fno-pie -fno-builtin -Wl,-e,_start -Wl,--build-id=none -O2`.

The final `qcom-spmi-adc5.ko` is SHA-256 `5aed3bd3ea14818e5ef3a14172c4ab6266a942ff846ee7c38bbc4d0535b977a2`, with unchanged target vermagic and `qcom-vadc-common` dependency. No helper rebuild was needed. The helper module stays byte-identical to its original dist/candidate SHA `72093a37ba2d28724211fd9fb143c577b21b70c79a1984a44bb6e7dbbb775344`.

## Frozen components and candidates

- Image `0ff4cfba48ec933b9aa5683a3ccd0240e0f1640ea1cd1c544fc261e29448de0d`.
- DTB `7a91c9a188d7b48650a00ca44aa5a1b51b41ad0728053a9ccd57de15e391ed55`.
- Cmdline `91fce6a370f0f8d4cba3a7685c3db05a90fae7554498a9d4e19c3024914b1e27`.
- Baseline CPIO `7c2d8d11ff93e2c6fb1f2d4fabfaad61871e82a37024faed661fe9f6026328f5`.
- SMB5 arm image `a822f94f7badbc7264fbed1b64d2c2110e05cb28febb40b806508d5272b87556`.
- Provider-only arm image `50c6c77de584512de89bd7d194ce3fd7df77a69f41952db63b6e5fe93c4c9069`.

Both actual CPIO module sets pass: 28 modules, 1,261 imports (1,203 kernel-first, 58 peer-only), zero CRC mismatches, zero untracked imports. Both boot-v2 readbacks are PASS. Pair comparison: 40 records, only `init` differs. Baseline-to-candidate additions and byte-identical fixed entries are detailed in `candidate-pair-audit.json`.

An initial manual make invocation used `LLVM=<absolute-bin-path>` but the Kbuild wrapper resolved the compiler as bare `clang` and returned `/bin/sh: clang: not found`. The reproducible command now prepends the pinned clang directory to PATH and uses `LLVM=1`; repeated isolated builds complete successfully. No kernel semantic or ABI blocker remains in the offline build.
