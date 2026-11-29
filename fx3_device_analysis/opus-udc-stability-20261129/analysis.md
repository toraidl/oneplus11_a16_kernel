# UDC 绑定致系统失稳：软件层失败模式、最小验证与里程碑

日期：2026-11-29。性质：纯主机侧静态分析（源码、DT、.config、既有记录）。**未执行 adb/fastboot，未操作设备，未改动任何既有目录。**

## 0. 路径约定与证据等级

| 简称 | 实际路径（相对 /home/bruce/kernel_build） | 说明 |
|---|---|---|
| `M/` | `fx3_device_analysis/dwc3-skip-phy-runtime-20261129/modules/` | D3-P 使用的 dwc3-msm 源码（`dwc3-msm-core.c`、`dwc3-msm-ops.c`）；与 D3 所用版本的差异只在 `skip_phy_runtime` 分支 |
| `K/` | `fx3_device_analysis/usb-phy-core-private-build-20261129/builds/src-baseline/` | controlled 5.15 内核树与 `.config` |
| `V/` | `oneplus11_a16/kernel_platform/msm-kernel/` | vendor interconnect 源码（`qnoc-kona.ko` 等的来源） |
| `DT` | `fx3_device_analysis/combined-armb-scm-r1-stagea-r1-20261129/candidate/combined-v3e.dts` | 删除 `iommus` 之前的基础 DT（D2/D3 在此基础上只删了 ssusb 的 `iommus`） |
| `I/` | `fx3_device_analysis/msm-dwc3-consumer-stage-d1-20261129/d3/` | D3 系列的 init、cmdline |

证据等级：**[实测]** 来自设备记录；**[源码]** 源码可直接证实；**[推断]** 基于源码/DT 的工程推断，未经运行验证。

### 已有事实（不重复论证）

- [实测] D2：DWC3 probe、PHY init、GDSC vote、UDC 注册成功，日志含 `dwc3 msm iommu domain not available`（`exp-boot1/device-logs/usbfix-msm-dwc3-d2-20261129/d2-udc-registered-20261129.md:10-19`）。
- [实测] D3-lite 配置全成功但不写 UDC → 正常；D3 写 UDC → capture_ok=0（`.../usbfix-msm-dwc3-d3lite-20261129/d3-bind-hang-20261129.md:5-8,12-32`）。
- [实测] D3-MS（mass_storage）同样失败 → 公共路径（`.../usbfix-msm-dwc3-d3ms-20261129/d3ms-common-path-20261129.md:5-13`）；D3-P（skip_phy_runtime）、D3-E（子进程绑定）也失败（`.../usbfix-msm-dwc3-d3p-20261129/UDC-BIND-STATUS-20261129.md:5-12`）。
- [实测] 5.15 下加载 arm_smmu 时，`arm_smmu_device_cfg_probe()` 读 ID0 即挂，而 stock 4.19 同一 DT 可读（`fx3_device_analysis/arm_smmu-hang-investigation-20261129/ROOT-DECISION.md:5-17`）。**这条是本报告排序的关键旁证。**

## 1. 写 UDC 后"第一次 USB DMA"到底发生在哪里

写 UDC 的同步链已在 `udc-bind-hang-analysis-20261129/analysis.md:11-41` 给出，这里只补充 **DMA 时序**：

1. `udc_bind_to_driver()`：`driver->bind()` → `usb_gadget_udc_start()` → `usb_udc_connect_control()`（`K/drivers/usb/gadget/udc/core.c:1510-1520`）。bind 与 udc_start 只做内存分配与 `request_threaded_irq()`，**没有 USB 主设备 DMA**。
2. `udc->vbus` 在注册时被置为 true（`K/drivers/usb/gadget/udc/core.c:1335`），所以 connect_control 必然走 `usb_gadget_connect()` → `dwc3_gadget_pullup()`（`core.c:1051-1061`）。
3. pullup → `pm_runtime_get_sync()`（`K/drivers/usb/dwc3/gadget.c:2690`）→ glue 若已 autosuspend（`M/dwc3-msm-core.c:6114-6115`，1 s autosuspend）则走 `dwc3_msm_resume()`（`M/dwc3-msm-core.c:4098` 起；其中总线投票在 `:4128`）。
4. `dwc3_gadget_soft_connect()`：core soft reset → `dwc3_event_buffers_setup()` → `__dwc3_gadget_start()` → `dwc3_gadget_run_stop(true)`（`K/drivers/usb/dwc3/gadget.c:2651-2663`）。
5. `__dwc3_gadget_start()` 末尾 `dwc3_ep0_out_start()`（`gadget.c:2857`）→ `dwc3_ep0_start_trans()` 发 `DEPCMD_STARTTRANSFER`（`K/drivers/usb/dwc3/ep0.c:63-78,276-287`）。**控制器在这一刻第一次以总线主设备身份从 DDR 取 EP0 TRB**；随后 `dwc3_gadget_enable_irq()`（`gadget.c:2859`）打开 DEVTEN，RUN 之后控制器开始向 event buffer 写事件（第二类 DMA）。
6. 同一窗口内还有 vendor kretprobe：`__dwc3_gadget_start` 入口触发 `DWC3_GSI_EVT_BUF_SETUP`，把 3 个 GSI event buffer 地址写进 `GEVNTADR(1..3)`（`M/dwc3-msm-ops.c:170-182,255-269`；`M/dwc3-msm-core.c:3276-3310`；DT 中 `qcom,num-gsi-evt-buffs = <0x03>` 位于 `DT:17187`）。

结论：D2 从未让控制器做过主设备访问；D3 系列每一次都在 pullup 之后、RUN 之前或刚 RUN 时第一次发起 DMA。**"寄存器访问正常（D2）/首次 DMA 即全局失效（D3）"这一分界与"DMA 通路未就绪"高度吻合。** 还有一个旁证：D3 的 host 侧 90 s 内"无 USB"（`d3-bind-hang-20261129.md:7`）。EP0 取 TRB 在 RUN/STOP 之前，若在这里卡住，D+ 上拉根本不会出现，host 不会产生任何枚举事件。不过 usb-watch 只看已枚举设备，这个旁证偏弱，见 §3.2。

## 2. 问题 1：无 IOMMU 驱动、DT 去掉 iommus 时，首次 DMA 的软件层失败模式（按工程概率排序）

### P1（最高）：apps-SMMU 硬件仍在通路上，但 5.15 下无人管理、无人供电/投票，首个 USB 事务卡在 TBU/TCU

- [源码/DT] 删除 `iommus` 只改变 Linux 的 dma_ops 选择（于是走直连/swiotlb），**不会把 USB 从硬件 SMMU 通路上移走**。USB 的 SID 为 0x0（基础 DT `iommus = <0x47 0x00 0x00>`，`DT:17170`；`0x47` 即 apps-smmu，`DT:11487`），落在 `anoc_1_tbu` 的 `qcom,stream-id-range = <0x00 0x400>` 内（`DT:11489-11494`）。也就是说，USB 的每个 AXI 事务都要经过 anoc_1_tbu；TBU 对未缓存的 stream 需要向 TCU 查询 SMR/S2CR。
- [实测] 5.15 下 TCU 寄存器窗口（ID0）读即挂（`ROOT-DECISION.md:5-17`），说明在 5.15 的运行状态中 TCU 很可能处于无时钟/无投票/不可响应状态。stock 4.19 中 apps-smmu 和 TBU 节点都带 `qcom,msm-bus` 投票（`DT:11481-11485,11495-11499`），5.15 下 `arm_smmu.ko` 未加载（`I/init_kexecfull.c:1607-1609` 被注释），这些投票一个都不存在。
- 失效表现：TBU 拿不到 TCU 应答 → USB 主事务永不完成 → AXI/NoC 挂死。这类挂死**没有软件超时可以介入**（DWC3 的命令轮询上限也救不了 MMIO/总线层的 stall），最终由安全侧 NoC 错误处理或看门狗复位整机，Linux 来不及留下任何日志。即使 TCU 有响应，bootloader 残留的 SMMU 状态（`sCR0.USFCFG=1` 让未匹配 stream 报 fault，或残留 SMR 指向 bootloader 页表）也会造成 fault 或错误翻译。驱动不读 `qcom,skip-init`（`DT:11474`；`ROOT-DECISION.md:10`）。
- 与已知事实的吻合度：同时解释"PHY/寄存器正常、首次 DMA 即全局失效、无 oops 无日志、与 function 种类无关"。

### P2：USB→DDR 的 NoC 带宽投票完全缺失，数据通路依赖 bootloader 残留

- [源码] dwc3-msm 用 `of_icc_get(dev, "usb-ddr"/"usb-ipa"/"ddr-usb")` 取路径，出错一律置 NULL（`M/dwc3-msm-core.c:398-409,5887-5891`）。基础 DT 的 ssusb 只有旧式 `qcom,msm-bus,*`（`DT:17191-17194`），没有 `interconnects` 属性，所以 `of_icc_get()` 直接返回 NULL（`K/drivers/interconnect/core.c:547-552`）。之后 `icc_set_bw(NULL, …)` 立即返回 0（`K/drivers/interconnect/core.c:626-633`），`dwc3_msm_update_bus_bw()` 也就成了静默空操作（`M/dwc3-msm-core.c:3775-3804`，resume 中调用于 `:4128`）。D1-C 日志 "No interconnects found / Using default bus votes" 与此一致（`M/dwc3-msm-core.c:5778,5875`；PROGRESS.md:5180）。
- [源码] init 只加载 `icc-debug/icc-bcm-voter/icc-rpmh`（`I/init_kexecfull.c:1611-1613`），**没有加载 kona 的 NoC provider `qnoc-kona.ko`**（它存在于 `V/../out/kona-thinlto/staging/.../interconnect/qcom/`），基础 DT 里也没有 `qcom,kona-*_noc` provider 节点。所以 Linux 侧对 USB 通路的投票为零。
- [源码] kona 拓扑：`xm_usb3_0 → qns_a1noc_snoc → qnm_aggre1_noc → gem/llcc → ebi`（`V/drivers/interconnect/qcom/kona.c:125-134,1096-1104,962-970`）。其中 `qnm_aggre1_noc` 属于 BCM **SN7，非 keepalive**（`kona.c:2278-2283`）；TCU 自身的主端口 `alm_sys_tcu` 属于 BCM **SH2，也非 keepalive**（`kona.c:2199-2204`）。而配置通路所在的 CN0（包含 `qhs_usb3_0`）是 keepalive（`kona.c:2121-2128`）。这就解释了**为什么 CPU 读写 USB 寄存器（D2）可以，USB 主设备访问 DDR 却得不到保证**。
- 注意陷阱 [源码]：之前建议"只在 DT 补 interconnects"（`UDC-BIND-STATUS-20261129.md:46-48`）本身不够。provider 未注册时 `of_icc_get()` 返回 `-EPROBE_DEFER`，dwc3-msm 又把它置成 NULL，结果仍是零投票。反过来，如果加载 `qnoc-kona.ko`，`get_bw` 桩返回 0（`V/drivers/interconnect/qcom/icc-rpmh.c:152-159,459`），节点注册时立即 `provider->set()`（`V/drivers/interconnect/core.c:978-996`），非 keepalive BCM 会被**主动提交为 0**（`V/drivers/interconnect/qcom/bcm-voter.c:66-115`），可能把 bootloader 残留的 SN7/SH2 投票清掉。所以 provider 与 USB 的 `interconnects` 必须同时到位，不能单独上任何一个。
- 与 P1 的关系：TBU/TCU 的可用性本身依赖 NoC 投票（stock 中 apps-smmu/TBU 的 msm-bus 投票即为此）。P1 与 P2 很可能是**同一根因的两个侧面**："DMA 通路（NoC + SMMU）在 5.15 下没有任何 Linux 侧所有者"。

### P3：GSI event buffer 在绑定窗口被编程，指向未初始化的 IPA/GSI 语境

- [源码] DT 指定 3 个 GSI 事件缓冲（`DT:17187-17188`）；probe 时 `DWC3_GSI_EVT_BUF_ALLOC`（`M/dwc3-msm-core.c:5689,3075-3110`）分配，`__dwc3_gadget_start` 的 kretprobe 入口把它们写进 `GEVNTADR(1..3)` 并置 `GSI_EN`（`M/dwc3-msm-ops.c:170-182`；`M/dwc3-msm-core.c:3276-3310`）。IPA/usb_bam 未加载。
- 判断：普通 function 的端点使用 interrupter 0，这些缓冲理论上闲置，因此概率中低。但它与首次 DMA 在同一时刻发生，二分时必须把它当成一个独立变量。

### P4：绑定窗口里的软件 oops，被配置放大成"无日志的立即重启"

- [源码] `CONFIG_PANIC_ON_OOPS=y`、`CONFIG_PANIC_TIMEOUT=-1`（`K/.config:6845-6847`），cmdline 带 `reboot=panic_warm` 且没有 `panic=`（`I/cmdline.txt`）。任何 oops 都会立即热复位，而 ramoops 不跨重启（`UDC-BIND-STATUS-20261129.md:31`）。所以"直接重启、无日志"**不能区分硬件挂死与软件 panic**。
- 候选：kretprobe 入口 `entry_dwc3_gadget_run_stop` 在 kprobe 上下文调用 `dev_info()`、`sched_set_normal()`（`M/dwc3-msm-ops.c:65-92`）；`entry_dwc3_gadget_pullup` 进入 `usb_redriver_*`（`M/dwc3-msm-core.c:3264-3275`）。这些在 vendor 量产 5.15 上是常规代码，概率中低，但区分成本极低（见 §4.1 的 `panic=0`）。

### P5：绕过 vendor OTG 状态机直接 pullup，glue 处于"无 VBUS"状态

- [源码] vendor 设计中，pullup 前 `dwc3_otg_start_peripheral()` 会做 GSI 事件缓冲 setup、`dwc3_override_vbus_status(true)`、DBM reset、perf/QoS 投票、设定 core_clk 速率（`M/dwc3-msm-core.c:6773-6851`）。configfs 写 UDC 走的是 UDC core 路径，`vbus_active` 可能为 0，glue 也可能处于 power-collapse 后的刚恢复状态（`:4334` 的 suspend 分支以 `!vbus_active` 为条件）。核心又被强制成 gadget 模式（`d2-udc-registered-20261129.md:15`）。
- 判断：这更容易导致"不枚举"，而不是"全局挂死"；只有当它与 P1/P2 叠加（例如访问未上电的块）时才会升级为整机失效。概率中低。

### P6（低）：DMA 地址/一致性不匹配

- 掩码设为 64 位（`M/dwc3-msm-core.c:6085-6091`），而 TBU 的 `qcom,iova-width = <0x24>`（36 位，`DT:11494`）。SM8250 的 DRAM 物理地址一般在 2^36 以内，ssusb 节点也没有 `dma-coherent`（`DT:17166-17200` 中无此属性），所以缓存一致性错配不成立，越界概率低。只有在 P1 的"残留翻译"情形下，地址问题才有意义。

### 已基本排除

ACM/gserial（D3-MS）、PHY runtime（D3-P）、configfs 本身（D3-lite）、父子进程等待（D3-E）。另外 bus AXI 时钟 `bus_aggr_clk` = `GCC_AGGRE_USB3_PRIM_AXI_CLK`（DT `clocks` 第 3 项 `<0x16 0x07>`，`DT:17166-17200`；`V/include/dt-bindings/clock/qcom,gcc-sm8250.h:21`）由 glue 在 resume 中打开（`M/dwc3-msm-core.c:3815-3870`），时钟缺失不是首要怀疑对象。

**排序汇总：P1 ≈ P2（同一根因的两面）> P3 > P4 > P5 > P6。**

## 3. 问题 2：`of_icc_get()` 为空、带宽投票缺失，会不会造成系统级不稳定？

### 3.1 结论

**会，而且表现正好是"寄存器能访问、首次 DMA 整机挂死并复位、无日志"。** 理由：

1. 零投票本身不会在 probe/寄存器阶段暴露问题，因为配置 NoC 的 CN0 是 keepalive（`kona.c:2121-2128`），D2 全部通过。
2. 主设备通路 SN7（aggre1→SNoC）和 TCU 主端口 SH2 都不是 keepalive，状态完全取决于 bootloader 残留以及 RPMh 中其他子系统的聚合投票。如果残留为零或在 handoff 中被撤销，**第一笔 USB 主事务就会在 NoC 上 stall**。NoC stall 不会以可恢复错误的形式返回给 DWC3 驱动，而是演化成总线挂死或安全侧的 NoC 错误处理，最后整机复位。
3. 投票缺失与 SMMU 无主（P1）相互放大：TBU→TCU 的查询同样要走 NoC。

需要注意：这是**条件性**结论。它的真假取决于 bootloader 是否留下了 SN7/SH2 投票，而 Linux 侧目前无法读取 RPMh 的 BCM 状态。因此必须实验验证，不能只靠静态分析下结论。

### 3.2 最小软件改动的验证方式（按代价从低到高）

| 序号 | 改动 | 优点 | 局限 |
|---|---|---|---|
| A | **零改动核对**：在下一次本来就会执行的成功运行（D3-lite 类）中，抓 `/sys/kernel/debug/interconnect/`（`CONFIG_DEBUG_FS=y`，`K/.config:6762`），确认没有 provider 节点、ssusb 没有 path | 无风险；把"零投票"从推断升级为实测 | 只能证实"Linux 没投票"，不能证实"通路断了" |
| B | **专用 BCM keepalive 投票模块**（与 `tbu-gdsc-vote-20261129` 同样的套路）：在 UDC 写入前，只用 cmd-db + bcm-voter 的导出接口对 SN7（`qnm_aggre1_noc`）和 SH2（`alm_sys_tcu`）各提交一个固定的 active/wake 投票；不加载 `qnoc-kona.ko`，不改 DT、不改 dwc3-msm | 单变量、可回退、不碰 provider 注册（避开 §2-P2 的"主动清零"陷阱） | 需要离线确认 bcm-voter/icc-rpmh 导出符号和 cmd-db 中 `SN7`/`SH2` 的地址；只投 NoC，不解决 TCU 时钟以外的 SMMU 配置问题 |
| C | 完整方案：DT 增加 kona NoC provider 节点 + 加载 `qnoc-kona.ko` + ssusb 增加三条 `interconnects`/`interconnect-names` | 走正路，可长期保留 | 改动大、变量多，失败时没有诊断价值，不适合作为验证 |

判读：B 若让绑定越过原挂点（系统继续到 kexec、host 出现枚举事件），P2 成立；若仍以同样方式失效，P2 降级，P1 中"SMMU 配置/TCU 本体"部分上升。

## 4. 问题 3：拿不到内核日志时的常规缩范围手段

### 4.1 无需改内核源码（启动参数 / init / 主机侧）

1. **`panic=0`（覆盖 `CONFIG_PANIC_TIMEOUT=-1`）**：软件 panic 会停机不再重启；外部复位（NoC/TZ/看门狗）照样重启。只需观察"重启 vs 永久卡住"，就能区分 P4 与 P1/P2。代价是卡住时需要用按键组合手动重启，必须事先确认这台测试机的物理恢复手段。
2. **主机侧被动观测**：运行期间在开发机上开 `dmesg -w` 和 usbmon，而不只是 usb-watch 轮询 lsusb。只要 host 看到连接或描述符读取错误（如 `device descriptor read/64, error -110`），就说明已经 RUN/STOP 并上拉 D+；完全没有事件，则挂点在 RUN 之前（EP0 取 TRB 的位置，`gadget.c:2857`）。
3. **只用 HS**：DT 设 `maximum-speed = "high-speed"`，把 SS PHY/QMP 链路从 pullup 阶段剔除。这是单变量改动，适合在 pullup 阶段的二分中使用。
4. **`regulator_ignore_unused`**：排除 regulator late cleanup 在约 30 s 时关掉 bootloader 留下的、5.15 无人认领的电源。`clk_ignore_unused` 已经测过，而且对模块化注册的 gcc 时钟无效（PROGRESS.md:3790-3800），不必重复。

### 4.2 极小的内核侧改动

5. **分阶段绑定（最推荐，见 §5）**：写 UDC 前把 `udc->vbus` 置 false。`usb_udc_vbus_handler(gadget, false)` 在未连接时只更新标志（`K/drivers/usb/gadget/udc/core.c:1072-1081`、`1051-1061`），这样 bind 和 udc_start 照常执行，但**不会 pullup、不会 resume、不会首次 DMA**。之后如需连接，可以单独写 `/sys/class/udc/a600000.dwc3/soft_connect`，它会绕过 vbus 直接 connect（`core.c:1644-1672`）。
6. **只启用控制端点**：上一步其实已经做到"只到 EP0"。要进一步把"取 TRB 的 DMA"与"RUN/STOP"切开，需要在 `__dwc3_gadget_start` 处加参数门控，跳过 `dwc3_ep0_out_start()`，但这会改动 GKI dwc3 核心，建议放到第二轮。
7. **去掉 GSI 变量**：在 DT 删掉 `qcom,num-gsi-evt-buffs`（`DT:17187`），GSI_EVT_BUF_SETUP 就会因 `!mdwc->gsi_ev_buff` 直接 break（`M/dwc3-msm-core.c:3278-3279`），用来单独排除 P3。
8. **更简单的 function**：ACM/mass_storage 已覆盖。空 config 在 bind 阶段就返回 -EINVAL，到不了 pullup（`K/drivers/usb/gadget/configfs.c:1360`；PROGRESS.md:5215），不能作为二分用。

### 4.3 取证通道建设（与 USB 解耦）

9. ramoops 放到 bootloader 和 stock 都不会覆盖、且热复位后保留的区域（目前 `0xB0000000` 不保留，`UDC-BIND-STATUS-20261129.md:31`），配合 `reboot=panic_warm`。
10. crashkernel 预加载 reader（`UDC-BIND-STATUS-20261129.md:38-40`）：只覆盖 P4（软件 panic），对 P1/P2 的总线挂死无效。应在 `panic=0` 判定为"软件 panic"之后再投入。

## 5. 问题 4：只允许再做一次实验时，选哪个

### 选择：**"绑定但不上拉"**（写 UDC 前置 `vbus=false`），其余与 D3 完全一致

**为什么选它，而不是直接修投票/SMMU：**
- 结果两种都有信息量。成功时一次性证明 bind/udc_start/IRQ 正常，并把挂点钉在 pullup→resume→首次 DMA 段；失败时则排除整个 DMA 假设族（P1/P2/P3/P6 都不可能在不 pullup 的情况下触发）。
- 成功分支可以**拿到完整日志**（系统会正常到 kexec），这是目前唯一能在该阶段取得内核侧证据的办法。B（BCM 投票）若失败，仍然拿不到日志。
- 成功分支本身就是一个**稳定中间里程碑**（gadget 已绑定、未连接、系统稳定）。

**最小实现**（离线可构建，不改 GKI 核心、不改 dwc3-msm、不改 DT）：
- 新增一个只有十几行的外部模块：通过 `bus_find_device_by_name(&platform_bus_type, NULL, "a600000.dwc3")` 拿到 dwc3 设备，`platform_get_drvdata()` 得到 `struct dwc3 *`，再调用 `usb_udc_vbus_handler(dwc->gadget, false)`，并打印 `FX3-DEFER-PULLUP done`。`struct dwc3` 布局取自 `K/drivers/usb/dwc3/core.h`，沿用现有 ABI 审计流程。
- init 在 `UDC registered` 之后、configfs 步骤之前加载它；写 UDC 处（`I/init_kexecfull.c:643-644`）保持不变。
- 写 UDC 之后、kexec 之前，**只做被动读取**：`write_UDC` 的返回值；`/sys/class/udc/a600000.dwc3/state`；`/sys/devices/platform/soc/a600000.ssusb/power/runtime_status` 及 dwc3 子设备的同名文件；`/proc/interrupts` 中 dwc3 行连读两次（检查 IRQ 风暴）；`dmesg` 中含 `dwc3|msm-dwc3|udc|configfs` 的行。**不要读 dwc3 debugfs regdump**（会触发 MMIO 和 runtime resume）。
- 主机侧同时运行 `dmesg -w`，只观察，不作为变量。

**预期与判据：**

| 结果 | 判定 | 含义 / 下一步 |
|---|---|---|
| `write_UDC rc>0`、`UDC state=not attached`、capture_ok=1、diagnostic_chain_ok=1、dwc3 IRQ 计数稳定、host 无任何 USB 事件 | **成功** | bind+udc_start+IRQ 正常；故障确定在 pullup 之后（resume/soft-connect/EP0 取 TRB/RUN）。下一步按 P2→P1 顺序做 §3.2-B 投票模块，或做 §4.2-6 的 EP0 门控 |
| capture_ok=0，失效方式与 D3 相同 | **失败** | 故障在 bind/udc_start，DMA 假设族整体降级。重点转向 `request_threaded_irq()` 之后的 IRQ 风暴（bootloader 残留的 GEVNTCOUNT/中断电平，参见 `gadget.c:2871-2893`）和 configfs_composite_bind 公共段；下一次实验改为 `panic=0` 判别 |
| capture_ok=1 但 `write_UDC` 返回错误 | **无效** | 绑定没有走完，结论不成立；修正后重做，不能计入二分 |
| capture_ok=1 但 host 出现枚举事件 | **无效** | vbus 门控没有生效（例如 vendor `dwc3_otg_start_peripheral` 的 force pullup，`M/dwc3-msm-core.c:6847-6851`），需检查模块加载顺序 |

## 6. 问题 5：bring-up 的合理中间里程碑

| 里程碑 | 判据 | 状态 |
|---|---|---|
| M0 控制器就绪 | DWC3 probe、PHY init、GDSC vote、UDC 注册，系统稳定到 kexec | **已达成**（D2） |
| M1 绑定稳定 | gadget 绑定但不上拉，系统稳定，日志完整（即 §5 的实验） | 下一步 |
| M2 取证独立 | 至少一条不依赖 USB 的失败取证路径：`panic=0` 判别 + 保留型 ramoops 或 crashkernel + host usbmon | 与 M1 并行建设 |
| M3 DMA 通路有主 | Linux 对 USB→DDR（SN7）、TCU（SH2）有明确投票，且 apps-SMMU 状态可知（短期 bypass 要有书面依据，长期修复 ID0 挂起） | 依赖 M1 结论 |
| M4 EP0 枚举 | 只用 HS、单一 function、soft_connect 手动上拉；host 读到设备描述符并完成 SET_CONFIGURATION | — |
| M5 数据面 | 单 function（ACM 或 FunctionFS）完成双向 bulk 传输，系统稳定、可重复 ≥3 次 | — |
| M6 回归正式架构 | 恢复 `iommus` 并让 arm_smmu 正常接管（translated DMA）；SS 链路；按需加入 GSI/IPA | — |

原则：每个里程碑**单变量推进**；未达到 M2 之前，不重复任何"预期会整机失效且无日志"的运行（与 `d3-bind-hang-20261129.md:51` 的约束一致）。M3 之前的所有 USB 数据结论都只在"SMMU bypass"的语义下成立，不能用于 DMA 隔离或安全结论（`d2-udc-registered-20261129.md:44-45`）。

## 7. 未知项与风险

- bootloader 退出时 SN7/SH2 的残留投票、SMMU `sCR0`/SMR 状态都未知，Linux 侧目前无法读取。P1、P2 仍是推断。
- 本文行号以 D3-P 的 dwc3-msm 源码为准。D3 本身使用的模块与它只差 skip_phy_runtime 分支，但仍需在实现时对照实际构建产物复核。
- §5 的外部模块依赖 `struct dwc3` 布局，必须使用 controlled 树的 `core.h` 并通过现有 ABI 审计。
- `panic=0` 会让软件 panic 时设备停住不重启，需要人工恢复，执行前确认物理恢复手段。
