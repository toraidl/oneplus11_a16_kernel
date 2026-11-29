# Find X3 (SM8250/Kona) DWC3 interconnect/NoC 投票依赖审计

日期：2026-11-30  
范围：只做源码、DT、已有捕获日志审计；无设备操作；无 git 提交。  
结论级别标记：**CONFIRMED** / **HYPOTHESIS** / **UNKNOWN**。

## 0. 审计输入与权威源码

- 5.15 模块实际编译源是 `oneplus11_a16/kernel_platform/msm-kernel`：`qnoc-kona.ko` 由 `drivers/interconnect/qcom/kona.c` 编译，证据见 `fx3_device_analysis/adc5-channel-repair-20261129/build/kbuild-out/drivers/interconnect/qcom/.kona.o.cmd`（编译命令直接引用该源文件）。
- 5.15 DWC3 源码：`oneplus11_a16/kernel_platform/msm-kernel/drivers/usb/dwc3/dwc3-msm-core.c`。
- 5.15 Kona 参考 USB DTS：`oneplus11_a16/kernel_platform/msm-kernel/arch/arm64/boot/dts/vendor/qcom/kona-usb.dtsi`。
- 4.19 stock 完整源码在 `lineage_sm8250_sparse` git 对象中，本文以 `lineage_sm8250_sparse@98a7970:<path>:<line>` 引用；stock DT 反编译文本在 `fx3_device_analysis/boot-unpack/boot-dtb.dts`。
- D3-NP 现有捕获：`fx3_device_analysis/exp-boot1/device-logs/usbfix-msm-dwc3-d3np-20261130/ffs-capture-attempt-1.bin` 及 `ffs-validation.txt`。
- 我用只读 Python 直接解析了 D3-NP 的 `dtb-v3e.dtb`；没有生成额外 DT 文件。

---

## 1. DWC3-MSM 请求的 ICC path、状态投票与 4.19 对应关系

### 1.1 5.15 请求的 path

**CONFIRMED**：DWC3-MSM 固定请求三条 ICC path：

| 数组序 | ICC 名称 | 5.15 Kona 参考 DTS 端点 | 语义 |
|---|---|---|---|
| 0 | `usb-ddr` | `<&aggre1_noc MASTER_USB3_0 &mc_virt SLAVE_EBI1>` | USB3 master 到 DDR/EBI |
| 1 | `usb-ipa` | `<&aggre1_noc MASTER_USB3_0 &config_noc SLAVE_IPA_CFG>` | USB3 master 到 IPA 配置空间 |
| 2 | `ddr-usb` | `<&gem_noc MASTER_APPSS_PROC &config_noc SLAVE_USB3_0>` | APPS/CPU 到 USB3 配置空间；名字虽叫 `ddr-usb`，参考端点源是 `MASTER_APPSS_PROC` |

证据：

- path enum 和名称：`dwc3-msm-core.c:383-400`。
- probe 中逐条 `of_icc_get(dev, icc_path_names[i])`，错误被改写成 `NULL`：`dwc3-msm-core.c:5859-5863`。
- Kona 参考 DTS 的三条 `interconnects`：`kona-usb.dtsi:52-55`。
- 现代端点编号：`MASTER_APPSS_PROC=2`、`MASTER_USB3_0=46`、`SLAVE_EBI1=512`、`SLAVE_IPA_CFG=529`、`SLAVE_USB3_0=547`，见 `include/dt-bindings/interconnect/qcom,kona.h:11,55,68,85,103`。

### 1.2 5.15 各 USB 状态的 avg/peak

驱动内置表（单位按驱动表原样列出）：

| 状态 | usb-ddr avg/peak | usb-ipa avg/peak | ddr-usb avg/peak | 何时使用 |
|---|---:|---:|---:|---|
| `BUS_VOTE_NONE` | 0/0 | 0/0 | 0/0 | suspend/LPM |
| `BUS_VOTE_NOMINAL` | 1000000/1250000 | 0/2400 | 0/40000 | 默认 active/resume |
| `BUS_VOTE_SVS` | 240000/700000 | 0/2400 | 0/40000 | host 侧仅 high-speed |
| `BUS_VOTE_MIN` | 1/1 | 1/1 | 1/1 | sysfs fixed-min 调试覆盖 |

证据：

- 内置表：`dwc3-msm-core.c:402-410`。
- `icc_set_bw()` 循环逐 path 下发：`dwc3-msm-core.c:3765-3795`。
- suspend/LPM 设置 NONE：`dwc3-msm-core.c:4032`。
- resume 时 host-highspeed 用 SVS，否则用 `default_bus_vote`（默认 NOMINAL）：`dwc3-msm-core.c:4111-4114`。
- host 设备加入且非 SS root port 时切 SVS；移除/回SS时回 default：`dwc3-msm-core.c:6418-6438`。
- sysfs fixed min/max/cancel：`dwc3-msm-core.c:5066-5119`。
- peripheral/gadget 启动没有单独的“device HS=SVS”分支；通常走 default NOMINAL。

**CONFIRMED**：如果 DT 提供 `qcom,interconnect-values-nom/svs`，会覆盖内置 NOMINAL/SVS 表：`dwc3-msm-core.c:5741-5800`。5.15 Kona 参考值是 NOMINAL `1000000/6500000, 0/2400, 0/40000`，SVS `240000/1000000, 0/2400, 0/40000`：`kona-usb.dtsi:56-63`。

**CONFIRMED**：当前 D3-NP effective DT 的 `/soc/ssusb@a600000` 没有 `interconnects`、`interconnect-names`、`qcom,interconnect-values-nom/svs`；仍有 legacy `qcom,msm-bus,*`。因此 `dwc3_msm_interconnect_vote_populate()` 在 `of_property_count_strings(..., "interconnect-names") < 0` 后打印 `No interconnects found.`（`dwc3-msm-core.c:5747-5751`），随后打印 `Using default bus votes`（`dwc3-msm-core.c:5845-5847`）。D3-NP 原始捕获在 16.455987/16.455992 秒确有这两条日志。

**CONFIRMED**：因为 DT 也没有 `interconnects`，`of_icc_get_by_index()` 直接返回 `NULL`（`drivers/interconnect/core.c:455-459`），DWC3 再把错误/NULL path 全部置为 NULL（`dwc3-msm-core.c:5859-5863`）；`icc_set_bw(NULL, ...)` 直接返回 0（`drivers/interconnect/core.c:626-635`）。所以当前所有“默认投票”都是静默无操作，既无错误也不会投票。

### 1.3 与 4.19 `qcom,msm-bus,vectors-KBps` 的对应

**CONFIRMED**：4.19 vector 格式是每个 path 四元组 `(src,dst,ab,ib)`，循环按 usecase×path 解析：`lineage_sm8250_sparse@98a7970:drivers/soc/qcom/msm_bus/msm_bus_of.c:125-163`；`KBTOB(a)=a*1000ULL`：`lineage_sm8250_sparse@98a7970:drivers/soc/qcom/msm_bus/msm_bus_core.h:37`。

4.19 DWC3 usecase enum 与 5.15 相同：NONE=0、NOMINAL=1、SVS=2、MIN=3，见 `lineage_sm8250_sparse@98a7970:drivers/usb/dwc3/dwc3-msm.c:193-199`；4.19 用该索引调用 `msm_bus_scale_client_update_request()`，见同文件 `2497-2524`、suspend `2694`、resume `2771-2774`。

stock USB vector 在 `fx3_device_analysis/extracted-nodes/usb_a600000.dts:26-29` / `boot-unpack/boot-dtb.dts:15322-15325`：

| usecase | path（按序对应 5.15） | legacy src→dst | raw ab/ib (KBps) | 与 5.15 内置表关系 |
|---|---|---|---:|---|
| 0 NONE | usb-ddr | 61→512 | 0/0 | 全零一致 |
| 0 NONE | usb-ipa | 61→676 | 0/0 | 全零一致 |
| 0 NONE | ddr-usb | 1→583 | 0/0 | 全零一致 |
| 1 NOMINAL | usb-ddr | 61→512 | 1000000/2500000 | avg 相同；peak 不等于 5.15 内置 1250000，也不等于参考 DTS 6500000 |
| 1 NOMINAL | usb-ipa | 61→676 | 0/2400 | 数值一致 |
| 1 NOMINAL | ddr-usb | 1→583 | 0/40000 | 数值一致 |
| 2 SVS | usb-ddr | 61→512 | 240000/700000 | 与 5.15 内置 SVS 一致；不等于参考 DTS peak 1000000 |
| 2 SVS | usb-ipa | 61→676 | 0/2400 | 一致 |
| 2 SVS | ddr-usb | 1→583 | 0/40000 | 一致 |
| 3 MIN | 三条 | 同上 | 1/1 | 与 5.15 MIN 一致 |

legacy ID 证据：`MSM_BUS_MASTER_AMPSS_M0=1`、`MSM_BUS_MASTER_USB3=61`：`lineage_sm8250_sparse@98a7970:include/dt-bindings/msm/msm-bus-ids.h:114,175`；`MSM_BUS_SLAVE_EBI_CH0=512`、`MSM_BUS_SLAVE_USB3=583`、`MSM_BUS_SLAVE_IPA_CFG=676`：同文件 `390,461,554`。

**UNKNOWN**：5.15/QCOM ICC 层这些整数在硬件投票链中的最终物理单位不能只看 DWC3 表断言；legacy 明确是 KBps 并乘 1000，现代 ICC API 名义上是 bandwidth 值但 BCM 还经 `cmd-db` aux `unit/vote_scale` 缩放。本文不把“数值相同”扩大解释成“物理单位已经完全证明相同”。

---

## 2. qnoc-kona provider/path、keepalive 与清零风险

### 2.1 注册的 provider

**CONFIRMED**：`qnoc-kona` 对 11 类 compatible 注册同一平台 driver：aggre2、config、dc、gem、mc_virt、ipa_virt、system、aggre1、npu、compute、mmss；每类调用 `qcom_icc_rpmh_probe()`，成功打印 `Registered ICC provider`。证据：`kona.c:2741-2779`；driver `.sync_state = qcom_icc_rpmh_sync_state`：`kona.c:2782-2789`。

USB 三条参考 path 至少需要以下 provider 协同存在：

- `qcom,kona-aggre1_noc`：`MASTER_USB3_0` 节点登记在 provider 数组中，`kona.c:2318-2332`；`xm_usb3_0` link 到 `SLAVE_A1NOC_SNOC`，`kona.c:125-134`。
- `qcom,kona-system_noc`：`MASTER_A1NOC_SNOC`/`qnm_aggre1_noc` 在 system provider 中，`kona.c:2635-2655`；SN7 BCM 聚合 `qnm_aggre1_noc`，`kona.c:2278-2283`，且 SN7 属于 system_noc BCM 列表，`kona.c:2621-2633`。
- `qcom,kona-mc_virt`：`SLAVE_EBI1`/`ebi` 节点，`kona.c:1749-1756`、`2565-2585`。
- `qcom,kona-config_noc`：`SLAVE_IPA_CFG`、`SLAVE_USB3_0` 节点，`kona.c:1318-1325`、`1525-1532`、`2392-2463`。
- `qcom,kona-gem_noc`：`MASTER_APPSS_PROC` 节点，`kona.c:2488-2531`。

### 2.2 keepalive / 非 keepalive

**CONFIRMED**：Kona 明确 `.keepalive = true` 的 BCM 只有七处：

- MM0：`kona.c:2067-2073`
- CN0：`kona.c:2120-2151`（其中 CN0 覆盖 `qhs_usb3_0/qhs_usb3_1/qhs_ipa` 等 config 节点）
- MC0：`kona.c:2174-2180`
- QUP0：`kona.c:2182-2189`
- SH0：`kona.c:2191-2197`
- SN0：`kona.c:2227-2233`
- SN1：`kona.c:2235-2241`

`kona.c` 没有 `keepalive_early` 赋值。SN7 明确不是 keepalive：`bcm_sn7` 在 `kona.c:2278-2283` 没有 `.keepalive`。

### 2.3 是否会清零 bootloader 遗留投票

**CONFIRMED（否定简单版结论）**：源码不支持“只要单独加载 qnoc-kona，就会把全部非 keepalive（含 SN7）立即提交为 0”这一简单说法。理由：

1. provider probe 时，只有 `bcm->keepalive || bcm->keepalive_early` 的 BCM 会被立即 `voter_add + commit`：`icc-rpmh.c:243-252`。SN7 不在此列。
2. `sync_state` 到最后一个 provider 后，也只遍历 `keepalive/keepalive_early` BCM；非 keepalive 直接 `continue`：`icc-rpmh.c:591-607`。
3. bcm-voter probe 只是创建 voter、置 `init=true`、挂载链表，不发 RPMh 写：`bcm-voter.c:454-478`。
4. 初始 commit 对 keepalive 不是写 0；在 voter init 阶段强制 AMC/WAKE/SLEEP 都是 16000：`bcm-voter.c:103-117`。
5. sync 后清 init，keepalive 若汇总数为 0 也只保底写 1，而不是写 0：`bcm-voter.c:118-124`、`440-450`。

**CONFIRMED（限定版风险）**：非 keepalive BCM 一旦进入 commit list，`bcm_aggregate()` 会按当前 consumer 汇总生成 vote；若 consumer 请求 0，确实会生成/提交零或无效投票，从而覆盖 bootloader 残留状态。`bcm-voter.c:66-101` 聚合，`328-434` 实际 `rpmh_write_batch()`。ICC consumer 的 path 更新会把相关 BCM 放入 voter commit 队列并 commit：`icc-rpmh.c:33-45,111-125`。

**HYPOTHESIS**：因此真正危险窗口不是“probe qnoc-kona 的瞬间清零 SN7”，而是“provider 已生效、DWC3 已取得 path，但在第一次 NOMINAL/SVS 之前就进入 NONE/suspend，或 QoS 初始化路径把非 keepalive BCM 以零汇总提交”。`qcom_icc_rpmh_configure_qos()` 会为需要 QoS proxy 的 BCM 临时强制 keepalive 投票再在 `disable_qos_deps()` 复原并重新 commit：`icc-rpmh.c:274-351`；是否波及 SN7 需要以实际 BCM-node 归属和 qosbox 计算确认，目前不能断言。

**UNKNOWN**：bootloader/kexec 前到底保留了哪些 SN7/MC0/CN0 投票值，本次工作区没有直接硬件寄存器或 RPMh TCS 证据；不能把“bootloader 一定留有 USB 所需 SN7 非零投票”当成事实。

---

## 3. 现有 init 中 cmd-db/qcom_rpmh/icc-rpmh 链是否真正 probe 成功

### 3.1 日志事实

D3-NP 原始捕获的关键行：

- 9.578s：`/modules/cmd-db.ko rc=0`
- 9.587123s：`rpmh: probe of af20000.rsc failed with error -22`
- 9.587751s：`/modules/qcom_rpmh.ko rc=0`
- 9.590971s：`/modules/clk-rpmh.ko rc=0`
- 9.626127s：`gcc-sm8250 100000.qcom,gcc: Registered GCC clocks`
- 15.763695/15.765489/15.766649s：`icc-debug.ko`、`icc-bcm-voter.ko`、`icc-rpmh.ko` 均 `rc=0`
- 16.455987s：`msm-dwc3 a600000.ssusb: No interconnects found.`

### 3.2 源码解释

**CONFIRMED**：`cmd-db.ko rc=0` 只是模块 init 返回 0，不是完整硬件语义证明；但 apps RSC probe 先在 `rpmh_rsc_probe()` 开头调用 `cmd_db_ready()`，失败会直接返回：`rpmh-rsc.c:1590-1600`。后续错误发生在读取 `qcom,drv-count`：`rpmh-rsc.c:1611-1613`。因此“cmd-db 至少 ready 到足以进入 apps RSC probe 后段”是强证据。

**CONFIRMED**：`qcom_rpmh.ko rc=0` 也只表示 `platform_driver_register()` 成功，不等于所有 RSC probe 成功。D3-NP 明确有 display RSC `af20000.rsc` probe -22。effective DT 中 `/soc/rsc@af20000` 没有 `qcom,drv-count`，而 `/soc/rsc@18200000` 有 `qcom,drv-count=3` 且有 `drv@2` 子节点；这与源码 `of_property_read_u32(..., "qcom,drv-count")` 失败返回完全吻合。

**CONFIRMED/强推断**：apps RSC `/soc/rsc@18200000` 极可能 probe 成功：effective DT 有 `drv@2/clock-controller` 和 `drv@2/bcm_voter`；捕获中 `clk-rpmh.ko rc=0`、GCC 注册成功、rpmh regulator 层级对象出现。相反，没有看到 `18200000.rsc` probe failure。这个结论是“probe 级强推断”，不是直接 printk 证明。

**CONFIRMED**：icc-rpmh/bcm-voter 模块 `rc=0` 仍只是 driver 注册/模块初始化成功。由于 effective DT 没有 `qcom,kona-*_noc` provider 节点，也没有 provider 上的 `qcom,bcm-voters` 引用，当前不可能形成真正 qnoc ICC provider。D3-NP 中没有任何 `Registered ICC provider` 日志。

### 3.3 qnoc-kona 前置条件

**CONFIRMED**：qnoc-kona 真正工作至少需要：

1. cmd-db ready；BCM 名称能通过 `cmd_db_read_addr()`/`cmd_db_read_aux_data()` 查到，见 `icc-rpmh.c:193-240`。
2. apps RSC 可用；bcm-voter 最终调用 `rpmh_write_batch()`：`bcm-voter.c:364-421`。
3. DT 中存在 `qcom,bcm-voter` 节点并先 probe；`of_bcm_voter_get()` 找不到 voter 会返回 `-EPROBE_DEFER`：`bcm-voter.c:200-242`。
4. qnoc provider DT 节点存在，且每个节点有 `qcom,bcm-voter-names`/`qcom,bcm-voters`；`qcom_icc_rpmh_probe()` 逐 voter 获取，失败直接返回：`icc-rpmh.c:466-486`。
5. DWC3 consumer 节点有成对的 `interconnects/interconnect-names`；否则即使 provider 全部正常，consumer 仍是 NULL path。

**CONFIRMED**：当前 D3-NP DT 只满足第 1/2/3 的一部分（apps `bcm_voter` 节点存在），不满足第 4/5；所以“只 insmod qnoc-kona.ko”不会自动建立 USB ICC path。

---

## 4. 最小、单变量、可回退实验设计

目标：把“ICC 是否缺失导致 pullup 后 EP0 DMA 卡住”从 SMMU/TCU 变量中分离；同时避免在非受控时机把 bootloader 遗留投票清零。

### 4.1 基线

基线就是 D3-NP 已验证镜像：configfs + composite bind + UDC write 稳定，`dwc3-no-pullup.ko` 跳过 pullup 后系统活到 kexec；运行时证据见 `d3np-m1-bind-without-pullup-20261130.md`。不要同时改 SMMU、PHY、GDSC、dma-mask、pullup 行为。

### 4.2 Stage ICC-A：stub/no-hardware-write 合同验证（首 gates）

变量只有一个：**加入 qnoc provider/consumer ICC 合同，但 provider 先保持 `qcom,stub`，不做真实 BCM/RPMh 写**。

顺序：

1. 保持现有 `cmd-db → qcom_rpmh → clk-rpmh/gcc` 顺序不变。
2. 保持 `icc-debug → icc-bcm-voter → icc-rpmh` 顺序。
3. 在 DWC3 前加载 `qnoc-kona.ko`。
4. 再加载 `dwc3-msm.ko`，仍保留 `dwc3-no-pullup.ko`。

预期证据：

- 出现多条 `Registered ICC provider`，至少 aggre1/system/config/gem/mc_virt。
- 不再出现 `No interconnects found.` / `Using default bus votes`。
- init 诊断能证明三条 `of_icc_get` path 非 NULL；若只在驱动里静默成功，需增加一次性 breadcrumb，不允许靠猜。
- 不应出现 `bus bw voting ... failed`、cmd-db 地址缺失、BCM commit/rpmh write 错误。
- no-pullup 结果必须与 D3-NP 相同：UDC present、configfs write/read 成功、无 oops/reset。

证伪条件：

- 仍出现 `No interconnects found`：consumer DT/compatible 合同未生效。
- 无 `Registered ICC provider`：provider DT/voter/compatible 前置未生效；此时不能进入真实投票阶段。
- stub 阶段即 reset/hang：说明问题不仅是带宽投票，立即停止并回到 SMMU/CLK/GDSC 审计。

停止条件：任何 reset、oops、RPMh write 错误、PMIC/SPMI/GPIO 基线回归、stock 不能恢复；不自动重试。

### 4.3 Stage ICC-B：真实投票但仍 no-pullup（唯一硬件写变量）

只有通过 ICC-A 后，才把同一个 ICC 合同从 stub 切到真实 voter。**不要在同一次构建中同时改 pullup/SMMU/PHY**。

关键防止清零规则：

1. `qnoc-kona` 必须在 `dwc3-msm` 前完成 provider probe。
2. DWC3 probe 必须取得三条 path；若任一为 NULL/EPROBE_DEFER，不进入 pullup 后续实验。
3. 第一次 `dwc3_msm_update_bus_bw()` 必须是 NOMINAL 或 SVS，不允许第一笔是 NONE。实验 init 应在 DWC3 probe 后立即保持 runtime active/立即完成 configfs UDC bind，避免 autosuspend 先触发 `BUS_VOTE_NONE`。
4. 在 EP0 pullup 前必须抓到/记录一笔非零 usb-ddr 投票；没有该证据就不允许做 pullup 版本。
5. 不手写 `bus_vote=none`；若需要固定票，只能用源码确认的 min/nonzero 语义，且作为单独变量。

预期证据：

- qnoc provider 注册成功；无 `failed to place initial vote`、`Error sending AMC/WAKE/SLEEP RPMH requests`。
- DWC3 不再打印 default/null ICC；第一次有效 vote 为 NOMINAL：`usb-ddr 1000000/<peak>`、`usb-ipa 0/2400`、`ddr-usb 0/40000`（或 DT 覆盖值）。
- no-pullup 稳定性与 D3-NP 完全相同。

证伪条件：

- 真实投票后 no-pullup 就 reset/hang：ICC/RPMh 写本身会破坏平台状态；否决“先进行 pullup DMA 验证”。
- 投票顺序第一笔是 NONE：实验无效，因为它可能正在测试“清零 bootloader 投票”而非测试“USB 是否需要正投票”。

### 4.4 Stage ICC-C：pullup 验证（独立后续变量）

只有在 ICC-B 证据闭合后，移除 `dwc3-no-pullup.ko` 作为下一个单独变量。判读：

- 若 pullup 仍 reset：不能单独归因于“无投票”，因为此时投票已证实存在；应转向 SMMU/TCU/DMA 地址/EP0 TRB 路径。
- 若 pullup 不 reset 且 host 枚举：强支持“缺失 ICC/NoC 投票是 EP0 DMA 卡死的必要因子”。
- 若仅枚举不稳定，需要比较 ICC-A/B/C 的 capture，不得加入第三个变量。

### 4.5 回退

- 回退单元是整个 boot image/DT+initramfs 组合； baseline 继续使用已验证 D3-NP 镜像。
- ICC-A/B 任一门失败即回到 baseline，不做“再多加载几个模块/顺手改 SMMU”的混合实验。
- 因本审计不授权设备操作，以上只是离线设计；执行前仍需按项目主线程审查/授权流程。

---

## 5. 最终判断

**CONFIRMED**：

1. 当前 D3-NP 的 DWC3 ICC 是完整缺失状态：无 DT `interconnects`，`of_icc_get` 得 NULL，`icc_set_bw(NULL)` 静默返回，不会有任何 USB NoC 投票。
2. 4.19 stock 的三条 legacy path与现代三条 ICC path在顺序和端点语义上可对应；SVS 与 MIN 数值基本吻合，NOMINAL DDR peak 在 legacy、5.15 内置、5.15 参考 DTS之间不同，不能盲目照搬一个数。
3. 当前 init 的 apps RPMh/clk/GCC 链有强证据基本起来，但 display RSC `af20000` probe -22；`rc=0` 不能当作 probe 证明。
4. qnoc-kona 当前即使加载也没有可匹配的 qnoc provider DT 节点，且 DWC3 consumer 也没有 ICC phandle；因此单独加载不会修复 USB 投票。
5. “单独 qnoc probe 立即把所有非 keepalive BCM 清零”与源码不符；真正风险是 consumer/QoS 将非 keepalive BCM 纳入 commit 后按零汇总提交。

**HYPOTHESIS**：

1. USB EP0 DMA 需要 usb-ddr 路径上的 system/SN7/MC0/CN0 组合投票；其中 SN7 非 keepalive 是最可疑缺口。
2. 若 bootloader/kexec 前存在残留正投票，错误的 NONE-first 实验顺序可能把它清掉，从而把实验污染成“清零测试”。

**UNKNOWN**：

1. bootloader 实际残留哪些 RPMh/BCM 投票，当前无直接证据。
2. SN7 是否一定会被 QoS proxy 初始化路径间接提交零，需要进一步逐 BCM-node/qosbox 归属验证。
3. ICC 数值经 cmd-db aux/unit/vote_scale 后的最终物理单位尚未闭环。
