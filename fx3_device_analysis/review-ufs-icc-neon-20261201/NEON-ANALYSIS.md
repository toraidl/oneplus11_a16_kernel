# UFS ICC `-22` 故障与 `qnoc preload+wait` 方案独立分析报告

- **日期**：2026-12-01
- **分析范围**：纯只读离线分析（未修改候选镜像、未操作设备、未提交 git）
- **核心结论（TL;DR）**：[`e4f-r14-flush-20261201/UFS-ICC-FINDING.md`](/home/bruce/kernel_build/fx3_device_analysis/e4f-r14-flush-20261201/UFS-ICC-FINDING.md) 中“UFS 在 qnoc/ICC provider 绑定前 probe 导致 `-22` 失败，需要 wrapper `qnoc preload+wait`”的归因**被 r14/r15 日志与内核源码直接证伪**。
  1. 在 r14 和 r15 中，**全部 5 个 `qnoc-kona` ICC provider 均在 UFS probe 之前 11–48 ms 已经完成注册绑定**；
  2. UFS 持续报错 `-22`（`failed (-22) to get ib/ab`）的真实根因是 **DTB 属性名不匹配**（clockfix DTB 仅含 4.19 风格的 `qcom,msm-bus,*`，缺少 5.15 `ufs-qcom.c` 所需的 `qcom,ufs-bus-bw,name` 等 6 个属性），导致 `host->qbsd = NULL`，代码甚至**从未走到 `of_icc_get()`**；该问题在 [`phase2-ufs-qos-20261130/UFS-QOS-PASS.md`](/home/bruce/kernel_build/fx3_device_analysis/phase2-ufs-qos-20261130/UFS-QOS-PASS.md) 中已通过 `dtb-v3e-qos.dtb` 实机清零；
  3. 该 `-22` **是非致命的**：r14/r15 中 UFS 已完整枚举 `sda`–`sdf` 全部分区，`init_r14` 自己也成功打开 `/dev/sdf17` 并写入 118 个有效块，`msm-dwc3` 也已成功 probe；1.5s–11.3s 的高频 `-22` 刷屏实为 **logger 写 `sdf17` 唤醒 UFS → 触发 `-22` 日志 → 脏块 250 ms 后再写 `sdf17`** 的自激反馈循环（周期 ~301.7 ms）；
  4. **真正导致 ~11.3 s 重启的原因尚未出现在日志中**，因为内核命令行缺少 `printk.devkmsg=on`，用户态 `/init.stock` 在输出恰好 **10 条** `init:` 日志（触发 Linux `DEFAULT_RATELIMIT_BURST=10`）后被内核静默限流丢弃，导致 first-stage mount 的真实失败点（约在模块加载完成后 ~9.7 s，高度疑似 Android `init` 10 秒 `WaitForFile`/mount 超时后 `InitFatal` 重启）完全不可见。

---

## 1. 问题一：为什么 r14/r15 中 qnoc 先加载后 UFS 仍报 `-22`？缺失了什么？五个路径代表什么？

### 1.1 事实核查：qnoc 并没有“未完成绑定”，反而在 UFS 之前就全部绑定了

逐行比对 r14 与 r15 的持久化内核日志，关键时间线如下：

| 阶段 | r14 (`reserve5-log.txt`) | r15 (`reserve5-log.txt`) |
|---|---|---|
| `qnoc-kona` 5/5 注册完成 | `0.959632s`–`0.960974s`（L747–L770，`caller=T1`） | `0.959084s`–`0.960284s`（L722–L737，`caller=T1`） |
| `arm-smmu` probe 完成 | `0.960285s`–`0.967249s`（L756–L1127，`caller=T123`） | `0.994910s`–`1.000240s`（L752–L931，`caller=T1`） |
| `kona-pinctrl` probe 完成（含 `gpio180/ufs_reset`） | `0.966747s`–`0.969305s`（L975–L2075，`caller=T1`） | `1.004403s`–`1.007160s`（L932–L2065，`caller=T1`） |
| `ufshcd-qcom 1d84000.ufshc` 开始 probe | `0.971479s`（L2077，`caller=T123`，**晚于 qnoc 10.5 ms**） | `1.008816s`（L2066，`caller=T10`，**晚于 qnoc 48.5 ms**） |
| UFS 报 `Bus name missing!` | `0.972575s`（L2083） | `1.009470s`（L2073） |
| UFS 报 `Failed: getting bus_scale data` | `0.972586s`（L2086） | `1.009476s`（L2076） |
| UFS 首次报 `failed (-22) to get ib/ab` | `0.973466s`（L2095） | `1.010071s`（L2085） |
| SCSI 枚举 `sda`–`sdf` 完成 | `1.015s`–`1.029s`（L2160–L2318） | `1.050s`–`1.065s`（L2148–L2308） |
| `init_r14` 打开 `sdf17` (`RESV5_OPEN_OK`) | `1.370s`（L2353–L2354） | `1.402s`（L2343–L2344） |
| `msm-dwc3 a600000.ssusb` probe 完成 | `1.561s`–`1.564s`（L2369–L2395） | `1.511s`–`1.513s`（L2345–L2371） |
| 最后一条持久化日志 | `11.287657s`（L2993） | `11.327078s`（L2980） |

证据文件：
- [`e4f-r14-flush-20261201/run-20261201T033411Z/tail-parse/reserve5-log.txt:747-770`](/home/bruce/kernel_build/fx3_device_analysis/e4f-r14-flush-20261201/run-20261201T033411Z/tail-parse/reserve5-log.txt:747-770)、[`2076-2117`](/home/bruce/kernel_build/fx3_device_analysis/e4f-r14-flush-20261201/run-20261201T033411Z/tail-parse/reserve5-log.txt:2076-2117)、[`2351-2395`](/home/bruce/kernel_build/fx3_device_analysis/e4f-r14-flush-20261201/run-20261201T033411Z/tail-parse/reserve5-log.txt:2351-2395)
- [`e4f-r15-qnoc-before-ufs-20261201/run-20261201T033627Z/tail-parse/reserve5-log.txt:722-737`](/home/bruce/kernel_build/fx3_device_analysis/e4f-r15-qnoc-before-ufs-20261201/run-20261201T033627Z/tail-parse/reserve5-log.txt:722-737)、[`2066-2107`](/home/bruce/kernel_build/fx3_device_analysis/e4f-r15-qnoc-before-ufs-20261201/run-20261201T033627Z/tail-parse/reserve5-log.txt:2066-2107)、[`2341-2371`](/home/bruce/kernel_build/fx3_device_analysis/e4f-r15-qnoc-before-ufs-20261201/run-20261201T033627Z/tail-parse/reserve5-log.txt:2341-2371)

结论：**在 UFS probe 时，没有任何 qnoc/ICC provider 缺失**。

### 1.2 `-22`（`-EINVAL`）的真实根因：5.15 驱动与 4.19 DTB 属性名不匹配

查看 5.15 内核源码 [`oneplus11_a16/kernel_platform/msm-kernel/drivers/scsi/ufs/ufs-qcom.c:2053-2058`](/home/bruce/kernel_build/oneplus11_a16/kernel_platform/msm-kernel/drivers/scsi/ufs/ufs-qcom.c:2053-2058) 和 [`2141-2166`](/home/bruce/kernel_build/oneplus11_a16/kernel_platform/msm-kernel/drivers/scsi/ufs/ufs-qcom.c:2141-2166)：

1. `ufs_qcom_bus_register()` 首先调用 `ufs_qcom_get_bus_scale_data(dev)`；
2. 该函数读取 DT 属性 `"qcom,ufs-bus-bw,name"`，但 r14/r15 使用的 clockfix DTB（SHA256 `76686b73...`，与 E4/r12 同源）里 `/soc/ufshc@1d84000` 节点只有 4.19 的 `"qcom,msm-bus,name"`（见 [`frozen-dtb-7a91c9a.effective.dts:5483-5487`](/home/bruce/kernel_build/fx3_device_analysis/adc5-channel-audit-20261129/frozen-dtb-7a91c9a.effective.dts:5483-5487)），没有 `qcom,ufs-bus-bw,*` 也没有 `interconnects`/`interconnect-names`；
3. `of_property_read_string()` 返回 `-22`（`-EINVAL`），打印 `Error: (-22) Bus name missing!` 并返回 `NULL`；
4. `ufs_qcom_bus_register()` 打印 `Failed: getting bus_scale data` 后**直接 `return 0`（非致命）**，保持 `host->qbsd = NULL`，**根本没有执行后面的 `of_icc_get(dev, "ufs-ddr")` 和 `of_icc_get(dev, "cpu-ufs")`**；
5. 此后每次 UFS 升降频或 runtime PM 唤醒/挂起调用 `ufs_qcom_set_bus_vote()` / `ufs_qcom_update_bus_bw_vote()` 时，进入 `ufs_qcom_get_ib_ab()`（[`ufs-qcom.c:1881-1882`](/home/bruce/kernel_build/oneplus11_a16/kernel_platform/msm-kernel/drivers/scsi/ufs/ufs-qcom.c:1881-1882)）：
   ```c
   if (!host->qbsd)
       return -EINVAL;
   ```
   于是必然打印 `Error: failed (-22) to get ib/ab`。

### 1.3 五个 qnoc 路径实际代表什么？

E2c [`init_kexecfull.c:3300-3304`](/home/bruce/kernel_build/fx3_device_analysis/phase2-ufs-e2c-20261130/candidate/init_kexecfull.c:3300-3304) 轮询的 5 个 sysfs 路径，对应 [`phase2-ufs-qos-20261130/candidate/qos.dts:17188-17236`](/home/bruce/kernel_build/fx3_device_analysis/phase2-ufs-qos-20261130/candidate/qos.dts:17188-17236) 中的 5 个 Kona NoC ICC provider 节点（均由 `qnoc-kona.ko` 绑定）：

| sysfs 路径 | DT compatible | phandle | 角色说明 |
|---|---|---|---|
| `1500000.interconnect` | `qcom,kona-config_noc` | `0x667` | Config NoC（CNOC），含寄存器配置从端 `SLAVE_UFS_MEM_CFG` (546) 与 `SLAVE_USB3_0` |
| `16e0000.interconnect` | `qcom,kona-aggre1_noc` | `0x668` | Aggre1 NoC（A1NOC），含 DMA 主端 `MASTER_UFS_MEM` (45) 与 `MASTER_USB3_0`；依赖 GCC 3 个时钟 |
| `1620000.interconnect` | `qcom,kona-system_noc` | `0x669` | System NoC（SNOC），A1NOC 与 GEM_NOC / CNOC 之间的中继主干 |
| `9100000.interconnect` | `qcom,kona-gem_noc` | `0x66a` | GEM NoC，含 CPU 主端 `MASTER_APPSS_PROC` (2) 到 SNOC/DDR 的路径 |
| `soc:interconnect@2` | `qcom,kona-mc_virt` | `0x66b` | 虚拟内存控制器节点（MC_VIRT），含 DDR 从端 `SLAVE_EBI1` (512) |

在修复后的 [`qos.dts:5484-5485`](/home/bruce/kernel_build/fx3_device_analysis/phase2-ufs-qos-20261130/candidate/qos.dts:5484-5485) 中，UFS 消费的两条 ICC 路径覆盖了全部这 5 个 NoC：
- `ufs-ddr`：`aggre1_noc (MASTER_UFS_MEM=45)` → `system_noc` → `gem_noc` → `mc_virt (SLAVE_EBI1=512)`
- `cpu-ufs`：`gem_noc (MASTER_APPSS_PROC=2)` → `system_noc` → `config_noc (SLAVE_UFS_MEM_CFG=546)`

### 1.4 为什么 1.5s–11.3s 会持续刷屏 `-22`？

这是 **`init_r14` 持久化 logger 与 UFS runtime PM 形成的自激反馈循环**：
- [`init_r14.c:904-911`](/home/bruce/kernel_build/fx3_device_analysis/e4f-r14-flush-20261201/source/init_r14.c:904-911) 中，只要 `block_dirty == 1` 且 `age >= 250 ms`，就会调用 `flush_disk_block()` 向 `/dev/sdf17` 写盘并 `fsync`；
- 写盘唤醒 UFS，触发 `ufs_qcom_set_bus_vote(hba, true)` + `ufs_qcom_update_bus_bw_vote()`，产生 4 条 `-22` 日志；
- 约 55 ms 后 UFS 自动 clock-gate/suspend，触发 `ufs_qcom_set_bus_vote(hba, false)`，再产生 2 条 `-22` 日志；
- 这 6 条新日志立刻再次把 `block_dirty` 置 1，约 250 ms 后再次触发写盘（r14 日志间隔精确为 `301.7 ms`：`4.295s → 4.597s → 4.898s → 5.200s ... → 11.233s`）。

---

## 2. 问题二：wrapper `qnoc preload+wait` 是否足够？是否需要 UFS defer/retry？

### 2.1 `qnoc preload+wait` 既不充分，也打偏了靶心

- **对 `-22` 完全无效**：r14/r15 已经实测证明，即使 5/5 qnoc provider 在 UFS probe 前 11–48 ms 全部注册，只要使用不含 `qcom,ufs-bus-bw,*` 的 clockfix DTB，`-22` 依然 100% 出现。
- **对 ~11.3 s 重启无效**：因为 UFS 已经正常枚举出 `sda`–`sdf` 并稳定读写了 118 个 4 KiB 块（~472 KiB），~11.3 s 重启不是 UFS 或 qnoc 绑定顺序导致的。

### 2.2 qnoc 与 UFS 的真实 probe 依赖链

1. **`qnoc-kona` 的真实依赖**（见 [`icc-rpmh.c:421-500`](/home/bruce/kernel_build/oneplus11_a16/kernel_platform/msm-kernel/drivers/interconnect/qcom/icc-rpmh.c:421-500) 及 [`qos.dts:17188-17236`](/home/bruce/kernel_build/fx3_device_analysis/phase2-ufs-qos-20261130/candidate/qos.dts:17188-17236)）：
   - `socinfo` / `smem`（`qcom_icc_init_disabled_parts`）
   - `icc-bcm-voter` / `qcom_rpmh` / `cmd-db`（`of_bcm_voter_get`）
   - `gcc-sm8250` 时钟（仅 `16e0000.interconnect` / `aggre1_noc` 引用 `clocks = <0x16 0x06 0x16 0x07 0x16 0x08>`）
   - **不依赖** `qcom-pdc`、`rpmh-regulator` 或 `arm_smmu`。因此 r14/r15 中 `qnoc-kona.ko` 插入时 5 个设备均**同步一次 probe 成功**（全部在 `caller=T1` 进程内 1.3 ms 完成，无 deferred probe）。
2. **UFS 的真实 deferred probe 机制**：
   - 为什么 r14（UFS 模块在 qnoc/pinctrl 前加载）中 UFS 直到 `0.971s` 才 probe，且紧跟在 `kona-pinctrl` (`0.969s`) 之后？因为 `/soc/ufshc@1d84000` 依赖 `pinctrl-0`/`pinctrl-1`（`gpio180 = ufs_reset`），在 `pinctrl-kona.ko` 注册 TLMM 之前，内核自动将 `1d84000.ufshc` 挂入 deferred probe 队列；一旦 `pinctrl-kona` 完成 probe，内核的 `deferred_probe_work_func`（`caller=T123` / `T10`）**自动重试并成功绑定 UFS**，完全不需要用户态手动重试。
   - **注意**：一旦未来切到 `dtb-v3e-qos.dtb`（含 `interconnects`），若 `ufs_qcom` 在 `qnoc-kona` 前 probe，`of_icc_get()` 会返回 `-EPROBE_DEFER`，同样由内核 deferred probe 在 `qnoc-kona` 注册后自动唤醒（[`UFS-QOS-PASS.md:49`](/home/bruce/kernel_build/fx3_device_analysis/phase2-ufs-qos-20261130/UFS-QOS-PASS.md:49) 已实机验证，且在 E2c/QoS 中 `ufs_qcom` 就在 `qnoc-kona` 之前加载，未见任何错误）。
3. **为什么 E2c 成功了？**
   - E2c **并不是**靠“等待 qnoc 避免 UFS `-22`”才成功的。[`phase2-ufs-e2c-20261130/REPORT.md:104`](/home/bruce/kernel_build/fx3_device_analysis/phase2-ufs-e2c-20261130/REPORT.md:104) 明确记载：“UFSPHY/bus vote/QoS `-22` 是 clockfix 阶段已知非致命项”。
   - E2c 之所以能稳定运行到 ADB，是因为它运行的是**自定义诊断 `init_kexecfull`**（只做只读 8 KiB 分区头探测 + 启 ADB gadget），**从未执行 Android stock `/init.stock` 的 `DoFirstStageMount()`**（挂载 `metadata`/`super`/dm-linear/AVB/switch_root）。

### 2.3 为什么 r14/r15 在 ~11.3 s 重启却看不到原因？

检查 [`e4f-r14-flush-20261201/run-20261201T033411Z/tail-parse/reserve5-log.txt:614-629`](/home/bruce/kernel_build/fx3_device_analysis/e4f-r14-flush-20261201/run-20261201T033411Z/tail-parse/reserve5-log.txt:614-629) 和 [`e4f-r15-qnoc-before-ufs-20261201/run-20261201T033627Z/tail-parse/reserve5-log.txt:614-629`](/home/bruce/kernel_build/fx3_device_analysis/e4f-r15-qnoc-before-ufs-20261201/run-20261201T033627Z/tail-parse/reserve5-log.txt:614-629)：
- `init:` 恰好打印了 **10 行**（`init first stage started!` + 前 5 个模块的 Loading/Loaded）就彻底消失；
- [`phase2-ufs-e4-20261130/candidate/cmdline.txt:1`](/home/bruce/kernel_build/fx3_device_analysis/phase2-ufs-e4-20261130/candidate/cmdline.txt:1) 中**没有 `printk.devkmsg=on`**（对比 QEMU 测试 [`h2-write-gate-20261201/H2-GATE.md:16`](/home/bruce/kernel_build/fx3_device_analysis/h2-write-gate-20261201/H2-GATE.md:16) 显式加了 `printk.devkmsg=on`）；
- Linux 内核默认对 `/dev/kmsg` 写入启用 `devkmsg_ratelimit`（每 5 秒最多 10 条），因此 `/init.stock` 在模块加载（~1.56 s 结束）后的全部 first-stage mount 日志及最终 `InitFatal` / `RebootSystem` 原因全被内核限流吞掉，或最后一条 fatal 日志在 logger 下一个 250 ms flush 周期到来前就触发了重启。
- 时间吻合度：`dwc3-msm`（第 50 个模块）在 `1.51s`–`1.56s` 加载完成，设备在 `11.29s`–`11.33s` 停止记录，间隔约 **9.7–9.8 s**，高度吻合 Android first-stage init 默认的 **10 秒** 等待设备/分区（`WaitForFile` / `uevent` / `by-name`）超时后执行 `RebootSystem`！

---

## 3. 问题三：备选方案排序与最佳下一步实验

### 3.1 方案排序

| 排名 | 方案 | 评价与理由 |
|---|---|---|
| **1（强烈推荐）** | **命令行增加 `printk.devkmsg=on`（单变量观测修复）** | 零代码改动、零模块风险、直接解除 `/dev/kmsg` 10 条/5s 限流，让 stock `/init.stock` 在 0.8s–11.3s 期间的全部模块加载、fstab 解析、`DoFirstStageMount`、dm-linear/AVB 和最终 fatal/reboot 原因完整暴露。 |
| **2（推荐，可作为紧随其后的单变量或与 #1 配合）** | **切换 DTB 为已实机验证的 `dtb-v3e-qos.dtb`**（[`phase2-ufs-qos-20261130/UFS-QOS-PASS.md`](/home/bruce/kernel_build/fx3_device_analysis/phase2-ufs-qos-20261130/UFS-QOS-PASS.md)） | 一举清零全部 UFS `-22` 报错、彻底消除 301.7 ms logger-UFS 自激刷屏循环，并让 UFS 真正启用 `ufs-ddr`/`cpu-ufs` ICC 带宽投票。 |
| **3（不推荐）** | UFS bus-vote fail-soft / retry（改 `ufs-qcom.ko`） | `ufs_qcom_bus_register()` 本身已经 fail-soft（返回 0）；静默 `-22` 只是掩盖 DT 缺失，无法消除真正的 ~11.3 s 重启，且引入非标内核模块分叉。 |
| **4（不推荐）** | 调整 `modules.load` 顺序 | r14（UFS 在 qnoc 前）与 r15（qnoc 在 UFS 前）已覆盖两种顺序，两者 qnoc 都在 UFS 前绑定且结果完全一致；纯顺序调整已无新信息。 |
| **5（明确反对）** | wrapper `qnoc preload+wait` / custom init wait | 解决的是一个**不存在的竞态**（5/5 qnoc 已早于 UFS 绑定），对 `-22` 和 ~11.3 s 重启均无帮助，反而增加 wrapper 复杂度和副作用（见第 4 节）。 |

### 3.2 单一最佳下一步实验

- **实验设计（r16）**：基于 **r14** 镜像（保留 r14 已被证明可稳定完成 SMMU/TLMM/UFS/DWC3 的 `modules.load` 与 `init_r14`），**仅修改 boot cmdline 追加 `printk.devkmsg=on`**（可选：若希望同时消除 301.7 ms 的 UFS `-22` 噪声以免挤占最后 250 ms 的 flush 窗口，可在 r16 验证日志可见性后，在 r17 单独切换为 `dtb-v3e-qos.dtb`；若团队允许两项正交已知项合并以节省一次上机次数，需在记录中明确标注双变量）。
- **额外只读观测建议（不需改内核）**：`init_r14` 侧可考虑保持不变，以维持单变量；仅靠 `printk.devkmsg=on` 即可在 `reserve5-log.txt` 中看到完整 `init:` 输出。
- **确认成功的精确日志证据**：
  1. `reserve5-parse-report.json` 中 `valid: true`、`lost_count: 0`、`seq_gap_count: 0`；
  2. `reserve5-log.txt` 中 `caller=T1` 的 `init:` 日志**不再在 L629（第 10 条）截断**，能连续看到第 6–50 个模块的 `init: Loaded kernel module ...` 直至 `dwc3-msm.ko`；
  3. 看到 `init:` 进入 first-stage mount 阶段的关键行（如 `FirstStageMount`、`CreateLogicalPartitions`、`MountPartitions`、`Waiting for ...`、`Failed to mount ...` 或 `Rebooting into ...` / `InitFatal`），从而**直接定位 ~11.3 s 重启的真实根因**。

---

## 4. 问题四：在 stock `init` 之前预加载 `qnoc` 的风险分析

如果仍执意在 wrapper 中预加载 `qnoc-kona`（及其完整依赖链）并等待绑定，会引入以下具体风险：

1. **依赖链膨胀与与 stock `init` 的 `EEXIST` 交互**：
   - 按 [`phase2-ufs-e4-20261130/candidate/modules.dep:4`](/home/bruce/kernel_build/fx3_device_analysis/phase2-ufs-e4-20261130/candidate/modules.dep:4)，`qnoc-kona.ko` 依赖 `qnoc-qos`、`icc-rpmh`、`socinfo`、`smem`、`icc-debug`、`icc-bcm-voter`、`qcom_rpmh`、`cmd-db`、`qcom_ipc_logging`，且 `aggre1_noc` 还依赖 `gcc-sm8250`（进而依赖 `clk-qcom`、`gdsc-regulator`），`smem` 有 softdep `qcom_hwspinlock`。wrapper 几乎要把前一半平台模块全搬出来自己加载。
   - 随后 stock `/init.stock` 的 `libmodprobe` 会再次遍历 `modules.load`：虽然 Android `libmodprobe` 通常把 `finit_module()` 的 `-EEXIST` 视为已加载并继续，但**绕过 `libmodprobe` 提前加载会导致 `modules.options` 里的参数（如 `qcom-scm`、`arm_smmu`）若由 wrapper 漏传或错传，在 `-EEXIST` 时无法被 stock `init` 补传**。
2. **SMMU probe 顺序回归风险**：
   - [`e4f-r10-ufs-first-20261201/ORDER-FIX.md`](/home/bruce/kernel_build/fx3_device_analysis/e4f-r10-ufs-first-20261201/ORDER-FIX.md) 已证明早期 SMMU 硬重启对模块加载顺序高度敏感（r10/r12/r14/r15 的顺序才让 `arm_smmu` 稳定通过 `reset_exit`、`smr_mask_test_after` 和 `interrupt_selftest_after`）。wrapper 提前加载时钟/RPMh/qnoc 会改变内核并发探测时序，存在重新触发 SMMU 异常的风险。
3. **ICC provider `sync_state` 状态风险**：
   - `qnoc-kona` 注册了 `.sync_state = qcom_icc_rpmh_sync_state`（[`kona.c:2788`](/home/bruce/kernel_build/oneplus11_a16/kernel_platform/msm-kernel/drivers/interconnect/qcom/kona.c:2788)）。虽然目前 DT 仅声明 5/11 个 Kona NoC，但提前拉长 qnoc 绑定到消费者（UFS/DWC3）绑定的时间窗口，没有收益却增加了 bootloader 初始总线投票状态被意外扰动的面。
4. **UFS 枚举与 logger 时序风险**：
   - UFS 实际阻塞在 `kona-pinctrl`（`ufs_reset`）而非 `qnoc`。wrapper 若在 `/sys` 挂载与等待循环中多阻塞数秒，只会推迟 `/init.stock` 启动、推迟 `sdf17` 出现时间，增加 logger 内存环形缓冲区（2048 slots）在开盘前溢出的风险。
5. **超时行为风险**：
   - 若 wrapper 等待 `/sys/bus/platform/drivers/qnoc-kona/...` 超时后直接 `fatal_reboot` 或阻塞，会造成本可继续启动的路径提前中止；即便 fail-open，也只是白白浪费启动时间，且无法解决真正的问题。

---

## 5. 问题五：最终裁决与置信度

- **裁决**：**不建议实施 wrapper `qnoc preload+wait`**（置信度：**高，95%+**）。
- **核心依据**：
  1. r14/r15 日志铁证显示 5/5 `qnoc-kona` provider 均在 UFS probe 前 11–48 ms 绑定完成；
  2. `ufs-qcom.c` 源码与 `frozen-dtb-7a91c9a.effective.dts`、`UFS-QOS-PASS.md` 铁证显示 `-22` 是 clockfix DTB 缺少 `qcom,ufs-bus-bw,*` 的已知非致命问题，且 UFS 已正常枚举并完成 `sdf17` 写盘；
  3. 真正卡住当前推进的盲区是 `cmdline` 缺少 `printk.devkmsg=on` 导致 `/init.stock` 第 10 条日志后全部被内核限流，掩盖了 ~11.3 s 重启的真实原因。
- **简洁建议**：
  1. **立即执行 r16（单变量）**：在 r14 基础上仅向 cmdline 添加 `printk.devkmsg=on`，完整捕获 stock `/init.stock` first-stage mount 日志，锁定 ~11.3 s 重启的真实根因；
  2. **随后执行 r17（单变量）**：将 DTB 替换为已实机通过的 [`phase2-ufs-qos-20261130/candidate/dtb-v3e-qos.dtb`](/home/bruce/kernel_build/fx3_device_analysis/phase2-ufs-qos-20261130/candidate/dtb-v3e-qos.dtb)，彻底消除 UFS `-22` 报错与 301.7 ms logger-UFS 自激刷屏循环。
