# 评审：DWC3 LPM 断电抑制 + `usb/online=0` 修复草案

来源：另一线程提交的补丁草案与单模块编译脚本。本文件只做**证据分级与缺陷审查**，
不签署验收，也不修改任何源树或设备。写入者与验收者分离（治理规则 5）。

## 1. 逐条证据分级

| # | 主张 | 分级 | 依据 |
|---|---|---|---|
| 1 | 设备实际运行的是**外部构建的 `dwc3_msm`**，而非内置 `dwc3-qcom` | **VERIFIED** | 设备 `/proc/modules`：`dwc3_msm 118784 0 - Live (OE)`，且 `redriver` 依赖它；`out-ksu/.config` 与 `dist-kernel.config` 里 `CONFIG_USB_DWC3_QCOM=y` 是内置项，不是当前绑定者 |
| 2 | `dwc3-msm-core.c` 的断电判定在 `4019..4030`，`MDWC3_POWER_COLLAPSE` 决定关时钟与 `usb30_prim_gdsc` | **VERIFIED** | `msm-kernel/drivers/usb/dwc3/dwc3-msm-core.c:4019-4030` 原文一致 |
| 3 | `lpm_flags` 在校验时是"粘滞位"，需要显式清除 | **VERIFIED，且草案漏了** | `:4191` 在 resume 路径 `&= ~MDWC3_POWER_COLLAPSE`；但 `:6084` 有一次**直接赋值** `lpm_flags = MDWC3_POWER_COLLAPSE \| MDWC3_SS_PHY_SUSPEND`。因此只"不置位"不足以保证首次挂起不触发 4024/4027 的断电分支 |
| 4 | `disable_irq_nosync` 与唤醒事件交错是重插挂死的根因 | **HYPOTHESIS** | 无日志、无 trace、无复现步骤支撑；`atomic_set(&in_lpm, 1)` 提前还可能改变中断处理与 resume 的判定语义 |
| 5 | 断开外设后允许断电 → 重插时 NOC 挂死 | **HYPOTHESIS** | 与 #4 同类，未提供 `dd`/pstore/reserve5 证据 |
| 6 | `typec_sink_removal()` 未清理 `USB_PSY_VOTER`，而 `typec_src_removal()` 有 | **VERIFIED（缺失事实）** | `smb5-lib.c:6306-6320` 确实没有该 vote；"因此导致 `usb/online=0`"仍是 **HYPOTHESIS** |
| 7 | `USBIN_SUSPEND` 残留使 `usb/online`、`pc_port/online` 停在 0 | **HYPOTHESIS** | 需要同刻 `usb/online`、`pc_port/online`、`USBIN_SUSPEND`、votable 状态与插拔时刻的对应日志 |

## 2. 草案缺陷（必须修，否则补丁无效或代价过大）

### 草案 A

1. **未清位**：如 #3，`lpm_flags` 在 `:6084` 被直接赋过 `MDWC3_POWER_COLLAPSE`。补丁只加条件、不 `&= ~MDWC3_POWER_COLLAPSE`，第一次挂起仍会断电。正确写法是在判定前显式清位，或将该初始化改为按参数取值。
2. **默认全局关闭断电 = 功耗与挂起回归风险**：`fx3_prevent_power_collapse=true` 会让 USB 时钟与 `usb30_prim_gdsc` 在拔线后常开，直接影响待机功耗，并可能与系统挂起（GDSC 未关）冲突。应默认 **0**，用模块参数在实验里显式打开，且只作用于 `force_power_collapse == false` 的路径。
3. **`atomic_set(&mdwc->in_lpm, 1)` 提前**：`in_lpm` 被中断/resume 路径用来决定是否跳过寄存器访问，提前置位可能把"关时钟前的最后一段"也当成 LPM 态。若确需，应只包住 `disable_irq_nosync` 与时钟关闭之间的窗口，并在失败路径复位。
4. **未声明回滚**：这是 USB 传输层改动，一旦引入新的挂起死锁，需要能一键回到 `boot52`。

### 草案 B

1. 在 `typec_sink_removal()` 里无条件 `smblib_set_usb_suspend(chg, false)` 会在**本来应保持挂起**的场景（热保护、输入限流、source 已撤）里重新打开输入。应改为：仅当没有其它 voter 持有 USB suspend 时解除，或直接走 voter 语义而不是裸调 suspend。
2. 缺少"同一时刻谁在投票"的证据。修复顺序应是**先取值、再改码**：先抓一次插拔时刻的 votable 快照，确认 `USB_PSY_VOTER` 确实是残留者。

## 3. 单模块编译脚本的问题

| 问题 | 后果 |
|---|---|
| `make ... CONFIG_ARCH_KONA=y CONFIG_CFI_CLANG=y CONFIG_LTO_CLANG_THIN=y` | 命令行覆盖 config 不是构建外部模块的正确方式，可能触发与 `O=` 里 `.config` 不一致的重建；应直接使用 `O=` 现有 `.config` |
| `O="$ROOT/.kernel-sources/e5d9-v8-kernel-out"` | 该目录的 `Module.symvers` 是 `b728e000…`，而先前验证过的模块是拿 `out-ksu` 的 `88cb4810…` 对的。两者 release 串相同但符号表不同，**必须先确认哪个对应当前刷写的 `boot52`**，否则 CRC 不匹配、模块无法加载 |
| 只拷 3 个 .c 与若干头 | 与 `drivers/usb/dwc3/Makefile:57-60` 一致（`dwc3-msm-core.o debug_ipc.o` + 条件 `dwc3-msm-ops.o`），但未验证是否还依赖 `msm-kernel` 内的生成头或 `scripts/` 产物 |
| `llvm-strip --strip-debug` | 会改变体积与哈希；必须记录"strip 后"哈希并确认与线上模块的 strip 策略一致 |
| 无 CRC 对账 | 缺最关键的一步：**与线上 `dwc3-msm.ko` 的导入集合/CRC 逐条比对**（可从我已提取的 boot45 ramdisk 模块做基线） |

## 4. 建议的最小验证路径（单变量）

1. **先取证，不改码**：一次插入/拔出循环，同刻抓 `usb/online`、`pc_port/online`、`chg->usb_icl_votable` 各 voter、`USBIN_SUSPEND`、`dwc3_msm` 的 `lpm_flags`/`in_lpm`、`dmesg` 中 `power collapse` 行。这一步就能把 #4/#5/#7 从 HYPOTHESIS 变成 VERIFIED 或 REJECTED。
2. **单变量补丁**：只上草案 A（默认关、带清位、带参数），不动 smb5；或只上草案 B。**不同时上**，否则无法归因。
3. 构建后先做 CRC 对账与 `vermagic` 对比，再把 `.ko` 放进 boot ramdisk 的 `lib/modules/5.15/`，一次只换一个模块。
4. 设备侧按 `REGRESSION_MATRIX.md` 的 G 门禁执行，并记录 `Source Commit` + boot/vendor 哈希；失败即回滚到 `boot52`。

## 5. 未决

- `usb/online=0` 是否与 SMB5 的 `typec_sink_removal` 有关，目前**没有**同刻证据。
- 本报告不对"重插挂死"给根因；它只指出草案当前是假设级补丁，且 A 存在两个会使其失效/回归的具体缺陷。
