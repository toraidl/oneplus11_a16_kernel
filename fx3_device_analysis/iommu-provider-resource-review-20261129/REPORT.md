# IOMMU provider resource/reset review

2026-11-29. Offline host-only review. 本目录为 `fx3_device_analysis/iommu-provider-resource-review-20261129/` 独占；未修改共享源码、DT、Kbuild、PROGRESS、原报告或候选；未做设备/ADB/fastboot/ARTEMIS/SMC/MMIO/模块加载、任何 build 或 boot 打包；未创建子代理。

机器表：`evidence/resource-map.json` / `evidence/resource-map.tsv`；reset 表：`evidence/reset-scope.tsv`；actual-ELF 证据：`evidence/provider-elf-evidence.txt`。输入/输出 SHA 见 `SHA256SUMS.txt`。

## 结论摘要

1. **存在一个真实、具体、可机器证明的 4.19→5.15 clock 编号漂移**：`anoc_1_pcie_tbu` 在 effective DT 中仍是 `clocks = <0x16 0x03>`。5.15 actual `gcc-sm8250.ko`（sha256 `fd5e24de…`）的 dispatch slot **4** 才是 `gcc_aggre_noc_pcie_tbu_clk`；slot **3** 是 `gpll9`。这不是 SSPHY 类比猜测，也不是 header-only 推断。首次 TBU probe 会按 clock-name 获取该句柄并调用 `clk_get_rate()`，必要时 `clk_round_rate/clk_set_rate()`；它因此拿到错误 clock 对象。虽然首次 TBU probe **不 enable** clock，这仍是 provider 契约 hardgap，必须先由后续私有 DT 变换修正；本任务不自行修复。
2. **四个 MNOC TBU GDSC 不是“不存在供应者”**：四个 `vdd-supply` 分别指向 effective DT 中存在的 `/soc/qcom,gdsc@17d050/17d058/17d054/17d06c`。`gdsc-regulator.ko` 已在当前 32 模块 baseline，且其平台驱动匹配 `qcom,gdsc`。因此不需要发明未加入的平台 provider，也不需要猜 TCSR/power 地址。但若该模块未注册或节点未绑定，TBU `devm_regulator_bulk_get()` 会 deferred/fail，进而使全部 TBU 子设备检查和 apps-SMMU probe 卡住；这是**条件性 hardgate**，不是缺失供应者。
3. **apps-SMMU 与其余六个 TBU没有声明 clock/regulator/power-domain/reset**。5.15 driver 对缺失 `clock-names`/`qcom,regulator-names` 的处理是资源数 0，不是 probe 错误；driver 也不使用 reset framework 或 direct power-domain API。因此这些是 Linux 资源契约层的 **optional missing/无契约**，不能当作存在硬依赖。但“MMIO 在 handoff 时确实有电/有时钟”仍是 runtime ownership unknown。
4. **PCIE TBU clock 供应者 `gcc-sm8250.ko` 已在 32 模块 baseline，不需要新 provider**；问题是 numeric specifier 错，不是缺少 GCC。GDSC 供应也在 baseline。尚未证明的是它们在未来 provider-only 启动序列中的实际 bind 顺序/结果。
5. **SMMU reset 范围在正常非 GVM 配置下是全量重新编程**：`CONFIG_QTI_QUIN_GVM` 未开；`arm_smmu_device_reset()` 对每个 mapping group 执行 `write_sme`（S2CR 必写；SMR 在 stream-matching `smrs` 表存在时写）、写所有 context bank、清 FSR、TLB invalidate、最后写 sCR0。`ARM_SMMU_DISABLE_BYPASS_BY_DEFAULT=y` 使未匹配 stream 默认 FAULT。`qcom,skip-init` 在 DT 中存在但 5.15 driver/ELF 不消费，不能保留 bootloader 映射。
6. `register_iommu_sec_ptbl` 在本配置为 inline 0，`CONFIG_MSM_TZ_SMMU` 未开；**不把它重复当作 SCM blocker**。`qcom,qsmmu-v500` 走 `qsmmuv500_impl`，也不是 `qcom_scm_is_available()` gate 的 `qcom_smmu_create` 路径。
7. provider-before-consumer 已确证且不能绕过：DWC3 child probe 已开始分配/编程 DMA 地址。provider-only 阶段必须不含 USB controller consumer。静态最小方案仍存在，但在上机前至少卡住于：(a) PCIE TBU clock 编号修正未应用；(b) GDSC/GCC bind runtime gate 未证明；(c) SMMU reset 对入口时既有 firmware/master ownership 的影响未知。

## 1. Effective DT 资源映射（首次 probe 视点）

输入 effective DTB：`iommu-provider-preparation-20261129/out/iommu-provider-effective.dtb` sha256 `87ebb90b57eb5d46a0a2a36fb71c17c09de2149970e08415e58ad75deae41b22`。apps-SMMU node 为 `/soc/apps-smmu@15000000` phandle `0x47`，十个 TBU phandle `0x3ea`..`0x3f3`。

| effective node | SID range / width | DT clock | DT regulator/GDSC | power-domain/reset | 首次 probe 真实行为 | 分类 |
|---|---:|---|---|---|---|---|
| `apps-smmu@15000000` | — | 无 | 无 | 无/无 | `qcom_dma_iommu_is_ready()` gate；populate 十个 TBU；resource count 0 后 `arm_smmu_power_on()`；随后 MMIO cfg probe/reset | apps 本体无 Linux resource hardgate；物理 handoff unknown |
| `anoc_1_tbu@15185000` | `0x0000+0x400` / 36 | 无 | 无 | 无/无 | 读取 `qcom,stream-id-range` 和 mandatory `qcom,iova-width`；ioremap；无 enable | optional missing；USB SID0 所属 TBU |
| `anoc_2_tbu@15189000` | `0x0400+0x400` / 36 | 无 | 无 | 无/无 | 同上 | optional missing |
| `mnoc_hf_0_tbu@1518d000` | `0x0800+0x400` / 32 | 无 | `vdd` → phandle `0x17c` `/soc/qcom,gdsc@17d050` `hlos1_vote_mmnoc_mmu_tbu_hf0_gdsc` | 无/无 | `devm_regulator_bulk_get()`；不 enable | conditional hardgate if supplier unbound；supplier exists |
| `mnoc_hf_1_tbu@15191000` | `0x0c00+0x400` / 32 | 无 | `vdd` → `0x17d` `/soc/qcom,gdsc@17d058` HF1 | 无/无 | 同上 | 同上 |
| `compute_dsp_1_tbu@15195000` | `0x1000+0x400` / 32 | 无 | 无 | 无/无 | 无资源获取 | optional missing |
| `compute_dsp_0_tbu@15199000` | `0x1400+0x400` / 32 | 无 | 无 | 无/无 | 无资源获取 | optional missing |
| `adsp_tbu@1519d000` | `0x1800+0x400` / 32 | 无 | 无 | 无/无 | 无资源获取 | optional missing |
| `anoc_1_pcie_tbu@151a1000` | `0x1c00+0x400` / 36 | name `gcc_aggre_noc_pcie_tbu_clk`; `<0x16 0x03>` → `/soc/qcom,gcc@100000` | 无 | 无/无 | `devm_clk_get()` + `clk_get_rate()`，必要时 rate round/set；**不 prepare/enable** | **real contract defect：0x03 是 4.19 编号；5.15 应为 0x04** |
| `mnoc_sf_0_tbu@151a5000` | `0x2000+0x400` / 32 | 无 | `vdd` → `0x17e` `/soc/qcom,gdsc@17d054` SF0 | 无/无 | regulator bulk_get only | conditional hardgate |
| `mnoc_sf_1_tbu@151a9000` | `0x2400+0x400` / 32 | 无 | `vdd` → `0x17f` `/soc/qcom,gdsc@17d06c` SF1 | 无/无 | regulator bulk_get only | conditional hardgate |

补充：`qcom,msm-bus,*` 存在于 apps/TBU节点，但当前 `arm-smmu-qcom-pm.c` 只读 `interconnects`/`interconnect-names`，不读 legacy `qcom,msm-bus,*`；effective DT 又无 `interconnects`。因此这些 legacy bus 属性在 5.15 首次 probe 中是 inert，不应伪装成已覆盖 interconnect 契约。

## 2. 4.19→5.15 编号/名称/API 差异

### 2.1 PCIE TBU clock：真实编号漂移

- 4.19 `include/dt-bindings/clock/qcom,gcc-kona.h`：`GCC_AGGRE_NOC_PCIE_TBU_CLK = 3`。
- 5.15 `msm-kernel/include/dt-bindings/clock/qcom,gcc-sm8250.h` 与 common header：`GPLL9 = 3`，`GCC_AGGRE_NOC_PCIE_TBU_CLK = 4`。
- effective DT 仍是 stock/4.19 lineage 的 `<gcc 3>`。
- actual ELF `gcc-sm8250.ko`：`gcc_sm8250_clocks` relocation slot 3 目标在 `gpll9` object 内；slot 4 目标是 `gcc_aggre_noc_pcie_tbu_clk` 的 `clk_regmap` member。详见 `evidence/provider-elf-evidence.txt`。

结论：SMMU 至少这一处确实发生了与 SSPHY 同类的编号漂移，但范围目前只证实为 `anoc_1_pcie_tbu` 唯一 clock。没有发现其他 SMMU/TBU clock specifier 可比较。

### 2.2 GDSC 名称/地址

四个 TBU GDSC 名称和直接寄存器地址在 4.19 stock lineage 与 effective DT 中一致：

| TBU | GDSC node/reg | regulator-name |
|---|---|---|
| HF0 | `qcom,gdsc@17d050` | `hlos1_vote_mmnoc_mmu_tbu_hf0_gdsc` |
| HF1 | `qcom,gdsc@17d058` | `hlos1_vote_mmnoc_mmu_tbu_hf1_gdsc` |
| SF0 | `qcom,gdsc@17d054` | `hlos1_vote_mmnoc_mmu_tbu_sf0_gdsc` |
| SF1 | `qcom,gdsc@17d06c` | `hlos1_vote_mmnoc_mmu_tbu_sf1_gdsc` |

5.15 `gcc-sm8250.c` 同时包含同四者的 generic-power-domain GDSC object，offset `0x7d050/58/54/6c`；GCC base `0x100000` 后正好对应上述物理寄存器。`qcom_cc_really_probe()` 会注册这些 power-domain 对象。TBU DT 没有 `power-domains`，所以声明消费路径仍是独立 `qcom,gdsc` regulator 节点。这个“双软件接口指向同一硬件寄存器”的事实需要列为 ownership audit gap；但不能据此断言已有 active master 冲突，因为本任务未找到 apps/TBU 使用 power-domain 的 DT 证据。

### 2.3 API/属性差异

- clock/regulator 获取 API 仍是 `devm_clk_get()` / `devm_regulator_bulk_get()`，但资源枚举由 `clock-names` 和 Qualcomm 私有 `qcom,regulator-names` 驱动；缺失列表返回 0，不 hard fail。
- TBU 首次 probe 只 acquisition；`regulator_enable()` / `clk_prepare_enable()` 只会在后续 `arm_smmu_power_on()` 路径发生，典型为 ATOS/debug/fault/outstanding-transaction 操作，不在本首次 TBU probe。
- apps-SMMU 首次 probe 确实调用 `arm_smmu_power_on()`，但 apps 节点资源数为 0，因此没有实际 clock/regulator 操作；随后直接 MMIO probe/reset。
- 没有任何 `resets`/`reset-names`/`power-domains` 被 apps-SMMU 或十个 TBU消费；SMMU “reset” 是 driver 对 SMMU 内部架构寄存器的重编程，不是 reset-controller reset。

## 3. SMMU reset / TBU halt 作用范围

| 阶段 | 范围 | 具体写入/读取 | 状态 |
|---|---|---|---|
| TBU first probe | 单个 TBU platform device | DT property + ioremap；资源 acquisition；无 TBU MMIO、无 halt、无 enable | static confirmed |
| apps impl init | 全部十个 TBU | `of_platform_populate()`；`device_for_each_child()` 要求每个 TBU 已有 driver，否则 apps probe deferred | static confirmed |
| qsmmuv500 cfg probe | SMMU global config | 清 `sACR.CACHE_LOCK` 并回读；若 secure permission 不允许，硬件上 WARN；离线不能证明结果 | MMIO effect unknown at runtime |
| `arm_smmu_device_reset()` | 全部 mapping groups/context banks | non-GVM 分支：每个 mapping group 都写 S2CR，且若硬件 probe 分配了 SMR shadow 表也写对应 SMR；每个 context bank 写/unassigned `SCTLR=0`；清 `CB_FSR`；`TLBIALLH/TLBIALLNSNH`；写 `sCR0` 开 client access/fault reporting | static confirmed，范围大 |
| bypass policy | 未匹配 stream | `CONFIG_ARM_SMMU_DISABLE_BYPASS_BY_DEFAULT=y` → 初始 S2CR type FAULT；不是 bootloader 状态 preservation | static confirmed |
| `qcom,skip-init` | 无 | DT 有 property，但 5.15 code/ELF 不消费 | no-op |
| TBU halt/resume | 被 SID 选中的 TBU + 相关 context bank | 仅 ATOS/debug/outstanding transaction 路径：写 `DEBUG_SID_HALT_REQ`、poll ACK；如有 stalled fault 可 terminate/resume；结束清 halt | 不属于 first probe/device_reset |

`CONFIG_MSM_TZ_SMMU` 未开，`register_iommu_sec_ptbl` 是 inline 0；secure pagetable registration 不是本配置 blocker。也没有证据把 `qcom,secure-context-bank` 放在本 apps-SMMU节点上；effective DTS 中该字符串出现于其他设备/上下文，不构成 apps-SMMU ownership 证明。

## 4. Ownership：能证明什么、不能证明什么

可证明：

- stock 4.19 历史工件表明 stock 系统曾让 `a600000.dwc3` 绑定并有 UDC；这只能证明 4.19 自有 SMMU driver generation 在 stock boot 中工作过。
- static DT facts（apps SID0、TBU range、atomic pool 等）被 5.15 reuse；但这不是 handoff 状态证据。
- 本 5.15 build 的 apps-SMMU probe 是普通 Linux platform-driver 初始化：注册 driver、资源 framework acquisition、MMIO ID/config probe、IOMMU registration，然后 architecture-register reset。它不是设计上“永远不能测”的黑箱，也没有本配置下的 SCM secure-pagetable blocker。

不可证明/未知：

- 5.15 kexec entry 时 bootloader 的 SMR/S2CR/CB/TLB 实际内容；没有可读 stock/历史工件证明具体 ownership 条件。
- entry 时 apps-SMMU/TBU 是否已 clocked/powered、是否有 active master 正依赖既有 translation。
- `sACR.CACHE_LOCK` secure permission 在实际硬件上是否允许 non-secure 清位。
- GDSC regulator 接口与 GCC power-domain 接口是否在同一 boot 中被其他 consumer 并发使用；当前 TBU DT 不使用 power-domain，因此未见具体冲突主体。

因此正确表述是：**新 kernel 控制 provider 属于正常 Linux 初始化路径，但该初始化会执行大范围 SMMU 重编程；若入口时存在固件遗留或活跃 master 依赖旧映射，则可能冲突。当前离线证据既不能证明存在这种 active ownership，也不能证明不存在。**

## 5. 不包含 USB controller 的 provider-only 最小方案审视

静态最小闭合可以是：

1. 当前 32 模块 baseline 已含 `gdsc-regulator.ko`、`clk-qcom.ko`、`gcc-sm8250.ko`、`qcom-scm.ko`、`secure_buffer.ko`；不需新增 GCC/GDSC 平台 provider。
2. `iommu-logger.ko` → `qcom_iommu_util.ko`：`/soc/dma_dev` compatible `qcom,iommu-dma` + existing `linux,cma` 可完成 `probe_finished`。
3. `arm_smmu.ko`：先注册 TBU driver，再注册 SMMU driver；十个 TBU 全部 bind 后 apps-SMMU 才能继续。
4. 不加载/不 probe 任何 USB controller；DWC3 consumer 必须在 apps-SMMU gate 之后才允许。

仍缺/阻止“可审最小上机方案”成立的具体项：

1. **契约缺口（明确停止点）**：`anoc_1_pcie_tbu` clock specifier 必须在一个未来私有 DT transform 中从 5.15 contract 角度修正为 GCC index 4；本任务不改候选、不输出镜像。
2. **runtime bind gate 未证明**：需要未来在执行环境中确认 `qcom,gcc-sm8250` 与四个 `qcom,gdsc` 节点实际 bind，且 TBU regulator acquisition 不再 deferred。离线只能证明 supplier 存在和 baseline module 包含。
3. **ownership safety gate 未证明**：大范围 reset 是否与入口遗留/活跃 master 冲突未知。不能泛化为永远不能测，但也不能授权直接上机。
4. **双接口 GDSC ownership 需静态裁定**：独立 `qcom,gdsc` regulator 与 GCC generic power-domain 对象共享物理寄存器；需确认没有 power-domain consumer 路径参与，或明确其仲裁/投票语义。不要猜新 TCSR/power 地址。
5. `qcom,iommu-dma` probe 自身仍需真实 CMA connect/atomic pool/64-bit mask 成功；准备报告只完成 host-static gate，未执行 runtime。

## 6. 最小后续建议（非执行命令）

- 只在未来新的私有变换中修正 PCIE TBU clock specifier；不要整份套 vendor dtsi，不要添加未证实 TCSR/power/reset 地址。
- 做一个小的 host-only ELF/DT validator：对全部 clock phandle+specifier 按 actual `gcc-sm8250.ko` relocation table 反解对象名，防止只用 header 复查。
- 在任何 provider-only 设计评审中把 “gdsc-regulator 与 gcc power-domain 是否并发拥有同一 GDSC” 作为独立裁决项；若证据不足，保持 unknown。
- 后续 runtime gate（本任务不执行）应分别记录 provider 注册、DT 节点 bind、TBU acquisition result、apps-SMMU bind、第一条 cfg/reset 错误；不要把模块 `insmod rc=0` 当作 bind/ownership 证据。
