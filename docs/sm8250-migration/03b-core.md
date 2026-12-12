# 03b · 共享内核第一次从干净提交全量构建

2026-12-12，原生 Codex 任务 `/root/sm8250_build`，`gpt-6-luna`、`max`，无 T3 链接。

**VERIFIED · BUILD-PASSED** 内核 `topic/sm8250-build@984d79b3c0b07e55936e0395c3d6729fc69aa0fb` 的 `build.sh core` 从空的树外 O= 完成 `Image modules`，耗时 271 秒，前后提交一致、工作区干净。使用 Android Clang 14.0.7 r450784e。共享 arm64 核心，无 KSU 变体、无 donor boot。构建机仍需指定工具链和主机依赖。

```bash
# 从 /tmp 调用。KERNEL_OUT 应为新的空目录。
CLANG_PATH="$HOME/kernel_build/oneplus11_a16/kernel_platform/prebuilts/clang/host/linux-x86/clang-r450784e/bin" \
  KERNEL_OUT="$(mktemp -d)/out" JOBS=10 "$HOME/kernel_sm8250_5.15-build/build.sh" core
```

**VERIFIED** 本次原始输出为 `/tmp/sm8250-core-full-s538Zf/out/`。选定产物、日志及清单另存记录库的 Git 忽略目录 `.kernel-sources/sm8250-984d79b3c/`，未复制签名私钥。该副本供回读，缺少完整构建中间文件，不能用作 KDIR。Image 为 40,761,856 B，release 为 `5.15.197-o-g984d79b3c0b0`。临时签名、源码版本和配置内的 O= 路径均影响重构建的哈希。

## 主机复核

- **VERIFIED** 原始输出和选定副本均通过 `sha256sum -c SHA256SUMS`。用 `scripts/extract-ikconfig` 从 Image 回读配置，和实际 .config 逐字节一致。相对 defconfig 只有白名单位置变化。CFI、ThinLTO、MODVERSIONS、TRIM_UNUSED_KSYMS 保持开启。
- **VERIFIED** vmlinux.symvers 共 8,638 项，与此前 control-noksu、ksu-v3.2.2 两个归档逐字节相同。Module.symvers 的 8,648 个唯一符号与 [03a 白名单](03a-whitelist.md) 集合一致，包含 zsmalloc 导出。树内模块是 zsmalloc、zram。
- **VERIFIED** 对 [snapshot.json](snapshot.json) 固定的 Find X3 r5 和 8T v61 boot，校验镜像及 `oplus_kmsg_wb.ko` 哈希后，用 `modprobe --show-modversions` 离线读取。对新 vmlinux.symvers 比对分别为 39/39、42/42，无缺失和 CRC 差异。旧模块 vermagic 包含旧 release，实际加载和功能未测。
- **REPRODUCED** 工具链缺失、脏源码、不安全路径均被拒绝。协调者用含已有文件的输出目录验证拒绝复用（rc 2），原文件保留。两目标 `info` 分别解析到 20061 和 19805。
- **VERIFIED** BTF 警告涉及的 5 个类型和 11 个未解析名称均见于 `fx3_device_analysis/review-ksu-20261205/impl/build-control.log`，重复类型的第二个 ID 编号有差别。另有主机 Python 转义及 modpost const 警告。未验证 BTF 消费者、实际加载、打包、开机或硬件。此 Image 尚不包含全部移植适配。

## 本次输出 SHA-256 和 BTF 日志摘录

```text
056c29e51a39c127651f96dcc9741820f512edb0fc27fcb51cc6854c2830ee15  arch/arm64/boot/Image
02f4a446229f85136b2d301b706981eb7cc4ac493789840ad877f6faee020c4c  vmlinux
88cb4810380895c5a796989f415fb3b92b47ffbbcd042e1326de07ea73d351c3  vmlinux.symvers
b728e000817dc26692a2a6f2dd69fbd8104a47e83cbbcd764f29a23dd79ea90f  Module.symvers
0db9787123f9a09e2279ea180e357d4c52b0539e76be577d8e4b9f40a586e080  include/config/kernel.release
dc9b5b81b378405cf10d00d0d12bf4bbbe525028d677db61e5259c75ad59db5f  .config
820d01975a373c60537c8a80ea48c24a859794360948e634619db93b07dfd02c  abi_symbollist.raw
bc0c5dc586bde70a84d40d844c31a7dd9d50b210560526f0a0bc8fa720b98152  drivers/block/zram/zram.ko
558f4a39759795eefee25eb6e346ceb9c02759bfba81203657746433369293f7  mm/zsmalloc.ko
WARN: multiple IDs found for 'file': 301, 17163 - using 301
WARN: multiple IDs found for 'path': 304, 17164 - using 304
WARN: multiple IDs found for 'vm_area_struct': 73, 17204 - using 73
WARN: multiple IDs found for 'task_struct': 465, 17239 - using 465
WARN: multiple IDs found for 'seq_file': 434, 17270 - using 434
WARN: resolve_btfids: unresolved symbol vfs_getattr
WARN: resolve_btfids: unresolved symbol tcp_slow_start
WARN: resolve_btfids: unresolved symbol tcp_reno_undo_cwnd
WARN: resolve_btfids: unresolved symbol tcp_reno_ssthresh
WARN: resolve_btfids: unresolved symbol tcp_reno_cong_avoid
WARN: resolve_btfids: unresolved symbol tcp_cong_avoid_ai
WARN: resolve_btfids: unresolved symbol should_failslab
WARN: resolve_btfids: unresolved symbol should_fail_alloc_page
WARN: resolve_btfids: unresolved symbol filp_close
WARN: resolve_btfids: unresolved symbol dentry_open
WARN: resolve_btfids: unresolved symbol __add_to_page_cache_locked
```
