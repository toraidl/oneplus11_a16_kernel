# 02 · 固定 Oplus 内部 ABI 符号清单

2026-12-12，原生 Codex 任务 `/root/sm8250_build`，`gpt-6-luna`、`max`，无 T3 链接。内核分支 `topic/sm8250-build`。

**VERIFIED** 提交 `7a2308d82ca6fe71c28950dee2ae692440a9658f` 在 `1322586e5` 之上只将 `android/abi_gki_aarch64_oplus_internal` 的 120000 外链换为 100644 文件。源自 OnePlusOSS `46a66233a2ce0cf4a9fc61e24ccd158cecfd711f` 的 `kernel_platform/oplus/config/abi_gki_aarch64_oplus_internal`。协调者复核 Git blob 为 `ba67f184d334b6b1823862d9df0031e3bea2b123`，共 76 个非空唯一符号。当前工作树余下 39 个跟踪链接均可解析。该笔 diff --check 通过。

**VERIFIED** `BUILD.bazel:34`、`build.config.gki.aarch64:39,42` 选用的是 `android/abi_gki_aarch64_oplus`。本树未发现对恢复文件的直接引用。对 `build.config.gki.aarch64` 的主表和附加表 39 项（38 份不同文件）按非空符号行去重并排序，得到 8,648 行，SHA-256 为 `820d01975a373c60537c8a80ea48c24a859794360948e634619db93b07dfd02c`，逐字节匹配旧 `abi_symbollist.raw`。内部表还含 11 个上述集合之外的符号，未自动加入。

复核命令在内核工作区运行。

```bash
git diff --check 1322586e5 7a2308d82
git diff --summary 1322586e5 7a2308d82
git ls-tree 7a2308d82 android/abi_gki_aarch64_oplus_internal
git show 7a2308d82:android/abi_gki_aarch64_oplus_internal | awk 'NF {print $1}' | LC_ALL=C sort -u | wc -l
```

本笔只恢复源码输入。defconfig 第 817 行的宿主路径由后续构建改动处理。此处未对实际内核导出、模块加载或硬件行为作验收。
