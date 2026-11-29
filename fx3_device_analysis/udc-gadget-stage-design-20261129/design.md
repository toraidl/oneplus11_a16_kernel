# D3：UDC / FunctionFS gadget 绑定边界设计

**性质：纯静态分析；未操作设备、未执行 adb/fastboot/su、未访问 `/dev`、未构建或改动内核。** 本报告不是 D1/D2/D3 实机验收，也不代表当前存在 UDC。

## 结论和前置边界

D3 只能在 D1 已证明 apps-SMMU provider 正常绑定、D2 已独立审定 PHY 初始化边界后进行。当前可用的最新实机证据仍是 D0：`msm-dwc3` 驱动已注册，但 `a600000.ssusb` 因 `15000000.apps-smmu` 未就绪而 defer，UDC 不存在；因此 D3 尚不可开始，也没有 UDC/FunctionFS 运行时证据（`fx3_device_analysis/exp-boot1/device-logs/usbfix-msm-dwc3-d0-20261129/d0-runtime-20261129.md:8-17,42-46`; `fx3_device_analysis/PROGRESS.md:5168-5170`）。

严格区分：

1. **驱动注册**：`msm-dwc3` platform driver 存在。
2. **控制器 probe/绑定**：`a600000.ssusb` 与 `msm-dwc3` 绑定，建立 DWC3 child 并完成 PHY/core 初始化。
3. **UDC 注册**：DWC3 gadget 初始化把 UDC 加入 `/sys/class/udc`。
4. **gadget bind**：configfs composite gadget/function 绑定到 UDC。
5. **枚举和数据路径**：外部 USB host 发起枚举、endpoint transfer。D3 gate 到第 4 层为止；不执行第 5 层。

## 1. UDC 注册条件，以及 DRD / ID / VBUS

### 1.1 何时注册 UDC

`msm-dwc3` probe 只有在它的 suppliers/资源已可用后才能继续；其运行时状态机 `DRD_STATE_UNDEFINED` 调用 `dwc3_msm_core_init()`。后者依次初始化 HS PHY、按最大速率初始化 SS PHY，再 `of_platform_populate()` 建立 `snps,dwc3` child。DWC3 child 必须成功 probe，且进入 peripheral 或 OTG-device 路径，才会执行 `dwc3_gadget_init()`（`oneplus11_a16/kernel_platform/msm-kernel/drivers/usb/dwc3/dwc3-msm-core.c:5552-5597,6924-6950`; `oneplus11_a16/kernel_platform/msm-kernel/drivers/usb/dwc3/core.c:1296-1337`）。

`dwc3_gadget_init()` 分配 gadget/event/endpoint 资源并调用 `usb_add_gadget()`；UDC core 为其建立 UDC class device，并在 `/sys/class/udc` 可见。这里代码调用的是 `usb_add_gadget()`（本分支的 UDC-core API），不要误写为源码使用 `usb_add_gadget_udc()`（`oneplus11_a16/kernel_platform/msm-kernel/drivers/usb/dwc3/gadget.c:4502-4600`; `oneplus11_a16/kernel_platform/msm-kernel/drivers/usb/gadget/udc/core.c:1292-1344`）。

固定 peripheral 模式会直接走 gadget init；OTG 模式则由 DWC3 DRD 角色变化创建/销毁 gadget。DWC3 自身在 OTG 分支读取 `DWC3_OSTS.CONIDSTS`：ID float (`id=1`) 选择 device，ID grounded (`id=0`) 选择 host；device 分支才调用 `dwc3_gadget_init()`（`oneplus11_a16/kernel_platform/msm-kernel/drivers/usb/dwc3/drd.c:328-409`; `oneplus11_a16/kernel_platform/msm-kernel/drivers/usb/dwc3/core.c:1326-1331`）。

### 1.2 当前 `dr_mode="drd"` 的解析陷阱

有效合并 DT 的 child 实际写 `dr_mode = "drd"`（`fx3_device_analysis/combined-armb-scm-r1-stagea-r1-20261129/candidate/combined-v3e.dts:17197-17212`）。内核本分支的合法枚举只有 `host`、`peripheral`、`otg`；`drd` 不匹配：DWC3 通用解析得到 `USB_DR_MODE_UNKNOWN`，随后 `dwc3_get_dr_mode()` 将 unknown 设为 OTG。若硬件 IP 版本不低于 3.30a 且没有 `usb-role-switch`，DWC3 core 随后会把 OTG 改为 peripheral；其他版本/配置留在 OTG（`oneplus11_a16/kernel_platform/msm-kernel/drivers/usb/common/common.c:175-200`; `oneplus11_a16/kernel_platform/msm-kernel/drivers/usb/dwc3/core.c:48-103`）。因此不可仅凭 DTS 字符串断言它被解释成 peripheral 或 OTG。

MSM glue 有自己的 `dr_mode` parser，也不接受 `drd`，会把它保存成 `USB_DR_MODE_UNKNOWN`（`dwc3-msm-core.c:348-353,5689-5693`）。当前 DT 的 `ssusb` 没有 `extcon` 或 `usb-role-switch` 属性（`combined-v3e.dts:17166-17212`）；在两者都不存在时，glue 的 switch default 会设 `vbus_active=true`，并排队运行状态机（`dwc3-msm-core.c:6145-6178`）。这是一个默认进入 device/VBUS 语义的静态风险，不是已观测到的实际角色。

若由 extcon 供给角色，glue 分别订阅 `EXTCON_USB`（VBUS/B-session）和 `EXTCON_USB_HOST`（ID/host），并同步初始状态（`dwc3-msm-core.c:4760-4820`）；ID notifier 将 extcon USB_HOST 事件映射为 ID ground/float，VBUS notifier 更新 vbus_active（`dwc3-msm-core.c:4637-4666,4670-4724`）。在状态机中 ID grounded 选择 host，ID float 且 B-session-valid 选择 peripheral；ID float 但无 B-session 时保持 idle/允许 suspend（`dwc3-msm-core.c:6952-7008,7012-7025`）。D3 不得写 role-switch/debugfs 或人为伪造 ID/VBUS 来让 peripheral 启动。

## 2. Provider 依赖及 D1/D2 后剩余条件

| 依赖 | 静态依据 | D3 前置判断 |
|---|---|---|
| apps-SMMU/IOMMU | 父设备 `ssusb` 有 `iommus`、`qcom,iommu-dma="atomic"`；D0 已实测因 `15000000.apps-smmu` 不 ready 而 defer（`combined-v3e.dts:17166-17172`; `d0-runtime-20261129.md:13-17`; `PROGRESS.md:5168-5170`） | D1 必须完成 `arm_smmu` 正确 ABI、apps-SMMU 绑定和 `ssusb` probe；仅有 `soc:dma_dev` 或 SMMU 模块加载 rc=0 不够。保留有效 DT 的 IOMMU 语义，不采用 bypass 变体。 |
| HS/SS PHY | glue 解析 child 的 `usb-phy` 两项并要求两项可取得；`core_init` 会实际调用 `usb_phy_init()`（`dwc3-msm-core.c:5696-5710,5561-5572`） | D2 必须明确真实 PHY provider、rails/clocks/GDSC 覆盖及 init 结果；单纯 provider bind 不等于 init。 |
| GDSC / clocks / reset | `USB3_GDSC-supply`、六个 clock 和 `core_reset` 在有效 DT；probe 获取时钟/GDSC，runtime resume 才 enable（`combined-v3e.dts:17179-17185`; `dwc3-msm-core.c:4532-4611,6079-6088`） | D1/D2 需要确保 provider 已注册并只读确认 consumer vote/时钟。避免误把本阶段观察 UDC 等同于电源/PHY 安全证明。 |
| redriver | probe 开始处调用 `usb_get_redriver_by_phandle()`，失败进入 error；模块 softdep 中也列 PHY/EUD（`dwc3-msm-core.c:5924-5930,7353-7355`） | D0 依赖闭包曾包含 redriver/eud/phy-generic；未来 D1/D2 包必须再次逐模块/ABI 审核，不能只凭旧运行结果推定新包齐全（`d0-runtime-20261129.md:21-27`）。 |
| interconnect、PDC/IRQ | probe 解析 interconnect；`pwr_event_irq` 是 mandatory（`dwc3-msm-core.c:5949-5977`; 既有设计 `msm-dwc3-consumer-stage-design-20261129/design.md:76-77`） | 保持 D1/D2 已有 gate 通过；资源 defer/fail 时不进入 D3。 |
| extcon / USB role switch | glue 仅在 DT 有 `extcon` 或 `usb-role-switch` 时注册对应机制；当前有效 `ssusb` 未列这两个属性（`dwc3-msm-core.c:6096-6143`; `combined-v3e.dts:17166-17212`） | 当前 extcon 不是 probe provider 硬依赖，但 ID/VBUS 默认策略必须在 D3 前审清；不得删掉/绕过已有角色机制。 |
| Gadget/FunctionFS 软件栈 | 当前 exact image 已内建 gadget、configfs、FunctionFS 和 ConfigFS-F-FFS（见 §3） | 无需新增 USB function 模块；必须由单一受控用户态实例准备 FunctionFS descriptors/strings，并人工显式绑定。 |

**D1/D2 完成后的 D3 入场门**：同一候选镜像/同一次 kexec 中，`a600000.ssusb` 已绑定；D1 的 apps-SMMU/group domain 只读证据和 D2 的 PHY/GDSC/clock gate 均通过；无 probe defer、SMMU fault、oops/BUG/WARN。若 `dr_mode="drd"` 仍原样保留，D3 记录这个解析不匹配为未关闭风险，不能把“udc 出现”解释成角色状态正确。

## 3. FunctionFS/configfs 最小验证

### 3.1 当前 5.15 config 是否满足

精确镜像 config 有：`CONFIG_USB_DWC3=y`、`CONFIG_USB_DWC3_DUAL_ROLE=y`、`CONFIG_USB_GADGET=y`、`CONFIG_USB_LIBCOMPOSITE=y`、`CONFIG_USB_F_FS=y`、`CONFIG_USB_CONFIGFS=y`、`CONFIG_USB_CONFIGFS_F_FS=y`、`CONFIG_CONFIGFS_FS=y`、`CONFIG_EXTCON=y`（`fx3_device_analysis/iommu-cma-provider-stage-a-20261129/source/kernel/exact-image.config:4602-4605,4662,4692,4702,4709-4723,5407,6178`; 独立 IKCONFIG 同值：`fx3_device_analysis/parallel-opencode-glm-dwc3-20261129/evidence/exact-vmlinux-ikconfig.txt:4602-4605,4662,4692,4702,4709,4721,5407,6178`）。`USB_DWC3_DUAL_ROLE` 是同时启用 host/gadget 能力的 DWC3 mode choice，不要把 config 中 `# CONFIG_USB_DWC3_GADGET is not set` 单独解读成无 gadget 支持（`oneplus11_a16/kernel_platform/msm-kernel/drivers/usb/dwc3/Kconfig:24-50`）。因此 FunctionFS + configfs 的内核配置满足。DWC3 MSM glue 是额外 vendor 模块，历史设计记录为 `CONFIG_USB_DWC3_MSM=m`，其可加载性与 UDC 是否出现仍由 D1/D2 实机 gate 决定（`fx3_device_analysis/msm-dwc3-consumer-stage-design-20261129/design.md:156-159`; D0 的加载和 defer 结果：`d0-runtime-20261129.md:8-17,23-27`）。

### 3.2 最小用户态序列（未来经授权的 D3）

1. 先只读确认 `/sys/class/udc/a600000.dwc3` 出现，且无其他 configfs gadget 的 `UDC` 已绑定。确认外部 USB host 未连接；D3 不做 host 枚举。
2. mount configfs（若尚未挂载），创建独立 gadget `/sys/kernel/config/usb_gadget/fx3-d3`，填最少合法 VID/PID、device/config strings 与 config 属性。
3. 创建 `functions/ffs.d3`，将其链接到 `configs/c.1/ffs.d3`。FunctionFS mount 使用相同 instance 名，例如挂载 `functionfs` source `d3` 到 `/dev/usb-ffs/d3`（mount 会以该 source 创建 FFS instance：`drivers/usb/gadget/function/f_fs.c:1571-1605,1655-1662`）。
4. 启动一个受控的最小 FFS userspace helper：打开 `/dev/usb-ffs/d3/ep0`，按 FunctionFS ABI 依次写有效 descriptors 和 strings；保持 ep0/FunctionFS 实例存活，不向任何 endpoint queue/read/write 数据。内核只有收到两者并创建 epfiles 后才将 FFS 置为 ACTIVE；FunctionFS bind 要求状态为 ACTIVE（`f_fs.c:350-395,1864-1877`）。这一步是配置/绑定准备，不是 USB data-path 测试。
5. 最后把 `a600000.dwc3` 写入 gadget 的 `UDC` 属性以绑定 composite gadget。该 configfs store 会调用 `usb_gadget_probe_driver()`；绑定时 core 执行 composite bind、UDC start 和连接控制（`drivers/usb/gadget/configfs.c:292-328`; `drivers/usb/gadget/udc/core.c:1499-1524`）。**这一步会让 gadget 准备响应 host；不插入/连接 host，不执行 endpoint 传输，不写 UDC `soft_connect`。**
6. 只读采集 §5 路径、内核日志和当前 role/UDC state。完成后若要 unbind，应在授权的 D3 操作中将 configfs `UDC` 置 `none`，停止 helper 并卸载 FFS；不得以 kexec 代替正常 unbind/cleanup。

## 4. USB DMA 的 parent sysdev、translation 与只读证据

`snps,dwc3` 有 `linux,sysdev_is_parent`，DWC3 core 因而把 `dwc->sysdev` 设为父 `ssusb` 设备；event buffer、EP0 TRB/bounce buffer 通过 `dma_alloc_coherent(dwc->sysdev, ...)` 等 DMA API 使用该父设备（`combined-v3e.dts:17197-17203`; `drivers/usb/dwc3/core.c:1392-1403,401-421`; `drivers/usb/dwc3/gadget.c:4514-4536`）。父 `ssusb` 的有效 DT 使用 `iommus` 并设 `qcom,iommu-dma="atomic"`（`combined-v3e.dts:17166-17172`）。Qualcomm SMMU default-domain 选择代码把 `atomic` 映射为 `IOMMU_DOMAIN_DMA`（`drivers/iommu/arm/arm-smmu/arm-smmu-qcom.c:2809-2830`）；Linux sysfs ABI 定义 `DMA` 表示该 group 的 DMA transactions 经 IOMMU 翻译，`identity` 才是 bypass（`oneplus11_a16/kernel_platform/msm-kernel/Documentation/ABI/testing/sysfs-kernel-iommu_groups:33-50`）。**因此静态预期是 translated DMA，而非 bypass；D0 实机尚未有 apps-SMMU provider，所以当前并无此域/映射的实机证明**（`d0-runtime-20261129.md:13-17,42-46`）。

未来只读确认：解析 `/sys/bus/platform/devices/a600000.ssusb/iommu_group` symlink 得 group 编号；读取 `/sys/kernel/iommu_groups/<N>/devices/` 确认 `a600000.ssusb` 成员；读取 `/sys/kernel/iommu_groups/<N>/type`，预期 `DMA`，并检查 `/sys/bus/platform/devices/15000000.apps-smmu/driver` 指向 arm-smmu。只读 `type`；此 sysfs 属性在内核中技术上可写，D3 明确不写它（`oneplus11_a16/kernel_platform/msm-kernel/drivers/iommu/iommu.c:587-624`; ABI `oneplus11_a16/kernel_platform/msm-kernel/Documentation/ABI/testing/sysfs-kernel-iommu_groups:33-59`）。`identity`、无 group、无 driver symlink 或 apps-SMMU 未绑定均 FAIL/STOP。`DMA` group 是默认域/translation 模式的证据，不等于已验证某一 USB buffer 的 IOVA/PTE 或真实 bus transaction；D3 不做任何 DMA transfer，故不得报告数据路径已验证。

## 5. 最小 D3 gate：UDC 注册 + gadget bind，不做数据路径

### 注册 gate（只读）

- `/sys/bus/platform/drivers/msm-dwc3/a600000.ssusb` 存在：glue driver 已绑定。
- `/sys/class/udc/a600000.dwc3/` 存在：UDC 已注册。读取 `state`、`function`、`current_speed`、`maximum_speed`（属性由 UDC core 建立；`current_speed` 在无 host 时可能为 `UNKNOWN`，不得要求已枚举：`drivers/usb/gadget/udc/core.c:1310-1344,1676-1744`）。
- 既有 init 诊断 marker 是 `FX3DIAG: UDC registered`，该 marker 在候选 init 中来自只读存在性检查 `/sys/class/udc/a600000.dwc3`（`fx3_device_analysis/msm-dwc3-consumer-stage-d0-20261129/candidate/init_kexecfull.c:1405`）。

### bind gate（只读）

- `/sys/kernel/config/usb_gadget/fx3-d3/UDC` 内容等于 `a600000.dwc3`。
- `/sys/kernel/config/usb_gadget/fx3-d3/configs/c.1/ffs.d3` 链接存在；`/sys/class/udc/a600000.dwc3/function` 返回 `fx3-d3`（configfs 用 gadget 名作为 driver function；`configfs.c:1877-1882`; UDC `function` sysfs：`udc/core.c:1686-1696`）。
- `/dev/usb-ffs/d3/ep0` 存在，helper 已提交 descriptors/strings，且 endpoint 文件没有被用来传数据。无外部 host 时期望 UDC `state=not attached`、`current_speed=UNKNOWN`；这是未枚举边界，不是 UDC 失败。

### 期望日志

- UDC 注册 marker：`FX3DIAG: UDC registered`（上面的现有候选诊断）。
- FunctionFS 配置日志：`read descriptors`、`read strings`（`f_fs.c:366-389`）。
- 成功绑定可有 `registering UDC driver [fx3-d3]`，但这是 `dev_dbg()`，未启用 dynamic debug 时可能完全不出现；不能把它当唯一 PASS 信号（`drivers/usb/gadget/udc/core.c:1499-1515`）。本分支注册 UDC 本身也没有保证输出的 info-level 成功 printk；sysfs 才是主证据。

### PASS / STOP

PASS 必须同时满足：D1/D2 入场门通过；platform symlink + UDC 目录存在；configfs `UDC` 与 UDC `function` 双向对应同一 gadget；FunctionFS 已 ACTIVE 且 bind 成功；无外部 host/枚举/endpoint transfer；无 SMMU fault、oops、BUG、kernel WARN 或 probe error。记录后正常 unbind。任何 state/绑定不一致、自动 gadget/未知 gadget、unexpected host attach、日志 fault/error 即 STOP，保留原始日志并返回到 D2/D1 边界。

## 6. 风险与 D3 禁止项

| 风险 | 依据与边界 |
|---|---|
| SMMU fault / 错误 DMA domain | 当前 parent sysdev 依赖 apps-SMMU；`atomic` 预期 DMA domain，但仅 D1 的只读 group/type 和无-fault 日志能确认配置。出现 fault 立即 STOP，不进入 FunctionFS bind/data path（`combined-v3e.dts:17166-17172`; `d0-runtime-20261129.md:13-17`）。 |
| PHY 未 init 或电源岛/时钟不完整 | `dwc3_msm_core_init()` 会在 child DWC3 probe 前调用 HS/SS PHY init；此前 SSPHY BOUND 不能证明其已 init（`dwc3-msm-core.c:5552-5573`; `PROGRESS.md:5108-5109,5127-5129`）。 |
| ID/VBUS 误判及 `drd` 未识别 | 两套解析器都不接受 `drd`；glue 无 extcon/role-switch 时 unknown 默认路径置 `vbus_active=true`；DWC3 role 还受硬件 ID 状态影响（`common.c:175-200`; `dwc3-msm-core.c:5689-5693,6145-6178`; `core.c:48-103`; `drd.c:328-409`）。 |
| gadget 自动 bind/意外枚举 | configfs `UDC` 写入会绑定 composite driver并启动 UDC；UDC 可响应连接的 host。检查并禁止已有 gadget/Android init 自动配置；host 断开，不执行 `soft_connect`（`configfs.c:292-328`; `udc/core.c:1499-1524,1644-1674`）。 |
| kexec 时 UDC 未注销 | gadget exit 才调用 `usb_del_gadget()`；正常 remove 路径 depopulate 子设备；MSM glue 和 DWC3 platform_driver 定义均只有 probe/remove、没有 `.shutdown` callback。不能假定 kexec 会走 remove 并销毁 UDC（`gadget.c:4624-4637`; `dwc3-msm-core.c:6195-6232,7342-7350`; `core.c:1800,2150-2159`）。 |
| GDSC/clock/PHY 初始化窗口 | glue runtime resume 才开 GDSC/clock，ID/VBUS 无线缆时可能 suspend；`UDC` 存在不表示持续供电、PHY link 或 DMA data path 已可用（`msm-dwc3-consumer-stage-design-20261129/design.md:35-55,130-144`）。 |

**D3 不做：**

- 不强制把 DWC3 改成 peripheral，不修改 `dr_mode`，不伪造/强制 ID、VBUS、B-session、role-switch 或 extcon 状态。
- 不写 PHY/GDSC/clock/reset/IOMMU/UDC `soft_connect` 寄存器或 sysfs；不做 MMIO dump，不触发 manual resume 以延长电源窗口。
- 不删除 `iommus`、不切换 SMMU group 到 `identity`/bypass，不通过绕开 extcon/role policy 取得 UDC。
- 不绑定 ADB/MTP/RNDIS/storage 等现成 gadget function，不连接外部 host，不做 USB enumeration、control request、endpoint read/write/queue、带宽/吞吐测试。
- 不让自动服务创建 gadget/写 UDC；不跨 kexec 假定 UDC 已正常注销；不以模块加载 rc=0、sysfs UDC 存在或历史 FFS reader capture 宣称 USB 数据路径成功。

## 200 字内总结

UDC 仅在 DWC3 peripheral/OTG-device 路径成功初始化 gadget 后注册；D3 gate 是 UDC 可见、configfs gadget 与 FunctionFS 均绑定成功，且无枚举和数据传输。最大风险是 `dr_mode="drd"` 被解析为 UNKNOWN，造成 ID/VBUS 角色误判或意外枚举；kexec 还可能遗留未注销的 UDC。
