# 04 · 按核心构建和目标隔离模块

2026-12-12 · 内核分支 `topic/sm8250-build`，提交 `2fc119a0ee241ee4d6bb49b4404bac3529c7a76a`。原生 Codex 任务 `/root/sm8250_build`，`gpt-6-luna`、`max`，无 T3 链接。

**VERIFIED** 仅接入 `oplus_kmsg_wb.ko`。模块入口用 `KDIR` 指向[已核对的完整核心输出](03b-core.md)。按 `<MODULES_OUT>/<core_identity>/<target>` 建立全新目录，拷贝受版本控制的构建源，分开记录中间产物、输入、模块、日志和 SHA-256。既有 `pack-boot` 仍读取 `out/shared-ko`，未接通新入口，不应据此打包。

- 核心为 `984d79b3c0b07e55936e0395c3d6729fc69aa0fb`，identity 为 `43d0122b00dc6694fc5ef21c936e9606af8f101203861915ada4a6d221ebb36a`。
- 先 kebab 后 findx3 和反向各跑一组，先建目标目录的 SHA-256 清单在另一目标完成前后分别一致。四次均有 AArch64 ELF、ThinLTO/CFI 命令记录，42/42 导入 CRC 与核心匹配，vermagic 为 `5.15.197-o-g984d79b3c0b0 SMP preempt mod_unload modversions aarch64`。该模块未导出符号，自己的 Module.symvers 为空。
- 原始输出带调试路径。协调者在首轮四份临时副本上用 `llvm-objcopy --strip-debug --remove-section=.note.gnu.build-id` 比较，得到相同哈希 `3c133911725aa62291ad5406760679cfbdc32d53ad06ca8796bb84392571b0d7`。未改原始 ko，不声称任意路径原始二进制可复现。
- **REPRODUCED** 十项反向检查均拒绝并返回 2。包括缺失和未知目标、项目号冲突、禁用 kmsg_wb、KDIR 与 KERNEL_OUT 冲突、复用输出、KDIR 误指源码、来自其他树、核心源码过期、Image 哈希不符。运行摘要位于本机临时目录 `/tmp/sm8250-modules-04-final-oatizy/04-validation-summary.txt`。

## REPRODUCED · 提交后发现的版本标识问题

协调者从干净的 2fc119a0e 使用另一个 Git 仓库内的忽略目录作为 MODULES_OUT。两机仍各有 42/42 匹配，核心 7 项哈希均未变化；但两机 `modinfo -F scmversion` 均错误显示 `g6585fd87ad53-dirty`，取到了记录库版本。普通 /tmp 构建该字段为空。`scripts/Makefile.modpost:114-121` 调用 `scripts/setlocalversion` 在外置 M= 目录发现上层仓库。该批两个文件保留在 `/tmp/sm8250-coord.iZfAFMSq/04-before-fix/`，不作为最终产物。版本标识单独修复，不修改核心 release 或关闭 MODVERSIONS。
