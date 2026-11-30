# UFS bus vote/QoS -22 修正静态分析（review-ufs-qos-20261130）

分析日期：2026-11-30。**静态离线分析，无设备操作，无 git 提交，未修改任何既有文件。**
分析对象：5.15 `ufs-qcom.c`（vendor）、custom DTB `phase2-ufs-clockfix-20261130/candidate/dtb-v3e-clockfix.dtb`、5.15 vendor `kona.dtsi`、实机日志 `exp-boot1/device-logs/usbfix-msm-dwc3-ufs-clockfix-20261130/ufs-probe.txt`。

---

## 0. 结论速览

| 问题 | 根因 | 推荐修正 |
|---|---|---|
| `set bus vote failed -22` / `failed (-22) to get ib/ab` | custom DTB 只有 4.19 的 `qcom,msm-bus,*` 属性，5.15 驱动读 `qcom,ufs-bus-bw,*` 失败 → `host->qbsd == NULL` → `ufs_qcom_get_ib_ab()` 返回 `-EINVAL` | **选项 A-full**：在 `/soc/ufshc@1d84000` 增加 `qcom,ufs-bus-bw,*`（26 用例表）+ `interconnects`/`interconnect-names`（ufs-ddr、cpu-ufs 两条路径） |
| `QoS groups undefined` | ufshc 节点无可用子节点；4.19 扁平属性 `qcom,pm-qos-cpu-groups` 5.15 已不读 | **选项 A-qos**：加 `qos0`/`qos1` 子节点（`vote = <44>`） |
| `failed getting ib/ab` 是否来自 ICC/qnoc 顺序 | **否**。`-22` 在 `of_icc_get` 之前就发生；与加载顺序无关 | 无需为 -22 调整模块顺序 |

选项 B（移除 legacy 属性让驱动跳过）**不可行**：5.15 驱动没有"跳过"分支，删了 legacy 属性 -22 照旧（见 §3）。

---

## 1. -22 的精确来源

### 1.1 完整调用链（对照实机日志 ufs-probe.txt）

```
ufs_qcom_init()                                     ufs-qcom.c
 └─ ufs_qcom_bus_register(host)                      :2141
     ├─ ufs_qcom_get_bus_scale_data(dev)             :2046
     │   ├─ of_property_read_string(np,"qcom,ufs-bus-bw,name")   :2053
     │   │   → 属性不存在 → -EINVAL(-22)
     │   └─ dev_err "Error: (-22) Bus name missing!"  :2056   ← 日志 L15
     ├─ qsd==NULL → dev_err "Failed: getting bus_scale data"    :2149   ← 日志 L16
     └─ return 0    ← 关键：不失败 probe，host->qbsd 保持 NULL
 …
 └─ ufs_qcom_set_bus_vote(hba, true)                 :4694（init 末尾）
     ├─ saved_vote(0)==min_bw_vote(0) → ufs_qcom_update_bus_bw_vote :1990-1992
     │   ├─ ufs_qcom_get_bus_vote("MIN")             :1963
     │   │   = of_property_match_string(np,"qcom,bus-vector-names","MIN")  :1838
     │   │   → custom DTB 该属性存在（4.19 遗留，26 项含"MIN"）→ 返回 index 0
     │   └─ __ufs_qcom_set_bus_vote(host, 0)         :1918
     │       ├─ ufs_qcom_get_ib_ab()                 :1880
     │       │   → if (!host->qbsd) return -EINVAL   :1881-1882  ← **-22 的最终来源**
     │       ├─ dev_err "Error: failed (-22) to get ib/ab"      :1927   ← 日志 L18
     │       └─ return -22
     ├─ update 路径: dev_err "ufs_qcom_update_bus_bw_vote: failed -22" :1970 ← 日志 L19
     └─ __ufs_qcom_set_bus_vote(host, vote=0) 再失败一次          ← 日志 L20
         dev_err "ufs_qcom_set_bus_vote: set bus vote failed -22" :1999  ← 日志 L21
```

之后每次 pwr-mode 切换（`ufs_qcom_pwr_change_notify` :2325）、suspend/resume（:2685/:2747）、shutdown 都重复打印，所以日志里 `-22` 成对、多次出现（L72-92）。

### 1.2 为什么 custom DT 不满足

用 FDT 解析器直接解包 `dtb-v3e-clockfix.dtb` 的 `/soc/ufshc@1d84000`，全部属性与 5.15 vendor `kona.dtsi` 对照：

| 属性 | custom DTB（4.19 遗留） | 5.15 驱动要求 | 结论 |
|---|---|---|---|
| `qcom,msm-bus,name = "ufshc_mem"` | 有 | **不读**（驱动全文无 msm-bus 引用） | 死数据 |
| `qcom,msm-bus,num-cases = <26>` / `num-paths = <2>` / `vectors-KBps`(832B) | 有 | 不读 | 死数据 |
| `qcom,ufs-bus-bw,name/num-cases/num-paths/vectors-KBps` | **无** | 必需（:2053/:2060/:2072/:2079） | **-22 根因** |
| `qcom,bus-vector-names`（MIN…MAX 共 26 项） | 有 | 仍用（:1828，无需改） | 已兼容 |
| `interconnects` / `interconnect-names` | **无** | `of_icc_get("ufs-ddr"/"cpu-ufs")` 需要（:2154/:2163，宏定义 :57-58） | **票值落不了地** |
| QoS 子节点 `qos0/qos1`（`vote`） | **无**（只有扁平 `qcom,pm-qos-cpu-groups=<15 240>`，5.15 已不读） | `of_get_available_child_count(np)`（:3481） | **"QoS groups undefined" 根因** |

细节修正一个常见误判：`-22` **不是** ICC 读取失败。custom DTB 的 4.19 向量表（832B = 26 case × 2 path × 〈src, dst, ab, ib〉4 cell）与 5.15 vendor kona.dtsi 的 ab/ib 数值**逐 case 完全一致**（922/1000、2097152/102400、8388608/409600、MAX 7643136/307200 等全部对上），差的只是：属性名从 `qcom,msm-bus,*` 改成 `qcom,ufs-bus-bw,*`，且 5.15 格式每向量只剩〈ab, ib〉2 cell（master/slave ID 移到 `interconnects`）。

### 1.3 legacy `qcom,msm-bus,*` 在 5.15 是否还使用

**不再使用。** `ufs-qcom.c`/`ufs-qcom.h` 全文 grep 无 `msm_bus`/`msm-bus`/`bus_client` 任何引用；5.15 的总线投票完全走 `qcom,ufs-bus-bw,*` + `qcom,bus-vector-names` + Linux ICC（`of_icc_get` + `icc_set_bw`）。DTB 里的 `qcom,msm-bus,*` 与 `qcom,pm-qos-cpu-groups` 扁平属性都是 4.19 死数据：既不被读、也不造成失败，可保留。

---

## 2. 修正选型

| 方案 | 内容 | 能否消除 -22 | 真实票值落地 | 单变量 | 风险 | 评价 |
|---|---|---|---|---|---|---|
| **A-full（推荐）** | 加 `qcom,ufs-bus-bw,*` + `interconnects`/`interconnect-names`（+可选 qos0/qos1） | 是 | 是（icc_set_bw 走 qnoc→icc-rpmh→BCM） | 是：一次 DTB 重建、单节点加属性 | 低（依赖 qnoc-kona bind，R3 已证 5/5 provider bind；失败可整包回退） | **首选** |
| A-lite | 只加 `qcom,ufs-bus-bw,*`，不加 interconnects | 是 | **否**：vendor core.c 缺 `interconnects` 时 `of_icc_get` 返回 NULL，`icc_set_bw(NULL)=0`，票值静默丢弃 | 是 | 最低 | 只是把错误改成静默；仅可作中间验证步，不可作终态 |
| **B** | 移除 legacy `qcom,msm-bus,*` 等属性"让驱动跳过" | **否** | 否 | — | — | **否决**：5.15 驱动没有跳过分支，`qbsd==NULL` 时 init/suspend 照样 set_bus_vote 并 -EINVAL，删属性后日志不变（这是对任务假设 B 的直接否定，见 matrix M17） |
| C | 改驱动代码（`__ufs_qcom_set_bus_vote` 加 `!qbsd` guard） | 是 | 否 | 否（需改内核重编模块，破坏"仅 DT 修正"与模块哈希 pin） | 中 | 仅当未来想彻底删表时考虑 |
| C' | 调整 init 把 FX3UFS 移到 qnoc-kona 之后 | 不必要 | — | 是（但属第 2 变量） | 低 | 可选后手：只为消除预期中的 -517 一行 |

**结论：A-full 是唯一"单变量、消错、且有功能收益"的最小修正。** qos0/qos1 子节点与 bus-bw 属性互不影响（两条独立代码路径），若严格单变量应分两次实验；若一次 DTB 重建携带，需在报告里按两条错误线分别判定。

---

## 3. 可直接套用的 DT 属性片段

### 3.1 符号形式（dts，引用本 DTB 已存在的 provider 节点）

```dts
/* /soc/ufshc@1d84000 内新增；qcom,bus-vector-names（26 项）已存在，勿动 */
interconnects = <&aggre1_noc MASTER_UFS_MEM  &mc_virt    SLAVE_EBI1>,      /* "ufs-ddr" */
               <&gem_noc    MASTER_APPSS_PROC &config_noc SLAVE_UFS_MEM_CFG>; /* "cpu-ufs" */
interconnect-names = "ufs-ddr", "cpu-ufs";

qcom,ufs-bus-bw,name = "ufshc_mem";
qcom,ufs-bus-bw,num-cases = <26>;
qcom,ufs-bus-bw,num-paths = <2>;
qcom,ufs-bus-bw,vectors-KBps =
	<0 0>, <0 0>,                /* MIN: no vote */
	<922 0>, <1000 0>,           /* PWM_G1_L1 */
	<1844 0>, <1000 0>,          /* PWM_G2_L1 */
	<3688 0>, <1000 0>,          /* PWM_G3_L1 */
	<7376 0>, <1000 0>,          /* PWM_G4_L1 */
	<1844 0>, <1000 0>,          /* PWM_G1_L2 */
	<3688 0>, <1000 0>,          /* PWM_G2_L2 */
	<7376 0>, <1000 0>,          /* PWM_G3_L2 */
	<14752 0>, <1000 0>,         /* PWM_G4_L2 */
	<127796 0>, <1000 0>,        /* HS_RA_G1_L1 */
	<255591 0>, <1000 0>,        /* HS_RA_G2_L1 */
	<2097152 0>, <102400 0>,     /* HS_RA_G3_L1 */
	<4194304 0>, <204800 0>,     /* HS_RA_G4_L1 */
	<255591 0>, <1000 0>,        /* HS_RA_G1_L2 */
	<511181 0>, <1000 0>,        /* HS_RA_G2_L2 */
	<4194304 0>, <204800 0>,     /* HS_RA_G3_L2 */
	<8388608 0>, <409600 0>,     /* HS_RA_G4_L2 */
	<149422 0>, <1000 0>,        /* HS_RB_G1_L1 */
	<298189 0>, <1000 0>,        /* HS_RB_G2_L1 */
	<2097152 0>, <102400 0>,     /* HS_RB_G3_L1 */
	<4194304 0>, <204800 0>,     /* HS_RB_G4_L1 */
	<298189 0>, <1000 0>,        /* HS_RB_G1_L2 */
	<596378 0>, <1000 0>,        /* HS_RB_G2_L2 */
	<4194304 0>, <204800 409600>,/* HS_RB_G3_L2 */
	<8388608 0>, <409600 409600>,/* HS_RB_G4_L2 */
	<7643136 0>, <307200 0>;     /* MAX */

/* 可选：消除 "QoS groups undefined"（无 perf 子节点，最小环境安全） */
qos0 { mask = <0x0f>; vote = <44>; };
qos1 { mask = <0xf0>; vote = <44>; };
```

说明：数值即 vendor 5.15 `kona.dtsi` 原表，也与 custom DTB 4.19 表的 ab/ib 完全一致（已逐 case 核对 26/26）。`mask` 属性 5.15 代码不读（CPU mask 动态生成），仅自文档用途；`vote = <44>` 与 4.19 的 `qcom,pm-qos-cpu-group-latency-us = <44>` 等值。**不要加 `perf` 子节点**：那会启用 cpufreq 依赖路径（:3444-3456），first-stage 精简环境无 cpufreq policy 时才回退 `cpufreq_dis=true`，徒增一条 ERROR。

### 3.2 原始 u32 形式（直接给 DTB 补丁工具）

本 DTB 内 provider phandle（已在 `dtb-v3e-clockfix.dtb` 中实测）：

| provider 节点 | phandle | ID 常量（qcom,kona.h） | 值 |
|---|---|---|---|
| `/soc/interconnect@16e0000`（aggre1_noc，qcom,kona-aggre1_noc） | `0x668` | `MASTER_UFS_MEM` | `45 (0x2d)` |
| `/soc/interconnect@2`（mc_virt，qcom,kona-mc_virt） | `0x66b` | `SLAVE_EBI1` | `512 (0x200)` |
| `/soc/interconnect@9100000`（gem_noc，qcom,kona-gem_noc） | `0x66a` | `MASTER_APPSS_PROC` | `2` |
| `/soc/interconnect@1500000`（config_noc，qcom,kona-config_noc） | `0x667` | `SLAVE_UFS_MEM_CFG` | `546 (0x222)` |

四个端点均已确认在 `drivers/interconnect/qcom/kona.c` 对应 provider 节点表：`aggre1_noc_nodes[MASTER_UFS_MEM]=&xm_ufs_mem`、`mc_virt_nodes[SLAVE_EBI1]=&ebi`、`gem_noc_nodes[MASTER_APPSS_PROC]=&acm_apps`、`config_noc_nodes[SLAVE_UFS_MEM_CFG]=&qhs_ufs_mem_cfg`。

```text
interconnects        = <0x668 0x2d  0x66b 0x200   0x66a 0x2  0x667 0x222>;   /* 8 cell */
interconnect-names   = "ufs-ddr\0cpu-ufs\0";
qcom,ufs-bus-bw,name = "ufshc_mem\0";
qcom,ufs-bus-bw,num-cases  = <0x1a>;
qcom,ufs-bus-bw,num-paths = <0x2>;
qcom,ufs-bus-bw,vectors-KBps = 104 cell（26 case × 2 path × <ab ib>，取 3.1 表
   每行展开成 4 个 BE u32：p0.ab p0.ib p1.ab p1.ib；共 416 字节）;
qos0 { vote = <0x2c>; }; qos1 { vote = <0x2c>; };
```

写补丁时的注意事项：
- phandle `0x667..0x66b` 是当前 DTB 实测值，任何重建若改动了节点顺序会重编号，补丁工具必须在构建时重读 phandle（与既有 patch_dtb.py 的做法一致）。
- 4.19 `vectors-KBps`（832B、每向量 4 cell）不能原样复用：5.15 解析器 `idx = ((i*num_paths)+j)*2`（:2078-2100）只认〈ab,ib〉2 cell，直接换名不改长度会把 slave ID 当 ab 解析。必须同时改名+瘦身到 416B。
- 本仓库既有工具链已具备向 DTB 增加整节点的能力（5 个 qnoc provider 节点即前期合成），新增属性/字符串块条目同理可行；ICE 无需额外节点（`reg-names` 已含 `ufs_ice`，实机已识别 ICE v3.1.81）。

### 3.3 预期日志（修正后）

保持当前 init 顺序（UFS 先于 qnoc）时：

```text
FX3UFS: load 9/9 path=/modules/ufs_qcom.ko
ufshcd-qcom 1d84000.ufshc: WARN: Failed to get reset control -2        ← 既有 P3，与本修无关
ufshcd-qcom 1d84000.ufshc: Error: (-517) failed getting ufs-ddr path   ← 仅出现一次，预期且良性：
                                                                       首次 probe 时 qnoc-kona 尚未 bind，
                                                                       of_icc_get_from_provider 返回 -EPROBE_DEFER
… load socinfo / icc-rpmh / qnoc-qos / qnoc-kona …
（qnoc-kona bind → driver core deferred probe 自动重试 → 二次 probe 成功）
ufshcd-qcom 1d84000.ufshc: Found QC Inline Crypto Engine (ICE) v3.1.81
scsi host0: ufshcd
sd 0:0:0:0: [sda] 30816256 4096-byte logical blocks: (126 GB/118 GiB)
sda: sda1 … sda11    （sdb–sdf 同前）
sd 0:0:0:5: [sdf] Synchronizing SCSI cache …
ufshcd-qcom 1d84000.ufshc: ufs_qcom_shutdown, bypass_pbl_rst_wa.
```

**成功判定（负向+正向双证据）：**
1. 负向：全文不再出现 `Bus name missing`、`Failed: getting bus_scale data`、`failed (-22) to get ib/ab`、`set bus vote failed -22`、`update_bus_bw_vote: failed -22`、`QoS groups undefined`；suspend/resume/shutdown 段落同样无 -22。
2. 正向（A-full 独有）：FX3ICC `interconnect_summary` dump 中出现 `1d84000.ufshc` 的 request 行——HS gear 对应票值（如 L2 HS: `8388608/409600 KBps` 量级）落在 `xm_ufs_mem`→`qns_a1noc_snoc`→…→`ebi` 链与 `qhs_ufs_mem_cfg`，形态与 R3 中 `a600000.ssusb` 的 request 相同。A-lite 若被误用，此 dump 将没有任何 ufs request —— 可据此甄别"静默丢弃"。

---

## 4. 不修的性能/稳定性影响

**稳定性：无风险。** -22 路径是"读不到→提前 return"，不影响枚举、SCSI、ADB、kexec（clockfix 实测已证）。但有两点次生成本：

1. **性能（主要代价）**：UFS 对 DDR(EBI1/BIMC) 与 CNOC 的带宽投票完全缺失。HS G3/G4 时代码注释明确要求 4–8 GBps 量级的 vote 把 BIMC 推到 nominal/turo corner、200MBps 量级把 CNOC 推到 nominal；无票值时这些 NoC 频率只由其它 voter（如 USB 的 1GB）抬升，UFS 顺序吞吐在并发负载下会显著降速，xm_ufs_mem 的 NoC QoS 优先级也不被设置。first-stage（ADB/取证/kexec 交接）影响小，完整 mainline 化后是存储性能的主要短板。
2. **日志/可观测性**：每次 pwr-mode 切换、suspend/resume/shutdown 打一遍 -22，稀释真错误；且驱动 `:1936/:1946` 存在 `%s` 误传 int 的潜在打印缺陷，将来若真走到 `icc_set_bw` 失败分支（如 ID 写错）可能以 int 冒充指针打印（matrix M13），这也是必须用 vendor 精确 ID 的原因。
3. QoS 组缺失：无 per-IO CPU resume-latency 投票、无 hi-pri IRQ affinity/cpufreq bump（`cpufreq_dis` 保持 true），对交互延迟有小幅影响，无稳定性影响。

---

## 5. 与 ICC provider/qnoc 加载顺序的关系

- **现状 -22 与加载顺序无关**：`qcom,ufs-bus-bw,name` 读取失败发生在 `of_icc_get`（:2154）之前；即使 qnoc-kona 早已 bind，-22 也会照发。
- **修正后顺序关系**：init_kexecfull.c 的实际顺序是 FX3UFS chain（:3066-3086）→ socinfo（:3087）→ icc-rpmh（:3090）→ qnoc-qos（:3093）→ qnoc-kona（:3094）→ DWC3/ADB。UFS 先于 qnoc 加载：
  - 首次 probe：`interconnects` 存在但 aggre1/mc_virt/gem/config provider 未注册 → `of_icc_get_from_provider` 返回 `-EPROBE_DEFER` → `ufs_qcom_bus_register` 返回 -517 → 设备进 deferred list，**probe 不算失败**；
  - qnoc-kona bind 触发 driver-core `deferred_probe` 重试（毫秒级、自动），二次 probe 拿到两条 path handle，此后 `icc_set_bw` 才真正经 qnoc→icc-rpmh（cmd-db/BCM）落到 RPMH；
  - 3 秒 FX3UFS 观测窗口足够（qnoc 链在同一 init 内数百毫秒完成），且该窗口本就 nonfatal。
- **风险边界**：若 qnoc-kona 永不 bind（当前无此迹象，R3 实测 5/5 provider bind、qnoc_driver=1），UFS 将永久 deferred → 无存储。回退阶梯：clockfix `c501ac04…` → R3 `2c75576b…` → stock。
- **若想日志零噪音**：把 FX3UFS chain 移到 qnoc-kona 之后即可不出现 -517，但这是第 2 个变量（init 改动），应作为后续独立实验，不与本 DTB 修正混合。

---

## 6. 证据与文件清单

- 驱动：`oneplus11_a16/kernel_platform/msm-kernel/drivers/scsi/ufs/ufs-qcom.c`（行号均在正文标注）；`drivers/interconnect/core.c`（of_icc_get 缺 interconnects 返回 NULL；icc_set_bw(NULL)=0；provider 未注册返回 -EPROBE_DEFER）；`drivers/interconnect/qcom/kona.c`（四端点节点表）。
- 5.15 参照：`kernel_platform/qcom/proprietary/devicetree/qcom/kona.dtsi`（ufshc_mem 节点 interconnects/qcom,ufs-bus-bw/qos0/qos1 原表）；`include/dt-bindings/interconnect/qcom,kona.h`（45/512/2/546）。
- 实测 DTB：`fx3_device_analysis/phase2-ufs-clockfix-20261130/candidate/dtb-v3e-clockfix.dtb`（自解包：ufshc 属性表、4.19 向量表 832B 解码、5 个 provider 节点 phandle）。
- 实机日志：`fx3_device_analysis/exp-boot1/device-logs/usbfix-msm-dwc3-ufs-clockfix-20261130/ufs-probe.txt`（L15-22、L72-92）。
- 本目录产物：`report.md`（本文件）、`matrix.tsv`（18 行判定矩阵）。

## 7. 200 字总结

UFS 的 `set bus vote failed -22` 源头在 `ufs_qcom_get_ib_ab()`：custom DTB 只有 4.19 的 `qcom,msm-bus,*` 死属性，5.15 驱动读 `qcom,ufs-bus-bw,name` 失败后 `qbsd=NULL`，一切投票路径恒返 -EINVAL；`qcom,bus-vector-names` 本就兼容，`QoS groups undefined` 则因节点缺 qos 子节点。加载顺序（UFS 先于 qnoc）与现 -22 无关。移除 legacy 属性的方案 B 无效——驱动没有跳过分支；唯一单变量最小修正是按 vendor kona.dtsi 在 ufshc 节点补 `qcom,ufs-bus-bw,*`（26 用例、ab/ib 与 4.19 表同值）+ `interconnects`（0x668/45→0x66b/512、0x66a/2→0x667/546）+ 可选 qos0/qos1。修正后预期仅一条良性 -517 defer 重试日志，FX3ICC dump 应出现 1d84000.ufshc 票值行；不修不影响枚举稳定性，但 DDR/NoC 带宽与 QoS 投票长期缺失，拖累存储吞吐。
