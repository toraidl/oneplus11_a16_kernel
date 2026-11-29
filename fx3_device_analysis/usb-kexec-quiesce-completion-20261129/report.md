# USB kexec quiesce completion audit

日期：2026-11-29  
范围：**纯离线静态审查**。未执行 ADB / fastboot / ARTEMIS / 任何设备操作；未构建；未修改共享源码、DT、PROGRESS、既有候选或他人目录。可写范围仅 `fx3_device_analysis/usb-kexec-quiesce-completion-20261129/`。本报告复用前次 `parallel-usb-kexec-quiesce-audit-20261129` 的两个证据文件作为线索，但关键调用链、配置、字符串和哈希已独立重查；重查结果见 [evidence/callpaths-verified.txt](evidence/callpaths-verified.txt) 与 [evidence/marker-and-artifact-recheck.txt](evidence/marker-and-artifact-recheck.txt)。

证据等级：

- **[S] 静态证明**：冻结源码/配置/二进制中可直接确认。
- **[I] 条件推断**：由 [S] 推出，但依赖运行时状态或硬件语义。
- **[D] 需设备验证**：普通 sysfs/configfs/kmsg 不能静态闭合，必须在未来有界实机窗口验证。

## 0. 冻结输入与路径修正

- Image：`0ff4cfba48ec933b9aa5683a3ccd0240e0f1640ea1cd1c544fc261e29448de0d`。
- 配对 `common/vmlinux`：`8d05d7468729dbc47466405bed77e94f088495c974ecfc6a5ef17e21c749dfe0`。
- 因 `common/.config` 已污染，本审查使用 `parallel-opencode-glm-dwc3-20261129/evidence/exact-vmlinux-ikconfig.txt`；我用 `common/scripts/extract-ikconfig` 从 exact vmlinux 重新提取，6998 行，SHA256 `2fd02f997518680e6bb585bb2f04d22d438e38e14a8dda4abfac7b2225d01a1a`，与既有文件逐字节一致。`CONFIG_KEXEC_JUMP` 不存在；`CONFIG_DYNAMIC_DEBUG` 未设置。
- `dwc3-msm.ko` dist 哈希复验为 `2ebc53cc55123d5d5915080453bf7d6e5218e1b2435716b7c0c74e20032fe6af`。前证据中的 `/out/kona-thinlto/dist/dwc3-msm.ko` 是缩略写法；实际文件位于 `oneplus11_a16/kernel_platform/out/kona-thinlto/dist/dwc3-msm.ko`。

## 1. 总结论

1. **kexec 自身不会关闭 USB/DWC3。** 普通 `LINUX_REBOOT_CMD_KEXEC` 会走 `device_shutdown()`，但 exact 5.15 中 DWC3 core platform driver 与 MSM glue platform driver 都只有 `.remove`/PM，没有 `.shutdown`；arm64 `machine_shutdown()` 也只关非启动 CPU。USB 树内未找到相关 reboot notifier/restart handler/syscore/shutdown_pre。**[S]**
2. **configfs UDC 空写/`none` 是必要的 gadget 收尾，但不是 controller shutdown，也不是 DMA 完成证明。** 它会断开 pullup、ENDXFER 活动传输、清 RUN/STOP 并等待 `DEVCTRLHLT`、禁用 EP0/设备事件、unbind function、释放 gadget IRQ；但不会释放或清零 event buffer，不会关闭 PHY/clock/reset。更重要的是，RUN/STOP 超时不会使 configfs unbind 写入失败，也没有专用 printk。**[S]**
3. **在目标方案“child `dr_mode="otg"` + `usb-role-switch`、默认 DEVICE”且 glue 已进入 PERIPHERAL 的前提下，父 glue sysfs `mode=none` 确实存在一条正常 API → runtime PM → `dwc3_core_exit()` → `dwc3_event_buffers_cleanup()` 的源码路径。** 该路径是：mode none → `B_SESS_VLD=0/ID=1` → sm_work `dwc3_otg_start_peripheral(...,0)` → child `pm_runtime_put_sync` → DEVICE runtime suspend → `dwc3_gadget_suspend()`（通常因已 unbind 而幂等）→ `dwc3_core_exit()` → event buffer cleanup/PHY off/clocks off/reset assert；随后 parent glue 可入 LPM 并打印 `DWC3 in low power mode`。**[S] 路径存在；执行成立为 [I]/[D]。**
4. **child `usb_role_switch` 的 NONE 不是 stop。** child role-switch 对 NONE 会落到默认 mode；未显式 host 时默认 DEVICE。也不能依赖它作为关停接口。**[S]**
5. **mode=none 不是原子操作，存在 extcon/workqueue 重新拉起竞态。** extcon VBUS/ID notifier 可更新 `vbus_active/id_state` 并经 `resume_work`/`dwc3_ext_event_notify` 重排 sm_work。唯一在树内找到的、不使用 raw MMIO/手工 clock/reset/regulator 的再启用抑制接口是父 glue 的 write-only sysfs `dynamic_disable`；但它也是非原子、不可直接读回、内核等待无超时。即使用它，也不能静态证明竞态完全消除。**[S]/[I]**
6. **严格意义上的“USB DMA 已完成”不能由现有普通 API 完全证明。** 可证明的是：软件路径到达 controller halt/runtime suspend/glue LPM，且若 `DEVCTRLHLT` 已置位，primary event buffer 地址会被清零。没有普通只读接口暴露 `DEVCTRLHLT`、GEVNTCOUNT、GSI write-control 状态、in-flight DMA 或内存写完成 fence。因此最终只能是“多判据 runtime attestation + 失败不 kexec”，不能声称绝对完成。**[S]/[D]**

## 2. 推荐普通 API 顺序（设计；未执行）

前提：ACM acceptance 已结束，host 已关闭 ttyACM/停止数据循环；不推荐使用父/子 driver unbind 或 unload（parent remove 缺 extcon unregister，child unbind 会让 glue 持有复杂半解耦状态），不使用 raw MMIO，不直接操作 clock/reset/regulator。

1. **预载 reader（可选但建议）**：在 USB teardown 前完成 `kexec_file_load()`，只是把 4.19 reader 装入 kexec image，不跳转。目的：缩短“quiesce 验证通过 → 真正 jump”的竞态窗口。若预载失败，不进入 reader handoff。**[设计]**
2. **configfs unbind**：对 gadget 目录 `G=/sys/kernel/config/usb_gadget/g515acc` 写 `none`（或空串）到 `$G/UDC`。立即读回：
   - `$G/UDC` 为空；
   - `/sys/class/udc/a600000.dwc3/function` 为空（function 是 gadget dirname，例如 `g515acc`，不是 `acm.0`）；
   - `/sys/class/udc/a600000.dwc3/state` 精确为小写 `not attached`。
   - 不应把 `gadget: configfs-gadget ready` 当作任何 gate；configfs 不走普通 `composite_bind()` 的 ready INFO。
3. **父 glue mode none**：写 `none` 到 `/sys/bus/platform/devices/a600000.ssusb/mode`。读回必须为 `none`。注意 `cur_role...new_role:none` kmsg 在 DP-active no-op 分支前也会打印，因此它只能证明“请求进入过”，不能单独证明生效。
4. **有界等待 runtime/LPM 判据**：轮询（建议 5 s 内）：
   - `/sys/bus/platform/devices/a600000.dwc3/power/runtime_status` = `suspended`；
   - `/sys/bus/platform/devices/a600000.ssusb/power/runtime_status` = `suspended`；
   - kmsg 中 role none 请求之后出现 `DWC3 in low power mode`；
   - 无 `Trying to go in LPM`、`LPM is not performed`、`wait for SETUP phase timed out`、意外 `Event not allowed`、`dwc is NULL`。
5. **最后再启用 rearm blocker**：在上述 runtime/LPM 判据已满足后，写 `1` 到 `/sys/bus/platform/devices/a600000.ssusb/dynamic_disable`。放在最后是因为其内部 `WAIT_FOR_LPM` 循环无超时；提前写可能把 init 卡死。它不能消灭已发生的竞态，但能阻断之后的 VBUS/ID extcon notify 路径。若项目政策拒绝使用这个 vendor-specific sysfs 接口，则答案是：**现存普通 API 没有可证明无竞态的替代方案**。
6. **jump 前最终瞬时复查**：再次读 UDC state/function、parent mode、child/parent runtime_status，确认 host 侧 5.15 ACM 身份已消失且尚未出现 4.19 reader `22d9:2767`。全部通过才允许 `reboot(LINUX_REBOOT_CMD_KEXEC)`。
7. **失败阻断**：任一必需判据失败、超时、出现异常 marker、mode/runtime 被重新拉起，**不得调用 kexec reboot**。记录 FX3DIAG/FX3ISO 后走既有非 kexec `RESTART` fallback 或让既有 watchdog 复位，保证不进入 4.19 FFS reader。枚举失败本身不必然阻止 capture kexec；**quiesce 失败必须阻止 kexec**。

该顺序的目标不是“声明 DMA 绝对无可能”，而是把正常 API 能做到的关停、再启用抑制和可观察证据最大化，并把剩余不确定性变成硬 gate。

## 3. 判据强度与不足

| 判据 | 能证明 | 不能证明 / 缺陷 |
|---|---|---|
| `$G/UDC` empty + `function` empty + state `not attached` | configfs unbind 在 UDC core 中完成，gadget driver 已解绑 **[S]** | controller 已关、event buffer 已清、DMA 已 drain |
| host 1209:0515 消失 | host 已看到断连 **[D]** | controller/内部 DMA 停止；host 轮询有粒度误差 |
| parent `mode` readback `none` | `vbus_active=false/id=float` 当前软件角色表现 **[S]** | sm_work/core_exit 已完成；也不能证明后续 extcon 不会把它重新改回 peripheral |
| `new_role:none` kmsg | set_role 请求曾进入 **[S]** | DP-active 早退也会出现；不能单独 gate |
| child runtime_status `suspended` | runtime PM 认为 child suspend callback 成功 **[S]** | callback 内部是否真正 halt/cleanup；runtime 状态可在检查后变化 |
| parent runtime_status `suspended` + `DWC3 in low power mode` | glue suspend/LPM 路径完成 **[S]** | child cleanup 的全部硬件效果；严格讲还需结合 child 状态和调用链推断 |
| event buffer cleanup 源码路径 | 若 `DEVCTRLHLT` 置位，GEVNTADR/SIZ 会清零 **[S]** | `DEVCTRLHLT` 当时真的置位；in-flight write 已全局可见/完成；cleanup 无 readback |
| `dynamic_disable=1` 写返回 | 请求已发出 **[S]** | flag 是否真正置位（无 readback）；teardown 原子性；写前竞态不存在 |

`DWC3_GSI_EVT_BUF_CLEAR` 也不能当作清零证明：stop_peripheral 使用 CLEAR，只清 GSI event count；GSI 地址清零只存在于 CLEANUP case 中，而 CLEANUP 不是该 stop 路径，且两个 USB 树内未找到 caller；FREE 只在被拒绝的 parent remove 路径。**[S]**

## 4. extcon/workqueue 竞态结论

- 竞态真实存在：mode write 只排队 sm_work；extcon notifier 可先改 `mdwc->vbus_active/id_state` 再排 `resume_work`；`resume_work` 最终又调用 `dwc3_ext_event_notify`。**[S]**
- `dwc3_ext_event_notify` 开头 flush 当前 sm_work 只序列化“已排队”的旧 work，不为整个 teardown→kexec 窗口建立互斥。**[S]**
- `dynamic_disable` 对之后的事件有抑制：`dynamic_disable && (vbus_active || ID ground)` 时直接 `Event not allowed` return。但它：
  1. 在完成等待后才置 flag；
  2. 无写回 readback；
  3. 内核等待无超时；
  4. 被阻断的 connect event 仍可能先污染 `vbus_active`，使 `mode_show` 变成误导性 `peripheral`。
- 因而正确工程表述是：**mode none + dynamic_disable 可以把窗口压到很小并用最终复查捕捉大多数 rearm；不能在静态上证明零竞态。** 若最终复查失败，只能不 kexec。**[I]/[D]**

## 5. 可实现的阶段预算（不改变现有 170/150/300/330 限制）

数学约束：若等到 170 s watchdog 才 kexec，再加 reader 150 s 生命周期，runner 300 s / wrapper 330 s 无法可靠容纳 stock restore。因此 future acceptance 必须把 jump 提前；不能把旧 draft 的 host 180 s watcher 原样放入主线。

建议硬预算（从 fastboot boot/5.15 init 开始计 T）：

| 阶段 | 截止 | 预算内容 |
|---|---:|---|
| T+0–55 s | 55 s | 既有 supplier chain、controller release、UDC present；失败即进入 capture/teardown 决策，不重试 |
| T+55–75 s | 20 s | configfs bind + host enumeration acceptance；20 s 未 configured/enumerated 即 acceptance FAIL，不再占主窗口 |
| T+75–83 s | 8 s | 可选 ACM fixed-pattern data loop；可裁剪，不是 enumeration 最低验收 |
| T+83–85 s | 2 s | host close/停止流量、记录 SESSION-END 前置 marker |
| T+85–95 s | 10 s | USB teardown：configfs unbind ≤5 s（EP0 0.5 s + RUN/STOP 最坏约 2–4 s），mode none + runtime/LPM poll ≤5 s |
| T+95–100 s | 5 s | dynamic_disable、最终复查、立即 kexec jump；**T+100 是建议 jump hard deadline** |

这样到 170 s wdchild 仍留 70 s 余量；若 reader 完整占 150 s，则其结束约在 T+250，runner 300 s 内还有约 50 s 给 stock reboot/boot_completed，wrapper 330 s 还有额外 30 s。该预算依赖“reader 从 jump 附近开始计 150 s”的保守假设；不能用观察到的旧 timing 作为保证。

## 6. 独立未解决条件：SCM/SPMI

`parallel-scm-kexec-audit-20261129/report.md` 指出：如果 `qcom_scm` 在 live DT 中 bind，kexec 的 `device_shutdown()` 会执行 `qcom_scm_shutdown()`，并无条件 `disable_sdi` + `halt_spmi_pmic_arbiter`。这不是 USB cleanup 能掩盖或解决的问题；本报告只把它列为**独立未解决 handoff 条件**。即使 USB quiesce gate 全绿，SCM/SPMI 条件未闭合时也不能宣称整个 kexec reader handoff 无风险。**[S]/[I]，依 SCM 审计输入**

## 7. 不做/不推荐事项

- 不推荐 parent glue unbind/unload：parent remove 缺 extcon notifier unregister，已有静态 UAF 风险。
- 不推荐 child unbind 作为日常 teardown：glue 多处直接 `platform_get_drvdata(mdwc->dwc3)`，child remove 会清 drvdata，状态耦合未完整审计且风险不对称。
- 不用 child role-switch NONE；它可能默认 DEVICE。
- 不做 raw MMIO，不手工 clock/reset/regulator，不推荐更改 IOMMU/SCM 策略，不扩展新启动候选。

## 8. 最终回答

在目标 5.15 configfs ACM acceptance 后、4.19 kexec FFS reader 前，现有正常 API 的最佳可行方案是：

`configfs UDC none` 完成 gadget/endpoint 收尾 → 父 glue `mode=none` 触发 OTG state machine 的 peripheral stop → runtime PM child suspend 进入 `dwc3_core_exit/event_buffers_cleanup` → parent glue LPM → 最后用父 glue `dynamic_disable=1` 抑制 extcon rearm → 立刻复查并 jump。

但这不是数学意义上的 DMA-complete 证明。它是：**静态可证明的关停调用链 + 运行时多判据 attestation + quiesce 失败不 kexec**。若验收标准要求严格证明“所有 USB DMA 已完成且不可能再写 memory”，现有普通 API 证据不足，必须作为 [D] 在未来设备窗口验证，或在更高层策略上把 kexec 阻断条件保持为保守 fail-closed。
