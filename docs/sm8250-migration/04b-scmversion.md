# 04b · 固定模块源码版本及第一阶段交付

2026-12-12 · 内核 `topic/sm8250-build@dd188296c800f027f202da8aadba70d02dd116bc`。原生 Codex 任务 `/root/sm8250_build`，`gpt-6-luna`、`max`，无 T3 链接。

**VERIFIED** [04 的错误版本归属](04-modules.md) 已修复。在 kmsg_wb 的临时 M= 目录中按模块源码提交生成 `.scmversion`。构建时检查核心开启 CONFIG_MODULE_SCMVERSION，并验证产物的 scmversion 等于模块源码版本。未改核心 Makefile、核心 release 或 modversion 检查。

## 协调者从最终提交复跑

**VERIFIED** 复用[03b 的核心](03b-core.md)，在记录仓库的忽略目录中分别编译两机模块，再在不属于任何仓库的 /tmp 下复编 kebab。三件均报告 `scmversion=gdd188296c800`；vermagic 为 `5.15.197-o-g984d79b3c0b0 SMP preempt mod_unload modversions aarch64`，与实际核心一致。两份留档模块均用 `modprobe --show-modversions` 逐条对照核心 Module.symvers，42/42 CRC 匹配。核心产物 7/7 哈希通过。

本机仅供核验的选定文件位于 `.kernel-sources/sm8250-984d79b3c/`。模块在其 `modules/43d0122b00dc6694fc5ef21c936e9606af8f101203861915ada4a6d221ebb36a/<target>/artifacts/oplus_kmsg_wb.ko`。不包含完整 KDIR 或签名材料。

| 目标 | 归档原始模块 SHA-256 |
| --- | --- |
| findx3 | `df2f58bf3c6fcd2fe989114bbc510ce86ca42364e2b0f1c7c8ce4ed6c3cb6451` |
| kebab | `77b65647274128be199627a886d384300e1023e10833093f0d84843e95ffe184` |

**VERIFIED** 对本次三个产物的临时副本执行 `llvm-objcopy --strip-debug --remove-section=.note.gnu.build-id`，比较结果完全相同，SHA-256 为 `36998d70e88e391c177198c6ad43025e2b11e7814672e3baba556e096cec05cb`。完整文件保留调试路径和 build ID。未用处理后的副本打包。

## 从新工作区构建

在干净的内核源码库执行。以下会使用当前提交生成新核心，因此版本和 SHA 不必与本次归档一致。CLANG_PATH 需指向 Android Clang r450784e 的 bin 目录。需要保留完整 KDIR 才能继续构建模块。

```bash
set -eu
export CLANG_PATH="$HOME/kernel_build/oneplus11_a16/kernel_platform/prebuilts/clang/host/linux-x86/clang-r450784e/bin"
export KERNEL_OUT="$(mktemp -d)/out"
JOBS=10 ./build.sh core
for target in findx3 kebab; do
  OPLUS_TARGET="$target" KDIR="$KERNEL_OUT" ./build.sh modules
done
```

**边界** 本阶段只接入 kmsg_wb 外置模块。打包仍走原 donor 和 shared-ko 流程。下一批从计划 05 的设备与原厂输入身份校验开始。后续替换模块前须解决[两机旧音频与 MHI 的版本差异](03b-archive-crcs.md)。未生成手机 boot/vendor 包，未刷写、实机验收、合并或推送。
