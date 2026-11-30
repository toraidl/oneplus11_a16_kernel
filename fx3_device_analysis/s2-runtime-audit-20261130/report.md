# Find X3 S2 IOMMU / USB 运行期审计

日期：2026-11-30  
范围：只读检查 S2 运行捕获、构建记录及指定 Linux 5.15 源码；未操作设备、未构建、未改源文件。  
目标镜像：`3aacacb2c6323a596da96300d505ba1e3ad4520a82ed44ca138782eade901a6d`

输入路径说明：任务给出的 `msm-dwc3-consumer-stage-d1-20261129/builder/s2_insert.c` 不存在；本次读取到的 S2 插入源码位于 [`s2-iommus-20261130/builder/s2_insert.c`](</home/bruce/kernel_build/fx3_device_analysis/s2-iommus-20261130/builder/s2_insert.c>)。

## 结论速览

- **CONFIRMED：S2 通过 M4 的核心验收。** `a600000.ssusb` 成功加入 IOMMU group 0，DWC3 UDC 注册并绑定，主机持续枚举 `1d6b:0104`，随后采回了有效的 4 MiB DBGC/ramoops 数据。此结论覆盖父设备 SMMU attach、真实 pull-up/基本 USB 枚举和观测到的捕获传输；不等同于完整的 CDC ACM tty 用户场景验收。
- **CONFIRMED：`dwc3 msm iommu domain not available` 是子设备私有 domain 查询未命中。** 查询传入 `a600000.dwc3` 子设备；IOMMU group 0 加入者则是 `a600000.ssusb` 父设备。`linux,sysdev_is_parent` 正是让 DWC3 DMA 走父设备。
- **CONFIRMED：`disabling translation` 来自 apps-SMMU 的 shutdown/remove 路径，在 kexec handoff 期间。** 它出现在 UDC BOUND、host enumeration、`kexec_file_load_rc=0` 之后，不是枚举期间的 S2CR 运行期变化证据。
- **UNKNOWN：捕获流是否由标准 host `cdc_acm` + device `ttyGS0` 用户态读写产生。** 现有材料记录了 USB endpoint 读出 DBGC，不记录 host 驱动绑定、`/dev/ttyACM*`、device `/dev/ttyGS0` 的打开者或端点归属。
- **HYPOTHESIS：实际 DWC3 DMA 走父设备的 IOMMU DMA ops/默认 translated domain。** DTS、driver path、group 0 与无 fault 的实际传输都支持这一结论；本次没有记录运行时 `dma_ops` 指针、IOVA 映射表或 SMMU 寄存器快照，故不能把映射细节标成现场直接读回的 CONFIRMED。

## 1. `dwc3 msm iommu domain not available` 的来源和原因

### 1.1 调用对象

**CONFIRMED：** 该字符串位于 `dwc3_msm_iommu_get_domain()`，日志由 MSM glue 设备 `mdwc->dev` 发出；函数实际查询的是 `iommu_get_domain_for_dev(&mdwc->dwc3->dev)`，即 DWC3 子设备。查询发生在 OTG state machine 转入 `DRD_STATE_IDLE` 后。[`dwc3-msm-core.c:6887-6900,6949-6950`](</home/bruce/kernel_build/oneplus11_a16/kernel_platform/msm-kernel/drivers/usb/dwc3/dwc3-msm-core.c:6887>)

S2 捕获中的两条设备身份是明确的：

- `16.493200`：`msm-dwc3 a600000.ssusb: Adding to iommu group 0`
- `16.562225`：`msm-dwc3 a600000.ssusb: dwc3 msm iommu domain not available`

这两条均见本次 DBGC 原始捕获 [`ffs-capture-attempt-1.bin`](</home/bruce/kernel_build/fx3_device_analysis/exp-boot1/device-logs/usbfix-msm-dwc3-s2-iommus-20261130/ffs-capture-attempt-1.bin>)；第一条的设备前缀明确为 `a600000.ssusb`。

### 1.2 为什么 parent 有 group，child 查询仍返回 NULL

**CONFIRMED：** `iommu_get_domain_for_dev()` 只对传入设备执行 `iommu_group_get(dev)`；设备没有自己的 `iommu_group` 时直接返回 NULL，不会按 parent 查找。[`iommu.c:2327-2342`](</home/bruce/kernel_build/oneplus11_a16/kernel_platform/msm-kernel/drivers/iommu/iommu.c:2327>) IOMMU core 的 “Adding to iommu group” 日志使用被加入的那个 `dev` 名称。[`iommu.c:902-958`](</home/bruce/kernel_build/oneplus11_a16/kernel_platform/msm-kernel/drivers/iommu/iommu.c:902>)

**CONFIRMED：** S2 DT 把 `iommus = <apps-smmu SID 0>` 放在 `/soc/ssusb@a600000` glue 父节点；DWC3 的子节点没有单独的 `iommus`。Linux 5.15 的 `of_iommu_configure()` 注释明确指出它不会沿设备树向上找 parent IOMMU。[`of_iommu.c:110-169`](</home/bruce/kernel_build/oneplus11_a16/kernel_platform/msm-kernel/drivers/iommu/of_iommu.c:110>) 因此这不是“父设备 `of_iommu_configure` 没完成”：父设备已成功被 SMMU 识别、加组；子设备无自己的 group，查询子设备当然为 NULL。

**CONFIRMED：** `linux,sysdev_is_parent` 在 DWC3 core 中令 `dwc->sysdev = dwc->dev->parent`。[`core.c:1397-1402`](</home/bruce/kernel_build/oneplus11_a16/kernel_platform/msm-kernel/drivers/usb/dwc3/core.c:1397>) S2 构建报告记录该属性仍在、父设备具备 `iommus`，并且只给父设备加入了新 `iommus` 属性。[`s2-iommus/report.md`](</home/bruce/kernel_build/fx3_device_analysis/s2-iommus-20261130/report.md>)

**CONFIRMED：** 这条报错函数只在找到 domain 后给其安装 `dwc3_msm_smmu_fault_handler`；domain NULL 分支只输出错误。它并未返回或提供 DMA mapping domain。故应把它定性为 glue 的私有 fault-handler/domain lookup 对象选错，而不是 DWC3 core DMA 已无 domain 的直接证据。

### 1.3 不是 `atomic` 配置造成的

**CONFIRMED：** `qcom,iommu-dma = "atomic"` 是 SMMU default-domain 配置：Qualcomm QSMMU 代码将其选为 `IOMMU_DOMAIN_DMA`，并在 domain mapping 配置里置 `atomic=1`。[`arm-smmu-qcom.c:2809-2832`](</home/bruce/kernel_build/oneplus11_a16/kernel_platform/msm-kernel/drivers/iommu/arm/arm-smmu/arm-smmu-qcom.c:2809>) [`arm-smmu.c:2065-2099`](</home/bruce/kernel_build/oneplus11_a16/kernel_platform/msm-kernel/drivers/iommu/arm/arm-smmu/arm-smmu.c:2065>) 它不会替子设备创建 group，也不会让 `iommu_get_domain_for_dev(child)` 继承父设备的 domain。

**CONFIRMED：** 原始捕获显示 SMMU probe 最终 `probe_success_exit ret=0`，父设备加组，`DWC3-PROBE ... udc=PRESENT`；日志链和有效捕获见 [`ffs-validation-attempt-1.txt:18-24`](</home/bruce/kernel_build/fx3_device_analysis/exp-boot1/device-logs/usbfix-msm-dwc3-s2-iommus-20261130/ffs-validation-attempt-1.txt:18>)。因此“domain 查询 NULL = IOMMU 初始化失败”与本次事实不符。

## 2. ACM/DWC3 DMA 实际路径及私有 domain 影响

### DMA 路径

**CONFIRMED（源码路径）：** `linux,sysdev_is_parent` 令 DWC3 core 的 DMA device 指向 `a600000.ssusb`。core 的 event buffer 通过 `dma_alloc_coherent(dwc->sysdev, ...)` 分配；DWC3 gadget 的 TRB pool、EP0 TRB、endpoint request map/unmap 也使用同一个 `dwc->sysdev`。[`core.c:401-419`](</home/bruce/kernel_build/oneplus11_a16/kernel_platform/msm-kernel/drivers/usb/dwc3/core.c:401>) [`gadget.c:496-520`](</home/bruce/kernel_build/oneplus11_a16/kernel_platform/msm-kernel/drivers/usb/dwc3/gadget.c:496>) [`gadget.c:1580-1600`](</home/bruce/kernel_build/oneplus11_a16/kernel_platform/msm-kernel/drivers/usb/dwc3/gadget.c:1580>) [`gadget.c:4516-4533`](</home/bruce/kernel_build/oneplus11_a16/kernel_platform/msm-kernel/drivers/usb/dwc3/gadget.c:4516>) EP0 setup request也以 `dwc->sysdev` 映射。[`ep0.c:999-1047`](</home/bruce/kernel_build/oneplus11_a16/kernel_platform/msm-kernel/drivers/usb/dwc3/ep0.c:999>)

**HYPOTHESIS（最符合证据的运行时实现）：** DMA 由 parent `a600000.ssusb` 的 group 0 default translated DMA domain 处理，经 `iommu_dma_ops` / `dma-iommu` 映射后交给 apps-SMMU SID 0；不是由 `dwc3_msm_iommu_get_domain()` 的 child 查询决定，也不是预期走 dma-direct。`iommu_setup_dma_ops()` 在 domain 为 DMA domain 时将 `dev->dma_ops` 设为 `iommu_dma_ops`；该 ops 提供 coherent alloc 与 map/unmap。[`dma-iommu.c:1338-1388`](</home/bruce/kernel_build/oneplus11_a16/kernel_platform/msm-kernel/drivers/iommu/dma-iommu.c:1338>) 本次没有现场读取 parent 的 `dma_ops` 或 IOVA，故此处保留 HYPOTHESIS。

**CONFIRMED：** 私有查询 NULL 不会阻断 ACM/DWC3 core 的 buffer mapping 调用，因为 core 传的是 `dwc->sysdev`（父设备）。**HYPOTHESIS：** 它会让 MSM glue 自定义 fault handler 未安装到实际父 domain，削弱该自定义 fault telemetry；应仍可从 arm-smmu 通用 fault handler 的日志/寄存器字段诊断 fault。

## 3. `arm-smmu ... disabling translation` 的来源和时机

**CONFIRMED（源头）：** 文本由 `arm_smmu_device_remove()` 在 `context_map` 或 `secure_context_map` 非空时打印，随后 unregister IOMMU、写 `sCR0.CLIENTPD` 并关电源；`arm_smmu_device_shutdown()` 直接调用 remove，platform driver 的 `.shutdown` 指向该函数。[`arm-smmu.c:4054-4088,4292-4295`](</home/bruce/kernel_build/oneplus11_a16/kernel_platform/msm-kernel/drivers/iommu/arm/arm-smmu/arm-smmu.c:4054>)

**CONFIRMED（本次时序）：** 捕获顺序为 `GADGET result=BOUND`（25.563247）→ `FX3ISO: kexec_file_load_rc=0`（41.730205）→ `disabling translation`（41.730792）→ `kexec_core: Starting new kernel`（41.731901）。源码中 `kernel_kexec()` 调 `kernel_restart_prepare("kexec reboot")`；`kernel_restart_prepare()` 调 `device_shutdown()`；device core 对设备调用 `.shutdown`。[`kexec_core.c:1171-1187`](</home/bruce/kernel_build/oneplus11_a16/kernel_platform/msm-kernel/kernel/kexec_core.c:1171>) [`reboot.c:77-83`](</home/bruce/kernel_build/oneplus11_a16/kernel_platform/msm-kernel/kernel/reboot.c:77>) [`core.c:4570-4577`](</home/bruce/kernel_build/oneplus11_a16/kernel_platform/msm-kernel/drivers/base/core.c:4570>) 这与 SMMU `.shutdown` 路径完整吻合。

**CONFIRMED：** 主机 `usb-watch.log:45-68` 连续 24 个一秒采样看见 `1d6b:0104`，之后 `:71` 起恢复为 stock `22d9:2767`；SMMU “disabling”发生在 kexec handoff 之后段，而非本次枚举窗口。[`usb-watch.log:45-71`](</home/bruce/kernel_build/fx3_device_analysis/exp-boot1/device-logs/usbfix-msm-dwc3-s2-iommus-20261130/usb-watch.log:45>) 

**CONFIRMED：** 本次该行应定性为 kexec/shutdown 清理，不是运行中 S2CR/domain 变化的证据，也不表示枚举失败。它确实会在 handoff 时关闭 SMMU translation；若 kexec 没有成功切换而继续留在旧内核，则需另行核查 shutdown 后恢复，但本次随后出现 `Starting new kernel`。

## 4. host 枚举与 ACM 数据面的证据边界

**CONFIRMED：** configfs 写 UDC 的日志 `rc=13` 是 `write()` 成功写入 13 字节（`"a600000.dwc3\n"`），不是 errno 13。`gadget_write_step()` 记录原始 write 返回字节数，并以其是否等于输入长度判成功；紧随其后的 `verify_UDC rc=0` 和 `GADGET result=BOUND` 也通过。[`init_kexecfull.c:570-584,703-723`](</home/bruce/kernel_build/fx3_device_analysis/msm-dwc3-consumer-stage-d1-20261129/s1_early/init_kexecfull.c:570>)

**CONFIRMED：** host `usb-watch.log` 连续看见配置中声明的 `1d6b:0104` 24 秒；捕获还有 `android_work: sent uevent USB_STATE=CONFIGURED`（20.068080）。这足以判定基本 EP0 device/config enumeration 与稳定连接完成，不只是 UDC 注册或 gadget bind。

**CONFIRMED：** FFS reader 读到 endpoint `0x81` 的 `4,194,304` bytes；验证文件将载荷识别为有效 `ramoops_dbgc_raw`，含 5.15.197 banner 和诊断链。[`ffs-read-attempt-1.log:1-2`](</home/bruce/kernel_build/fx3_device_analysis/exp-boot1/device-logs/usbfix-msm-dwc3-s2-iommus-20261130/ffs-read-attempt-1.log:1>) [`ffs-validation-attempt-1.json`](</home/bruce/kernel_build/fx3_device_analysis/exp-boot1/device-logs/usbfix-msm-dwc3-s2-iommus-20261130/ffs-validation-attempt-1.json>) 因此已观测的 USB 捕获端点有实际数据传输；没有 context/global SMMU fault、reset 或 Oops 记录。[同一 DBGC 捕获](</home/bruce/kernel_build/fx3_device_analysis/exp-boot1/device-logs/usbfix-msm-dwc3-s2-iommus-20261130/ffs-capture-attempt-1.bin>)

**UNKNOWN：** 目前没有 host `cdc_acm` driver bind / `/dev/ttyACM*`、device `/dev/ttyGS0` 被用户态打开、DTR/line coding、双向已知 payload echo 的记录。ACM function `set_alt()` 会调用 `gserial_connect()` 建立 ttyGS link；但其调用不代表用户空间 reader/writer 已打开该 tty。[`f_acm.c:430-475`](</home/bruce/kernel_build/oneplus11_a16/kernel_platform/msm-kernel/drivers/usb/gadget/function/f_acm.c:430>) FFS reader 对 endpoint `0x81` 的传输不能单独证明 standard CDC ACM tty 路径、双向数据或端点绑定细节。

**CONFIRMED / UNKNOWN：** host 描述符、`USB_STATE=CONFIGURED` 和 4 MiB 捕获证明 M4 所需的枚举及被测传输；若 M5 定义为“ACM tty 用户数据双向稳定通信”，仍需上述 tty/driver/已知负载证据。SMMU 映射是这些被测传输能工作的强证据，但没有读回每个 IOVA/PTE 或故障寄存器，不能推成完整映射审计。

## 5. M5 / M6 风险与最小验证

### 风险清单和判别证据

1. **CONFIRMED：私有 fault-handler lookup 的设备对象不匹配。** 当前用 child 查 domain，日志缺少“dwc3 msm iommu fault handler registered”。M5/M6 若遇 fault，应保留通用 arm-smmu IRQ 输出；若要补齐 MSM 自定义 handler，目标应改为 `mdwc->dev`（父 ssusb）或等价的 `dwc->sysdev`，不要给 child 凭空造独立 domain。
2. **UNKNOWN：ACM tty userspace 路径。** host 检查 `cdc_acm` probe、interface driver symlink、`/dev/ttyACM*`；device 检查 `/dev/ttyGS0` 是否存在、open/read/write 用户、DTR/`SET_LINE_CODING` 和 `gserial_connect`。执行有序双向已知字节/校验和测试，并同步记录 host usbmon/URB status、设备 `ttyGS0` read/write 计数及 ACM endpoint queue/completion。
3. **HYPOTHESIS：若发生 DMA fault，arm-smmu 通用日志足以区分“没 ACM reader”与翻译错误。** 保留 `Unhandled arm-smmu context fault`、`FAR`/IOVA、`FSR`、`FSYNR0/1`、`context bank#`、`SID`、`TTBR0`、`TCR`；源码默认 fault report输出这些字段，Qualcomm helper还读 FSR/FSYNR/FAR、CBFRSYNRA/SID。[`arm-smmu.c:731-802,990-1030`](</home/bruce/kernel_build/oneplus11_a16/kernel_platform/msm-kernel/drivers/iommu/arm/arm-smmu/arm-smmu.c:731>) 若可在受控诊断窗口读寄存器，再配 SMMU `SMR/S2CR`、对应 CB `SCTLR/TTBR0/TCR/FSR/FAR` 与 SID；不要只依据 “no data” 推 fault。
4. **UNKNOWN：端点 buffer/队列是否支持长时间双向压力。** 同步记录 host bulk/interrupt URB 的 submit/completion/status/actual length；DWC3 `GEVNTADRLO/HI`、`GEVNTCOUNT`、endpoint `DEPCMD`/TRB 地址与请求完成日志；ACM `usb_ep_queue()` 失败、STALL/timeout、tty 无 reader 与 SMMU fault 时间戳对齐。无 SMMU FAR/FSR fault 且 host URB 未提交/ACM 没有请求队列，倾向 tty/host/队列问题；有 fault 且 SID/IOVA/CB 指向 USB consumer，则为 SMMU DMA 问题。
5. **CONFIRMED：当前无 ICC path。** 本次 probe 输出 `No interconnects found.` / `Using default bus votes`，源码对缺失 `interconnect-names` 返回错误后走默认 bus vote 配置。[`dwc3-msm-core.c:5741-5751,5845-5862`](</home/bruce/kernel_build/oneplus11_a16/kernel_platform/msm-kernel/drivers/usb/dwc3/dwc3-msm-core.c:5741>) 这没有阻止 24 秒枚举或 4 MiB 捕获。
6. **HYPOTHESIS：目前不应把补 DWC3 ICC vote 当作 M5 的前置改动。** 现有实测通过了 M4 和所观测捕获传输；ICC/带宽更多影响持续高吞吐、latency/电源状态，当前没有过流、丢包、URB 延迟或 bus vote failure 的证据。只有 M5 的高负载/长时结果显示吞吐退化，再核对 interconnect path/provider/vote；先不要同时改 DT/ICC/domain。
7. **HYPOTHESIS（M6结构风险）：** `qcom,skip-init` 下单个 SID/consumer attach 成功，不证明多 consumer、不同 probe 顺序或后续运行期 suspend/resume 的 SMR/CB 分配安全。若 M6 扩大 consumer 集或测 warm/handoff 路径，保留 SMR/S2CR/CB 分配及 TBU fault 证据，逐项扩展。

### M5 最小改动建议

- **优先零功能改动：** 在相同 S2 上补 host `cdc_acm`/`ttyACM` 与 device `ttyGS0` 状态记录，并做有校验的双向 payload；同时采 host URB 与设备 ACM queue/completion。这样先证实哪一层缺数据。
- **若要补观测代码：** 仅把 `dwc3_msm_iommu_get_domain()` 的 domain lookup 从 DWC3 child 改为真实 IOMMU consumer parent (`mdwc->dev` / `dwc->sysdev`)，并保留返回值/fault handler 注册日志；此改动用于 fault 诊断，不是已证明的 ACM DMA 修复。
- **暂不改动：** 不移除 S2 `iommus`、不改 `qcom,iommu-dma="atomic"`、不改 SMMU 翻译策略；不先补 ICC。若 M5 出现故障，先用 fault FAR/SID/CB、host URB 与 endpoint queue 证据确定方向，再做单变量修复。

## 证据索引

- S2 构建/DT：[`fx3_device_analysis/s2-iommus-20261130/report.md`](</home/bruce/kernel_build/fx3_device_analysis/s2-iommus-20261130/report.md>)
- 本次 S2 原始 USB/SMMU capture：[`ffs-capture-attempt-1.bin`](</home/bruce/kernel_build/fx3_device_analysis/exp-boot1/device-logs/usbfix-msm-dwc3-s2-iommus-20261130/ffs-capture-attempt-1.bin>)
- 运行结果/host 观察：[`ffs-validation-attempt-1.txt`](</home/bruce/kernel_build/fx3_device_analysis/exp-boot1/device-logs/usbfix-msm-dwc3-s2-iommus-20261130/ffs-validation-attempt-1.txt>)、[`ffs-read-attempt-1.log`](</home/bruce/kernel_build/fx3_device_analysis/exp-boot1/device-logs/usbfix-msm-dwc3-s2-iommus-20261130/ffs-read-attempt-1.log>)、[`usb-watch.log`](</home/bruce/kernel_build/fx3_device_analysis/exp-boot1/device-logs/usbfix-msm-dwc3-s2-iommus-20261130/usb-watch.log>)、[`test.log`](</home/bruce/kernel_build/fx3_device_analysis/exp-boot1/device-logs/usbfix-msm-dwc3-s2-iommus-20261130/test.log>)

## 最后 200 字总结

**CONFIRMED：S2 已达到 M4：apps-SMMU 父设备 attach、真实 UDC bind、主机 EP0/config 枚举及 4 MiB 捕获传输均成功。两个日志分别是 child 查询父 domain 的私有 fault-handler 未命中，以及 kexec shutdown 关闭 SMMU；都不是本次枚举失败。M5 最小先验证 host cdc_acm/ttyACM 与设备 ttyGS0 双向 payload、同步采 URB/队列和 SMMU fault 字段；必要时仅把私有 domain lookup 改到 parent。当前不需先改 ICC 或 SMMU DMA 配置。**
