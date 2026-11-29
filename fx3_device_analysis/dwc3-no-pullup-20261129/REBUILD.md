# dwc3-no-pullup kprobe 诊断模块重建报告

日期：2026-11-29。输出根目录：`/home/bruce/kernel_build/fx3_device_analysis/dwc3-no-pullup-20261129/`。

## 1. 结论

**构建成功，静态 ABI 审计通过。**最终模块：

| 项 | 结果 |
|---|---|
| 模块 | `dwc3-no-pullup.ko` |
| SHA256 | `1ce44b3ac1f875637369137df7e6c07c34da1d64a63fd682e3cf8d7ee27ffd1e` |
| 大小 | 143848 字节 |
| ELF | ELF64 / AArch64 / relocatable |
| vermagic | `5.15.197-o-g5f6c469e916c-dirty SMP preempt mod_unload modversions aarch64` |
| `module_layout` | `0x0222dd63`（与 controlled `Module.symvers` 完全一致） |
| 导入 CRC | 7/7 匹配，0 mismatch，0 untracked |

本次只完成主机侧构建和静态审计。**未加载模块，未执行 adb/fastboot/su，未读写 `/dev`，未刷写或启动任何设备。**

## 2. 写入边界

所有新文件均位于上述输出目录。模块以 external module 方式对既有 controlled 树只读构建；构建前后关键 controlled 文件 stat 无变化，且对 controlled 树做会话开始后 mtime 扫描的结果为 **0 个文件被修改**。证据见 `evidence.json` 的 `controlled_kernel.post_session_start_modified_file_scan`。

## 3. 模块行为

`dwc3-no-pullup.c` 实现极小 kprobe：

1. `.symbol_name = "dwc3_gadget_pullup"`；
2. pre-handler 写 `regs->regs[0] = 0`，使调用者看到成功返回值；
3. pre-handler 写 `regs->pc = regs->regs[30]`，直接返回调用者；
4. pre-handler 返回 **1**。这一步是必要的：arm64 kprobe 代码规定 pre-handler 返回非零时不单步执行被探测指令；若返回 0，`pc` 会被 XOL 单步流程覆盖，跳过语义不成立；
5. 仅第一次命中打印一次 `DWC3-NO-PULLUP hit=1`，后续命中静默，避免日志洪泛；
6. exit 路径只调用 `unregister_kprobe()`。

不修改 DWC3、USB gadget、configfs 或任何其它驱动源码。

## 4. controlled 输入固定值

使用的 controlled 树：

`/home/bruce/kernel_build/fx3_device_analysis/usb-phy-core-controlled-pair-20261129/builds/src-controlled`

关键输入均为冻结值：

| 输入 | SHA256 / 值 |
|---|---|
| `.config` | `2fd02f997518680e6bb585bb2f04d22d438e38e14a8dda4abfac7b2225d01a1a` |
| `Module.symvers` | `b728e000817dc26692a2a6f2dd69fbd8104a47e83cbbcd764f29a23dd79ea90f` |
| `System.map` | `cbfbf10926d07eedb5ac774ca4ab5ccee2f23b21640ceaa6a34f6919a85828bd` |
| `vmlinux` | `cd94c7d794d75712ef706fa9c57342b4ab0860479421f6866acf811edec2a7dc` |
| kernel release | `5.15.197-o-g5f6c469e916c-dirty` |
| `CONFIG_KPROBES` | `y` |
| `CONFIG_KALLSYMS_ALL` | `y` |
| `CONFIG_MODVERSIONS` | `y` |

符号事实已按 frozen `System.map` 复核：

| 符号 | 结果 |
|---|---|
| `dwc3_gadget_pullup` | `ffffffc008b3eb74 t` |
| LTO 别名 | `dwc3_gadget_pullup.03df821701b870fa6a70fdb3dfe5b9b1` 同一地址 |
| CFI jump-table | `dwc3_gadget_pullup.03df821701b870fa6a70fdb3dfe5b9b1.cfi_jt` at `ffffffc009209088` |
| `usb_gadget_probe_driver` | `ffffffc008b915e8 T`，导出 CRC `0x15230af0` |
| `usb_udc_connect_control` | 不在符号表，符合“已内联”前提 |

## 5. 构建方式

固定工具链：Android clang r450784e / clang 14.0.7。可复现入口：

```sh
cd /home/bruce/kernel_build/fx3_device_analysis/dwc3-no-pullup-20261129
./build.sh
./audit.py
```

核心 Kbuild 命令：

```sh
make -C /home/bruce/kernel_build/fx3_device_analysis/usb-phy-core-controlled-pair-20261129/builds/src-controlled \
  M=/home/bruce/kernel_build/fx3_device_analysis/dwc3-no-pullup-20261129 \
  ARCH=arm64 LLVM=1 LLVM_IAS=1 CROSS_COMPILE=aarch64-linux-gnu- \
  -j6 V=1 modules
```

输出目录内的空 `.scmversion` 用于隔离外层 workspace git 修订号；最终模块没有 `MODULE_INFO(scmversion)`，但 vermagic 保持精确匹配。

文本产物哈希：

| 文件 | SHA256 |
|---|---|
| `dwc3-no-pullup.c` | `c0d640ac57385cc9c11c442eb7432ad4e7df2897f92c28f6350f7ce52c72b8ce` |
| `Makefile` | `37775f1d2d6688c9124abdf7e2b0470ca2fb762d2ef0de8217dffa14e5e38ede` |
| `build.sh` | `acf7f7ab6a57066c1c1ecbc308c8fc67a9ddecb3ee27246385aee1dc01721d5f` |
| `audit.py` | `e65fa254d7115f0c5f0ea24864f96080d5c70b942e6b120ac4fbd9680078a9c7` |
| `kbuild.log` | `987bab05e062bbfaa10a98570538e2858b7c0d8a53b5174c8875e92941a8f0c2` |

## 6. ABI 审计明细

`modprobe --show-modversions dwc3-no-pullup.ko` 共发现 7 个 versioned import，全部与 controlled `Module.symvers` 匹配：

| 符号 | 模块 CRC | controlled CRC | 结果 |
|---|---:|---:|---|
| `module_layout` | `0x0222dd63` | `0x0222dd63` | PASS |
| `cpu_hwcap_keys` | `0xd14fef22` | `0xd14fef22` | PASS |
| `arm64_const_caps_ready` | `0x14b89635` | `0x14b89635` | PASS |
| `__ubsan_handle_cfi_check_fail_abort` | `0xdf7a4c69` | `0xdf7a4c69` | PASS |
| `unregister_kprobe` | `0xeb78b1ed` | `0xeb78b1ed` | PASS |
| `_printk` | `0x92997ed8` | `0x92997ed8` | PASS |
| `register_kprobe` | `0x0472cf3b` | `0x0472cf3b` | PASS |

`register_kprobe` / `unregister_kprobe` 都是 GPL export，因此模块许可证为 GPL。

## 7. 静态可探针性审计

- frozen 入口首条指令是 `hint #25`（PACIASP）。该内核的 arm64 kprobe hint 白名单包含 `AARCH64_INSN_HINT_PACIASP`。
- `gadget.c` 中没有 `NOKPROBE_SYMBOL(dwc3_gadget_pullup)`。
- 目标地址是普通 `.text`，不在 entry/irq/hyp/idmap 这些静态黑名单段。
- 最终模块机器码中可见预期序列：从 `pt_regs` 读取 x30（偏移 240）、向 x0 写 0、向 pc（偏移 256）写 x30、常量返回 1。
- 探针在函数入口命中，尚未执行函数体的 PACIASP 和 shadow-call-stack push；因此直接异常返回不会造成本函数的 x18 shadow-stack 不平衡。

限制：这些证据证明“按 frozen 静态内容应当可注册且跳过语义正确”，但不能替代运行态 `register_kprobe()` 结果；本任务硬约束禁止设备操作，因此没有做加载试验。

## 8. kprobe 注册失败时的替代方案

1. **基名解析失败（`-ENOENT`）**：如果基名在运行态 kallsyms 中不可见，但 frozen `System.map` 仍有 LTO 后缀别名，可改用 `dwc3_gadget_pullup.03df821701b870fa6a70fdb3dfe5b9b1` 重建。该后缀是构建特异值，不能跨内核沿用；它只解决符号名解析，不解决指令解码拒绝。
2. **真实入口被 PACIASP/CFI 组合拒绝（通常表现为 `-EINVAL`）**：可评估探测本构建的 `dwc3_gadget_pullup.03df821701b870fa6a70fdb3dfe5b9b1.cfi_jt`。源码中 `pullup` 只经 ops 间接引用，frozen jump-table 是 `hint #34; b dwc3_gadget_pullup...`；在 jump-table 入口 x30 仍是原始返回地址。此方案必须先重新审查 CFI 覆盖率。**不要简单改用 `offset=4`**：那时 PACIASP 已执行，x30 可能已变成签名指针，直接跳到它会得到错误地址。
3. **符号消失、黑名单覆盖或 kprobe 被策略禁用**：最后手段是在 controlled 内核源码中为 `dwc3_gadget_pullup` 加显式 early-return 诊断补丁并重整镜像。这不再是纯模块实验，必须单独审查。
4. **不建议**直接跳过 `usb_gadget_connect`：那会把 `gadget->connected` 状态更新也一起绕过，语义比“只跳过 DWC3 pullup”更宽，不能作为等价替代。

## 9. 交付清单

必需项均存在：`dwc3-no-pullup.c`、`Makefile`、`dwc3-no-pullup.ko`、`REBUILD.md`、`evidence.json`。另有 `SHA256SUMS.txt`、`build.sh`、`audit.py`、`kbuild.log`、`audit.stdout/stderr`、`rebuild-verify.stdout/stderr` 和 Kbuild 中间文件用于复核。
