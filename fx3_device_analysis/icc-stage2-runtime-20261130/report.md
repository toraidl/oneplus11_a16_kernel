# Find X3 Phase2 ICC 首次实机失败审计

- 日期：2026-11-30
- 范围：只读现有源代码、镜像构建证据、已有 boot capture 与阶段报告；未执行设备操作。
- 目标包：`phase2-ss-icc-20261130/candidate/phase2-icc.img`
- SHA-256：`dafa7e69813e93ba8c4d23d3b6e24a312a7d95352306ea5619d018d82290dcb7`
- 标记：**CONFIRMED** = 直接日志/源码/包证据；**HYPOTHESIS** = 证据强但仍需独立复现；**UNKNOWN** = 没有足够运行证据。

## 结论

**CONFIRMED：** `apps-smmu` 在这次 5.15 启动中成功 probe；后续 DWC3 不是被 `apps_smmu_not_bound` 分支跳过。Phase2 init 实际加载了 `dwc3-msm.ko`，并进入 UDC 等待，但 `qpnp-pdphy` 加载门被 PDPHY live-IIO 校验挡住，接着 init 按设计跳过 SSPHY。最终 `a600000.ssusb` 未绑定、UDC 不存在，故 ACM 配置没有执行到写 UDC/pullup。

**CONFIRMED：** 首个直接失败是 PDPHY IIO phandle 不匹配：运行 DT 的 PDPHY `io-channels` 全部引用 `0x7ad`，但同次运行读取的 SMB5 IIO provider phandle 为 `0x7b3`；`pdphy_validate_iio()` 对这种不相等返回 code 3，主流程随后输出 `USBPD-PDPHY SKIPPED`。同一校验在 Phase2 ADB R2 通过时两边都是 `0x7ad`。

**HYPOTHESIS（强）：** Phase2 新增的 6 个基树 phandle（BCM voter 与 5 个 qnoc provider，最大值从 S2 的 `0x704` 升到 `0x70a`）使 bootloader/DTBO 合并后的 overlay phandle 整体后移 6；overlay 中 SMB5 provider 从 `0x7ad` 变为 `0x7b3`，而基树中的 PDPHY `io-channels` 引用未随之改变。S2/R2 的 SS PHY `extcon` phandle 从 `0x70c` 到本次 `0x712` 也恰好增加 6。最小修复是保留 S2/M4 和 ICC 功能，只把新增的 6 个 phandle 分配到基树已确认未分配且未被引用的空号，使基树最大 phandle 仍为 `0x704`。

## 1. DWC3 链为何没起来

### 运行顺序与分支判断

1. **apps-SMMU 确实成功。** 原始 ramoops capture 在 `0x18d946` 有：`[9.674510] ... SMMU-PROBE-BREADCRUMB step=probe_success_exit ret=0`。`test.log:61` 的 `apps_smmu_driver=.../arm-smmu` 也显示设备已绑定。
2. **`IOMMU-STAGEA-BOUNDARY` 不是退出分支。** `candidate/init_kexecfull.c:1535-1543` 只是打印 `/sys/module/arm_smmu`、driver、DWC3 和 UDC 的状态，并把固定文本 `classification=expected_stage_boundary_not_hardware_failure` 写入日志；`stagea_iommu_load_sequence()` 在 `:1545-1565` 仅作 CMA/TBU/GDSC/SSPHY pre-gate 与 CMA provider 检查。它没有 `apps_smmu_not_bound` 条件，也不会跳过后续 qnoc/USB 链。实际 apps-SMMU 在 `:1644` 已于 GCC 前加载。
3. **D1 的 skip 代码不在本镜像 init 中。** D1 插入块 `msm-dwc3-consumer-stage-d1-20261129/builder/d1_insert.c:21-23` 才会打印 `DWC3-CHAIN skipped=1 reason=apps_smmu_not_bound`。Phase2 init 没有该分支；其 stage marker 看起来像旧的 D1 边界文案，容易误读。
4. **真正拦截发生在 PDPHY gate。** 原始 capture 偏移 `0x19fa91` 与 `test.log:181-186` 显示 IIO refs 为 `0x7ad`、SMB5 provider phandle 为 `0x7b3`、`PDPHY-IIO-GATE ... FAIL code=3`，然后 `USBPD-PDPHY SKIPPED reason=live_iio_gate_failed`。实现位于 `candidate/init_kexecfull.c:736-749`：code 3 就是第 i 个 IIO phandle 不等于 SMB5 provider phandle或 channel id 不符；该日志中 channel ids 与静态期望相同，差异是 phandle。
5. **SSPHY 因 PDPHY 未绑定被有意略过。** `candidate/init_kexecfull.c:1721-1728` 只有 gate 通过才加载 `usbpd.ko` 和 `qpnp-pdphy.ko`；`:1759-1760` 在 `pdphy_bound==0` 时不加载 `phy-msm-ssusb-qmp.ko`。运行锚点在 `test.log:195-206`：PDPHY `<unbound>`，随后 `SSPHY-LOAD skipped=1 reason=pdphy_not_bound`。
6. **DWC3 驱动模块有加载，但平台设备/UDC没有绑定。** `candidate/init_kexecfull.c:1811-1835` 无条件加载 generic PHY、redriver、EUD 和 `dwc3-msm.ko`，然后等 UDC；运行结果在 `test.log:211-215`：driver registered、ssusb symlink `NOT-BOUND`、UDC absent、`GADGET result=FAIL`。没有进入 `configure_acm_gadget()` 的 UDC-present 分支（`:1887-1903`）。

因此，本次不是“没有 ACM/no-pullup 逻辑”：构建证据 `candidate/build-provenance.json` 的 `pullup_real=true`、`dwc3_no_pullup_absent=true`，且 init 中有 `configure_acm_gadget()`。只是该配置要等 UDC 存在，本次没到那一步。**DWC3 probe 的最终内核 errno/具体 return 点 UNKNOWN**：现有 capture 有未绑定状态，但没有保存可证实其内核 probe 返回值的 DWC3 错误行。源码 `dwc3-msm-core.c:5696-5710` 显示获取 `usb-phy` 的 SS PHY 失败会返回错误；这与前置跳过吻合，但不把缺失的 errno 当已证事实。

### phandle 重排证据链

- S2 DTB 最大 phandle `0x704`；Phase2 DTB 在 `phase2-icc.dts:17167-17215` 新增 voter `0x705` 与 5 个 provider `0x706..0x70a`，所以最大值增加 6。
- S2 / ADB R2 的捕获中 `SSPHY-DT-LIVE ... extcon_hex=0000070c`，`SMB5-IIO-PROVIDER-LIVE phandle_hex=000007ad`，PDPHY gate `PASS code=0`（`phase2-adb-r2-20261130/ffs-validation.txt:102,126-128`）。
- 本次同类运行值为 `extcon_hex=00000712`，IIO refs 仍是 `0x7ad`，SMB5 phandle 却变成 `0x7b3`（`test.log:181-196`）。两个 overlay 对象均呈现 `+6`，符合 overlay 重编号；该结果支持而非单独证明通用 DTBO 合并因果。
- `phase2-icc-20261130/dtb/diff-vs-s2.json` 记录 DTB 只新增 5 个 provider 节点和 5 条既有节点属性，无既有属性变化。静态 FDT diff 没有检测“运行时 overlay 目标 phandle 被重编号后，基树里固定数值引用没有同步更新”这一组合问题。

## 2. qnoc/ICC 覆盖与实际投票状态

### Provider 与拓扑覆盖

**CONFIRMED：** 运行原始 capture 在 `0x1904f3..0x19062f` 有 5 条 `Registered ICC provider`：config (`1500000`)、aggre1 (`16e0000`)、system (`1620000`)、gem (`9100000`) 与 mc_virt (`soc:interconnect@2`)。与 `candidate/dtb-v3e.dtb` 新增的 5 个 qnoc-compatible 节点相符，qnoc-kona 的 match 和 probe 在 `oneplus11_a16/kernel_platform/msm-kernel/drivers/interconnect/qcom/kona.c:2741-2771`。

5 provider 足够包含 `usb-ddr`、`usb-ipa`、`ddr-usb` 三条完整路径。三个端点在 `phase2-icc.dts:17222-17225`：

| path | src → dst | provider 闭包 |
|---|---|---|
| usb-ddr | aggre1 `46` → mc_virt `512` | aggre1 → system → gem → mc_virt |
| usb-ipa | aggre1 `46` → config `529` | aggre1 → system → gem → config |
| ddr-usb | gem `2` → config `547` | gem → system → config |

闭包结果来自 `tools/kona-graph.json`；qnoc 的 source node/link 定义见 `kona.c:125,515,692,704,724,962,982,1096,1190,1309,1318,1525,1702,1749,1901,1999`，描述符/match 覆盖见 `kona.c:2345-2353,2455-2463,2524-2532,2578-2586,2661-2669,2755-2771`。

**apps-SMMU 的 legacy vector 路径也在这 5 个 provider 图中有节点覆盖**：旧 vector 为 GEM_NOC_SNOC → IMEM_CFG，对应 5.15 system_noc `MASTER_GEM_NOC_SNOC` (53) → config_noc `SLAVE_IMEM_CFG` (528)，中间经系统 CNOC 连接。路径闭包记录于 `phase2-ss-icc-20261130/report.md:190-218` / `tools/kona-graph.json`。但**本镜像没有把这条现代路径接到 apps-SMMU consumer**：DT diff 只改 `ssusb` 的 `interconnects`，apps-SMMU 仍只有旧 `qcom,msm-bus,vectors-KBps`，见 `dtb/diff-vs-s2.json` 的 `changed_props=[]` 和 `phase2-icc.dts:11584`。因此“图覆盖”不等于 apps-SMMU 正在使用 ICC。

### No interconnects、`icc_set_bw` 与同步

- **“No interconnects found”本次未见，但不能据此宣布 consumer path 成功。** Phase2 `ssusb` 静态 DT 有 `interconnect-names` 和三条 path（`:17222-17225`）；DWC3 `dwc3_msm_interconnect_vote_populate()` 只在其 probe 到达该函数且名字缺失时打印错误（`dwc3-msm-core.c:5741-5752`）。本次 ramoops 也没有 `Using default bus votes`、`invalid path` 或 src/dst lookup error；但 `ssusb` 未绑定且 probe 的执行边界未知，所以这些缺失日志不证明 path handle 有效或已消费。
- **apps-SMMU 不会提交 ICC vote：CONFIRMED。** `arm-smmu-qcom-pm.c:283-300` 只有 DT 有 `interconnects` 才申请 path；缺省时直接返回，后续 `arm_smmu_raise_interconnect_bw()` 遇到 NULL path 在 `:91-96` 直接返回 0。legacy `vectors-KBps` 不会自动变成 5.15 ICC path。
- **本次不能确认 DWC3 的 `icc_set_bw` 已提交。** DWC3 的 `of_icc_get()` 对三个名字逐个取 path，并把错误句柄静默改成 NULL，见 `dwc3-msm-core.c:5859-5863`；`icc_set_bw(NULL,...)` 会成功返回 0 而不产生约束（`interconnect/core.c:621-635`）。真实 vote 调用点为 `dwc3-msm-core.c:3783-3794`，主要由运行时电源/总线状态驱动；当前 `ssusb` 未绑定，没有 `icc_set_bw` trace、debugfs 请求快照或 RPMh 提交锚点。**UNKNOWN：本次是否曾成功获取 path；更明确地说，运行期带宽请求/BCM 下发没有证据。**
- provider/consumer 顺序是合理的：init 先加载 `gcc-sm8250.ko`（Phase2 init `:1646`），再加载 `icc-bcm-voter`、`icc-rpmh`、`qnoc-qos`、`qnoc-kona`（`:1692-1701`），之后才加载 DWC3（`:1811-1814`）。缺 provider 时 `of_icc_get_from_provider()` 起始错误为 `-EPROBE_DEFER`（`interconnect/core.c:357-360`）；provider 注册后 DWC3 才加载，避免本次消费者早于 provider。
- `FX3P2: icc_providers_bound=4 of=4` 不是五个均 bound 的独立证据：探针只数四个固定 sysfs 名，没有计 `soc:interconnect@2`（init `:1702-1710`）。五条内核 `Registered ICC provider` 才是本次五个实例的直接证据。可修正探针为实际枚举五个 device/link。
- **sync_state 限制：CONFIRMED（源码行为）。** `kona.c:2782-2789` 把 qnoc 驱动的 `.sync_state` 指向 `qcom_icc_rpmh_sync_state()`；函数按 of-match 表计数，Kona 有 11 个 compatible（`kona.c:2755-2778`），只有计数达到 11 才清理各 BCM 的 init vote（`icc-rpmh.c:570-608`）。当前只打包/注册 5 个，最多只有 5 个回调，故不能到达 clear-init 路径。provider 可用于图解析并不代表 bootloader init votes 已清除；不要将其与 DWC3 是否绑定混为一谈。

## 3. 镜像基座与 pdphy 缺失

**CONFIRMED：该镜像是 S2/M4 基座，不是 D1/D0 基座。** `candidate/build-provenance.json` 写明 base 为 S2 镜像 `3aacacb2…`、内核与 cmdline hash 与 S2 相同；`phase2-ss-icc-20261130/report.md:463-483` 给出差异：41 模块 = S2 的 39 + `qnoc-qos.ko`、`qnoc-kona.ko`，`arm_smmu.ko` hash、early arm_smmu 顺序和 gadget pullup 均保留。S2/M4 报告 `s2-runtime-20261130.md:8-17` 记录 apps-SMMU probe 成功、UDC bind 和 24 秒 `1d6b:0104` 枚举。

**pdphy 缺失是运行期 gate 主动跳过，不是模块从包里漏掉。** 包含 `usbpd.ko` 与 `qpnp-pdphy.ko`；但 gate code 3 时，init 不执行 `loadrep()`，所以 capture 同时报 `driver_registered=0` 和 `driver_bound=0`（`test.log:181-186`）。相反，已知通过的 ADB R2/M5c 捕获 SMB5 provider phandle 为 `0x7ad`，gate code 0，随后 PDPHY bound（`phase2-adb-r2` validation 和 `m5-acm` validation）。这说明坏点不是一般的 SMB5 没绑定：本次 `SMB5-WAIT result=BOUND`，而是 phandle 对不上。

## 4. 最小单变量重建方案

以 S2/M4 为基座保留现有 ICC provider/path 设计，只修新增 phandle 分配，不改驱动、门控策略或已接受的硬件序列：

1. 重分配新增 6 个 ID：BCM voter 一个、qnoc provider 五个；将最大基树 phandle 保持在 S2 的 `0x704`，并同步改写 `qcom,bcm-voters`、`ssusb/interconnects` 所引用的 phandle。
2. 初步扫描 S2 DTS 后，`0x666-0x66b` 这六个值在 base 中没有 phandle 定义，也没有以数值形式出现的引用；可作为离线候选映射，最终仍要通过 FDT 唯一性/引用扫描。不要重用像 `0x642` 这样虽无定义但已被 base 引用的空洞。
3. 仅重建 DTB 与镜像；内核、S2 的 `arm_smmu.ko`、CMA/SCM/GDSC/SSPHY 属性、ICC path 值和 init 加载逻辑保持原样。当前子任务只做离线报告，没有启动/刷写该重建候选。

必须保留的逻辑：

- S2 apps-SMMU `qcom,skip-init`、`ssusb/iommus`、IOMMU CMA provider 与已通过的 SMMU-before-DWC3 次序。
- 真 pullup 的 `configure_acm_gadget()`、FunctionFS capture/handoff、UDC write/verify；不加入 `dwc3-no-pullup.ko`。
- `M5c` 已通过的 ACM echo 逻辑与 `Phase2 ADB R2` 已通过的 FFS 描述符、ADB 协议、shell 与退出/handoff 逻辑。它们当前分属不同候选；不要把它们误称为本次 41 模块 ICC 镜像已含 ADB。后续如需组合，应沿用通过实现并单独审阅组合差异。
- HS PHY → SMB5 → USBPD/PDPHY → SSPHY/QMP → DWC3 的供应链、IIO 完整性 gate 和 SSPHY 13-register/144-pair contract；修 phandle 后要求 gate 通过，不要绕过 gate 或强制加载 PDPHY。
- 五个 qnoc provider、三条 DWC3 ICC path、`qcom,skip-qos` 和现有 NOM/SVS 数值。

## 5. 预期锚点、证伪和回退

后续若另行授权验证，先在新 capture 中核对如下锚点；本报告不授权设备操作：

| 检查 | 预期 | 证伪条件 |
|---|---|---|
| live DT phandles | PDPHY io-channel provider == SMB5 IIO provider；对照 S2/R2 为 `0x7ad` | 仍见 `0x7ad` vs `0x7b3`，停止后续 USB 阶段 |
| qnoc 注册 | 五条 `Registered ICC provider`；计数探针应报告 5/5 | 有 provider 失败、RPMh/voter 错误或 path lookup error |
| IIO/PDPHY | `PDPHY-IIO-GATE PASS code=0`、PDPHY bound | code 非 0 或未 bound，保留原 capture，停止 SSPHY/DWC3 |
| SS PHY | `SSPHY-WAIT result=BOUND` | 仍 skipped 或 NOT-BOUND，不继续 UDC |
| DWC3/ACM | ssusb bound、UDC present、`GADGET result=BOUND`、host 观察到 `1d6b:0104` | ssusb/UDC 未绑定或真实枚举回归 |
| ICC 实际提交 | DWC3 bound 后观察 `icc_set_bw` trace/debugfs 请求与 BCM 提交；确认 path 非 NULL | 仅看到 provider 注册或 `No interconnects` 消失不算投票通过 |

最小修复若失败，回到 S2/M4 镜像哈希 `3aacacb2c6323a596da96300d505ba1e3ad4520a82ed44ca138782eade901a6d`；不要在失败后继续叠加 QoS、全量 qnoc、SMMU interconnect 或其它变量。特别不要删除 `iommus` 或全局常开任何供电/总线资源。

## 6. 未决事项

- **UNKNOWN：** 这次 DWC3 platform probe 的确切失败 errno。只确认 driver 已注册、设备未绑定、UDC 缺失；当前原始日志没有可归因的最终 DWC3 return errno。
- **UNKNOWN：** 三条 ICC `of_icc_get()` 是否都返回有效 path，以及 RPMh TCS 是否实际提交过 DWC3 带宽。没有 request trace/debugfs/BCM 运行期回读。
- **HYPOTHESIS：** overlay phandle 集体 `+6` 由基树 max phandle 增加造成，且是本次唯一触发 IIO gate 失配的包级原因。现有 S2/R2 对照很强，但仍需修号后复现 live phandle equality 才算闭环。
- `icc_providers_bound=4 of=4` 是当前探针少计 mc_virt；不能用它单独判断第五个 provider 未绑定。

## 最后 200 字总结

已证实：DWC3 没走 D1 的 apps_smmu_not_bound 分支；apps-SMMU 在 qnoc 加载前已 probe 成功。init 随后因 IIO phandle 检查失败（引用 0x7ad、provider 为 0x7b3）跳过 USBPD/PDPHY，再跳过 SSPHY；dwc3 模块虽加载，ssusb/UDC 未绑定，ACM pullup 未执行。最小重建从 S2/M4 出发，仅把新增六个 phandle 放入未分配且未引用的旧号，保持最高 phandle 0x704，保留 ICC 路径与 USB 供应链。最不确定的是 overlay phandle +6 的因果闭环、以及失败 probe 的准确 errno和实际 ICC vote/TCS 提交状态。
