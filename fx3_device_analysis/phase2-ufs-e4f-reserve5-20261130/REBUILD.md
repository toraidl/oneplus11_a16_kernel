# E4f 离线重建

工作目录：`/home/bruce/kernel_build/fx3_device_analysis/phase2-ufs-e4f-reserve5-20261130/`

## 固定输入

- E4 stock CPIO：`../phase2-ufs-e4-20261130/candidate/initramfs-stock-e4.cpio`
- E4 kernel：`../phase2-ufs-e4-20261130/candidate/kernel.Image`
- E4 DTB：`../phase2-ufs-e4-20261130/candidate/dtb-v3e-clockfix.dtb`
- E4 cmdline：`../phase2-ufs-e4-20261130/candidate/cmdline.txt`
- 编译器：`oneplus11_a16/kernel_platform/prebuilts/clang/host/linux-x86/clang-r450784e/bin/clang`，Android clang 14.0.7 / r450784e。

## 重建

从此目录运行：

```bash
bash tools/rebuild.sh
```

脚本以 `-nostdlib -static` 编译 `source/init_e4f.c`，通过 `tools/build_initramfs.py` 重命名 stock init 并增加 wrapper，以 gzip mtime 0 压缩，再调用 `tools/pack_boot.py` 封装 E4 kernel、DTB、cmdline。所有输出都写在本目录的 `candidate/`。

## 离线审计

```bash
python3 tools/audit_e4f.py
sha256sum -c SHA256SUMS
```

审计会比对 stock CPIO 中所有原始条目、fstab、AVB 与 50 个模块；解析 boot v2 header 和嵌入组件；检查 sdf17 节点验证、`/proc/partitions` EOF 读取、logger idle backoff、loss accounting、parent ack markers 与 postimage runbook；执行 parser/diff 合成自测；并连续重建两次以验证确定性。`candidate/evidence/static-checks.json` 保存逐项结果，当前 22/22 通过。

`tools/parse_reserve5_log.py IMAGE_OR_TAIL -o OUTPUT_DIR` 解析 64 MiB reserve5 镜像或抽出的 2 MiB 尾区。`tools/check_reserve5_diff.py PREIMAGE POSTIMAGE` 检查只有 `[62 MiB,64 MiB)` 有差异。两个工具均为只读输入。

未来一次设备运行的 postimage 收窄验收流程、`SLOT_END` 计算、`reserve5_analyze.py`/`validate_relaxed_diff.py`/tail parser 顺序及结果矩阵见 [RUNBOOK.md](RUNBOOK.md)。手册只记载经单独授权后才可执行的模板；本次构建审计不执行设备命令。

本流程只构建和检查文件；不执行镜像，不访问设备，不改写分区，也不执行 Git 操作。实际设备测试需要单独的设备身份、preimage、限区授权和运行计划。
