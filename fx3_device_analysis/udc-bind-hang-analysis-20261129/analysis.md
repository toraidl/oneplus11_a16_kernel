# UDC 绑定同步路径挂起点与最小二分方案

日期：2026-11-29。范围：静态源码分析及现有 D2/D3/D3-lite 记录；本次没有执行任何设备命令或设备操作。下文代码路径以 /home/bruce/kernel_build 为根，判断区分已知事实与源码推断。

## 结论摘要

D3-lite 完成全部 configfs 配置而 D3 只在写 UDC 后失去 capture，强烈把故障窗口收敛到 UDC store 的同步调用链。对 configfs gadget，实际 bind 回调是 configfs_composite_bind()，不是通用 composite.c:composite_bind()。它先同步绑定函数，再由 UDC core 调用 DWC3 udc_start 注册 IRQ，随后因 UDC 注册时 udc->vbus=true，正常情况下同一写入会继续触发 pullup/runtime resume。风险优先级最高的是后半段中的 runtime resume 电源/时钟/PHY/MMIO，以及 DWC3 EP0 命令寄存器轮询；但 ACM 的 TTY 端口分配和 TTY 设备注册发生在创建 functions/acm.usb0 时，早于写 UDC，不能把它误列成 UDC store 内的首要挂点。

## 1. 写 UDC 后的同步调用链

```
configfs 的 UDC 属性 store
  gadget_dev_desc_UDC_store()                    [configfs.c:292-328]
    持有 gi->lock；保存 UDC 名称
    usb_gadget_probe_driver()                    [udc/core.c:1544-1589]
      持有 udc_lock；匹配 a600000.dwc3
      udc_bind_to_driver()                       [udc/core.c:1499-1524]
        driver->bind()                           [configfs 驱动模板]
          configfs_composite_bind()              [configfs.c:1326-1465]
            composite_dev_prepare()              [composite.c:2246-2290]
            遍历配置/函数，usb_add_function()    [configfs.c:1416-1457]
              function->bind() = acm_bind()      [composite.c:314-364; f_acm.c:611-703]
        usb_gadget_udc_start()                   [udc/core.c:1113-1127,1514]
          gadget->ops->udc_start() = dwc3_gadget_start()
                                                   [gadget.c:2871-2893,3052-3059]
            request_threaded_irq()；记录 driver
        usb_udc_connect_control()                [udc/core.c:1518-1520]
          udc->vbus 默认 true                    [udc/core.c:1334-1338]
          usb_gadget_connect()                   [udc/core.c:673-698,1051-1060]
            gadget->ops->pullup() = dwc3_gadget_pullup()
                                                   [gadget.c:2666-2713,3052-3059]
              pm_runtime_get_sync()               [gadget.c:2690-2696]
                DWC3 child resume/core init       [core.c:1832-1855,1917-1976,2012-2039]
                glue resume（若父设备在 LPM）     [dwc3-msm-core.c:4084-4194]
              若 PM 返回正值且尚未连接，才 soft-connect
                                                   [gadget.c:2690-2712]
                core soft reset / event buffers
                __dwc3_gadget_start()             [gadget.c:2788-2868]
                  EP0 OUT/IN enable、EP0 setup TRB、IRQ
                dwc3_gadget_run_stop(true)        [gadget.c:2500-2573]
```

实际 configfs 路径的 driver->bind 来自 configfs 模板：configfs.c:1726-1740 将 .bind 指向 configfs_composite_bind。composite.c:2368-2415 的通用 composite_bind() 是另一种 composite driver 路径；它有助理解 composite 生命周期，但不是这次 configfs 的实际回调。配置函数同步 bind 通过 usb_add_function() 触发：composite.c:314-364。

dwc3_gadget_start() 名字容易误导：UDC core 的 start 回调这里只请求 threaded IRQ 并保存 gadget driver（gadget.c:2871-2893），不执行核心硬件启动。实际硬件 soft-connect 在后续 pullup 回调中执行 dwc3_gadget_soft_connect()，继而 EP0 初始化和 RUN/STOP（gadget.c:2651-2713,2788-2868）。

pullup 有两个条件层次：usb_udc_connect_control() 仅在 udc->vbus 为真时连接；但 UDC core 在 UDC 注册时明确将其置真（udc/core.c:1334-1338），所以没有其他 deactivate 状态干预时，写 UDC 后会同步调用 pullup。usb_gadget_connect() 若 gadget 已 deactivated，只记录 connected 状态、不调用 pullup（udc/core.c:673-698）；当前输入未报告这种 deactivation。进入 dwc3_gadget_pullup() 后，pm_runtime_get_sync() 返回 0 或负数会提前返回；只有返回正值且 pullups_connected 状态需要变化时才继续 soft-connect（gadget.c:2690-2712）。child 和 glue 两级 runtime-PM 回调由各自设备 PM 状态决定，静态链不能断言两者每次都执行。所以“写 UDC 调到 pullup”是源码确定路径，“该次一定执行 soft-connect/完整 resume”则不是，须用运行时 breadcrumb 判定。

## 2. 可能阻塞/无响应的步骤

“可能”指源码存在同步等待、硬件访问或锁等待；不能据此断言本次实际挂在某处。

| 阶段 | 代码位置 | 风险与判读 |
|---|---|---|
| configfs / UDC 锁 | configfs.c:308-327；udc/core.c:1544-1589,1499-1524 | 写操作持有 gi->lock，注册过程持有 udc_lock 并同步调用 bind/start/connect。锁竞争会表现为 store 不返回；D3-lite 降低配置阶段普遍锁问题的可能。breadcrumb 应包住获得锁之后和调用返回点。 |
| composite 与 ACM bind | configfs.c:1416-1457；composite.c:314-364；f_acm.c:611-703 | 分配 string/interface IDs、usb_ep_autoconfig()、请求和描述符对象；通常是 RAM/list 操作及 GFP_KERNEL 分配，没有在 acm_bind() 中 enable 数据端点或 DMA 传输。内存回收/分配可拖慢，但普通返回错误会作为 errno 回到 UDC store。 |
| TTY | f_acm.c:836-854；u_serial.c:1224-1279,1490-1523 | ACM 的 gserial_alloc_line() 在 functions/acm.usb0 实例创建时调用 gs_port_alloc() 和 tty_port_register_device()；全局 tty_register_driver() 是 u_serial 初始化时注册。这两者都早于写 UDC。D3-lite 已越过该步骤，故不是本次 UDC store 中的直接同步挂点。ACM 的 gserial_connect() 和数据端点 enable 在主机配置接口后的 acm_set_alt()（f_acm.c:423-466），不是初次绑定阶段。 |
| UDC start / IRQ | udc/core.c:1511-1519；gadget.c:2871-2893 | request_threaded_irq() 及 IRQ 分配/同步是 start 回调的同步操作；回调本身没有 PHY/MMIO 初始化。start 入口/返回日志可单独切开 bind 与 pullup。 |
| runtime PM、GDSC、clock、PHY | gadget.c:2690-2709；dwc3/core.c:1832-1855,1917-1976,2012-2039；dwc3-msm-core.c:4084-4194,3007-3032 | pm_runtime_get_sync() 可同步等待 DWC3 child runtime resume；child resume 可能 reset、开 clocks、core init 并恢复 gadget。父 glue 处于 LPM 时还会走 dwc3_msm_resume()：互斥锁、interconnect vote、GDSC regulator_enable()、core reset、dwc3_clk_enable_disable()、usb_phy_set_suspend(ss/hs,0) 及 POR/MMIO。底层 provider、bus/寄存器访问失常都可能令 store 卡住或内核失去响应。具体哪些层被执行取决于两级设备的 PM 状态；resume 不必然重新跑完整 PHY init。 |
| DWC3 寄存器命令与轮询 | gadget.c:2500-2573,2651-2664,2788-2868；EP 命令 gadget.c:298-461,571-600 | soft-connect 写 DWC3 寄存器、发 EP0 endpoint commands，并通过 dwc3_gadget_run_stop() 轮询 DSTS；软件循环有 timeout=2000、每轮 sleep 1–2 ms 的上限（约数秒量级），EP 命令有 5000 次轮询上限。若 MMIO readl/writel 本身因 NoC/电源岛/总线故障不返回，软件轮询上限无法生效。 |
| DMA / event / EP0 | gadget.c:4516-4535,2651-2664,2836-2859；EP0 TRB ep0.c:276-285 | EP0 TRB/bounce buffer 在 dwc3_gadget_init()、即 UDC 注册之前 coherent 分配；soft-connect 为 event buffer 编程并以 EP0 TRB 接收 SETUP，可能触及 DMA 地址/控制器访问，但此时尚无 ACM bulk 数据传输。现有 DT 删除 SSUSB iommus 且无 arm_smmu，改变 DMA 隔离/映射风险；它不能解释一个发生在尚未枚举前的纯 TTY 注册挂起。 |

acm_bind() 的 notification request 分配与 usb_ep_autoconfig() 属于同步 bind；acm_set_alt() 中 gserial_connect() 会 usb_ep_enable() IN/OUT 并可能开始 TTY I/O，只有主机后续完成配置才到达（f_acm.c:423-466、u_serial.c:1302-1360）。因此 D3 的“无 USB / capture 失败”不能直接推导到函数数据端点已启用或已发生 USB DMA。

## 3. 为什么 D2 不触发、bind 才触发

D2 已有 UDC 对象注册，说明 DWC3 gadget probe 和 UDC class 对象创建成功；但还没有 gadget driver 绑定。创建 DWC3 gadget 对象、初始化 endpoints、分配 EP0 DMA buffers 与 usb_add_gadget() 在 UDC 注册阶段发生（gadget.c:4502-4600），这和写 UDC 是不同阶段。

只有 configfs UDC store 才调用 usb_gadget_probe_driver()；随后同步执行 gadget driver bind、configfs composite 准备、ACM function bind、UDC start/request IRQ、usb_udc_connect_control() 与 pullup（configfs.c:292-328；udc/core.c:1499-1524）。D2 不执行这些动作，尤其不执行写 UDC 后的 pm_runtime_get_sync()/DWC3 soft-connect 路径。因此“UDC 注册成功”不等于“UDC 已启动并连接”，也不证明 pullup/runtime resume/EP0 command 正常。

写 UDC 时只启用 DWC3 EP0 接收控制请求；ACM 的 bulk/notify function endpoints 在后续枚举 set-configuration/set-interface 后才 enable。D2 与 D3 的分界准确落在 gadget driver 注册与硬件连接这一段。

## 4. 最小二分方案

以下都是下一次获得授权后可采用的候选；本次不运行设备、不改内核源码。风险含实验语义混淆，建议每次只改一个变量。

### A. ACM 改成 ECM/NCM 等非 gserial function

- **改动：** 保持相同 gadget descriptors/configfs/UDC，改用一个已启用且可独立工作的非 gserial function。ECM/NCM bind 路径仍会分配接口、autoconfig endpoints 和 notification request（例如 f_ecm.c:745-775、f_ncm.c:1503-1527）。先离线确认目标构建确实启用该 function 及其依赖；用户列出的 CONFIG_USB_F_ACM/F_FS/LIBCOMPOSITE 不能证明 ECM/NCM 已启用。
- **风险：** ECM/NCM 增加 gether/netdev 依赖，改动不再是单一 gserial 因子；若没有启用或 function 本身创建失败，不能作 hang 归因。UDC start、runtime resume、pullup 和 EP0 公共路径仍保留。
- **预期：** ACM 失败而 ECM/NCM 成功，支持 ACM acm_bind() 或 function instance 特有路径；两者都在相同阶段挂则更支持 composite 公共路径、DWC3 start/pullup/runtime PM。只凭 ECM/NCM 成功不能绝对排除函数相关性。
- **离线可验证：** 可检查 defconfig/最终 .config、模块清单、Makefile/Kconfig 依赖、configfs function 注册名和源码差异；无法离线确认运行时分支。

### B. 加同步 breadcrumb（建议首个定位实验）

- **改动：** 在 gadget_dev_desc_UDC_store() 调用 probe 前/返回后；udc_bind_to_driver() 的 driver bind 前后、udc_start 前后、connect_control 前后；configfs_composite_bind() 的 prepare 前后、每次 usb_add_function() 前后；dwc3_gadget_start() IRQ 请求前后；dwc3_gadget_pullup() runtime get 前后、soft-connect 前后；dwc3_gadget_soft_connect() 的 reset、event setup、EP0 start、run_stop 前后加唯一序号的轻量 pr_info。入口/出口成对记录单调时间戳和返回码。定位点见 configfs.c:292-328,1326-1465、udc/core.c:1499-1524、gadget.c:2651-2713,2788-2893。
- **风险：** 新 printk 改变时序/锁竞争并增加日志量；避免在持锁路径做复杂日志。若硬 hang 位于不可返回的 MMIO，最后一条只能指出进入该调用前。pr_info 只有在目标日志持久化/捕获链可用时才有证据价值；D3 capture_ok=0，需先确认独立于 USB 的日志保存方式。
- **预期：** 最后一个 breadcrumb 即前一个成功边界，下一条未出现的入口/出口将挂点缩窄到一个调用段；入口出现而返回缺失，重点看 pm_runtime_get_sync、EP command 和 run_stop。
- **离线可验证：** 可静态审核 diff、日志点覆盖和锁上下文；本次不做构建或设备验证。

### C. 写 UDC 后立即 kexec / 缩短窗口

- **改动：** 作为保护窗口策略，预先准备独立的定时恢复路径，再启动 UDC 写入；只有写入返回时，紧接 kexec 才能在同一流程中执行。日志采样须先于恢复动作，并记录明确的 UDC write enter/return marker。
- **风险：** UDC store 是同步调用；若内核卡在其中，顺序脚本到不了“写后 kexec”。另起用户态 watchdog 也只能处理调度仍可运行的软卡死；MMIO hard hang、CPU/IRQ/SError 故障不保证触发 kexec。立即 kexec 还可能截断采集和最后日志 flush。
- **预期：** 若 store 已返回，立即 kexec 可缩短后续运行窗口；若 store 未返回而观察窗结束/系统停止，只证明 hang 持续到截止，不定位具体函数。因此“90 秒改 2 秒”不是路径二分。
- **离线可验证：** 可审阅 shell 控制流、超时和日志顺序；不能证明目标机上的 watchdog/kexec 对该故障有效。本条不是首个诊断实验。

### D. 先做无设备的函数/回调路径审计（最小且零副作用）

- **改动：** 用目标最终 .config、模块清单和构建产物确认 ACM、ECM/NCM 的确切可用性；核实 configfs function instance 创建发生在 UDC write 之前；核实 gadget 是否可能 deactivated，以及目标采用的 dwc3_msm_resume 状态。
- **风险：** 静态配置和目标实际加载的 kernel/module 可能不匹配；静态结论不能取代动态 trace。
- **预期：** 将 TTY 注册从 UDC 同步链移除；明确 pullup/runtime PM 是否必经，避免无效的 gserial vs non-gserial 试验。
- **离线可验证：** 是；推荐第一步，可用现存源码/配置/manifest 完成，不产生设备风险。

## 5. 推荐顺序与判定标准

1. **先固定现有事实和静态构建身份。** 检查 D3 运行所用 kernel config、function 是否在写 UDC 前创建成功及是否有 deactivation。若 ACM 实例创建日志成功，TTY alloc/register 不再列为 UDC-store 首选挂点；若最终 config 与源码不匹配，先停在此处，避免错误映射路径。
2. **优先准备 breadcrumb 与独立日志保存方案，再做一次短窗 bind。** 关键判据：最后成功边界在 configfs bind / UDC start / pullup / runtime resume / soft-connect 哪一段；至少需有 bind 入口和 store 返回状态。若日志依赖正在验证的 USB 通道或 capture 仍为 0，先不重跑，完善离线日志捕获设计。
3. **按 breadcrumb 最后边界做单变量替换。** 若停在 function bind，再选可用 ECM/NCM 作 A/B；若已进入 pullup/runtime resume，不先换 function，因为公共 DWC3 路径相同。标准：同一构建、相同配置之外唯一变量；函数变化后是否越过原边界。
4. **恢复保护与恢复策略另行评审。** “写后立即 kexec”只用于 store 返回后的窗口缩短；若预设恢复依赖用户态，须承认不覆盖不可调度硬挂起。确认采集先完成、恢复标记明确，才作为安全边界；它不替代 breadcrumb。

## 6. 判定边界

- **已实机确认（来自用户输入/记录）：** D2 的 DWC3 probe、PHY init、GDSC vote、UDC 注册成功；D3 写 UDC 后约 90 秒无 USB 且 capture_ok=0；D3-lite 配置到 ACM symlink 后不写 UDC，capture_ok=1、result=CONFIGURED、无 oops/BUG/SError。记录：fx3_device_analysis/exp-boot1/device-logs/usbfix-msm-dwc3-d3lite-20261129/d3-bind-hang-20261129.md:3-38。
- **源码已证实：** configfs UDC store 同步调用 UDC probe/bind/start/connect；UDC 初始 vbus 为 true；ACM tty port 在 function instance 创建时分配；ACM 的 gserial connect/data endpoints 在后续 set_alt；DWC3 pullup 可同步触发 PM/runtime resume。
- **静态推断：** 当前故障在 D3 的 write_UDC 调用区间；尚不能在 composite function bind、IRQ start、runtime resume、PHY/MMIO 和 EP0/DWC3 command 等候选之间定点。没有 SError/oops 不能排除硬件总线 hang；“无 USB”也不能证明是否已 pullup。
- **未知：** D3 该次最后一个成功内核函数/PC、线程状态、UDC vbus 运行时值是否被其他路径改写、实际卡住的 MMIO/PM provider，以及 arm_smmu 缺失是否与此 hang 有因果关系。
