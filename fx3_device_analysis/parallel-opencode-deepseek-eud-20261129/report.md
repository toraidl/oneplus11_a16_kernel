# Find X3 (PEDM00 / OP4E5D / kona) — EUD-only 最小启用静态审计

日期：2026-11-29
范围：只读源码/DT/模块/既有采集分析；**没有**任何 ADB / fastboot / ARTEMIS / 设备访问，**没有**构建、打包、加载或启动。
本目录之外未修改任何文件；未创建子代理；未使用 REA 工具。按任务要求，不重审已解决的 CRC/vermagic/source 绑定、TLMM pin 权限或 GPIO180 负移位。

证据等级标记：

- **[R]** 既有实机采集/已验收运行时证据（引用 capture SHA）。
- **[S]** 源码/DT/二进制静态确定。
- **[I]** 由 [S] 推出的强推断（条件明确）。
- **[U]** 未知，必须由下一候选的有界探针回答。

---

## 0. 结论（TL;DR）

1. **当前有效 DT 下不能直接加载 `eud.ko`。** EUD 节点带 `qcom,secure-eud-en`，`msm_eud_probe()` 会在 `eud.c:765` 调用 `check_eud_mode_mgr2()` → `qcom_scm_io_readl()`。但有效 DTS、packed base DTB、effective DTB、stock boot DTB 四份输入里 `scm` 字符串命中数都是 **0**（`evidence/dt-eud-node.txt`），`qcom_scm` 平台驱动没有设备可绑；`__scm == NULL`，而 `qcom_scm.c:877` 无条件解引用 `__scm->dev`。`finit_module` 会在 PID 1 上下文同步执行 probe，预期结果是 **oops/panic（"Attempted to kill init"）**，不是 probe 错误返回；FFS 采集大概率丢失。**[S]/[I]**
2. **HS PHY 的 `0x88e2000` 4 字节占用与 EUD 不是 Linux resource 冲突，没有确定的 EBUSY。** HS PHY 用 `devm_ioremap_resource()` 独占 `[0x88e2000, 0x88e2004)`；EUD 只对 `eud_base [0x88e0000, 0x88e2000)` 做 `devm_ioremap_resource()`，`eud_mode_mgr2` **只取 `res->start` 作为物理地址**，用 SCM 读写，不 `request_mem_region`、不 `ioremap`。两段 Linux 资源不相交，所以当前 5.15 `eud.c` 不需要"共享 resource"契约。反过来，任何将来对 `eud_mode_mgr2` 做 `devm_ioremap_resource()` 的改动都会因 HS PHY 的 4 字节占用得到 `-EBUSY`；本阶段不要这样做。**[S]**
3. **`0x88e2000 + 0x0`（`EUD_REG_EUD_EN2`）确实是同一个 32-bit 硬件寄存器**：HS PHY 直接 `readl_relaxed()` 读它（`phy-msm-snps-hs.c:442-443, 1019`），EUD 通过 SCM 读/写它（`eud.c:134-135, 153, 180-182, 216-218`）。两者是不同访问路径，不是同一 Linux 映射；secure 模式下两条路径读到的值是否一致是 **[U]**。
4. **EUD 的 `clocks = <&gcc 42>` 在 5.15 binding 下是空槽，但不阻塞 probe。** 5.15 `GCC_NPU_CFG_AHB_CLK = 42` 且 `gcc_sm8250_clocks[42]` 没有注册；`qcom_cc_clk_hw_get()` 对 `cc->rclks[42] == NULL` 返回 NULL，`clk_get()`/`devm_clk_get()` 因此返回 NULL（不是 error），`clk_prepare_enable(NULL)` 返回 0。于是 probe 继续，但**不投任何 clock vote**。这是 4.19→5.15 clock 编号平移造成的静默差异（4.19 的 42 是已注册的 `GCC_NPU_BWMON_CFG_AHB_CLK`），不是本轮 EUD 启用的阻塞项，本阶段**不改**。**[S]**
5. **最小下一步候选** = 已验收的 HS+SMB5 29 模块基线 + 在 **base DTB** 的 `/firmware` 下加最小 `qcom_scm { compatible = "qcom,scm"; }` + 加入 `eud.ko`（30 模块）+ 在 init 中加 "SCM 先于 EUD" 门控。保持 `msm-dwc3`/SSPHY/generic PHY/usbpd/qpnp-pdphy 未注册。**不需要改任何驱动源码**；没有资源冲突；唯一"补丁"是 DT 前置节点（`patches/firmware-qcom-scm.dtsi`）。
6. 不写 `enable=1`、不 raw MMIO 写 `0x88e2000`、不删除 `eud_enable_reg` 资源、不删除 `qcom,secure-eud-en`。

---

## 1. 有效 DT 中的 EUD 节点与供应商

冻结有效树：`fx3_device_analysis/hsphy-dpdm-smb5-20261129/source/input/mask-baseline/candidate-effective-base-plus-stock-dtbo.dts`
（DTS SHA-256 `c03dc79f…b5ce7`；effective DTB `f94f171a…76a48`；packed base DTB `0839955a…40db`）。

### 1.1 节点

`/soc/qcom,msm-eud@ff0000`，行 7570–7583：

| 属性 | 值 | 说明 |
|---|---|---|
| compatible | `qcom,msm-eud` | 匹配 `msm_eud_dt_match[]`（`eud.c:831-834`） |
| status | `ok` | 设备会被 of_platform 创建 |
| reg[0] / name | `0x88e0000` + `0x2000` / `eud_base` | 唯一被 EUD `devm_ioremap_resource()` 的段 |
| reg[1] / name | `0x88e2000` + `0x1000` / `eud_mode_mgr2` | **只取 `res->start`**，不在 Linux 侧 request/ioremap |
| secure | `qcom,secure-eud-en`（布尔） | 打开 SCM 读路径与 SCM 使能写路径 |
| clock vote | `qcom,eud-clock-vote-req`（布尔） | 强制 `devm_clk_get("eud_ahb2phy_clk")` + `clk_prepare_enable` |
| clocks | `<0x16 0x2a>` → GCC clock id 42 | phandle `0x16` = `/soc/qcom,gcc@100000`，compatible `qcom,gcc-sm8250` |
| IRQ | `interrupts = <0x0b 0x04>`，`interrupt-parent = <0x75>` | PDC hwirq 11，level-high；`0x75` = `/soc/interrupt-controller@b220000`（`qcom,kona-pdc`,`qcom,pdc`） |
| IRQ name | `eud_irq` | `platform_get_irq_byname()`（`eud.c:679`） |
| 可选 clkref | 无 `eud_clkref_clk` | 驱动把它置 NULL，不是缺项 |
| 可选 TCSR | 无 `qcom,eud-tcsr-check-enable` | 不进入 TCSR SCM 写路径（`eud.c:743-763`） |

### 1.2 供应商最小闭包

| 资源 | DT 引用 | 供应商 | 实际状态 | 证据 |
|---|---|---|---|---|
| EUD 平台设备 | `compatible=qcom,msm-eud`, `status=ok` | `msm-eud` | 设备存在；当前包**无 `eud.ko`**，driver 未注册 | [S] 行 7570–7582；[R] 本任务无 eud |
| `eud_base` MMIO | `0x88e0000`/`0x2000` | 无（自映射） | 无其他节点占用 | [S] DTS 行 7575 |
| `eud_mode_mgr2` | `0x88e2000`/`0x1000` | 无（SCM 物理地址） | 不 request/ioremap | [S] `eud.c:681-694` |
| clock | `<&gcc 42>`, `eud_ahb2phy_clk` | `gcc-sm8250.ko` | **provider 已 bound [R]；id 42 是空 clock 槽 [S]** → `devm_clk_get` 返回 NULL | [R] `gcc BOUND`；[S] `evidence/gcc-clock-42.txt` |
| IRQ | `<&pdc 11 4>`, `eud_irq` | `qcom-pdc.ko` | **已 bound [R]**；pin 11 → GIC 491 静态有效 | [R] `pdc-BOUND`；[S] `qcom-pdc.c:510-545` |
| SCM | **有效 DT 无 `qcom,scm` 节点** | `qcom-scm.ko` | **module loaded rc=0，但无设备 → 未 bound** | [R] `/modules/qcom-scm.ko` + `rc=0`；[S] 四份 DT/DTB `scm` 命中 0 |
| extcon class | EUD 自己注册 | `CONFIG_EXTCON=y`（builtin） | builtin | `out/kona-thinlto/msm-kernel/.config:6191` |
| tty/serial | `uart_add_one_port` | `CONFIG_SERIAL_CORE=y`（builtin） | builtin | `.config:2960` |
| power_supply `"usb"` | 运行时 `power_supply_get_by_name("usb")` | SMB5 `qpnp-smb5-main.ko` | arm B 已 bound [R]；只在 IRQ work 路径用，不是 probe 供应商 | `eud.c:266-280` |

**结论：真正缺的不是 module，而是 SCM 设备。** `qcom-scm.ko` 已在基线包/运行时（SHA `7a658862…4d34b1`），但有效 DT 没有任何 `compatible = "qcom,scm"` 的节点，`qcom_scm` 平台驱动永远不会 probe，`__scm` 保持 NULL。

---

## 2. 0x88e2000 共享：谁申请独占资源，是否会 EBUSY

### 2.1 源码事实

| 驱动 | 资源 | API | 是否申请独占 | 源码 |
|---|---|---|---|---|
| HS PHY | `hsusb_phy_base` `0x88e3000`+`0x110` | `devm_ioremap_resource` | **是** `[0x88e3000,0x88e3110)` | `phy-msm-snps-hs.c:861-874` |
| HS PHY | `eud_enable_reg` `0x88e2000`+`0x04` | `devm_ioremap_resource` | **是** `[0x88e2000,0x88e2004)` | `phy-msm-snps-hs.c:894-902` |
| HS PHY | 可选 `phy_rcal_reg` | `devm_ioremap`（raw） | 否 | `phy-msm-snps-hs.c:876-892`（本 DT 无该资源） |
| EUD | `eud_base` `0x88e0000`+`0x2000` | `devm_ioremap_resource` | **是** `[0x88e0000,0x88e2000)` | `eud.c:668-678` |
| EUD | `eud_mode_mgr2` `0x88e2000`+`0x1000` | **仅 `res->start`** | **否** | `eud.c:681-694`（693 行只取 `res->start`） |

`devm_ioremap_resource()` 的实现是 `devm_request_mem_region()` + `devm_ioremap()`；request 失败返回 `-EBUSY`（`lib/devres.c:165-167`）。`devm_ioremap()` 本身不申请 region。

### 2.2 结论

- Linux resource 树中，HS PHY 持有 `[0x88e2000,0x88e2004)`；EUD 从不申请 `[0x88e2000,0x88e3000)`。两段不相交/不覆盖，**没有 EBUSY**，也**不需要**任何 `request_mem_region` 共享/`IORESOURCE_BUSY` 例外。
- 物理上重叠的只有 `0x88e2000 + 0x0` 这一个 32-bit 寄存器（`EUD_REG_EUD_EN2`，`eud.c:39`）：
  - HS PHY 直接读：`phy-msm-snps-hs.c:442-443`（`msm_hsphy_init`，仅 usb_phy_init 路径）与 `:1019`（probe 尾部，已实际执行并成功，因为 HS PHY BOUND）。
  - EUD 通过 SCM 读/写：`eud.c:134-135, 153`（读），`:180-182, 216-218`（写，仅 module param 路径）。
  - 这是"同一硬件寄存器、不同软件访问路径"，不是"同一 Linux resource"。
- **契约（静态）**：只要 5.15 `eud.c` 继续只用 `res->start` + SCM，HS PHY 的 4 字节独占就不会冲突。不要为了"读一下 EUD 状态"给 `eud_mode_mgr2` 加 `devm_ioremap_resource`/`request_mem_region`；那会确定 EBUSY。
- 不要删除/缩小 HS PHY 的 `eud_enable_reg` 资源：`msm_hsphy_init()` 与 probe 尾部依赖它做 EUD 状态判定；删除会改变 HS PHY 的既有行为。

---

## 3. SCM 读/写条件、默认 enable、bootloader 分支、IRQ/clock 正常 probe

### 3.1 SCM 读/写条件

- **读**（probe 内，条件 `qcom,secure-eud-en`）：
  - `check_eud_mode_mgr2()`：`qcom_scm_io_readl(eud_mode_mgr2_phys_base + 0x0000, &val)`，返回 `val & BIT(0)`（`eud.c:149-155`）。
  - `msm_eud_hw_is_enabled()`：`qcom_scm_io_readl(eud_mode_mgr2_phys_base + 0x0000, &val)`，失败时打印 `qcom_scm_io_readl failed with rc: %d` 并返回 0（`eud.c:128-147`）。
- **写**（probe 内**不会**发生）：
  - `enable_eud()`/`disable_eud()` 才会 `qcom_scm_io_writel(0x88e2000, 1/0)`（`eud.c:180-182, 216-218`），只由 module parameter set callback 触发；`param_eud_set()` 在 `!eud_ready` 时直接返回（`eud.c:235-262`）。
  - TCSR 写只在 `qcom,eud-tcsr-check-enable` 存在时发生（`eud.c:743-763`）；本 DT 没有该属性。
- **条件链**：`qcom_scm_io_readl()` → `qcom_scm_call_atomic(__scm->dev, …)`（`qcom_scm.c:864-883`，解引用在 877 行）→ `__scm` 由 `qcom_scm_probe()` 在 `qcom_scm.c:3147-3148` 赋值，只有 `compatible = "qcom,scm"`（匹配表 `qcom_scm.c:3221`）的设备 probe 成功才会发生。
- **当前事实**：有效 DT/DTB 都没有 `qcom,scm`（`evidence/dt-eud-node.txt` 中四份输入 `scm` 命中 0），所以 `__scm == NULL`。在 `eud.c:765` 第一次 SCM 读就 NULL deref。`qcom_scm_io_readl` 没有 NULL 保护；`qcom_scm_call_atomic` 的参数在调用点就已解引用。
- **次要源码缺陷（记录，不建议本阶段修）**：`check_eud_mode_mgr2()` 忽略 `qcom_scm_io_readl` 的返回；SCM 读失败时 `val` 未初始化，可能把 module-param 镜像 `enable` 误置 1。这个镜像不产生硬件写，但意味着"`enable=1`"只有在没有 `qcom_scm_io_readl failed with rc` 日志时才可信。

### 3.2 默认 enable 参数 / bootloader 已启用分支

- `static int enable = EUD_DISABLE_CMD;`（0）（`eud.c:93`）；`module_param_cb(enable, …, 0644)`（`eud.c:264`）。
- probe **不会**调用 `enable_eud()`。默认值就是 0。
- bootloader 已启用分支：
  - `eud.c:765-766`：secure 且 `check_eud_mode_mgr2()` 为真 → 仅把变量 `enable` 置 1。
  - `eud.c:778-803`：`msm_eud_hw_is_enabled()` 为真 → `msm_eud_clkref_en(true)`（`eud_clkref_clk` 为 NULL，`clk_prepare_enable(NULL)=0`，无操作）、`msm_eud_enable_irqs()` 写 `0x88e0000+0x24`、`extcon_set_state_sync(EXTCON_USB,true)` + `EXTCON_CHG_USB_SDP,true`，再置 `enable = 1`。
  - 这条分支**不写** `0x88e2000`，也不写 `CSR_EUD_EN`；它是"跟随 bootloader 状态"，不是"使能 EUD"。
- 因此：`/sys/module/eud/parameters/enable` 是 bootloader 状态的**只读镜像**（在 SCM 读成功前提下），不是本轮写操作的结果。

### 3.3 IRQ 与 clock 的正常 probe 行为

- **IRQ**：`platform_get_irq_byname(pdev,"eud_irq")`（`eud.c:679`）→ `devm_request_irq(..., IRQF_TRIGGER_HIGH, "eud_irq")`（`eud.c:715-721`）→ `device_init_wakeup` + `enable_irq_wake`（`722-723`）。
  - PDC 已 bound [R]；`qcom,pdc-ranges` 第一段 `(0, 0x1e0, 0x5e)` 覆盖 pin 11 → GIC `0x1e0+11=491`（`qcom-pdc.c` `get_parent_hwirq`）。
  - 若 IRQ 取不到/request 失败：`devm_request_irq` 返回 `-EINVAL`，驱动打印 `request failed for eud irq`，`goto error` 关闭 clock 并返回错误。可观测。
- **clock**：`qcom,eud-clock-vote-req` 存在 → `devm_clk_get(dev,"eud_ahb2phy_clk")`（`eud.c:696-702`）→ `clk_prepare_enable()`（`eud.c:706`）。
  - 该 DT cell 在 5.15 provider 下是空槽：`GCC_NPU_CFG_AHB_CLK=42` 未注册（`evidence/gcc-clock-42.txt`）。
  - provider 是 `gcc-sm8250` 的 `qcom_cc_clk_hw_get()`：`cc->rclks[42] == NULL` → 返回 NULL（`common.c:283-298`）。
  - `of_clk_get_hw_from_clkspec()` 把 NULL 原样返回（`clk.c:5052-5075`）→ `clk_get()` 走 `clk_hw_create_clk(dev,NULL,...) = NULL`（`clkdev.c:100-109`）→ `devm_clk_get()` 只检查 `IS_ERR`，NULL 被当作合法值返回（`clk-devres.c:22-62`）→ 驱动的 `IS_ERR()` 检查通过 → `clk_prepare_enable(NULL)` 返回 0（`clk.c:1057-1064,1279-1286`）。
  - 结果：probe **不因 clock 失败**，但没有任何 clock vote。这与驱动意图（AHB2PHY 时钟）不一致，与 stock 4.19 的行为（投了 `GCC_NPU_BWMON_CFG_AHB_CLK`，同样是"错误"的时钟）也不完全一致；本阶段只记录，不改。

### 3.4 probe 顺序（决定第一个致命点）

`msm_eud_probe()`（`eud.c:638-806`）顺序：

1. extcon alloc/register（`654-666`）
2. `eud_base` resource + `devm_ioremap_resource`（`668-678`）
3. `platform_get_irq_byname`（`679`）
4. secure 判定 + `eud_mode_mgr2` 只取 `res->start`（`681-694`）
5. clock get + enable（`696-710`）——本 DT 下 NULL/无操作
6. `devm_request_irq` + wake（`715-723`）
7. uart port 填充（`725-741`）
8. 可选 TCSR（`743-763`）
9. **`check_eud_mode_mgr2()` → SCM 读（`765-766`）← 当前 DT 的第一个致命点**
10. `uart_add_one_port`（`768`）
11. `msm_eud_hw_is_enabled()` → SCM 读（`778`）
12. `return 0`

所以：**在补 SCM 之前加载 `eud.ko` 会走到第 9 步 NULL deref，而不是一个普通的 probe 错误。** 由于 `finit_module` 由 PID 1 发起、probe 在 `platform_driver_register()` 内同步执行，oops 会进入 `make_task_dead()` 的 global-init 分支 → `panic("Attempted to kill init!")`。这不是"load rc 非 0"可以捕获的失败。

---

## 4. EUD bind 后可能自动重试的消费者 / 隔离边界

有效 DT 中 EUD phandle `0x3a2` 只被一个消费者引用：

```
/soc/ssusb@a600000: extcon = <0x70a 0x3a2>;   // 0x70a = qcom,usb-pdphy@1700, 0x3a2 = eud
```
（`candidate-effective-base-plus-stock-dtbo.dts:17854`）

- **唯一消费者是 `a600000.ssusb`（`qcom,dwc-usb3-msm`）**。没有其他节点引用 EUD。
- 在 EUD-only 候选中，`msm-dwc3` **未注册**：既有 capture 明确 `FX3DIAG: driver msm-dwc3 NOT-registered` [R]。没有 driver，driver core 不会发起 probe；EUD 的 extcon provider 注册最多改变 fw_devlink 的 supplier 可用状态，不会产生 `a600000.ssusb` 的 probe 调用。
- 内建 `dwc3` core 是注册的（`CONFIG_USB_DWC3=y`，capture `driver dwc3 registered` [R]），但它只匹配 `snps,dwc3` 的**子平台设备**；该子设备由 `msm-dwc3` 在它自己的 probe 中创建/populate。没有 glue，就没有子设备，也没有 UDC。
- **PDPHY 与 EUD 无引用关系。** `0x70a`（qpnp-pdphy）是同一 `ssusb` 消费者的**并列** supplier，不是 EUD 的 supplier/consumer。EUD bind 不会触发 pdphy probe，pdphy 未注册也不会影响 EUD probe。
- EUD 自己在 probe 期消费的只有：GCC clock（NULL，无操作）、PDC IRQ、extcon class（自我注册）、可选 `power_supply "usb"`（只在 IRQ work 运行时按名字查找，不是 probe supplier）。因此 EUD-only 对内是封闭的。
- 需要保持**未注册/未加载**的模块（与已验收基线相比）：
  - `dwc3-msm.ko`（`msm-dwc3`）——绝不加载；
  - `phy-msm-ssusb-qmp.ko`（SS PHY）；
  - `phy-generic.ko`；
  - `usbpd.ko`、`qpnp-pdphy.ko`、`redriver.ko`；
  - 任何 gadget/UDC/角色切换模块。
- 内建 `dwc3` core 无法卸载，但如上所述没有子设备，保持 `a600000.dwc3` 未绑定、`/sys/class/udc` absent（既有 capture 已如此 [R]）。

**结论：EUD-only 在"msm-dwc3 未注册"前提下是安全隔离的，不会误释放 DWC3。** 前提必须由 `driver msm-dwc3 NOT-registered` 门控确认，而不是假设。

---

## 5. 下一候选构成与可验证门槛

### 5.1 候选 E1（建议名：`eud-only-hs-smb5-scmoj-20261129`）

**基线**：已验收的 `usbfix-hsphy-smb5-reviewed-20261129` arm B（HS PHY + SMB5，29 模块，Image `0ff4cfba…48de0d`，capture `242a1590…93bc`）。

| 组成 | 变更 |
|---|---|
| kernel Image | 不变（`0ff4cfba48ec933b9aa5683a3ccd0240e0f1640ea1cd1c544fc261e29448de0d`） |
| base DTB | 在 `/firmware` 下加 `qcom_scm { compatible = "qcom,scm"; };`（`patches/firmware-qcom-scm.dtsi`），其余字节不变 |
| stock DTBO | 不变（bootloader 继续按 `androidboot.dtbo_idx=0` 应用） |
| cmdline | 不变 |
| 模块 | 29 → **30**：新增 `eud.ko`（dist SHA `e886fd44…65915a`，354,976 B，`depends: qcom-scm`，alias `of:N*T*Cqcom,msm-eud`）；`qcom-scm.ko` 已在基线（SHA `7a658862…4d34b1`） |
| init | 在既有 arm B 顺序（HS PHY → SMB5）之后，**先确认 SCM bound，再加载 eud.ko**；不改变任何既有诊断参数/模块 |

> 为什么保留 SMB5：SMB5 不是 EUD 的 probe 供应商；保留它是为了不改变已验收的 29 模块基线，同时它的 `"usb"` power_supply 只在 EUD 的 IRQ work 路径被按名查找。更"纯"的做法是去掉 SMB5，但那会让基线变化更大，不是更小。EUD 的 probe 不依赖 SMB5、HS PHY 或 DPDM。
>
> 与旧 `parallel-audit-eud-dwc3-20261128.md` 的关系：旧报告建议"EUD-only 时不要带 HS PHY"，并假设 SMB5/PDPHY 先于 HS PHY。该阶段顺序已被实机 DPDM 供应链推翻（HS PHY/DPDM 必须先于 SMB5）。本候选因此**沿用已验收的 HS PHY → SMB5 顺序**，再追加 EUD；EUD 自身不依赖 HS PHY，保留 HS PHY 只是复现已验收基线，不是新增 EUD 依赖。
>
> 本候选不依赖新的 reserve5 writer（该 Image 未集成 writer，且 UFS disabled）；采集仍走既有 FFS/ramoops reader。

**不加载**：`dwc3-msm.ko`、`phy-msm-ssusb-qmp.ko`、`phy-generic.ko`、`usbpd.ko`、`qpnp-pdphy.ko`、`redriver.ko`、任何 gadget。

**加载顺序**（关键）：
1. 既有基线：RPMh/clk/GCC/regulators → PDC → SPMI → pinctrl/TLMM → RTC/ADC → HS PHY → SMB5。
2. `qcom-scm.ko` 保持既有位置（在 HS PHY 之前）。
3. 等待 `/sys/bus/platform/devices/firmware:qcom_scm/driver`（≤12 s）。
4. 若 SCM 未 bound：记录 `FX3EUD: SCM result=NOT_BOUND`，**跳过 eud.ko**，不产生 probe。
5. 若 SCM bound：`finit_module` 加载 `/modules/eud.ko`，等待 `/sys/bus/platform/devices/88e0000.qcom,msm-eud/driver`（≤12 s）。
6. 采集本候选诊断（见 5.2），然后走既有 stock 恢复/FFS 路径。

### 5.2 可验证门槛（全部只读）

**为什么不能用 load rc=0**：`finit_module` 的返回值只代表 `msm_eud_init()`（`uart_register_driver` + `platform_driver_register`）成功；probe 在同一调用内同步执行，probe 失败**不会**改变 module load rc（`eud.c:851-872`）。必须用 bus/class 的实际对象。

**SCM（前置，任何 eud 加载之前）**：

| 检查 | 期望 | 失败含义 |
|---|---|---|
| `/sys/firmware/devicetree/base/firmware/qcom_scm/compatible` | 存在且为 `qcom,scm` | base DTB 节点被 bootloader 丢弃/未加成功 → 停止，不加载 eud |
| `/sys/bus/platform/devices/firmware:qcom_scm/driver` | 存在（symlink 到 `…/drivers/qcom_scm`） | SCM 未 probe → 停止 |
| kmsg 无 `habmm_socket_open failed` / `Unknown current SCM calling convention` | 无 | SCM 路径异常 → 停止 |
| 可选：`/sys/bus/platform/devices/firmware:qcom_scm/of_node/compatible` | `qcom,scm` | 设备名/节点混淆排查 |

> 设备名是 `firmware:qcom_scm`，**不是** `qcom_scm`。无 `reg` 的节点在 `of_device_make_bus_id()` 里走 `"%s:%s"` 分支，用父节点 basename 拼名（`of/platform.c:74-92`；`/firmware` 无 compatible 时由 `of_platform_default_populate_init()` 的 `/firmware` 专用 populate 创建，`of/platform.c:535-539`）。

**EUD（加载后）**：

| 检查 | 期望 | 说明 |
|---|---|---|
| `/sys/bus/platform/devices/88e0000.qcom,msm-eud/driver` | 存在，readlink basename `msm-eud` | **actual platform bind**；设备名来自 `reg[0]=0x88e0000` + 节点名 `qcom,msm-eud`（`%llx.%pOFn`，`of/platform.c:88`） |
| `…/of_node/compatible` | `qcom,msm-eud` | 同一节点 |
| `…/uevent` | 含 `DRIVER=msm-eud` | 防 driver_override/手动 bind 混淆 |
| `/sys/class/extcon/*/name` 扫描 | 至少一个等于 `88e0000.qcom,msm-eud` | extcon class 设备名是动态 `extconN`（`extcon.c:1134`），**不要**硬编码 `extcon0`；`name` 属性才是父设备名 |
| `/sys/class/tty/ttyEUD0` | 存在 | `uart_add_one_port` 成功的独立证据；`/device` 应指回 `88e0000.qcom,msm-eud` |
| kmsg | 含 `ttyEUD0 at MMIO 0x88e0000 (irq = …, base_baud = 0) is a EUD UART` | `uart_report_port()` 的 `pr_info`（`serial_core.c:2384`），是 probe 成功的内核侧证据 |
| `/sys/module/eud/parameters/enable` | 可读，0 或 1 | 仅记录；1 只有在没有 `qcom_scm_io_readl failed with rc` 时才可解释为 bootloader 已启用 |
| `/sys/kernel/debug/devices_deferred` | **不含** `88e0000.qcom,msm-eud` 和 `a600000.ssusb` | 既有 capture 本来含 `soc:regulator-dbb1 … pm8009 pinctrl not ready`；所以不要用"列表为空"作门槛 |
| `/sys/bus/platform/drivers/msm-dwc3` | 不存在 | 证明没有误释放 DWC3 |
| `/sys/bus/platform/devices/a600000.ssusb/driver` | 不存在 | SSUSB 仍未绑定 |
| `/sys/class/udc` | absent | UDC 仍未注册 |
| `/sys/bus/platform/devices/88e3000.hsphy/driver` | 存在 | HS PHY 仍在，DPDM 对象仍在 |
| kmsg 反例 | 无 `probe of 88e0000.qcom,msm-eud failed with error`、`request failed for eud irq`、`can't request region`、`failed to add uart port`、`qcom_scm_io_readl failed with rc` | 任一出现即失败 |

**基线不回退**：既有 TLMM 173 offsets/mask、PDC、SPMI 10/10、三路 PMIC GPIO、RTC/alarmtimer、ADC5 IIO 五属性、SMB5 `probed successfully`、HS PHY/DPDM 对象，全部保持。

**通过定义**：SCM bound + EUD platform bound + extcon `88e0000.qcom,msm-eud` 对象存在 + `ttyEUD0`/EUD UART 日志 + 无上述反例 + DWC3/UDC 仍未释放。仅"eud.ko load rc=0"不算通过；仅"extcon class 存在"也不算（extcon 在 probe 早期注册，后续失败会 devres 释放，但 oops 不会回滚）。

### 5.3 明确不建议

- 不写 `/sys/module/eud/parameters/enable`（默认 0；写 1 会走 `enable_eud()` 的 SCM 写路径，且 `eud_ready` 门控之外没有额外保护）。
- 不 raw MMIO 写 `0x88e2000`（会绕过 TZ/SCM 策略，且与 HS PHY 的 4 字节映射形成真正的双写者）。
- 不删除 `eud_enable_reg`/`hsusb_phy_base` 资源，不改 HS PHY 的 EUD 读分支。
- 不删除 `qcom,secure-eud-en` 来"绕过 SCM"（改变 stock 安全契约，且 `enable_eud` 会走非 secure CSR 路径）。
- 不在同一候选里加载 `msm-dwc3`/SSPHY/PDPHY。

---

## 6. 静态推断、未知与证据边界

**[S] 静态确定**
- 有效 DT 的 EUD 节点属性/资源/供应商与 5.15 驱动要求匹配（除 SCM provider 缺失）。
- 有效 DT/DTB 无 `qcom,scm`；5.15 `qcom_scm` 仅通过该 compatible 绑定；`qcom_scm_io_readl` 无 NULL 保护。
- HS PHY 与 EUD 的 Linux resource 不相交；EUD 的 `eud_mode_mgr2` 只取物理地址。
- 5.15 `gcc_sm8250_clocks[42]` 为空；`clk_get`→NULL→`clk_prepare(NULL)=0`。
- 有效 DT 中 EUD 只有一个消费者（`ssusb@a600000`）。
- `eud.ko` 的 52 个 import（50 kernel + 2 peer `qcom_scm_io_readl/writel`）CRC 全部匹配（`evidence/eud-abi-audit.json`）。

**[I] 强推断（条件明确）**
- 不补 SCM 直接加载 `eud.ko` → `eud.c:765` NULL deref → PID 1 oops/panic → 无 FFS 采集。
- 补 `qcom,scm` 节点后 SCM 可 probe（无 clocks/resets 要求；`is_dload_enabled()` 为真但无 `qcom,dload-mode` 时仅退化为一次 call-available 查询）。

**[U] 未知（必须由下一候选回答）**
- 该固件上 SCM convention / `SYS_IO_READ` 对 `0x88e2000` 的实际返回；secure 下 HLOS 直读与 SCM 读是否一致。
- bootloader 是否已启用 EUD（`EUD_EN2` bit0），以及 HS PHY probe 是否已因此保持 LDO。
- PDC pin 11 的运行时映射/IRQ 是否真的 request 成功（静态有效 + PDC bound，但未在该节点上实测）。
- 没有 clock vote 时 EUD CSR 访问是否可靠（stock 也只投了无关的 NPU clock，故大概率 bootloader 已常开）。
- 新增 `/firmware/qcom_scm` 节点是否会被该 stock bootloader 的 DTBO/fixup 保留（必须用 live DT 门控）。
- `qcom_scm` 绑定后注册的 restart handler 对该临时 boot 的 reboot 路径是否有影响（`qcom_scm_do_restart` 只在 warm/custom reset 时动作；cmdline 未设置，预期无影响）。

**不在本报告范围**：DWC3 `dr_mode="drd"`、DWC3 core/UDC、SS PHY、PDPHY、SMB5 供应链、TLMM pin 权限、GPIO180 负移位、CRC/vermagic/source 绑定（均已由其他报告覆盖或已解决）。

**旁证（不展开，交给 DWC3 owner）**：4.19 与 5.15 的 GCC clock 数字空间整体相差 1（`evidence/gcc-clock-42.txt`）。任何来自 stock 4.19 DT 的 `<&gcc N>` **clock** 引用在 5.15 `gcc-sm8250` 下都可能指向不同 clock；EUD 的 42 是第一个被实际触发的点。DWC3 glue 的 clock 引用在做 DWC3 阶段时必须单独核对，本报告不代替该审计。

---

## 7. 交付物与哈希

| 文件 | 内容 |
|---|---|
| `report.md` | 本报告 |
| `report/EUD_DEPENDENCY_TABLE.tsv` | 机器可读依赖/供应商表 |
| `report/EUD_RESOURCE_MAP.tsv` | 地址/API/独占性/重叠表 |
| `report/EUD_MODULE_CLOSURE.tsv` | 模块闭包与保持未加载清单 |
| `report/eud-analysis.json` | 结构化结论/门槛/未知 |
| `patches/firmware-qcom-scm.dtsi` | 最小 DT 前置节点草稿（未应用） |
| `patches/README.md` | 草稿用途/应用位置/禁止事项 |
| `evidence/dt-eud-node.txt` | 有效 DT 精确行、provider、四份输入 `scm` 计数 |
| `evidence/runtime-strings.txt` | SMB5 capture 的原始行（gcc/hsphy/ssusb/dwc3/deferred） |
| `evidence/gcc-clock-42.txt` | 4.19 vs 5.15 clock id 42 解析 |
| `evidence/eud-abi-audit.json` | eud.ko/qcom-scm.ko import CRC 审计 |
| `evidence/source-hashes.txt` | 引用源码/模块 SHA-256 |
| `evidence/extract_evidence.py`, `evidence/check_gcc_clock_42.py`, `evidence/audit_eud_imports.py` | 只读复现脚本 |

关键输入哈希：

- 有效 DTS `c03dc79fcb2356b460109006bef8e9154e8d6fba355ee875f1d15b081fcb5ce7`
- effective DTB `f94f171a86a3b68c6e53cadc8179097d4795a6e2303dc786b0db4e0a78676a48`
- packed base DTB `0839955a245bb45e3210814833c818c230b1c372bea2daf37c0fccdd075b40db`
- SMB5 capture `242a1590950f1b4d361cc32769fa48bc865601dc13d7708a09c9e090229a93bc`
- consumer image `cbc34c9402d48676eeaf933ce65290caf3d6c9599c533b8b605d1a60c3042451`
- `eud.ko` `e886fd4469113547b4b55bd7fbe966c3282d6eeefd46a0b9c7bb335d6d65915a`
- `qcom-scm.ko` `7a6588626482ed11dd8475074febecec3fe304437d3cd26d0bc83f04494d34b1`

没有设备操作、没有构建、没有加载；本报告结束时不再执行任何后续动作。
