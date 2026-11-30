# E4d 与 panic-harvest 计划审查结论

日期：2026-11-30  
范围：离线只读审查；未调用 adb/fastboot，未刷写或写分区。只新增本 verdict 文件，未提交。

## 结论

**NO-GO：当前 E4d 镜像和两次 fastboot boot 收割流程不能作为可行的 panic-harvest 方案执行。**

主要阻断项是 `fx3kmsg` 写入地址算错：ramoops 的 `record-size=0x40000` 是每个 dmesg 记录槽的大小，不是整个 dmesg 区大小。按实际 4 MiB 布局，dmesg 区有 6 个槽、总计 `0x180000`；pmsg 起点是 `0xB0200000`（相对 ramoops 偏移 `0x200000`），不是 `0xB00C0000`。当前 2 MiB 写入范围与 dmesg、console、ftrace 三个内核使用区重叠。

另外，E4d 失败后先自动启动普通 stock 4.19，再人工启动 reader-only 的流程没有证明能保留日志。reader-only 镜像的 xamoops 补丁可阻止**reader 这次启动**绑定 ramoops，但不能阻止其前面的普通 stock 启动初始化 ramoops。

## 分项结果

| 项目 | 结果 | 审查结论 |
|---|---|---|
| 1. E4d 镜像、header、输入 pin、模块清单 | **PASS（静态字节）** | SHA256 `b757737e1e2d4e5ad17ea05934a3aff17c84bf8cf6485a2b0eaef67c65cc185d`，大小 `53,665,792`；Android boot v2、page `4096`、header size `1660`。kernel、DTB、cmdline 与 E4 相同，哈希分别为 `5e97d120678e6f38fb65c334d1e3a7866d92d9263ad7c48401ad4b8c763aebf4`、`76686b73d53d0820764db9fabea657c5cf82be22fa9be2ab33d65176d200a07b`、`638796b8b985e0ca3b4104c1fbf7384ce730899159dfa42f90f2019ad6cfc4a5`。从镜像解压解析 cpio：51 个模块；E4 原有 50 个 `.ko` payload 全部逐字节相同；`modules.load` 的前两项为 `fx3kmsg.ko`、`qcom-scm.ko`，其余顺序不变；`modules.dep` 仅增加 `fx3kmsg.ko:`。`init`、`fstab.qcom`、`oplus.fstab`、3 个 AVB 公钥均与 E4 输入相同。gzip mtime 为 0，cpio 可解析。静态检查为 12/12。 |
| 2. fx3kmsg ABI / strict init 风险 | **PASS（fx3kmsg 静态 ABI）/ UNVERIFIED（全链实机加载）** | vermagic 为 `5.15.197-o-g5f6c469e916c-dirty SMP preempt mod_unload modversions aarch64`；`module_layout=0x0222dd63`；14 个 undefined imports 均在 controlled `Module.symvers` 找到且 CRC 相同；没有 `__asan_*`。仍有 `__ubsan_handle_cfi_check_fail_abort`，CRC `0xdf7a4c69`，与 controlled kernel 匹配。`fx3kmsg` 无 qcom-scm 依赖且排第一，`qcom-scm.ko` 排第二，现有 `qcom-scm.*` cmdline 参数仍可在 qcom-scm 首次加载时读取。全链风险仍未消除：E4 报告记录其余 50 个模块 vermagic 混有 37 个 `5.15.197-g8b939bbf6d30-dirty` 与 13 个 `5.15.197-o-g5f6c469e916c-dirty`，stock init strict `LoadListedModules` 未实机验证，任一后续模块拒载仍可能 fatal。 |
| 2. ramoops 地址与区域不重叠 | **FAIL** | DTB 为 base `0xB0000000`、size `0x400000`、record `0x40000`、console `0x40000`、ftrace `0x40000`、pmsg `0x200000`。实际分区：dmesg records `[0x000000,0x180000)`（6 × `0x40000`），console `[0x180000,0x1C0000)`，ftrace `[0x1C0000,0x200000)`，pmsg `[0x200000,0x400000)`。源码 `fx3kmsg.c` 的目标 `0xB00C0000`，大小 `0x200000`，即偏移范围 `[0x0C0000,0x2C0000)`：覆盖 dmesg `[0x0C0000,0x180000)`、整个 console、整个 ftrace，最后才进入 pmsg 的前 `0x0C0000`。marker 的实际地址也不是 pmsg 起点。 |
| 3. reader-only 镜像 | **PASS（reader 自身保护）/ FAIL（当前两次启动收割链）** | 镜像哈希为 `9a5cabcbb6057965023007a9486e81f18e1f4863d83d7273235140ec0e7adc97`，大小 `72,388,608`。其外部 DTB 中 `/reserved-memory/ramoops@0xB0000000` 的 compatible 为 `xamoops`，reg 仍为 `0xB0000000/0x400000`，zone 属性保持原值；ramdisk 含 `fx3roops.ko`，模块源读取 `0xB0000000` 起的 4 MiB 原始内存。xamoops 会阻止 reader kernel 绑定 ramoops、避免 reader 初始化该 backend 时改写区。但它不影响 E4d 失败后先运行的普通 stock kernel。 |
| 4. 失败路径文档 | **PARTIAL** | 已写明：首模块加载失败可能触发 strict init fatal；模块加载前 panic 没有 notifier；超过缓冲容量会截断。未解决 pmsg 起点/重叠；对 pmsg 跨 stock boot 保留的描述自相矛盾；也没有写明 `memremap()` 或 64 KiB `kmalloc(GFP_ATOMIC)` 失败会静默不 dump、notifier 注册返回值被忽略，以及 hang/watchdog reset 而非 panic 时只留下 insmod 时快照。 |
| 5. 一次 E4d boot + 一次 reader-only boot、无分区写入 | **NO-GO** | 当前地址错误使 dump 写进 ramoops 内核区；即使把地址修正到 pmsg，既有 E4 run2 会回到普通 stock 4.19 的流程也可能在 reader 启动前清理 pmsg。当前证据不足以保证收割得到 E4d 内容。 |

## 可复核值与命令

### E4d 镜像与 reader 镜像

```sh
sha256sum \
  fx3_device_analysis/phase2-ufs-e4d-fx3kmsg-20261130/candidate/phase2-ufs-e4d.img \
  fx3_device_analysis/exp-boot1/out/findx3-reader-only.img
```

预期：E4d `b757737e1e2d4e5ad17ea05934a3aff17c84bf8cf6485a2b0eaef67c65cc185d`；reader-only `9a5cabcbb6057965023007a9486e81f18e1f4863d83d7273235140ec0e7adc97`。

```sh
modinfo -F vermagic fx3_device_analysis/phase2-ufs-e4d-fx3kmsg-20261130/inputs/fx3kmsg-e4.ko
modprobe --dump-modversions fx3_device_analysis/phase2-ufs-e4d-fx3kmsg-20261130/inputs/fx3kmsg-e4.ko
readelf -Ws fx3_device_analysis/phase2-ufs-e4d-fx3kmsg-20261130/inputs/fx3kmsg-e4.ko | awk '$7=="UND"{print $8}'
```

14 个 import CRC 与 controlled `Module.symvers` 全部匹配：

```text
module_layout                         0x0222dd63
__stack_chk_fail                      0xc2c193d2
panic_notifier_list                   0x07ceeac9
__ubsan_handle_cfi_check_fail_abort   0xdf7a4c69
atomic_notifier_chain_unregister      0x7181db30
kmalloc_order_trace                   0xb8b9f817
kfree                                 0x037a0cba
kmsg_dump_get_line                    0x4f2c996d
kmsg_dump_rewind                      0x480305ca
__memcpy_toio                         0xf77555cd
memunmap                              0x9e9fdd9d
memremap                              0x4d924f20
_printk                                0x92997ed8
atomic_notifier_chain_register        0x2b9997fb
```

### ramoops 几何

controlled kernel 中的计算依据：`fs/pstore/ram.c` 以
`dump_mem_sz = size - console_size - ftrace_size - pmsg_size` 建立 dmesg
区，再按 `record_size` 切成多个记录槽；建立顺序为 dmesg、console、ftrace、pmsg。
`fs/pstore/ram.c` 的 `ramoops_init_prz()` 对 pmsg 传入
`PRZ_FLAG_ZAP_OLD`，`fs/pstore/ram_core.c` 的 `persistent_ram_post_init()`
在启动初始化时会对该区域执行 zap。源码证据：

- `fx3_device_analysis/smmu-handoff-20261130/build/kernel/fs/pstore/ram.c:570-589,783-805`
- `fx3_device_analysis/smmu-handoff-20261130/build/kernel/fs/pstore/ram_core.c:506-545`

因此，`fx3_device_analysis/PROGRESS.md:4362-4363` 的“pmsg 是 userspace-only，5.15/stock 启动时都不会写，因此跨启动保留”是未经验证的推断；它忽略了 ramoops 初始化本身会清理 pmsg。这里直接审阅到的是 E4d 使用的 controlled 5.15 源码；stock 4.19 源码未在本任务材料中独立核对，所以对 stock 清理行为保留版本差异的不确定性。E4 run2 的自动 stock 回退使这项不确定性成为执行阻断，不能按“保留已证实”处理。

## 必须先修正的事项

1. 修正 `fx3kmsg` 目标地址为实际 pmsg 起点 `0xB0200000`，并重做静态几何检查，保证写入只落在 `[0xB0200000,0xB0400000)`；reader 搜索 offset 应相应改为 `0x200000`。当前 `0xB00C0000` 不是 pmsg。
2. 解决 E4d 结束与 reader-only 启动之间普通 stock 4.19 启动对 ramoops 的影响。需要有证据证明该具体 stock boot 不清空/覆盖 `0xB0200000..0xB03FFFFF`，或改为一个不经过该普通 stock boot 的可验证收割路径。reader image 的 xamoops 只能保护 reader 这次启动。
3. 明确 dump 写入/注册失败的可见状态，并区分 panic notifier 成功捕获与仅有 insmod 快照；当前 `memremap`、`kmalloc` 失败直接返回，notifier 注册返回值未检查。

## 审查边界

本审查验证了离线 hash、boot header、ramdisk/cpio 内容、模块列表、ABI CRC、reader image 外部 DTB 与 ramoops 布局。未验证实机上的 strict init 模块装载、panic notifier 调用、DDR 跨复位保持或 FFS 实际收割；因此“模块 ABI 匹配”和“reader-only 已有可用结构”不等于端到端收割已证明。
