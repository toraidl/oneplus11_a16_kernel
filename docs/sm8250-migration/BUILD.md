# 第一笔内核提交的离线验证

2026-12-12，基于本地 Git 对象，未修改内核 checkout。目标是让独立目录可以解析既有 defconfig，并编译受影响对象。仅限主机实验。

## REPRODUCED · 两处确定的构建阻断

| 临时树输入 | `vendor/sm8250_515_defconfig` 结果 |
| --- | --- |
| 仅内核 `7231617de` 的 git archive | rc 2，`init/Kconfig:874: can't open file "kernel/oplus_cpu/sched/Kconfig"` |
| 只补 CPU 目录（旧 e5 快照） | rc 2，`drivers/soc/Kconfig:26: can't open file "drivers/soc/oplus/storage/Kconfig"` |
| 继续补 storage（旧 e5 快照） | rc 0，配置逐字节一致 |
| 改用下方固定 OnePlusOSS 版本，保留原 Android 多仓目录层级 | rc 0，配置逐字节一致 |
| 独立内核目录，用下表最小选集代替原三个外链 | rc 0，配置逐字节一致，12 个对象编译成功 |

**VERIFIED** 第三个断链是 `android/abi_gki_aarch64_oplus_internal`。它和前两处一起影响独立交付，前两处已足以解释 Kconfig 失败。未证明第三个文件影响本次编译，建议另一个提交处理并独立核验 ABI 清单。

## VERIFIED · 已试过的独立目录选集

上游为本地 `oneplus11_a16` 的 OnePlusOSS/android_kernel_modules_and_devicetree_oneplus_sm8550，固定到 `46a66233a2ce0cf4a9fc61e24ccd158cecfd711f`。取 Git 对象，避免混入旧工作区生成物。选集仅针对当前配置，保留原路径和署名。发布前逐文件核对来源、许可证及随附材料。无法确认可分发的文件保持为固定版本外部依赖，并提供可复现的准备步骤。

| 上游相对路径 | 放到内核库 | 对象 ID 前缀 |
| --- | --- | --- |
| `vendor/oplus/kernel/cpu/sched/Kconfig` | `kernel/oplus_cpu/sched/Kconfig` | `e172b95e` |
| `vendor/oplus/kernel/cpu/sched/sched_tune/` | `kernel/oplus_cpu/sched/sched_tune/` | `b277d046` |
| `vendor/oplus/kernel/storage/{Kconfig,Makefile}` | `drivers/soc/oplus/storage/` | `e5283894`, `c942f424` |
| `vendor/oplus/kernel/storage/common/{fmonitor,io_metrics}/` | `drivers/soc/oplus/storage/common/` | `5b24995e`, `f6402e82` |
| `kernel_platform/oplus/config/abi_gki_aarch64_oplus_internal` | `android/abi_gki_aarch64_oplus_internal` | `ba67f184` |

## 复现命令

在记录仓库根目录用 Bash 运行。仅在新建临时目录中替换链接。约需 1.5 GiB 可用空间。保留临时目录供检查。

```bash
set -euo pipefail
d=$(mktemp -d)
echo "$d"
src="$d/common"
donor="$d/upstream"
mkdir "$src" "$donor"
git -C "$HOME/kernel_sm8250_5.15" archive 7231617de46aa339cba3ab2eb1c84a5aa9a4da46 |
  tar -xf - -C "$src"
git -C oneplus11_a16 archive 46a66233a2ce0cf4a9fc61e24ccd158cecfd711f \
  vendor/oplus/kernel/cpu/sched/{Kconfig,sched_tune} \
  vendor/oplus/kernel/storage/{Kconfig,Makefile,common/fmonitor,common/io_metrics} \
  kernel_platform/oplus/config/abi_gki_aarch64_oplus_internal |
  tar -xf - -C "$donor"
for f in kernel/oplus_cpu drivers/soc/oplus/storage android/abi_gki_aarch64_oplus_internal; do
  test -L "$src/$f"
  unlink "$src/$f"
done
mkdir -p "$src/kernel/oplus_cpu"
cp -a "$donor/vendor/oplus/kernel/cpu/sched" "$src/kernel/oplus_cpu/"
cp -a "$donor/vendor/oplus/kernel/storage" "$src/drivers/soc/oplus/"
cp "$donor/kernel_platform/oplus/config/abi_gki_aarch64_oplus_internal" "$src/android/"
export PATH="$PWD/oneplus11_a16/kernel_platform/prebuilts/clang/host/linux-x86/clang-r450784e/bin:$PATH"
kmake=(make -s -j4 -C "$src" O="$d/out" ARCH=arm64 LLVM=1 LLVM_IAS=1 CROSS_COMPILE=aarch64-linux-gnu-)
"${kmake[@]}" vendor/sm8250_515_defconfig
cmp "$d/out/.config" "$src/arch/arm64/configs/vendor/sm8250_515_defconfig"
sha256sum "$d/out/.config"
"${kmake[@]}" mm/cont_pte_hugepage.o kernel/oplus_cpu/sched/sched_tune/ \
  drivers/soc/oplus/storage/ kernel/sched/{core,fair,rt}.o
```

**VERIFIED** Android Clang r450784e 14.0.7。配置 SHA-256 为 `ca6e9ec878b736d0933127b86116f2dc804c1e3235f0980a613d2b48c23c8d70`。生成了 `tune.o`、`core.o`、`fair.o`、`rt.o`、`oplus_file_monitor.o`、`abnormal_io.o`、`block_metrics.o`、`f2fs_metrics.o`、`io_metrics_entry.o`、`procfs.o`、`ufs_metrics.o` 和 `cont_pte_hugepage.o`。主机侧有 `scripts/bpf_doc.py` 转义警告和 `scripts/mod/modpost.c:843` const 警告。未做完整 Image 链接、ABI 一致性验收、打包或实机测试。
