# Phase 2 — ICC 正式化 / SuperSpeed / skip-init 结构性修复

- 日期：2026-11-30
- 设备：OnePlus Find X3（SM8250 / kona），Linux 5.15.197 模块化 bring-up
- 基线：S2（M4 已达成：apps-SMMU probe 成功、`dwc3 a600000.ssusb` 进入 iommu group 0、
  真实 pullup、主机 24 s 内持续看到 `1d6b:0104`、无复位）
- 性质：**纯离线**。本任务未执行 adb / fastboot / su / 刷写 / 启动，未读写任何设备分区；
  未做 git 提交。写入范围仅 `fx3_device_analysis/phase2-ss-icc-20261130/`。
- 结论标记：**CONFIRMED**（有源码/二进制/日志直接证据）、**HYPOTHESIS**（有强证据但未闭环）、
  **UNKNOWN**（当前无证据）

---

## 0. 结论速览

| # | 问题 | 结论 | 级别 |
|---|---|---|---|
| 1 | qnoc-kona 在 S2 DT 上为何不能 probe | DT 里只有 4.19 的 `ad-hoc-bus`/`fab-*`，没有任何 `qcom,kona-*_noc` 节点、没有 `#interconnect-cells`、没有 `qcom,bcm-voters`、apps bcm_voter 无 phandle；驱动 of_match 无对象 → 0 个 provider | **CONFIRMED** |
| 1b | 最小迁入规模 | 只需 **5 个 provider**（aggre1/system/gem/config/mc_virt），不是 11 个；三条路径闭包共 8/10/6 个节点 | **CONFIRMED**（图闭包计算 + 源码） |
| 1c | 对已接受项影响 | DTB 结构 diff 仅 +5 节点 +5 属性，0 改动 0 删除；SCM/SSPHY/CMA/GDSC/apps-SMMU 逐字节不变 | **CONFIRMED**（FDT 结构 diff） |
| 2 | 三路径与 apps-smmu legacy vector 的现代映射 | 见 §2.1/§2.2；apps-smmu `161→627` = `system_noc MASTER_GEM_NOC_SNOC → config_noc SLAVE_IMEM_CFG`，驱动固定 `icc_set_bw(0,1000)` 与 legacy `0/1000 KBps` 数值一致 | **CONFIRMED**（源码）/ **UNKNOWN**（RPMh 物理单位） |
| 2b | 加载顺序 | `cmd-db → qcom_rpmh → socinfo → gcc → icc-bcm-voter → icc-rpmh → qnoc-qos → qnoc-kona → dwc3-msm`；qnoc 必须在 gcc 之后（否则 `icc_provider_add` 后 `clk_bulk_get_all` 返 DEFER 会泄漏半个 provider） | **CONFIRMED**（`icc-rpmh.c:493-499`） |
| 2c | bootloader 投票是否会被清零 | 只加载/探测 qnoc，**不会**清零 USB 路径资源；probe 期只会给 keepalive BCM 写 16000；唯一会被 probe 释放的是 gem_noc 的 SH2/SH3（GPU/TCU），加 `qcom,skip-qos` 后连这两条也不写 | **CONFIRMED**（BCM 表 + 源码） |
| 2d | 真正的清零窗口 | consumer 第一笔投票为 `BUS_VOTE_NONE`（0/0）时，`tcs_cmd_gen` 置 `valid=0`，SN7/SN11/ACV/SH4 四条非 keepalive 资源被释放 | **CONFIRMED**（`bcm-voter.c:135-140`） |
| 3 | SuperSpeed 是否已被 DT 堵死 | **没有**。`maximum-speed="super-speed"`、ssphy 节点 enabled、驱动 bound、`usb-phy` 已含 ssphy、供电 L18/L9 真实；`usb3_dp_phy_gdsc` 是 **dummy 且这是 Kona 的正常形态**（stock 4.19 DT 也没有该 GDSC） | **CONFIRMED** |
| 3b | S2 为什么只看到 USB2 | 主机侧 `usb:5-1` / `Bus 005` 是 HS 总线，SS 从未被真正观测；S2 日志无任何 SS PHY 错误 | **HYPOTHESIS（强）** |
| 3c | M6 的 SS 最小改动 | DT 无需为 SS 增删；只需 ICC + 在 init 打印 UDC `current_speed`，并在 **SS 主机端口**上复测 | 设计 |
| 4 | skip-init 结构性代价 | `smrs[]/context_map` 全空、SMR0 被 `test_smr_masks` 破坏、无 `qcom,handoff-smrs`、无 `CONFIG_MSM_TZ_SMMU`；S2 单消费者只是运气好 | **CONFIRMED** |
| 4b | 正式修复 | 推荐 **handoff 扫描（HW 读 SMR/S2CR 并 pin）+ pinned-aware reset**，两处均为本树已有代码的“解锁”，不需要引入 TZ/secure SMMU | 设计 |
| 5 | 是否产出候选镜像 | **已产出**：`phase2-icc.img`（77,643,776 B，`dafa7e69…`），41 模块，ABI 2039 imports / 0 mismatch / 0 untracked | **CONFIRMED**（离线构建+审计） |

**交付物**

| 文件 | 说明 |
|---|---|
| `candidate/phase2-icc.img` | 候选 boot 镜像，`dafa7e69813e93ba8c4d23d3b6e24a312a7d95352306ea5619d018d82290dcb7` |
| `candidate/` 其余 | `kernel.Image`（=S2）、`dtb-v3e.dtb`、`initramfs-kcap.cpio(.gz)`、`init_kexecfull(.c)`、`cmdline.txt`、`build-provenance.json` |
| `dtb/phase2-icc.dts` / `.dtb` | 可复现的完整 DTS 源 + 编译产物（d1e.dts 反编译→编辑→dtc，可 byte-identical 往返） |
| `dtb/phase2-vs-d1e.diff` | 84 行最小 diff |
| `dtb/diff-vs-s2.json` | FDT 结构级 diff 与 11 项断言 |
| `tools/make_phase2_dtb.py` | 生成并编译 DTB |
| `tools/build_phase2.py` | 由 S2 派生的镜像构建（幂等、可复现） |
| `tools/audit_phase2.py` | boot header / 段哈希 / 41 模块 ABI / 静态检查 / 复现性 |
| `tools/parse_kona_graph.py` | 从 `kona.c` 计算三条路径的节点/provider 闭包 |
| `tools/parse_kona_bcms.py` | 计算每个 provider 在 probe 时会提交哪些 BCM、哪些会被释放 |
| `tools/kona-graph.json`、`tools/kona-bcms.json` | 上述两份计算的输出（证据） |
| `candidate/evidence/*.json` | ABI 审计、静态检查、模块 pin |

---

## 1. Q1：qnoc-kona 为什么在 S2 DT 上不能 probe，以及最小迁入设计

### 1.1 现状：S2/live DT 里到底有什么

**CONFIRMED**（`s2-iommus-20261130/dtb/decompiled/d1e.dts`、FDT 解析）：

| 需要的东西 | S2 DT 实际 | 后果 |
|---|---|---|
| `compatible = "qcom,kona-aggre1_noc"` 等 11 个之一 | **0 个** | `qnoc_of_match` 无匹配，`qnoc_probe()` 永不执行 |
| `#interconnect-cells` | **0 个** | `of_parse_phandle_with_args(..., "#interconnect-cells")` 无法解析 |
| `qcom,bcm-voters` / `qcom,bcm-voter-names` | **0 个** | `qcom_icc_rpmh_probe()` 即便被调用也会 `of_bcm_voter_get()` 失败 |
| apps `bcm_voter` 节点 | 存在（`/soc/rsc@18200000/drv@2/bcm_voter`，`compatible="qcom,bcm-voter"`） | **没有 phandle**，无法被引用 |
| disp `bcm_voter` 节点 | **不存在**（`rsc@af20000` 缺 `qcom,drv-count`，probe 已 `-22`） | gem_noc/mc_virt 的第二个 voter 无处可取 |
| `ssusb` 的 `interconnects` | **没有**，只有 legacy `qcom,msm-bus,vectors-KBps` | `of_icc_get_by_index()` 直接返回 NULL |
| 现存的 NoC 描述 | `/soc/ad-hoc-bus`（`qcom,msm-bus-device`）+ `fab-*` | 属于 4.19 `msm_bus`，5.15 树里没有对应驱动 |

所以 S2 的 `msm-dwc3 a600000.ssusb: No interconnects found.` / `Using default bus votes`
不是“投票失败”，而是**整个 ICC 子系统在 DT 层就不存在**：
`of_icc_get()` 因 `interconnects` 属性缺失返回 NULL（`drivers/interconnect/core.c:457-458`），
`icc_set_bw(NULL,…)` 返回 0（`core.c:626-635`），三条 path 全部静默为空。
日志里没有任何 `Registered ICC provider` 行，与上表完全吻合。

### 1.2 最小节点集：不是 11 个，是 5 个（CONFIRMED）

用 `tools/parse_kona_graph.py` 直接解析 `drivers/interconnect/qcom/kona.c` 的
`.id/.links` 与 11 个 provider 的稀疏数组，对三条 path 做 BFS 闭包：

| path | 闭包（provider 顺序） | 节点数 |
|---|---|---|
| `usb-ddr` | aggre1 `xm_usb3_0`(46) → aggre1 `qns_a1noc_snoc`(552) → system `qnm_aggre1_noc`(11) → system `qns_gemnoc_sf`(557) → gem `qnm_snoc_sf`(27) → gem `qns_llcc`(558) → mc_virt `llcc_mc`(3) → mc_virt `ebi`(512) | 8 |
| `usb-ipa` | 同上前 5 跳 → gem `qns_gem_noc_snoc`(599) → system `qnm_gemnoc`(53) → system `qns_cnoc`(596) → config `qnm_snoc_cnoc`(51) → config `qhs_ipa`(529) | 10 |
| `ddr-usb` | gem `acm_apps`(2) → gem `qns_gem_noc_snoc`(599) → system `qnm_gemnoc`(53) → system `qns_cnoc`(596) → config `qnm_snoc_cnoc`(51) → config `qhs_usb3_0`(547) | 6 |

**必需 provider = {aggre1_noc, system_noc, gem_noc, config_noc, mc_virt}（5 个）**，
`missing_link_targets` 全为空。

这一点很关键：`path_find()` 在遍历时若遇到 `node->links[i] == NULL`（链路目标不存在）
会直接判 `-ENOENT`（`drivers/interconnect/core.c:198-201`），**不是** defer。
所以“只加 aggre1 + config 两个节点”这类局部迁入不会半工作，而是彻底失败；
5 个 provider 就是这个 SoC 上 USB 三路径的**真实最小集合**。
其余 6 个（aggre2/dc/ipa_virt/mmss/npu/compute）与 USB 无关，可以完全不迁。

### 1.3 最小 diff 设计

见 `dtb/phase2-vs-d1e.diff`（84 行），逐项理由：

| 变更 | 理由 |
|---|---|
| `bcm_voter` 加 `phandle = <0x705>` | 唯一被引用的 voter；0x705 是当前 DTB 最大 phandle 0x704 之后的首个空闲值（1695 个已有 phandle 无重复） |
| `interconnect@16e0000` = `qcom,kona-aggre1_noc`，reg `0x16e0000+0x1f180`，`clocks=<&gcc 6 7 8>` | `MASTER_USB3_0` 所在 provider；三个 GCC AGGRE 时钟（UFS_PHY/USB3_PRIM/USB3_SEC）与 kona.dtsi 一致，且 `gcc-sm8250.c:4101-4104` 确实注册了它们 |
| `interconnect@1620000` = `qcom,kona-system_noc` | 三条路径都经过 `qnm_aggre1_noc`/`qnm_gemnoc`/`qns_cnoc` |
| `interconnect@9100000` = `qcom,kona-gem_noc` | `qnm_snoc_sf`/`qns_llcc`/`acm_apps` |
| `interconnect@2` = `qcom,kona-mc_virt`（无 reg） | `llcc_mc`/`ebi`；无 reg 是 kona.dtsi 原样，`of_device_alloc()` 允许 0 resource |
| `interconnect@1500000` = `qcom,kona-config_noc` | `SLAVE_USB3_0`/`SLAVE_IPA_CFG` |
| 每个 provider 加 `qcom,skip-qos` | 不做 QoS 编程，且**避免 probe 期释放 BCM**（见 §2.4） |
| gem/mc 的 `qcom,bcm-voters = <&apps 705>, <&apps 705>` | 见下 |
| `ssusb` 加 `interconnect-names` + 3 条 `interconnects` | consumer 合同；端点 ID 46/512、46/529、2/547 |
| `ssusb` 加 `qcom,interconnect-values-nom/svs` | 显式写入与驱动内置表**完全相同**的数值（NOMINAL 1000000/1250000、0/2400、0/40000；SVS 240000/700000），等于 stock 4.19 legacy vectors；不加会继续打印 `Using default bus votes`，容易被误读成 ICC 失败 |

**为什么把 "disp" voter 指回 apps voter**（本设计的唯一“取巧”）：

- `kona_gem_noc` / `kona_mc_virt` 的 desc 硬编码两个 voter（`kona.c:2519-2532`、`2573-2586`），
  `qcom_icc_rpmh_probe()` 会逐个 `of_bcm_voter_get()`，拿不到就 `-EPROBE_DEFER`
  （`icc-rpmh.c:466-486`）→ 整个 provider 永远起不来。
- 真正的 disp voter 在 `rsc@af20000` 下，而该节点当前缺 `qcom,drv-count`，
  5.15 `rpmh_rsc_probe()` 在 `of_property_read_u32(dn,"qcom,drv-count")` 就返回 `-22`
  （`rpmh-rsc.c:1611-1613`，与 D3-NP 日志 `af20000.rsc failed with error -22` 一致）。
  要补它得加 `qcom,drv-count`、`drv@0`、`channel@0`（含 `qcom,tcs-config`），
  并让 `rpmh_probe_tcs_config()` 读真实 RSC 寄存器——这是本任务刻意回避的“碰新硬件”动作。
- 把第二个 phandle 指向 apps voter 是安全的：`bcm_needs_qos_proxy()` 只对
  `voter_idx == 0` 的 BCM 生效（`icc-rpmh.c:258-272`），disp BCM 永不被 QoS 代理；
  disp BCM 都不是 keepalive（`tools/kona-bcms.json`：`SH0(disp)/MC0(disp)/ACV(disp)` 均 `ka=0`），
  所以 probe 期不会对它们发任何 RPMh 写；USB 也永远不投 disp 节点。
  结论：**disp voter 只是一个“必须能解析到的句柄”，整条实验里不会产生一次 disp 资源写**。

**为什么每个 provider 都加 `qcom,skip-qos`**：见 §2.4——不加的话 gem_noc probe 会把
SH2/SH3（`alm_gpu_tcu`/`alm_sys_tcu`/`qnm_cmpnoc`）以 `valid=0` 提交，等于释放它们的
bootloader 投票。这不是 USB 路径，但对整机是真实副作用，M6 首版不值得引入。

### 1.4 对已接受内容的影响（CONFIRMED）

用 `tools/verify_dtb.py` 对 S2 DTB 与 phase2 DTB 做 FDT 结构 diff：

```
节点:   3543 -> 3548   （新增恰好 5 个 interconnect@*）
属性:   新增恰好 5 条（bcm_voter/phandle + ssusb 的 4 条）
删除:   0
值改变: 0
```

| 已接受项 | 是否受影响 | 证据 |
|---|---|---|
| SCM `/firmware/qcom_scm` | 否 | 节点与属性 0 改动 |
| SSPHY `ssphy@88e8000` | 否 | 13 reg 偏移 / 144 init pair / clocks / resets 全部逐字节不变 |
| IOMMU CMA provider（`qcom,iommu-dma` / addr-pool） | 否 | ssusb 上这两条属性未动 |
| GDSC（`USB3_GDSC-supply`、TBU vote GDSC） | 否 | 未改；新节点不占用任何 GDSC/regulator |
| apps-SMMU（`qcom,skip-init`、`#iommu-cells=2`、iommus 目标 phandle 0x47） | 否 | 断言通过；本阶段**没有**给 apps-smmu 加 `interconnects` |
| DWC3 节点 / `dr_mode=otg` / `maximum-speed` | 否 | 未动 |
| 寄存器地址冲突 | 无 | 新增 reg 仅与既有 `ad-hoc-bus` 的 reg 列表重叠（不同驱动 ioremap 同一块），不覆盖 SCM/SSPHY/GDSC/CMA |

**唯一真正的行为变化是 RPMh BCM 写**（keepalive 16000 + consumer 投票），
不是 DT 语义变化。这也是为什么本阶段把它作为唯一新变量。

### 1.5 一个必须先说清的前提：有效 DT ≠ 打包 DTB（bootloader 会合并 DTBO）

**CONFIRMED（推理链闭合）**：

- S2 运行的镜像哈希被验证为 `s2-iommus.img`，其中 DTB 是 d1e（`33e261e6…`）；
- d1e 的 `ssphy@88e8000` **没有** `extcon` 属性，且 d1e 的**最大 phandle 是 0x704**；
- 但 S2 运行期探针从 `/sys/firmware/devicetree/base/soc/ssphy@88e8000/extcon`
  读出 `0000070c`（= phandle 0x70c，**大于 d1e 的最大 phandle**），且该探针的
  `clock_names/clocks_hex/resets_hex/reg_hex` 与 d1e **逐字节一致**；
- 结论：设备启动时，ABL/bootloader 在打包 DTB 之上又合并了一层 DTBO
  （stock `dtbo.0` 里确有 `extcon` 片段；其自身 phandle 范围 0x1–0x14f，
  合并时被 libufdt 重编号到 base max 之后）。

对本设计的影响：

1. 本报告的“结构 diff 只 +5 节点 +5 属性”是**打包 DTB** 的事实；有效树是
   “打包 DTB + 板级 DTBO”。
2. **裸 phandle 引用能存活**：S2 已实证 base 树的 `iommus=<0x47>`、`clocks=<0x16 …>`
   在合并后的有效树里仍正确解析；否则 S2 的 SMMU attach 与 SS PHY 都不可能工作。
   因此本设计用裸 phandle 写 `interconnects` / `qcom,bcm-voters` 是安全的。
3. 残余风险：本设计占用 0x705–0x70a，紧贴打包 DTB 的最大值。观测到的 overlay 节点
   落在 0x70b–0x70c，**当前无冲突**；若未来某版 DTBO 把节点编号压进 0x705–0x70a，
   libufdt 必须重编号（它已经在重编号 overlay 节点），但值得用运行期锚点
   （5 条 `Registered ICC provider`）确认。若真出现冲突，把
   `make_phase2_dtb.py` 里的 `APPS_VOTER_PHANDLE` 改到 0x900 段重建即可（一行常量）。
4. 因此**不要**为了“省 phandle”而删改既有节点/`__symbols__`：那会破坏 DTBO 的
   label 解析，是本项目最不该碰的东西。

### 1.6 已构建的产物

| 项 | 值 |
|---|---|
| DTB | `dtb/phase2-icc.dtb`，573,543 B，`aedfb06ba4d727e88e4f221273f073073e8408bd5336445666f641e8775fcac5` |
| DTS 往返 | `d1e.dts` 用同一 dtc 编译可得到与 S2 DTB **完全相同的字节**（`33e261e6…`），因此 84 行 diff 就是全部差异 |
| dtc 告警 | 1297 条 Warning / 0 Error；S2 反编译源本身有 1293 条同类的 `reg_format`/`unit_address_vs_reg`/`clocks_property` 告警（反编译 DTS 用裸 phandle 的固有现象），新增 4 条全部落在新节点上、同一类别 |

---

## 2. Q2：三条 ICC path、apps-SMMU legacy vector、加载顺序与清零风险

### 2.1 三条 path 的现代端点（CONFIRMED）

`dwc3-msm-core.c:383-410` 固定三个名字，`:5859-5863` 逐条 `of_icc_get(dev,name)`，
并把任何 `IS_ERR` 改写成 NULL：

| 序 | 名字 | DT 端点（本设计） | 语义 | 内置 NOMINAL avg/peak | 内置 SVS avg/peak |
|---|---|---|---|---|---|
| 0 | `usb-ddr` | `<&aggre1_noc 46 &mc_virt 512>` | USB3 master → EBI/DDR | 1000000 / 1250000 | 240000 / 700000 |
| 1 | `usb-ipa` | `<&aggre1_noc 46 &config_noc 529>` | USB3 master → IPA cfg | 0 / 2400 | 0 / 2400 |
| 2 | `ddr-usb` | `<&gem_noc 2 &config_noc 547>` | APPS → USB3 cfg | 0 / 40000 | 0 / 40000 |

这三组数值与 4.19 stock `vectors-KBps`（`61→512 1000000/2500000`、`61→676 0/2400`、
`1→583 0/40000`；SVS `240000/700000`）在 **avg/ib** 上一致，NOMINAL 的 DDR peak
stock 是 2500000、5.15 内置是 1250000。本设计选择 **不引入新数值**，沿用内置表
（即与 stock 的 ab/ib 一致），避免把“单位/峰值语义不同”这个未闭环问题带进 M6。

### 2.2 apps-SMMU 的 legacy vector 如何映射（CONFIRMED）

S2 DT 的 `apps-smmu@15000000` 只有 legacy：

```
qcom,msm-bus,name = "apps_smmu";
qcom,msm-bus,num-cases = <2>;
qcom,msm-bus,vectors-KBps = <0xa1 0x273 0x00 0x00  0xa1 0x273 0x00 0x3e8>;
```

- `0xa1` = 161 = `MSM_BUS_MASTER_GEM_NOC_SNOC`，`0x273` = 627 = `MSM_BUS_SLAVE_IMEM_CFG`
  （`smmu-rootcause-audit-20261130/lineage-4.19-msm-bus-ids.h:275,505`）；
- 现代等价节点：`system_noc MASTER_GEM_NOC_SNOC` 就是 `qnm_gemnoc`（id 53），
  `config_noc SLAVE_IMEM_CFG` 就是 `qhs_imem_cfg`（id 528）；
  闭包为 `qnm_gemnoc(53) → qns_cnoc(596) → qnm_snoc_cnoc(51) → qhs_imem_cfg(528)`
  （`tools/parse_kona_graph.py` 计算，路径存在）；
- 5.15 的 `arm_smmu_init_interconnect()` 用 `devm_of_icc_get(dev, NULL)` 取第 0 条，
  并在 power on/off 时固定 `icc_set_bw(path, ARM_SMMU_ICC_AVG_BW=0, PEAK_BW_HIGH=1000)`
  （`arm-smmu-qcom-pm.c:15-17,91-101,283-304`），数值与 legacy 的 `0/1000 KBps` 完全对应。

因此正式的现代写法是：

```dts
interconnects = <&system_noc MASTER_GEM_NOC_SNOC &config_noc SLAVE_IMEM_CFG>;
qcom,active-only;   /* 对应 legacy 的 qcom,msm-bus,active-only */
```

**但 M6 首版不启用**（理由见 §2.3 的顺序副作用）：一旦 apps-smmu 有 `interconnects`，
`devm_of_icc_get()` 在 provider 未就绪时返回 `-EPROBE_DEFER`，会把 SMMU 的**成功 probe
从 9.67 s 推到 qnoc 加载之后（≈16 s）**，而 `ssusb` 作为 iommus 消费者会一直 defer 到那时。
这在原理上仍能工作（S2 的 dwc3-msm 也是 16.5 s 才加载），但它同时改动了
“SMMU 绑定时刻”和“一次成功的 probe 依赖链”，属于第二个变量。建议作为 **ICC-D** 单独做。

### 2.3 加载顺序与 sync_state

**推荐顺序（= 已构建 init 的实际顺序）**

```
cmd-db → qcom_rpmh(→ apps bcm_voter 设备) → socinfo → gcc-sm8250
       → icc-bcm-voter → icc-rpmh
       → qnoc-qos → qnoc-kona            ← 本次新增
       → ... pinctrl/hsphy/smb5/pdphy ...
       → phy-msm-ssusb-qmp → phy-generic/redriver/eud → dwc3-msm
```

三条硬约束（全部 **CONFIRMED**）：

1. **qnoc 必须在 gcc 之后**。`aggre1_noc` 有 3 个 GCC 时钟。若 GCC 未就绪，
   `qcom_icc_rpmh_probe()` 先执行 `icc_provider_add()`（`:493`），再 `devm_clk_bulk_get_all()`
   （`:497`）失败返回 `-EPROBE_DEFER`，**错误路径没有 `icc_provider_del()`** →
   留下一个已注册但无节点的 provider；重试时会重复注册，`of_icc_get_from_provider()`
   命中第一个（坏的）→ xlate 失败。这是本树驱动的真实缺陷，必须靠顺序规避。
2. **qnoc-qos 必须先于 qnoc-kona**。`modinfo` 显示 `depends: qnoc-qos,icc-rpmh`，
   `qnoc-kona.ko` 的 `qcom_qnoc4_ops`/`icc_qnoc_qos_regs` 由 `qnoc-qos.ko` 导出。
3. **dwc3-msm 必须在 qnoc 之后**。因为 `dwc3-msm` 把 `of_icc_get()` 的
   `-EPROBE_DEFER` **吞成 NULL**（`:5859-5863`）且 probe 只做一次，
   path 一旦为 NULL 本次启动内不会再取。

**sync_state 的真实行为（CONFIRMED，与直觉不同）**

`qcom_icc_rpmh_sync_state()` 用 `probe_count` 与 **of_match_table 里的 provider 数（11）**
比较（`icc-rpmh.c:570-590`）：

- 只迁 5 个 provider → `probe_count` 永远 < 11 → `qcom_icc_bcm_voter_clear_init()`
  **永不执行** → voter 一直处于 `init=true`，keepalive BCM 永远按 16000 提交
  （`bcm-voter.c:103-117`）。
- 迁满 11 个 → 第 11 个 probe 后 clear_init 执行一次，keepalive BCM 回落到聚合值
  （无 consumer 时保底写 1，`bcm-voter.c:118-124`）。

两种都**不会**把 USB 路径的非 keepalive 资源清零（下面 §2.4 的表）；
差别只是 keepalive 电平是否回落。5-provider 方案因此是“更保守的过量投票”，可接受。

### 2.4 清零风险：到底谁会被写（CONFIRMED）

`bcm_aggregate()` 里只有 `keepalive/keepalive_early` 的 BCM 才会被强制 16000；
其余按 consumer 聚合。`tcs_cmd_gen()` 在 `vote_x==0 && vote_y==0` 时把命令置
`valid=false`（`bcm-voter.c:135-140`）——**这不是“写 0”，而是“撤销投票”**，
等于放掉 bootloader/上一级残留。

**(a) provider probe 期会提交什么**（`tools/parse_kona_bcms.py` 输出）

| provider | keepalive BCM（提交 16000） | 非 keepalive 但被 QoS 代理（`skip-qos` 关掉后才会 `valid=0`） |
|---|---|---|
| aggre1_noc | QUP0 | — |
| system_noc | SN0、SN1 | — |
| gem_noc | SH0 | **SH2、SH3**（`alm_gpu_tcu`/`alm_sys_tcu`/`qnm_cmpnoc`） |
| mc_virt | MC0 | — |
| config_noc | CN0 | — |

→ **SN7 不在其中**。ICC 审计报告里“QoS 代理可能间接清零 SN7”的 HYPOTHESIS，
经逐 BCM 节点归属计算后可以收紧为：只有 gem_noc 的 SH2/SH3 会在 probe 期被释放，
SN7/SN11/ACV/SH4 在 probe 期**不会**被碰。加 `qcom,skip-qos` 后连 SH2/SH3 也不会被碰。

**(b) USB 三条路径实际覆盖的 BCM**

| BCM | provider | keepalive | 覆盖的路径节点 |
|---|---|---|---|
| CN0 | config_noc | 是 | `qhs_usb3_0`、`qhs_ipa`、`qnm_snoc_cnoc` |
| SH0 | gem_noc | 是 | `qns_llcc` |
| MC0 | mc_virt | 是 | `ebi` |
| SN0 | system_noc | 是 | `qns_gemnoc_sf` |
| **SN7** | system_noc | **否** | `qnm_aggre1_noc` |
| **SN11** | system_noc | **否** | `qnm_gemnoc` |
| **ACV** | mc_virt | **否** | `ebi` |
| **SH4** | gem_noc | **否** | `acm_apps` |

→ 真正会被“第一笔投票”决定命运的是 **SN7 / SN11 / ACV / SH4**。

**(c) 因此本设计规定**（写进验证矩阵）：

1. 第一次 `icc_set_bw` 必须是 NOMINAL。`dwc3_msm_resume()` 用
   `default_bus_vote`（默认 NOMINAL，`:4111-4114`），`suspend` 才写 NONE（`:4032`）。
2. init 里不允许写 `bus_vote=none`；也不允许在 UDC bind 前让 runtime PM 先 suspend。
3. 若日志里出现第一笔投票是 NONE，**本次实验作废**（测的是“放掉残留”而不是“USB 需要带宽”）。

---

## 3. Q3：SuperSpeed 所需资源、当前状态与 M6 最小改动

### 3.1 逐项核对（全部来自源码 + S2 实机日志）

| 资源 | 当前状态 | 级别 | 证据 |
|---|---|---|---|
| `maximum-speed` | **已是 `super-speed`**（dwc3 子节点） | CONFIRMED | d1e.dts `dwc3@a600000`；`dwc3-msm-core.c:5683-5687` 解析并 `dwc3_msm_set_max_speed()` |
| `usb3_dp_phy_gdsc` | **dummy regulator**，但这是 Kona 的正常形态：stock 4.19 DT 与 5.15 `kona-usb.dtsi` 都**没有**这个 GDSC；驱动里它是 optional | CONFIRMED | 日志 `msm-usb-ssphy-qmp 88e8000.ssphy: supply usb3_dp_phy_gdsc not found, using dummy regulator`；`phy-msm-ssusb-qmp.c:1137-1144` |
| `USB3_GDSC`（= `usb30_prim_gdsc`，`qcom,gdsc@10f004`） | 节点存在、`USB3_GDSC-supply=<0x181>`、dwc3-msm 在 resume 时 `regulator_enable` | CONFIRMED | d1e.dts；`dwc3-msm-core.c:3011-3024,4536` |
| SS PHY / QMP | `ssphy@88e8000` 存在且 enabled，`compatible="qcom,usb-ssphy-qmp-dp-combo"`，13 个 reg 偏移（正好覆盖 5.15 `enum qmp_phy_rev_reg` 的 0..12）+ 144 个 init pair（5.15 要求 2 元组），运行期契约校验通过，运行期 `result=PASS`；驱动 `msm-usb-ssphy-qmp` 已 bound | CONFIRMED | `FX3DIAG: SSPHY-DT-LIVE … validation_basic=0 … result=PASS`、`SSPHY-REGCONTRACT reg_len=52 init_pairs=144`、`SSPHY-PLATFORM … driver=…/msm-usb-ssphy-qmp`、`SSPHY-WAIT result=BOUND` |
| SS PHY 供电 | `vdd=<pm8150_l18>`、`core=<pm8150_l9>`，均真实 regulator | CONFIRMED | d1e.dts phandle 0x186/0x7c 解析 |
| `usb-phy` 列表 | `<&hsphy 0x182> <&ssphy 0x183>`，dwc3-msm 解析 `ret=0` | CONFIRMED | d1e.dts + `FX3DIAG: DWC3-PROBE step=extcon/parse_core_params` |
| SS lanes / orientation | 无 redriver、无 `qcom,extcon-polarity` → 不设 LANE_A/B；但 combo PHY 的 `USB3_AND_DP` 分支**仍然**执行 `msm_ssphy_qmp_setmode(USB3_DP_COMBO_MODE)`，USB3 模式照开 | CONFIRMED | `phy-msm-ssusb-qmp.c:393-455`（lane 选择只影响 TYPEC_CTRL 写，不阻止 USB3 enable） |
| RPMh/BCM 投票 | **完全缺失**（S2）→ 本次由 ICC 候选补上 | CONFIRMED | S2 日志 |
| `dr_mode` | `otg`，无 `usb-role-switch` → dwc3 core 强制 gadget | CONFIRMED | 日志 `Configuration mismatch. dr_mode forced to gadget`；`dwc3/core.c:88-101` |
| 主机侧实际速率 | **无证据**：`usb-watch` 只记录 `lsusb` 的 VID/PID，设备出现在 `Bus 005`/`usb:5-1`（HS 总线） | UNKNOWN | `usb-watch.log`、`test.log` 的 `usb:5-1` |

### 3.2 判断：SS 在 DT/驱动层**没有被堵死**

**CONFIRMED**：S2 的 DT 与驱动栈里，没有一项是“SS 必然失败”的硬阻塞：
`maximum-speed` 正确、SS PHY 存在且 contract 校验通过、供电/时钟/复位齐全、
USB3 模式会被强制打开、GDSC 该有的有、不该有的（`usb3_dp_phy_gdsc`）本来就不该有。

**HYPOTHESIS（强）**：S2 只枚举出 USB2，最可能的原因是**主机端口本身是 HS**：
设备在主机侧是 `usb:5-1`（Bus 005 的 1 号口），而 FFS reader 也出现在同一 Bus 005，
典型的 USB2 hub 拓扑；若主机是 SS 口，内核侧会给出 `new SuperSpeed USB device` 且
设备会挂在 3.x 总线上。**因此 M6 必须在一台确认可用的 USB3 主机端口 + SS 线缆上复测**，
否则 SS 结论永远无法闭环。

### 3.3 M6 的 SuperSpeed 最小改动

DT/驱动侧：**零改动**。需要的是“可观测性 + 正确的测试条件”：

1. 新增一条 init 探针（已写入候选镜像）：
   `FX3P2: udc_speed current=<…> maximum=<…> state=<…>`
   读 `/sys/class/udc/a600000.dwc3/{current_speed,maximum_speed,state}`。
   - `maximum=super-speed` 证 DT 生效；
   - `current=super-speed` 证 **SS 链路真的训练成功**（这是唯一不靠 USB 分析仪的判据）；
   - `current=high-speed` 而主机是 SS 口 → SS 失败，进入 3.4。
2. 主机侧同时记录 `lsusb -t`（`5000M` vs `480M`）与 `dmesg` 的
   `new SuperSpeed USB device` / `new high-speed USB device`。
3. 可选（**不要与 ICC 同批**）：把 `dr_mode` 从 `otg` 改为 `peripheral`
   （或补 `usb-role-switch`），消除 `Configuration mismatch` 强制 gadget 的路径差异；
   以及补 `snps,usb3_lpm_capable` / `snps,dis_u2_susphy_quirk` 等参考 DTS 属性。
   这些都不是 SS 的必要条件，属于后续单变量。

### 3.4 证伪条件（SS）

| 现象 | 判断 | 下一步 |
|---|---|---|
| `maximum=high-speed` | DT 的 `maximum-speed` 没生效（或 dwc3 子节点解析错） | 查 dwc3 子节点；查 `dwc3_msm_parse_core_params` 的 `ret` |
| `maximum=super-speed` + `current=high-speed` + 主机 SS 口 | SS PHY 初始化/pipe clock/PLL 未成功 | 抓 `SSPHY-WAIT`、`msm_ssphy_qmp_init` 返回值；查 `GCC_USB3_PRIM_PHY_PIPE_CLK` 是否 enable；必要时读 PCS 状态寄存器 |
| `current=high-speed` + 主机 HS 口 | **测试无效**，不是设备问题 | 换 SS 端口/线缆重测 |
| 主机完全看不到设备 | pullup/角色/PHY 供电问题（与 S2 不同） | 回 S2，查 gadget bind 与 `USB3_GDSC` |
| `current=super-speed` 但 bulk 传输 stall | 数据面（IOVA/NoC/CMA） | 转 M5 数据面，不属 SS 链路问题 |

---

## 4. Q4：skip-init 的结构性代价与正式修复设计

### 4.1 现状代价（CONFIRMED，S1/S2 已实证）

| 项 | 事实 | 影响 |
|---|---|---|
| 软件模型 | `smmu->smrs[]` 由 `devm_kcalloc` 清零、`s2crs[]` 默认、`context_map` 空 | 驱动不知道哪些 SMR/CB 仍属固件 |
| handoff | `CONFIG_MSM_TZ_SMMU` 未定义 → 只读 `qcom,handoff-smrs`；本 DT 没有该属性 → `arm_smmu_handoff_cbs()` 直接 `return 0` | 没有任何扫描 |
| SMR0 | `arm_smmu_test_smr_masks()` 取第一个“软件认为 free”的 idx（=0），写 `SMR(0)=MASK` 且 VALID=0 | **bootloader 的 SMR0 映射被破坏**（已发生） |
| reset | `qcom,skip-init` 跳过 87×SME + 74×CB 写 | 避开硬复位，但也放弃了“把未用项清干净”的机会 |
| 分配 | `find_sme()` 从 0 起找 free；`alloc_context_bank()` 从 `num_s2_context_banks=0` 起 | 新 consumer 会盲写 SMR0/CB0；S2 单消费者没炸属运气 |
| 隔离语义 | `disable_bypass=0` → 未匹配 stream 走 bypass | 只能做 bring-up，不能做 DMA 隔离结论 |

S2 的正面结果只证明“这一次、这一个 consumer、这一次 bootloader 现场”是安全的，
**不能外推**到多 consumer 或不同冷启动路径。

### 4.2 三种正式修复路线对比

| 方案 | 做法 | 改动量 | 风险 | 评价 |
|---|---|---|---|---|
| **A. handoff 扫描（推荐）** | 在 probe 时（skip-init 下）读全部 `SMR(i)/S2CR(i)`，把 HW-valid 项填进 `smrs[]/s2crs[]`、`pinned=true`、`bitmap_set(context_map, cbndx)`；让 `find_sme`/`alloc_context_bank` 自动避开 | 新增一个 option + ~40 行，全部是**只读硬件** | 极低（读失败=维持现状）；不改 reset 行为 | 首选 |
| **B. `CONFIG_MSM_TZ_SMMU`** | 直接打开该 config，复用 `arm_smmu.c:3277-3312` 已有的全量扫描 | 1 个 config | **高**：同时打开 secure SMMU 路径（`sec_id`、`ARM_MSM_SECURE` 页表格式、`msm_secure_smmu_map_pages`），是远超本问题范围的行为变化 | 不推荐 |
| **C. 安全 reset** | 不再 skip，而是只对“HW 确认无效/未被引用”的 SMR/CB 执行 reset；pinned 项一律跳过 | 把 `CONFIG_QTI_QUIN_GVM` 的 pinned 分支“解锁”为默认 | 中：需要 A 的扫描先成立，否则退化为危险的全量写 | 作为 A 之后的第二步 |

**关键发现（CONFIRMED）**：本树其实已经有全部零件，只是被两个 config 关掉了：

- `arm-smmu.c:3277-3312`（`#ifdef CONFIG_MSM_TZ_SMMU`）的 `arm_smmu_handoff_cbs()`
  就是纯硬件扫描：读 `SMR(i)`，VALID 则填 `mask/id/valid`；读 `S2CR(i)`，填
  `type/privcfg/cbndx`、`pinned=true`、`bitmap_set(context_map, cbndx)`——
  **不含任何 TZ 调用**。
- `arm-smmu.c:3164-3182`（`#if defined CONFIG_QTI_QUIN_GVM`）的 reset 已经写成
  “`if (!smmu->s2crs[i].pinned) arm_smmu_write_sme/CB`”——正是方案 C 需要的 pinned-aware reset。
- 调用次序天然正确：`handoff_cbs()` 在 `:4082`，`device_reset()` 在 `:4106`，
  `test_smr_masks()` 在 `:4111`——扫描先于 reset、先于自测。

### 4.3 推荐设计（A，最小且可回退）

1. `arm-smmu.h`：新增 `#define ARM_SMMU_OPT_HANDOFF_SCAN (1 << 8)`（本树已占 0–7，bit8 空闲）。
2. `arm-smmu.c` 的 `arm_smmu_options[]` 增加 `{ ARM_SMMU_OPT_HANDOFF_SCAN, "qcom,handoff-scan" }`。
3. 把 `#ifdef CONFIG_MSM_TZ_SMMU` 的那 35 行扫描函数体抽成
   `arm_smmu_scan_hw_smes()`，两个分支共用；`#else` 分支在
   `ARM_SMMU_OPT_HANDOFF_SCAN` 置位时调用它（否则保持现有 `qcom,handoff-smrs` 行为）。
4. **补一处健壮性**：扫描时对 `S2CR.type != TRANS` 的 HW-valid SMR 也置
   `smrs[i].valid = true`（但 `pinned` 只在 TRANS 时置），否则
   `test_smr_masks()` 仍可能挑中一个 BYPASS 项并写坏它。
5. `arm_smmu_test_smr_masks()`：`if (smmu->options & ARM_SMMU_OPT_SKIP_INIT)` 时
   直接返回（或仅在“HW 读回确认无效”的槽位上做），彻底消除 SMR0 破坏。
6. DT：`apps-smmu@15000000` 加 `qcom,handoff-scan;`（与 `qcom,skip-init` 并存）。
7. 第二阶段（可选）：把 reset 的 pinned 判断改为无条件（等价于解锁方案 C），
   并把 CB 循环改成按 `context_map` 跳过 pinned CB；**只有**在 A 的日志证明
   “扫描到 N 条 pinned、且 N 与固件预期一致”之后才做。

预期日志（新增）：`apps-smmu: handoff scan: 12 pinned smr, cbs 0x…`。
若打印 0 条，说明寄存器视图不可信（与 S1 记录的 GCC 前 ID 读异常同类），
此时仍保持 skip-init，不产生回归。

**风险与回退**

| 风险 | 缓解 |
|---|---|
| 扫描读到 0（SMMU 时钟未开/低功耗） | 只影响模型，不改硬件；日志可见；回退=去掉 DT 属性 |
| 扫描到 firmware stream 并 pin，导致可用 SMR 减少 | 87 组远多于本阶段 consumer 数；`-ENOSPC` 是可见错误而非挂死 |
| pin 了不该 pin 的 BYPASS 项 | 只影响分配顺序，不影响功能；可通过日志核对 |
| 与 `qcom,skip-init` 组合的行为差异 | 首版只读不写，硬件状态与 S2 完全一致 |

**不要做的事**：不要在 M6 直接去掉 `qcom,skip-init`（会回到 D1-E0 的 87×SME+74×CB 全量写、
即 Q3 的硬复位风险）；不要把 `CONFIG_MSM_TZ_SMMU` 当作“顺手打开”。

---

## 5. Q5：候选镜像、构建与审计

### 5.1 已构建（离线，全部通过）

| 项 | 值 |
|---|---|
| 镜像 | `candidate/phase2-icc.img` |
| SHA256 | `dafa7e69813e93ba8c4d23d3b6e24a312a7d95352306ea5619d018d82290dcb7` |
| 大小 | 77,643,776 B（S2 + 155,648 B） |
| DTB | `aedfb06ba4d727e88e4f221273f073073e8408bd5336445666f641e8775fcac5`（573,543 B） |
| kernel.Image | `5e97d120…`（**与 S2/Arm-B 完全一致，未重编内核**） |
| cmdline | `91fce6a3…`（与 S2 一致） |
| initramfs cpio / gz | `bdf67a5c…` / `7d5348c6…` |
| init 源码 / 二进制 | `8ad607a7…` / `3ccd8d5c…` |
| 模块数 | **41** = S2 的 39 + `qnoc-qos.ko` + `qnoc-kona.ko` |
| ABI | 2039 条 versioned import，**0 mismatch / 0 untracked**，`module_layout 0x0222dd63` 41/41 |
| 可复现 | 连续两次构建，镜像/cpio/gz/init 四项哈希一致 |

**相对 S2 的完整 delta**

1. DTB：+5 个 `interconnect@*` 节点、+5 条属性（§1.3/§1.4）；
2. init：在 `icc-rpmh.ko` 之后插入
   `loadrep("/modules/qnoc-qos.ko"); loadrep("/modules/qnoc-kona.ko");`
   + 一个 `FX3P2: icc_providers_bound=N of=4 qnoc_driver=1` 探针；
   在 `configure_acm_gadget()` 之后插入 `FX3P2: udc_speed current=… maximum=… state=…`；
3. 模块：+2（qnoc-qos/qnoc-kona，均来自同一 5.15 树的 `adc5-channel-repair` 构建，
   vermagic 一致、CRC 全匹配）。
4. **其它全部逐字节不变**：kernel、cmdline、arm_smmu.ko（`92618390…`，skip-init 版）、
   SCM r1 overlay、SSPHY、GDSC、early arm_smmu 块顺序、gadget 组合。

### 5.2 需要重点观察的日志锚点

| # | 锚点 | 期望 | 失败含义 |
|---|---|---|---|
| 1 | `qnoc-kona 16e0000.interconnect: Registered ICC provider`（×5） | 5 条 | 0 条 → provider 没 probe（看 `qcom,bcm-voters`/GCC/DEFER） |
| 2 | 没有 `could not find RPMh address` / `command db missing` | 无 | 有 → 该 BCM 未初始化，后续投票会静默释放资源 |
| 3 | `FX3P2: icc_providers_bound=4 of=4 qnoc_driver=1` | 4/4 | <4 → 逐项看 provider 绑定 |
| 4 | **没有** `msm-dwc3 a600000.ssusb: No interconnects found.` | 消失 | 仍出现 → consumer 合同没生效 |
| 5 | **没有** `of_icc_get_by_index: invalid path` / `error finding src/dst node` | 无 | path 解析失败（端点/provider 缺） |
| 6 | `dwc3 a600000.ssusb: Adding to iommu group 0` | 仍在 | — |
| 7 | `GADGET result=BOUND`、`write_UDC rc=13`、主机见 `1d6b:0104` | 同 S2 | 回归 → ICC 本身破坏了平台，立即回 S2 |
| 8 | `FX3P2: udc_speed current=super-speed maximum=super-speed` | SS | `high-speed` → 见 §3.4 |
| 9 | `capture_ok=1`、`final=normal` | 同 S2 | — |

### 5.3 验证矩阵（按变量逐个推进）

| 阶段 | 变量 | 期望 | 证伪即停 |
|---|---|---|---|
| **P2-ICC-A**（已构建） | 上述镜像（真实 provider + skip-qos + 真实 pullup） | 5 条 provider、path 非空、枚举不回归、UDC speed 可见 | 任何 reset/oops/RPMh 错误/主机不再枚举 → 回 S2 |
| P2-ICC-B | 去掉 `qcom,skip-qos`（唯一变量） | 只多出 SH2/SH3 的 QoS 提交；USB 无变化 | 任何 GPU/显示异常或 RPMh 错误 → 回 A |
| P2-ICC-C | 迁满 11 个 provider（让 sync_state 真正 clear_init） | keepalive 回落、USB 不变 | 任何 keepalive 资源异常 → 回 A |
| P2-ICC-D | apps-smmu 加 `interconnects`（legacy 161→627 的现代等价） | SMMU 绑定推迟到 qnoc 之后但仍成功 | SMMU 不再 bound → 回 A |
| P2-SMMU-A | `qcom,handoff-scan`（只读扫描，仍 skip-init） | 打印 pinned 数量、SMR0 不再被自测破坏、USB 不变 | 扫描读到 0 或枚举回归 → 去属性 |
| P2-SMMU-B | A + pinned-aware reset（去掉 skip-init） | 不再全量写、无硬复位 | 任何复位 → 回 A |
| P2-SS | 无 DT 改动，仅换 SS 主机口/线缆 | `current=super-speed` | — |

**回退阶梯**：S2（`3aacacb2…`）→ 本候选（`dafa7e69…`）→ D3-NP（`bd81d603…`）→ stock。
任何阶段失败都整镜像回退，不做“再改一点试试”。

### 5.4 为什么把 DT 迁入做成“可复现 DTS 源”而不是二进制补丁

反编译的 `d1e.dts` 用同一 dtc 重新编译可以得到 **byte-identical** 的 S2 DTB
（`sha256=33e261e6…`，已验证），所以：

- 不存在“二进制 patch 破坏 string table / phandle”的风险；
- 84 行 diff 就是全部语义变化，任何人可复核；
- 后续阶段（11 provider、apps-smmu ICC、`qcom,handoff-scan`）都只是在同一 DTS 上再加几行。

---

## 6. 未证明事项

1. `qnoc-kona` 在**本设备**上能否 5 个 provider 全部 probe 成功（依赖 cmd-db 里
   SN0/SN1/SN7/SH0/SH4/ACV/CN0 等 BCM 名称齐全）——离线只能证明代码路径与 DT 合同；
2. `qcom,skip-qos` 是否对所有平台行为都“足够”（QoS 未编程时 USB 带宽是否达标）——功能上可行，
   性能未证；
3. `socinfo_get_part_info(PART_DISPLAY)` 在本机的真实返回值（决定 disp voter 是被跳过还是
   指向 apps voter；两种都被本设计覆盖，但日志会不同）；
4. ICC 数值经 cmd-db `aux_data.unit/vote_scale` 后的物理单位是否与 legacy KBps 完全等价；
4b. 板级 DTBO 合并后的**完整**有效树内容（本任务只能从运行期探针反推被追加的属性）；
5. S2/候选镜像在 SS 主机口上的真实枚举速率（本任务无设备操作）；
6. bootloader 在 fastboot boot 路径下究竟留下哪些 RPMh 投票值（无 RPMh TCS 直接证据）。

---

## 7. 复现

```bash
cd /home/bruce/kernel_build/fx3_device_analysis/phase2-ss-icc-20261130

# 1) 图闭包与 BCM 计算（只读源码）
python3 tools/parse_kona_graph.py > tools/kona-graph.json
python3 tools/parse_kona_bcms.py  > tools/kona-bcms.json

# 2) DTB（d1e.dts -> phase2-icc.dts -> dtb）
python3 tools/make_phase2_dtb.py
python3 tools/verify_dtb.py          # 11 项结构断言

# 3) 镜像（S2 派生，幂等）
python3 tools/build_phase2.py

# 4) 审计
python3 tools/audit_phase2.py        # boot header/段哈希/41 模块 ABI/复现性
```

---

## 8. 中文总结（约 200 字）

M6 最小路径：DT 只迁 5 个 qnoc provider（aggre1/system/gem/config/mc_virt）+ bcm_voter
phandle + ssusb 三条 interconnects，全加 `qcom,skip-qos`；init 在 gcc 后、dwc3 前加载
qnoc-qos/kona；SS 侧 DT 零改动，只加 UDC 速率探针。已离线产出 `phase2-icc.img`
（`dafa7e69`，41 模块，ABI 0 mismatch）。最大风险是**投票时序**：SN7/SN11/ACV/SH4 为非
keepalive，第一笔若为 NONE 会以 `valid=0` 放掉 bootloader 残留；其次是 SS 从未在 SS
主机口上验证。ICC **必须先补合同**（否则三条 path 恒为 NULL），但它不是 SS 枚举的硬前提
——S2 在完全无 ICC 时已完成 HS 枚举。
