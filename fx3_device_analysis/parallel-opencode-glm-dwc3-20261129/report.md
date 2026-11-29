# SS PHY → MSM DWC3 glue → child core/UDC：最小启用闭包与 dr_mode 兼容（离线静态分析）

日期：2026-11-29。执行方：OpenCode Go GLM-5.3 独立离线分析子任务。
唯一可写目录：`fx3_device_analysis/parallel-opencode-glm-dwc3-20261129/`。本任务**未改任何共享源码、DT、Kbuild、PROGRESS 或其他候选**，未启动任何设备命令，未新建子代理。`patch/` 下的 unified diff 只是**草稿快照**，未应用到任何树；源码存在补丁草稿不等于已修复 UDC。未重复 DeepSeek 的 EUD 资源审计（本报告只定义 EUD 作为 extcon 供应商一侧的消费方验收），未重复 TLMM/PDC 既有结论，未做全量 ABI 审计。

## 0. 精确工件与身份（本报告全部结论的锚点）

| 项 | 值 |
|---|---|
| 实际 baseline boot image SHA-256 | `cbc34c9402d48676eeaf933ce65290caf3d6c9599c533b8b605d1a60c3042451`（HS+SMB5 arm，已实机通过） |
| HS+SMB5 arm 捕获 SHA-256 | `242a1590950f1b4d361cc32769fa48bc865601dc13d7708a09c9e090229a93bc` |
| 精确内核 Image（与两 arm 相同内核组件） | SHA-256 `0ff4cfba48ec933b9aa5683a3ccd0240e0f1640ea1cd1c544fc261e29448de0d`；= `llvm-objcopy -O binary -R .note -R .note.gnu.build-id -R .comment -S` 自 `oneplus11_a16/kernel_platform/common/vmlinux`（SHA-256 `8d05d7468729dbc47466405bed77e94f088495c97ecfc6a5ef17e21c749dfe0`，BuildID `5831ffa9edc619388c9eb58453ed37039b99b189`），绑定证据见 `tlmm-reserved-ranges-20261129/main-core-binding/image-vmlinux-binding.json` |
| kernel-first 符号表（本报告审计使用） | `oneplus11_a16/kernel_platform/common/Module.symvers`，SHA-256 `b728e000817dc26692a2a6f2dd69fbd8104a47e83cbbcd764f29a23dd79ea90f`（即既有审计所称 kernel-first b728 表） |
| peer 符号表 | `oneplus11_a16/kernel_platform/out/kona-thinlto/msm-kernel/Module.symvers`，SHA-256 `925ddca2c4bde9d8c9b1e902e74e3119194cc33036a1dfe2164204394b1512ae` |
| 有效树（base+stock DTBO） | `hsphy-dpdm-smb5-20261129/source/input/mask-baseline/candidate-effective-base-plus-stock-dtbo.dts`（base DTB SHA-256 `0839955a245bb45e3210814833c818c230b1c372bea2daf37c0fccdd075b40db`；对照 `boot-unpack/boot-dtb.dts` 与 `dtbo/dtbo.0.dts`） |
| cmdline（实际两 arm） | `…/mask-baseline/cmdline.txt`：含 `ignore_loglevel`、`androidboot.usbcontroller=a600000.dwc3`；**无** `deferred_probe_timeout=`（即默认 0） |

**配置取证警告（本任务新发现之一）**：`oneplus11_a16/kernel_platform/common/.config`（磁盘上的文件）已失效——它是一份 "Linux/x86 + gcc" 的配置，不能代表精确内核。本报告的内核配置一律取自**精确 vmlinux 内嵌 IKCONFIG**（`CONFIG_IKCONFIG=y`，`scripts/extract-ikconfig` 提取，全文快照已存 `evidence/exact-vmlinux-ikconfig.txt`）。之前若有人用 `fx3_device_analysis/dist-kernel.config` 或磁盘 `.config` 判断 IOMMU/DWC3 配置，其结论需要按本文件重校。关键内嵌配置行（`evidence/exact-vmlinux-ikconfig.txt`）：

- `CONFIG_MODULES=y`（:792）、`CONFIG_OF=y`（:1857）
- `CONFIG_USB_DWC3=y`（:4602）+ `CONFIG_USB_DWC3_DUAL_ROLE=y`（:4605）+ `CONFIG_USB_XHCI_PLATFORM=y`（:4544）→ **DWC3 core/gadget/host/drd 全部内建在精确内核里**（`nm common/vmlinux`：`dwc3_probe`、`dwc3_gadget_init`、`dwc3_drd_init`、`dwc3_get_dr_mode` 均在 vmlinux 中；无 `dwc3_msm_probe`——glue 只在 vendor 模块 `dwc3-msm.ko`）
- `CONFIG_USB_ROLE_SWITCH=y`（:4779）、`CONFIG_EXTCON=y`（:5407）
- `CONFIG_IOMMU_API=y`（:5281）、`CONFIG_OF_IOMMU=y`（:5298）、`CONFIG_IOMMU_DMA=y`（:5299）、**`# CONFIG_ARM_SMMU is not set`（:5301）**、`# CONFIG_QCOM_IOMMU is not set`（:5303）

**core/glue 同源性（新发现之二，直接决定 §2 结论的适用性）**：`kernel_platform/msm-kernel` 与 `kernel_platform/common` 两树的 `drivers/usb/dwc3/{core.c,core.h,drd.c,gadget.c}` **逐字节相同**（diff 0 行），且 `dwc3-msm.ko` 的 DWARF `struct dwc3` 字段偏移与精确 vmlinux 的 `pahole` 输出完全一致（drd_work:0, sysdev:408, xhci:416, ev_buf:616, gadget:880, regs:976, dr_mode:992, desired_dr_role:1000）。因此下文对 core/drd 的源码行号引用**就是实际运行的精确内核里的代码**，glue 通过 `platform_get_drvdata()` 访问内建 core 的 struct 不存在布局错配。vendor 树里 dwc3 core 也是 built-in（`CONFIG_USB_DWC3=y`），`dwc3-msm.ko` 只含 glue（Makefile: `obj-$(CONFIG_USB_DWC3_MSM) += dwc3-msm.o`，`arm_smmu-objs` 模式同理见 §3）。

## 1. 有效树解析：SSPHY / a600000.ssusb / a600000.dwc3（问题 1）

完整逐行快照：`evidence/effective-dt-usb-nodes.txt`；资源-供应商表：`resources-usb0-closure.csv`。下表只列判定性事实。

### 1.1 节点级 status/compatible 结论

| 节点（有效树全路径） | 行号 | compatible | 有效 status | 判定 |
|---|---|---|---|---|
| `/soc/ssusb@a600000` | 17824 | `qcom,dwc-usb3-msm` | 无 status → enabled | 与 5.15 glue match 表相符（`dwc3-msm-core.c:7340` 表、driver 名 `msm-dwc3` :7347） |
| `/soc/ssusb@a600000/dwc3@a600000` | 17856 | `snps,dwc3` | 无 status → enabled | 与内建 `dwc3_probe`（core.c:1624）match 相符；`dr_mode = "drd"`（:17869）；`usb-phy = <0x182 0x183>`（:17860）；**全树无 `usb-role-switch`（grep 0 命中，base DT 同样 0 命中）** |
| `/soc/ssphy@88e8000` | 17919 | `qcom,usb-ssphy-qmp-dp-combo` | 无 status → enabled | 在 5.15 `phy-msm-ssusb-qmp.c` match 范围内 |
| `/soc/hsphy@88e3000` | 17902 | `qcom,usb-hsphy-snps-femto` | 无 status → enabled | **运行时已绑定（实机已证）** |
| `/soc/ssusb@a800000`（USB1） | 17951 | `qcom,dwc-usb3-msm` | `disabled`（:17979） | 不进入闭包 |
| `/soc/qcom,msm-eud@ff0000` | 7570 | `qcom,msm-eud` | `ok`（:7581） | enabled；EUD 内部实现归 DeepSeek |
| `…/pm8150b@2/qcom,usb-pdphy@1700` | 4959 | `qcom,qpnp-pdphy` | 无 status → enabled | vdd=L2(0x185)、vbus=`smb5-vbus`(0x718)、vconn=`smb5-vconn`(0x719)——SMB5 已绑定 → 供应者就绪 |
| `/soc/apps-smmu@15000000` | 12126 | `qcom,qsmmu-v500` | 无 status → enabled | `#iommu-cells=<2>`(:12130)、`qcom,skip-init`(:12131)、`qcom,use-3-lvl-tables`(:12132)；TBU 子节点 12146+ |

### 1.2 extcon 归属（DTBO 覆盖事实）

base `boot-dtb.dts` **全文件 0 个 extcon 属性**；两处 extcon 均只来自 stock DTBO：
- `dtbo.0.dts:2329-2335` fragment@9（target=`usb0`，即 ssusb@a600000）：`extcon = <0x08 0xffffffff>` → fixup 后 = `<pdphy(0x70a), eud(0x3a2)>`（有效树 :17854）。
- `dtbo.0.dts:2336-2343` fragment@10（target=`usb_qmp_dp_phy`，即 ssphy@88e8000）：`extcon = <0x08>` → `<pdphy>`（有效树 :17935）。

因此：**在有效树上，ssusb 与 ssphy 都被 fw_devlink 强制挂到 PDPHY 供应商上**（`drivers/of/property.c:1366` `parse_extcon` 无 `.optional`）。这直接决定 §4 阶段顺序（PDPHY 绑定先行），也意味着"fragment 占位 phandle"不存在——两端都解析到真实节点。

### 1.3 已证现场状态表（区分 bound vs 仅有模块）

| 供应者 | 模块/驱动 | 现场状态（截至 HS+SMB5 arm 捕获） |
|---|---|---|
| HS PHY 88e3000 + DPDM regulator | phy-msm-snps-hs.ko | **BOUND（实机已证，regulator.78 元数据链全过）** |
| SMB5（含 smb5-vbus/vconn regulator） | qpnp-smb5-main.ko | **BOUND（`QPNP SMB5 probed successfully`）** |
| PDC/SPMI(10/10)/TLMM/Kona/RTC/alarmtimer/ADC5 IIO | 包内既有 | **BOUND（两 arm 均过门）** |
| GCC/rpmh-clk/gdsc-regulator/rpmh-regulator | 包内既有 | 模块已载、Kona/GPIO probe rc0 已证；`usb30_prim_gdsc`、L18/L9 等**单个 regulator 设备绑定未逐一快照**（阶段 D 现场判据覆盖） |
| SS PHY 88e8000 | phy-msm-ssusb-qmp.ko **未载** | 未绑定；设备存在（enabled 节点，of_platform 默认生成），probe 因 fw_devlink 等 PDPHY |
| PDPHY extcon | usbpd.ko+qpnp-pdphy.ko **未载** | 未绑定（下一阶段目标，另行负责） |
| EUD extcon | eud.ko **未载** | 未绑定（DeepSeek 范围；本报告只给消费方判据） |
| apps-smmu | arm_smmu.ko **未载且见 §3——精确内核 ARM_SMMU=n，模块是 vendor 树构建产物** | 未绑定；对 ssusb probe 的实际影响见 §3（不是 fw_devlink 阻塞） |
| `a600000.ssusb` → `msm-dwc3` | dwc3-msm.ko **未载** | 未绑定；"UDC absent"至此仍只是"未尝试"，不是"已试失败" |

## 2. dr_mode 全路径与 drd 别名补丁（问题 2）

### 2.1 调用顺序与分支条件（全部静态可证，行号=实际运行代码）

glue probe（`dwc3-msm-core.c`）：
1. `dwc3_msm_probe`（:5882 起）→ `dwc3_msm_parse_core_params`（:5677）：
   - :5689-5692 `of_property_read_string(dwc3_node,"dr_mode")` + `match_string(usb_dr_modes[])`；`usb_dr_modes[]={ "", "host", "peripheral", "otg" }`（:348-353，**无 drd**）→ DT `"drd"` ⇒ **`mdwc->dr_mode = USB_DR_MODE_UNKNOWN`**。
   - :5696-5713 `devm_usb_get_phy_by_node()` 取 HS/SS PHY：`__of_usb_find_phy`（`drivers/usb/phy/phy.c`）对"节点 enabled 但驱动未注册"返回 **-EPROBE_DEFER**（节点 disabled 才是 -ENODEV）。HS 已绑定通过；**SS PHY 未绑定时 glue probe 在此 defer**（kmsg 会打 `unable to get ssphy device`，4.19 stock 日志里同句已实际出现，见 §2.4）。
2. :6114 `if (of_property_read_bool(node,"extcon"))`（父节点有 DTBO 加的 extcon）→ `dwc3_msm_extcon_register`（:4753-4829）：
   - :4774-4776 `extcon_get_edev_by_phandle()` 对**已存在但未注册 extcon 的供应商返回 -EPROBE_DEFER** → glue probe defer（这是"`a600000.ssusb` 等待 `88e0000.qcom,msm-eud`"一类记录的第二个来源，与 fw_devlink 并存）。
   - pdphy extcon 注册了 `EXTCON_USB/EXTCON_USB_HOST/EXTCON_DISP_DP`（`drivers/usb/pd/policy_engine.c:513-518,4748-4755`），eud extcon 只注册 `EXTCON_USB/EXTCON_CHG_USB_SDP/EXTCON_JIG`（`drivers/soc/qcom/eud.c:87-90,654-661`）→ EUD 上 `EXTCON_USB_HOST` notifier 注册失败只置 `check_id_state=false`（:4804-4808），非致命。
3. :6134-6142 dpdm（=HS PHY 的 DPDM regulator，:6127 `devm_regulator_get_optional`）未使能时 → `queue_work(sm_work)`（:6141）；已使能则只挂 dpdm notifier，等 `REGULATOR_EVENT_DISABLE`（:5254-5267）。
4. :6145-6175 `if (!mdwc->role_switch && !mdwc->extcon)` 的默认模式 switch——**因 extcon 存在被整体跳过**（4.19 同结构同跳过）。:6177 `qcom,msm-probe-core-init` stock 无 → 不走。
5. 状态机 `dwc3_otg_sm_work`（:6903-7105）`DRD_STATE_UNDEFINED` 入口：:6934 `pm_runtime_resume_and_get` → :6940 `dwc3_msm_core_init` → 成功后 `DRD_STATE_IDLE`，无缆则回 LPM。**sm_work 本身不检查 dr_mode**。
6. `dwc3_msm_core_init`（:5551-5680）：`usb_phy_init(HS)`，max_speed≥SUPER 再 `usb_phy_init(SS)`；`of_platform_populate` 生成 child（:5579-5596）→ **内建 `dwc3_probe` 同步跑**；:5607-5612 `desired_dr_role==0 && dr_mode==OTG` 才 -EAGAIN；:5641-5646 `usb_role_switch_find_by_fwnode(child)`。

内建 core（`drivers/usb/dwc3/core.c`，与 vendor 树逐字节相同）：
7. `dwc3_get_properties`：:1394 `dwc->dr_mode = usb_get_dr_mode(dev)`——走 `drivers/usb/common/common.c:172-199`，同样无 drd ⇒ **child `dr_mode` = UNKNOWN**。
8. `dwc3_get_dr_mode`（core.c:48-101）：**:54-55 `UNKNOWN → OTG`**；随后 :85-94 **若 IP 不是"先于 330A 的 DWC3"（含全部 DWC31）且无 `usb-role-switch`，OTG 被强制 PERIPHERAL 并打 `Configuration mismatch. dr_mode forced to gadget`**。kona 实际 GSNPSID 未在任何现有捕获中出现过（4.19 日志的 `changing max_speed on rev 00000000` 出现在 gadget_init 时、revision 尚未读出，不可判版本）→ **此分支=运行时未知，判据见 §4 阶段 D**。
9. `dwc3_core_init_mode`（:1296-1338）：PERIPHERAL→`dwc3_gadget_init`（UDC 在 child probe 即注册）；OTG→`dwc3_drd_init`（`drd.c:565-617`）。

**drd→UNKNOWN 的后果（回答"是否在何处回退 OTG / glue 是否仍 UNKNOWN"）**：
- glue 侧**从不回退**：UNKNOWN 不再被映射。受影响分支：`:4721-4722` vbus notifier 只在 `dr_mode==OTG` 才 `queue_work(resume_work)`（PDPHY 的 VBUS 事件被丢弃）；`:2963` `dwc3_restart_usb_work` 同门；`:3925/:3936` suspend 保护失效。`:4831-4843` role_allowed 对 UNKNOWN 两角色都放行（非阻塞）。
- child 侧**有回退**：UNKNOWN→OTG（core.c:54-55），效果等同于 QCOM 自家 5.15 参考树给 child 写 `dr_mode="otg"`（`oneplus11_a16/kernel_platform/qcom/proprietary/devicetree/qcom/kalama-usb.dtsi:81-83`——同一 5.15 代码的配套 DT 语义）。
- `EXTCON_USB_HOST` 的 id notifier（:4637-4666）**不检查 dr_mode**，事件来即 `queue_work(resume_work)`；但 pdphy 是否真的发 ID 事件取决于策略引擎角色，运行时未知。

### 2.2 与 4.19 stock 的对照（全部源码可证）

| 4.19 stock（oppo_find_x3 树） | 5.15 精确内核 |
|---|---|
| `drivers/usb/common/common.c:98-104` `usb_dr_modes[]` 含 `[USB_DR_MODE_DRD]="drd"` → 解析为 DRD | 两处表均无 drd → UNKNOWN |
| `core.c:67-76` UNKNOWN 时 usb31→DRD / 否则 OTG | core.c:54-55 UNKNOWN→OTG；:85-94 330A/DWC31 强制 PERIPHERAL |
| `core.c:1568-1577` **probe 时 `dwc3_is_otg_or_drd()||PERIPHERAL` 即 `dwc3_gadget_init`** → stock 上 UDC 在 child probe 就注册 | OTG 路径下 gadget 只在角色切到 DEVICE 时注册（core.c:245-258），而角色切换被 §2.3 的 role-switch 机制挡住 |
| `core.h:1557-1561` `dwc3_is_otg_or_drd()`；`dwc3-msm.c:3389` vbus 事件以 `dwc3_is_otg_or_drd()` 放行 `queue_work(resume_work)`；`:1806-1807` restart 同；`:4030-4045` DRD 与 OTG 在默认模式 switch 里同分支 | 对应门一律只认 `==USB_DR_MODE_OTG`（:4721/:2963），UNKNOWN 全部不通 |

### 2.3 新发现：role-switch 机制缺口（比 dr_mode 更硬的 UDC 前提）

5.15 glue 切换 child 角色的**唯一**路径是 `usb_role_switch_set_role(mdwc->dwc3_drd_sw,…)`（:6608/:6681/:6804）。`dwc3_drd_sw` 按 **child fwnode** 查找（:5641），而 child 只有在节点带 `usb-role-switch` 时才注册 role switch（`drd.c:569-571` → `dwc3_setup_role_switch` :536-559，:554 注册，:541-548 同时在 probe 期把 desired 角色设成 DEVICE/HOST）。`usb_role_switch_find_by_fwnode` 查不到返回 **NULL**（`drivers/usb/roles/class.c:186-199`），NULL 不是 IS_ERR → glue 静默带 NULL 继续跑；`usb_role_switch_set_role(NULL,…)` 直接 return 0（roles/class.c `IS_ERR_OR_NULL`）。**stock 有效树全树无 `usb-role-switch`** ⇒ `dwc3_drd_sw=NULL` ⇒ 角色 no-op ⇒ OTG 路径下 `dwc3_gadget_init` 永不执行 ⇒ **UDC 永不出现——这一结论独立于、且强于 dr_mode 问题**。QCOM 自家 5.15 参考树正是把 `usb-role-switch;` 放在 child 上（kalama-usb.dtsi:83）来打通该机制。例外：若 §2.1 第 8 步运行时走"强制 PERIPHERAL"分支，则 child probe 即注册 UDC，不需要 role switch——所以**阶段 D 的首要现场输出之一就是分辨这两个分支**。

### 2.4 stock 4.19 实机时间线（既有捕获的直接证据，非新采集）

`exp-boot1/device-logs/usbfix-hsphy-smb5-reviewed-20261129/proc-boot_dmesg-post.raw`（stock 4.19 恢复内核）：0.634s `88e8000.ssphy: failed to get phandle for msm_ssphy_qmp`（4.19 驱动的自有依赖）→ 0.637s `msm-dwc3 a600000.ssusb: unable to get ssphy device`（defer）→ 重试至 **2.116s ssphy 绑定（`No separate ID extcon device`）**→ ssusb 过 parse（`Linked as a consumer to regulator.81`）→ 2.176/2.177 `DWC3 exited/entered low power mode` → **10.828s `configfs-gadget gadget: high-speed config #1`**。证明：stock 的成功路径就是"最后供应商（4.19 下是 SS PHY）绑定 → driver core 自动重试 ssusb → 状态机 → gadget"。`Failed to get clk 'ref': -2` 为可选 clock 非致命；`msm-dwc3 … Linked as a consumer to 15000000.apps-smmu` 是 4.19 的 device-link，不构成本阶段判据。

### 2.5 drd 最小别名补丁草稿与"只修 glue 是否够"

- 草稿：`patch/drd-alias-glue-only.patch`（含 before/after 快照 `patch/dwc3-msm-core-parse-dr_mode.{before,after}.txt`）。做法：在 :5689-5692 解析处把 `"drd"` 字符串**规范化为 `"otg"`** 再 match_string；**不新增 enum、不动 common.c、不改任何 DT 值**（stock DTBO 只重写父节点 extcon，不触碰 child dr_mode；字符串别名在源码层，DTBO 覆盖无关）。
- **是否只修 glue 就够**：就"drd 解析差异"本身，**够**——glue 侧 UNKNOWN 的三处门（:4721/:2963/保护）全部恢复 4.19 等价行为；child 侧无需 common.c 别名，因为内建 core 的 UNKNOWN→OTG 回退（core.c:54-55）产出与参考 DT `dr_mode="otg"` 完全相同的值。给 common.c 加 drd 会改变所有 `usb_get_dr_mode()` 消费者，属不必要扩散，不建议。
- **但 drd 补丁 ≠ UDC 修复**（§2.3）。真正让 UDC 出现还需要以下之一，属下一批候选、须单独评审：(a) 有效树 child 加 `usb-role-switch;`（新增属性，非改值；stock fragment@9/@10 不触碰 child，故 overlay 不会冲掉）+ drd 别名或等价处理；(b) glue 源码级直接驱动角色（改动更大，不推荐首选）。选择 (a)/(b) 前必须先跑 §4 阶段 D 拿到"IP 版本分支"与"drd 实际解析值"的现场证据。
- 草稿中的 `dev_info` 一行同时是**现场判据**：阶段 D kmsg 出现 `legacy dr_mode "drd" normalized to otg` 即证明补丁生效路径被执行。

## 3. IOMMU 三模块与 SSUSB effective iommus（问题 3）

前提更正：精确内核**有** OF_IOMMU/IOMMU_DMA（内嵌 IKCONFIG :5281/:5298/:5299），ARM_SMMU **内建关闭**（:5301）。供应商节点 `apps-smmu@15000000` 有效树 enabled、`#iommu-cells=2`、`qcom,skip-init`、TBU 子节点齐全（:12126-12144+）。`ssusb` 的 `iommus=<0x47 0x00 0x00>` 指向它（:17828），`qcom,iommu-dma="atomic"` + 池 `<0x90000000 0x60000000>`（:17829-17830）只在 SMMU ops 挂接时被消费（`arm-smmu.c:2078`、`arm-smmu-qcom.c:2819` 附近）。

三条互相独立的静态链：
1. **fw_devlink**：`iommus` 在 supplier 绑定表里是 `.optional`（`drivers/of/property.c:1358`），非 strict 模式直接跳过不建链（:1418-1423）。⇒ **SMMU 未绑定不会通过 fw_devlink 挂起 ssusb**；既有的"a600000.ssusb 等待 eud"式记录与 SMMU 无关，与 extcon（:1366，非 optional）相吻合。
2. **of_iommu_configure（probe 时 dma_configure 链）**：`platform_dma_configure → of_dma_configure → of_iommu_configure`。SMMU 驱动未注册时 `iommu_ops_from_fwnode()`=NULL → `of_iommu_xlate` 返回 `driver_deferred_probe_check_state(dev)`（`of_iommu.c:22-51`）；后者在 `initcalls_done && deferred_probe_timeout==0` 时返回 **-ETIMEDOUT**（`dd.c:291-293`；实际 cmdline 无 deferred_probe_timeout）。诊断流程的模块在 /init 里 insmod，必然 initcalls_done 之后 ⇒ **ETIMEDOUT → ops=NULL → probe 以直映 DMA 继续，不 defer、不失败**（`of_iommu_configure` 只透传 -EPROBE_DEFER，其余置 NULL；`device.c:198-210`）。反之若把 `deferred_probe_timeout>0` 加进 cmdline，行为会变成等待 defer——**改 cmdline 的人必须知道这点**。
3. **模块闭包/可用性**（用 kernel-first b728 表 + peer 925ddc 表逐符号审计，方法与 adc5 任务的 audit_module_abi.py 相同；结果全文 `evidence/module-import-audit.json`）：
   - `arm_smmu.ko`：162 imports，13 个非 kernel-first 全部由 `qcom_iommu_util`(10)/`iommu-logger`(2)/`qcom-scm`(包内已有) 提供；`arm_smmu-objs` 含 `arm-smmu-qcom.o`（`qcom,qsmmu-v500` impl + qsmmuv500/TBU 处理都在这一个 .ko 内）。
   - `qcom_iommu_util.ko`：唯一非 kernel-first import 是 `hyp_assign_phys` ← `secure_buffer.ko`（包内已有）。
   - `iommu-logger.ko`：13 imports 全 kernel-first。
   - ⇒ **三模块加进包即可形成可加载闭包**（前提 qcom-scm/secure_buffer 已在包内——当前 29 模块包满足）。
   - 其余 USB 模块：`dwc3-msm.ko` 181 imports，非 kernel-first 仅 ipc_log(3)/clk-qcom(1)/redriver(9)——**redriver.ko 是唯一必须新增的硬依赖模块**；`eud.ko`(52) 仅差 qcom-scm；`phy-msm-ssusb-qmp.ko`(39) 与 `redriver.ko`(9) 全 kernel-first；`usbpd.ko`/`qpnp-pdphy.ko` 只差 qcom_ipc_logging/usbpd（均在 PDPHY 阶段计划内）。
   - `dwc3-msm.ko` **没有任何 dwc3_* import**：glue 与内建 core 只经 struct 字段与 `usb_role_switch_*`/`extcon_*` 内核 API 交互（§0 已证布局一致，故这是合法的）。

**结论边界（按要求不给"必须/不必"断言）**：静态上，**不加载**三 IOMMU 模块不是 ssusb probe 的阻塞（链 1+2 证明），加载则得到与 stock 同类的翻译 DMA。两选项均留待阶段 D 评审：
- 选项 A（首试保守）：不加三模块。运行时后果=直映 DMA；若 bootloader 给 USB 流留下的是 bypass/identity（`qcom,skip-init` 暗示延续现态），USB DMA 可能直接工作；若 bootloader 留有翻译映射则可能 fault。**现场未知**。
- 选项 B（贴 stock 语义）：先载 `iommu-logger.ko → qcom_iommu_util.ko → arm_smmu.ko`（顺序在 dwc3-msm 之前，否则 ETIMEDOUT 已定型），获得 atomic 池翻译。新增运行面：5.15 首次碰该 SMMU 的 probe/attach 风险。
无论选哪个，阶段 D 必采 `Adding to IOMMU failed: %d` dev_dbg（ignore_loglevel 可见）与 `devices_deferred`（`dd.c:242-255` 现打印 reason 列）作判定。

## 4. PDPHY 绑定后的分阶段启用计划（问题 4，只定义验收，不启动）

自动触发关系（driver core，静态可证）：**供应商设备绑定 → fw_devlink 自动重试其消费设备 probe**（extcon 链为强制链）。因此阶段间多数"probe 重试"不需要手工 bind：PDPHY bind → 自动重试 `88e8000.ssphy`（extcon 供应商）与 `a600000.ssusb`（extcon[0]）；EUD bind → 再重试 `a600000.ssusb`（extcon[1]）；`dwc3-msm` 驱动注册 → platform 总线对未绑定的 `a600000.ssusb` 立即 initial probe；glue `dwc3_msm_core_init` 的 `of_platform_populate` 生成 child → 内建 `dwc3` 驱动立即绑定 child。**反向注意**：`msm-dwc3` 绑定必须在 EUD/PDPHY/SSPHY 全部就位后才有意义（否则 `extcon_get_edev_by_phandle`/`devm_usb_get_phy_by_node` 直接 defer，白烧一次日志窗口）。

每阶段统一底座：与 hsphy-dpdm-smb5 相同的 Image/DTB/DTBO/cmdline/24+5 模块与 FFS/ramoops 只读采集路径；`ignore_loglevel` 已在 cmdline。全程不向 `/sys/module/eud/parameters/enable` 写值、不做缆线插拔类操作（另行授权）、不复用 4.19 FFS reader 结果充当 5.15 USB 证据（那只证明采集链）。USB 温度 0x50/0x55 legacy consumer 风险与本 controller 根因分账，不在本计划判据内。

**阶段 P1 — SSPHY provider**
- 新增模块：仅 `phy-msm-ssusb-qmp.ko`（无依赖）。前置：PDPHY 已绑定（fw_devlink 供应商）。
- 事实边界（静态可证）：本阶段 probe 只做 DT/资源解析（`phy-msm-ssusb-qmp.c:1123-1145` vdd/core 必取、`usb3_dp_phy_gdsc` 缺失以 -ENODEV 容忍；时钟/reset 只 devm 取用），**不做 QMP 寄存器 init**（init 在 glue `dwc3_msm_core_init` 的 `usb_phy_init` 才发生）⇒ 阶段隔离干净。
- 现场判据：`88e8000.ssphy` 的 `driver` symlink；kmsg 无 `msm-usb-ssphy-qmp 88e8000.ssphy` 错误行；`devices_deferred` 中 `88e8000.ssphy` 行消失或 reason 更新为不再指 pdphy；模块 insmod rc=0。
- 验收：仅"provider 绑定"，不宣称 USB 数据/PHY 上电成功。

**阶段 P2 — EUD supplier（实现归 DeepSeek；此处只给消费方判据）**
- 新增模块：仅 `eud.ko`（qcom-scm 包内已有）。无新前置（PDC IRQ 11、GCC clock、SCM 均已就绪）。
- 现场判据：`88e0000.qcom,msm-eud` driver symlink；extcon 类设备出现且名字含 "eud"（`extcon_get_edev_name` 亦被 glue :4353-4358 用名字匹配 EUD 分支）；kmsg 采集 EUD probe 的 SCM/IRQ 错误（若有）；**不写 enable 参数**。
- 验收：`a600000.ssusb` 的 deferred reason 不再指 eud；不做任何 EUD 启用断言。

**阶段 P3 — DWC3 glue/core 释放（一次引入，分层取证）**
- 新增模块与顺序：`redriver.ko`（硬依赖，先载）→ `dwc3-msm.ko`（其后）；若评审选 §3 选项 B，则在最前追加 `iommu-logger→qcom_iommu_util→arm_smmu`。可选（不推荐首试）：`sps_drv+usb_bam`（usbbam child 无驱动仅闲置，非 UDC 依赖）。
- 预期级联（判据即逐层打勾）：`a600000.ssusb`→`msm-dwc3` symlink → 无 `unable to get ssphy device`/`no extcon device found` → sm_work 入口 dev_dbg（`%s state`/`XCVR:*`）→ `dwc3_msm_core_init`（HS/SS `usb_phy_init` 错误行若有）→ `a600000.dwc3`→`dwc3` symlink（内建驱动绑定）→ **IP 版本分支标记**：kmsg 是否出现 `Configuration mismatch. dr_mode forced to gadget` → `DRD_STATE_IDLE` 后回 LPM 的 dbg 行。
- **UDC/gadget 真验收点**（分两级）：
  1. 分支 A（强制 PERIPHERAL，即 kmsg 有 forced-to-gadget）：验收=`/sys/class/udc/a600000.dwc3` 存在 + `dwc3_gadget` 探测行；此时 drd 别名补丁对 UDC 非必需，仅补 VBUS 角色语义。
  2. 分支 B（OTG，无 forced 行）：**预期 UDC 仍缺失**——该缺失按本报告 §2.3 归因为 role-switch 机制缺口（`dwc3_drd_sw=NULL`），不是 probe 失败；验收=完整采集到"bind+级联全通+UDC 缺"的分层证据，为 (a)/(b) 修复候选提供决定性输入。drd 别名补丁若已带上，其 `normalized to otg` 行应出现，且 VBUS 事件路径恢复（可用 PDPHY extcon 事件在已授权范围内验证）。
  3. 最终 gadget 枚举验收（分支 A 或缺口修复后，另行授权阶段）：`/sys/class/udc/a600000.dwc3` + configfs gadget 绑定该 UDC + `configfs-gadget … config #1` 类 kmsg + 主机侧枚举；对应 cmdline 的 `androidboot.usbcontroller=a600000.dwc3`。

## 5. 证据分级与"无新发现"声明

**静态已证**（源码/工件行号可复核）：§0 配置与同源性；§1 全部节点属性/供应商解析；§2.1-§2.3 调用链与分支；§2.4 stock 时间线；§3 fw_devlink optional、of_iommu ETIMEDOUT 链、三模块 import 闭包、redriver 硬依赖；§4 自动触发关系。
**推断**（静态证据支持的预测，未运行）：PDPHY 绑定会自动解除 ssphy/ssusb 的 extcon defer；不载 SMMU 模块时 ssusb 以直映 DMA probe 成功；分支 B 下 UDC 因 role-switch 缺口缺失。
**未知**（必须现场分辨）：kona 实际 DWC3 IP 版本（决定 §2.1 第 8 步分支，任何静态源码都无法替代 GSNPSID 读数）；`usb30_prim_gdsc`/L18/L9 单设备绑定细节与 DPDM 在 glue probe 时刻的使能态（决定 sm_work 是否在 probe 期排队一次）；bootloader SMMU 现态（决定直映 DMA 是否 fault）；EUD SCM 读返回（DeepSeek 侧）；PDPHY 是否实际发 ID 事件。
**无新发现/未重复**：EUD/PDPHY 的 DT 资源匹配与 2026-11-28 审计一致（未重查）；TLMM mask/PDC/ADC/SMB5 既定结论未重猜；hsphy/smb5 两 arm 的既有现场结论未改动；"UDC absent 不能当已尝试失败"边界保持。

## 6. 交付物索引

| 文件 | 内容 |
|---|---|
| `report.md` | 本报告 |
| `resources-usb0-closure.csv` | 节点×资源×供应商×模块×现场状态表 |
| `evidence/module-import-audit.json` | 9 个后段模块 vs b728/925dd 的逐符号审计（方法与既有 audit 一致） |
| `evidence/exact-vmlinux-ikconfig.txt` | 精确 vmlinux 内嵌配置全文（纠磁盘 .config 之误） |
| `evidence/effective-dt-usb-nodes.txt` | 有效树 USB 节点逐行快照 |
| `patch/drd-alias-glue-only.patch` | drd→otg glue-only 别名补丁草稿（未应用） |
| `patch/dwc3-msm-core-parse-dr_mode.{before,after}.txt` | 补丁前后源码快照 |
| `NEXT-BUILD-NOTES.md` | 下一构建复用说明（模块集/顺序/判据采集） |
| `SHA256SUMS.txt` | 本目录交付物哈希 |
