# E4d：fx3kmsg panic dump 变体（离线构建与审计）

日期：2026-11-30  
任务目录：`phase2-ufs-e4d-fx3kmsg-20261130/`  
性质：纯离线构建/静态审计；未启动、未刷写、未操作设备分区。

## 1. 目的

E4 run2 中 stock init 没有留下可读的 5.15 日志；5.15 与 stock 的 ramoops
都在 `0xB0000000`，stock 回退启动会复用该区域。E4d 在 E4 的基础上只做
一个改动：

- 把 controlled-ABI 的 `fx3kmsg.ko` 作为 **`modules.load` 第一项**，
  在 stock init 的早期加载；
- `fx3kmsg` 在 insmod 时 dump 当前 kmsg 到 `0xB00C0000`（ramoops pmsg
  zone，2 MiB），并注册 panic notifier；若 stock init 随后 panic，
  notifier 会把完整 kmsg 再写入该区域；
- qcom-scm 仍为第二项，cmdline 的 `qcom-scm.*` 参数仍会在它首次加载时
  生效（fx3kmsg 不依赖 qcom-scm）。

随后可用已有的 `exp-boot1/out/findx3-reader-only.img`（stock 4.19
reader + xamoops + `fx3roops` 读取 `0xB0000000` 4 MiB）只读收割，
搜索 `FX3KMSG1`。pmsg zone 在 stock/5.15 正常启动中都不由内核写入，
这是既有工程结论。

## 2. 结果摘要

| 项 | 值 |
|---|---|
| 镜像 | `candidate/phase2-ufs-e4d.img` |
| SHA256 | `b757737e1e2d4e5ad17ea05934a3aff17c84bf8cf6485a2b0eaef67c65cc185d` |
| 大小 | 53,665,792 B |
| boot header | v2 / page 4096 / header 1660 |
| kernel | `5e97d120…`（与 E4 相同） |
| DTB | `76686b73…`（与 E4 相同） |
| cmdline | `638796b8…`，824 B（与 E4 相同） |
| 模块数 | **51**（E4 的 50 + fx3kmsg） |
| modules.load 前两项 | `fx3kmsg.ko`、`qcom-scm.ko` |
| stock `/init` | `8773fd85…`（未变） |
| stock `/fstab.qcom` | `00fd600f…`（未变） |
| fx3kmsg SHA256 | `3ee42414c405607486a3023c0d46ad6157c0f1dbe906cce350af6b0ae85f611b` |
| fx3kmsg `module_layout` | `0x0222dd63` |
| fx3kmsg imports | 14/14 与 controlled kernel `Module.symvers` 的 CRC 匹配 |
| 静态检查 | 12/12 |

## 3. fx3kmsg 重建

原 `kmsg515/fx3kmsg.ko` 使用旧树的 `module_layout=0x0e85b0f9`，且带
`__asan_*` 未定义符号；不能用于 E4 内核。已用 controlled 5.15 树
（`smmu-handoff-20261130/build/kernel`，`module_layout=0x0222dd63`）
重建：

```
obj-m += fx3kmsg.o
KASAN_SANITIZE_fx3kmsg.o := n
UBSAN_SANITIZE_fx3kmsg.o := n
CFLAGS_fx3kmsg.o += -fno-sanitize=kernel-address -fno-sanitize=undefined
```

重建后无 `__asan_*`；仍有一个
`__ubsan_handle_cfi_check_fail_abort`，controlled kernel 以
`0xdf7a4c69` 导出，CRC 匹配。vermagic 为
`5.15.197-o-g5f6c469e916c-dirty ...`。

## 4. 镜像构造

从 E4 的 `candidate/initramfs-stock-e4.cpio` 出发：

- 原 50 个模块与所有 stock cpio 条目逐字节保持；
- 追加 `lib/modules/5.15/fx3kmsg.ko`；
- `modules.load` 前插 `fx3kmsg.ko`，其余 50 行不变；
- `modules.dep` 前插 `fx3kmsg.ko:`，其余不变；
- 重新 gzip（mtime=0）并用 E4 同一 `pack_boot.py` 打包。

`candidate/evidence/static-checks.json` 记录 12/12 检查；镜像内部
`modules.load` 为 51 行，`fx3kmsg` payload 哈希与输入一致。

## 5. 收割计划（需单独授权）

1. `fastboot boot candidate/phase2-ufs-e4d.img` 一次；
2. 等待最多 300 s；预期仍无 E4 ADB；
3. 若失败并自动回 stock，立即用现有
   `exp-boot1/out/findx3-reader-only.img`（SHA256
   `9a5cabcbb6057965023007a9486e81f18e1f4863d83d7273235140ec0e7adc97`）
   `fastboot boot` 一次，FFS 读 4 MiB；
4. 在 4 MiB 中搜索 `FX3KMSG1`（预期 offset 0xC0000）、`5.15.197`、
   `Kernel panic`、`init:`；若存在，解析完整 kmsg；
5. 全程只读收割，不写分区；reader-only 不挂载 Android 分区。

## 6. 残余风险

- `fx3kmsg` 若在 strict stock init 下加载失败，init 会 fatal；这本身也是
  一条可观测结果。
- 若 E4 在 fx3kmsg 加载前就 panic（内核/DTB 阶段），没有 dump。
- pmsg zone 可能被 stock 启动写入；既有 `capfv2` 结论认为不会，但需本次
  实机确认。
- reader-only 只读 4 MiB；若 dump 超出 2 MiB 会被截断。
- 本报告只证明离线字节/ABI/结构；不证明 E4d 运行或 panic 捕获成功。
