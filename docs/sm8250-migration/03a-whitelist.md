# 03a · 从内核仓库生成 KMI 白名单

2026-12-12，原生 Codex 任务 `/root/sm8250_build`，`gpt-6-luna`、`max`，无 T3 链接。

**VERIFIED** 内核 `topic/sm8250-build@693b689ea6469cd3030f8284cecb1a45cd0351d7` 相对 `7a2308d82` 新增 `tools/sm8250/prepare_kmi_whitelist.py`。defconfig 仅第 817 行变化，去掉本机旧目录。新 defconfig SHA-256 为 `3b24d6d381e8200585b44f3992f47eb864ec53ea8643311214e931b7b8d10d69`。旧 [01](01-scheduler-storage.md) 的配置哈希只适用于当时的提交。

在已运行 `vendor/sm8250_515_defconfig` 的专用 O= 下，于内核库执行以下命令。相对占位文件没有随源码提交，手动只运行 defconfig 无法完成后续内核构建。构建入口应负责该步骤。

```bash
python3 -B tools/sm8250/prepare_kmi_whitelist.py --out-dir "$out"
wc -l "$out/abi_symbollist.raw"
sha256sum "$out/abi_symbollist.raw"
```

**VERIFIED** 协调者对照旧归档文件，结果逐字节相同。39 个声明项，38 个不同输入文件，8,648 个符号，SHA-256 为 `820d01975a373c60537c8a80ea48c24a859794360948e634619db93b07dfd02c`。生成器仅重定向输出 .config 的白名单路径。MODVERSIONS、CFI_CLANG、LTO_CLANG_THIN、TRIM_UNUSED_KSYMS 均为 y。

**REPRODUCED** 未生成清单时 `scripts/gen_autoksyms.sh` 拒绝缺失文件（rc 1）。包含 shell 特殊字符的输出路径被拒绝（rc 2）。协调者另以禁用 CFI 的 .config 验证，生成器拒绝（rc 2）且没有输出白名单。实际 Image 导出及设备可用性留给后续验证。
