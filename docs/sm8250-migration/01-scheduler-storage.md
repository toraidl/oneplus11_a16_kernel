# 01 · 独立构建所需的 Oplus 调度和存储源码

2026-12-12，内核库 `topic/sm8250-build`。实现由原生 Codex 任务 `/root/sm8250_build` 完成，模型 `gpt-6-luna`，推理强度 `max`。原生任务未返回 T3 链接。

**VERIFIED** 内核提交 `1322586e50fd3ed26dec48e53692a8d5bb11ff9a`，父提交 `7231617de46aa339cba3ab2eb1c84a5aa9a4da46`。按 [BUILD.md](BUILD.md) 选集前四行导入 OnePlusOSS `46a66233a2ce0cf4a9fc61e24ccd158cecfd711f`。协调者逐一核对 Git blob，4 个 CPU 文件和 18 个 storage 文件全部一致，模式从 100755 改为 100644。差异仅有这 22 个新增文件以及两条旧仓外链接的删除。临时编译树中的 22 个文件与提交内容一致。ABI 清单链接留给第 02 笔。

**REPRODUCED** [此前独立配置失败](BUILD.md) 的两个缺失 Kconfig 已补齐。用内核提交的干净导出目录作为 src 和空的树外目录作为 out，按以下方式复核。需要将 Android Clang r450784e 的 bin 目录加入 PATH。

```bash
set -eu
kmake=(make -s -j4 -C "$src" O="$out" ARCH=arm64 LLVM=1 LLVM_IAS=1 CROSS_COMPILE=aarch64-linux-gnu-)
"${kmake[@]}" vendor/sm8250_515_defconfig
cmp "$out/.config" "$src/arch/arm64/configs/vendor/sm8250_515_defconfig"
"${kmake[@]}" mm/cont_pte_hugepage.o kernel/oplus_cpu/sched/sched_tune/ \
  drivers/soc/oplus/storage/ kernel/sched/{core,fair,rt}.o
```

**VERIFIED** 配置 SHA-256 为 `ca6e9ec878b736d0933127b86116f2dc804c1e3235f0980a613d2b48c23c8d70`。协调者检查 12 个对象均非空，具体路径和本次字节数如下。字节数仅用于记录本次运行。

```text
215376 drivers/soc/oplus/storage/common/fmonitor/oplus_file_monitor.o
425092 drivers/soc/oplus/storage/common/io_metrics/abnormal_io.o
251196 drivers/soc/oplus/storage/common/io_metrics/block_metrics.o
276032 drivers/soc/oplus/storage/common/io_metrics/f2fs_metrics.o
173760 drivers/soc/oplus/storage/common/io_metrics/io_metrics_entry.o
221592 drivers/soc/oplus/storage/common/io_metrics/procfs.o
285532 drivers/soc/oplus/storage/common/io_metrics/ufs_metrics.o
340808 kernel/oplus_cpu/sched/sched_tune/tune.o
2089828 kernel/sched/core.o
1195568 kernel/sched/fair.o
561148 kernel/sched/rt.o
880296 mm/cont_pte_hugepage.o
```

**VERIFIED** `git diff --check 7231617de 1322586e5` 返回 2。上游 fmonitor 的 Kconfig、Makefile、oplus_file_monitor.c 末尾各有一个空行，调度 Kconfig 第 197–200 行有空格后接制表符。为保持来源可核验，本笔未清理格式。主机构建有 bpf_doc.py 转义和 modpost.c const 警告。部分上游文件无独立 SPDX 头，发布前核对分发依据及本人签署。未验收完整 Image、模块 ABI 或设备功能。原 defconfig 第 817 行仍引用宿主机的符号表。
