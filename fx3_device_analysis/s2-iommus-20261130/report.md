# S2 构建报告：ssusb iommus 恢复 + 真实 UDC pullup

日期：2026-11-30
任务目录：`/home/bruce/kernel_build/fx3_device_analysis/s2-iommus-20261130/`
组件：`msm-dwc3-s2-iommus`
基线：S1（`msm-dwc3-consumer-stage-d1-20261129/s1_early/s1-early.img`，`e15ef163`）
性质：**纯离线构建/审计**。本任务未执行 adb、fastboot、su、刷写或启动；未读写任何设备分区。

---

## 0. 结论

S2 离线构建成功，全部 48 项静态/ABI 检查通过。

| 项目 | 结果 |
|---|---|
| 镜像 | `s2_iommus/s2-iommus.img`，77,488,128 B |
| 镜像 SHA256 | `3aacacb2c6323a596da96300d505ba1e3ad4520a82ed44ca138782eade901a6d` |
| DTB | d1e `33e261e6…`（= S1 d2 **仅** +`ssusb/iommus`） |
| 模块数 | 39（S1 为 40，去掉 `dwc3-no-pullup.ko`） |
| ABI | 2067 imports = 1973 kernel + 94 peer，0 mismatch，0 untracked，`module_layout 0x0222dd63` 39/39 |
| 静态检查 | 48/48 通过 |
| 可复现 | 连续两次构建，镜像/init/cpio.gz 哈希完全一致 |

S2 与 S1 的差异被刻意压到最小：DT 只多一个属性，init 只去掉 pullup 抑制并在运行时打印 DT
iommus，模块只少一个。内核、cmdline、SCM gate、SSPHY、IOMMU CMA provider、early arm_smmu
块、GDSC 逻辑全部逐字节保持。

---

## 1. 选定 DTB 与 DT diff

### 1.1 候选评估

对所有候选做 `dtc -I dtb -O dts` 反编译 + 独立 FDT 结构解析（`builder/fdt_probe.py`）：

| 候选 | SHA256 | `ssusb/iommus` | apps-smmu `qcom,skip-init` | 相对 S1 d2 的其他差异 | 结论 |
|---|---|---|---|---|---|
| `d1c2/dtb-v3e.dtb`（=d1c） | `6c9656…cf06` | **无** | 有 | 无 | 与 S1 同类，无 iommus，弃 |
| `d1d/dtb-v3e.dtb` | `44056c…a7ec` | 无 | 有 | 无（= S1 d2） | S1 基线 |
| `d2/dtb-v3e.dtb` | `44056c…a7ec` | 无 | 有 | 无（= S1） | S1 基线 |
| **`d1e/dtb-v3e.dtb`** | **`33e261e6…132d`** | **有** | **有** | **仅 +iommus** | **选中** |
| `iommu-cma-provider-stage-a-r1/candidate` | `712f5f1e…20e0` | 有 | 有 | +iommus、`dr_mode=drd`、删除 `/firmware/qcom_scm` | 弃（多改 2 个已接受变量） |
| `combined-armb-scm-r1-stagea-r1/candidate` | `b03de387…6937` | 有 | 有 | +iommus、`dr_mode=drd` | 弃（多改 1 个已接受变量） |

选择 **d1e** 的理由：

1. 它与 S1 实际镜像 DT（d2）的结构化差异**只有一条属性**；
2. 保持 `dr_mode = "otg"`（S1 设备运行验证过的值），不引入 `drd` 这一新变量；
3. 保留 `/firmware/qcom_scm` 节点（SCM gate 依赖它）；
4. 该 DT 本身在 D1E0（镜像 `9bf767f1`）上真实启动过，格式/节点无未知；
5. iommus 的 phandle/args 与 live DT **逐字节一致**。

### 1.2 结构化 diff（比 dts 文本更强）

`dtb/dt-diff-vs-s1.json`：

```
节点集合:    完全相同（3543 / 3543）
属性总数:    17168 -> 17169
新增属性:    [["/soc/ssusb@a600000", "iommus"]]
删除属性:    []
属性值改变:  []
```

dts 文本 diff 同样只有一行：

```diff
@@ -17167,6 +17167,7 @@
 			compatible = "qcom,dwc-usb3-msm";
 			reg = <0xa600000 0x100000>;
 			reg-names = "core_base";
+			iommus = <0x47 0x00 0x00>;
 			qcom,iommu-dma = "atomic";
 			qcom,iommu-dma-addr-pool = <0x90000000 0x60000000>;
```

### 1.3 iommus 解析与 live DT 对照

| 项 | 值 |
|---|---|
| 原始字节 | `000000470000000000000000` |
| phandle | `0x47` |
| 指向节点 | `/soc/apps-smmu@15000000`（`compatible = "qcom,qsmmu-v500"`） |
| `#iommu-cells` | `2` |
| args | `stream-id = 0x0`，`sid = 0x0` |
| live DT 同属性 | `0000 0047 0000 0000 0000 0000`（完全一致） |
| apps-smmu `qcom,skip-init` | 存在（live DT 同样存在） |

`iommus_args_match_cells = true`（1 个 phandle + 2 个 args = 12 字节），不存在长度错配。

由于候选 d1e 本身已带该属性且与 live DT 完全一致，**不需要**从 live-dt 重新生成 DTB，也不存在
phandle 重编号风险；本次直接复用 d1e 原始字节。

### 1.4 对已接受内容的影响

| 已接受项 | 是否受影响 | 证据 |
|---|---|---|
| SCM / `qcom_scm` 节点 | 否 | `/firmware/qcom_scm` 存在，节点集不变 |
| SSPHY（`/soc/ssphy@88e8000`） | 否 | 整棵子树属性哈希不变 |
| IOMMU CMA provider | 否 | `qcom,iommu-dma="atomic"`、`qcom,iommu-dma-addr-pool=<0x90000000 0x60000000>` 不变 |
| GDSC | 否 | `USB3_GDSC-supply = <0x181>` 不变 |
| apps-SMMU 自身 | 仅多一个消费者 | `qcom,skip-init`、`#iommu-cells=2`、TBU 子树均不变 |
| DWC3 节点 | 否 | `snps,dwc3` 全属性不变，`dr_mode=otg`，`linux,sysdev_is_parent` 仍在 |

结论：**除 ssusb 新增 iommus 外，DT 没有任何其它语义变化。**

---

## 2. 构建脚本派生（`build_s1_early.py` → `build_s2_iommus.py`）

| 项 | S1 | S2 |
|---|---|---|
| `OUT` | `s1_early` | `s2_iommus` |
| 镜像 | `s1-early.img` | `s2-iommus.img` |
| package | `msm-dwc3-d3-configfs-acm` | `msm-dwc3-s2-iommus` |
| `D3_CODE` | `builder/d3np_insert.c`（no-pullup） | **`builder/s2_insert.c`**（真实 configfs + UDC bind） |
| no-pullup 模块 | 打包 + load | **完全移除**（模块、load 行、字符串都不在） |
| DTB 源 | `d2/dtb-v3e.dtb`（无 iommus） | **`d1e/dtb-v3e.dtb`（含 iommus）** |
| early arm_smmu | 有（gcc 之前） | **保留，逐字节不变** |
| 其余模块/顺序 | — | **不变**（34 个 Stage-A 模块 + 5 个 dist 模块） |

`s2_insert.c` 相对 `d3_insert.c` 只加不改：

- 新增 18 行 S2 运行时 DT 探针（`FX3S2: dt_ssusb_iommus=… expect_hex=… apps_smmu_skip_init=…
  arm_smmu_module=… pullup=real`）；
- 末尾 banner 改为 `phase=msm-dwc3-s2-iommus; … dt_ssusb_iommus=present … gadget_pullup=real`。

`d3_insert.c` 本身与 `d3np_insert.c` 的唯一差别就是删掉
`loadrep("/modules/dwc3-no-pullup.ko");`，因此 S2 使用的是**真正会 pullup 的 D3 路径**：
`configure_acm_gadget()` → 写 `configfs/.../UDC` → UDC core 调用 `dwc3_gadget_pullup(1)`。

保留项（逐项断言，任一缺失即构建失败）：SCM runtime gate/postload gate、Arm B SSPHY 块、
`stagea_iommu_load_sequence()`、`configure_acm_gadget()`、`nsleep(6)` 枚举等待、
`gadget_write_step("write_UDC"…)`、early 块内部顺序
（qcom-scm → secure_buffer → iommu-logger → qcom_iommu_util → arm_smmu → gcc-sm8250）。

---

## 3. 构建结果

| 产物 | SHA256 | 大小 |
|---|---|---|
| `s2_iommus/s2-iommus.img` | `3aacacb2c6323a596da96300d505ba1e3ad4520a82ed44ca138782eade901a6d` | 77,488,128 |
| `kernel.Image` | `5e97d120678e6f38fb65c334d1e3a7866d92d9263ad7c48401ad4b8c763aebf4` | 41,875,968 |
| `dtb-v3e.dtb` | `33e261e6895cb986a9edaceb751f7eb707c3bfde2d73e063bf57a4e547c1132d` | 572,341 |
| `initramfs-kcap.cpio.gz` | `db66361549246c5ce4d79990e0fffef74b671397a1aa0c4e2f19167bef1ca7ca` | 35,030,683 |
| `initramfs-kcap.cpio` | `902ca905dbb08f341ded4c15545f25d3615ac4fc67fcc76a46547919a28de207` | 101,134,900 |
| `init_kexecfull` | `a2f8013cf30065c8b7ee4fd9d69f89dbaf0373a770a6da2ed60873ae6a6a4969` | 145,088 |
| `init_kexecfull.c` | `493af7fc6c8987cd2784b32f0f0d498946868bc40b2c2bc31e7a8654526c2281` | 118,346 |
| `cmdline.txt` | `91fce6a370f0f8d4cba3a7685c3db05a90fae7554498a9d4e19c3024914b1e27` | 344 |

- S2 镜像比 S1 小 45,056 B：减少 1 个模块（`dwc3-no-pullup.ko` 143,848 B 未压缩），
  但 DT 多 24 B、init 多约 1 KB，压缩后净减少。
- boot header v2 回读：`kernel_size/ramdisk_size/dtb_size` 与文件一致，按页对齐切出的三段
  SHA256 分别等于 `kernel.Image`、`cpio.gz`、`dtb-v3e.dtb`，cmdline 与 `cmdline.txt` 一致。
- 复现性：连续两次执行构建脚本，三项哈希不变。

### 3.1 镜像内 DT 与 init 的静态事实

- `dtb-v3e.dtb` 中 `/soc/ssusb@a600000/iommus = <0x47 0x00 0x00>`，phandle 指向
  `/soc/apps-smmu@15000000`，该节点 `qcom,skip-init` 存在；
- `modules/arm_smmu.ko` 与钉住的 skip-init 模块**字节相同**（`92618390…`），且二进制内含
  `qcom,skip-init` 选项串；
- `modules/` 下**没有** `dwc3-no-pullup.ko`，整个 cpio 中 `no-pullup`/`no_pullup` 出现 0 次；
- init 源码中 early 块唯一，位于 `gcc-sm8250` 之前（第 1640–1646 行），内部顺序正确；
- 编译后 init 二进制含 `FX3S1: early_arm_smmu before_gcc=1`、`FX3S2: dt_ssusb_`、
  `expect_hex=000000470000000000000000`。

---

## 4. 模块集与 ABI 审计

模块集：**39 个** = Stage-A 基线 34 个 + S2 追加 5 个
（`phy-generic.ko`、`redriver.ko`、`eud.ko`、`dwc3-msm.ko`、`arm_smmu.ko`）。
相对 S1 只少 `dwc3-no-pullup.ko`，无新增。

| 指标 | S1 | S2 |
|---|---|---|
| module_count | 40 | **39** |
| total_imports | 2074 | **2067** |
| kernel imports | 1980 | **1973** |
| peer imports | 94 | **94** |
| mismatches | 0 | **0** |
| untracked imports | 0 | **0** |
| `module_layout` | `0x0222dd63` | **`0x0222dd63`** |
| module_layout 覆盖 | 40/40 | **39/39** |

1973/94 与 S1 的差值 7 正好等于 `dwc3-no-pullup.ko` 自身的 7 个 versioned imports
（该模块 REBUILD 记录为 7），说明其他 39 个模块的 import 集合没有变化。

`symvers` 哈希仍为 `b728e000…`（kernel）与 `925ddca2…`（peer），与 S1 相同。

---

## 5. 静态检查清单（48 项，全部通过）

关键项：

| 检查 | 结果 |
|---|---|
| cpio.gz / cpio / init / 镜像哈希与 provenance 一致 | PASS |
| module_count = 39，模块列表与 provenance 一致 | PASS |
| `modules/arm_smmu.ko` = 钉住 skip-init 模块（`92618390…`） | PASS |
| arm_smmu 二进制含 `qcom,skip-init` | PASS |
| `dwc3-no-pullup.ko` 不在 cpio；无 `dwc3_no_pullup` 符号 | PASS |
| `qcom-scm.ko` = SCM r1 overlay（`8eefb6e0…`） | PASS |
| init 二进制含 early marker / S2 DT 探针 / `dt_ssusb_iommus=present` | PASS |
| init 二进制不含 `dwc3-no-pullup` | PASS |
| init 源码 early 块唯一且早于 `gcc-sm8250` | PASS |
| early 块内部顺序：scm→secure_buffer→iommu-logger→qcom_iommu_util→arm_smmu | PASS |
| SCM gate、Stage-A IOMMU 序列、SSPHY load、`write_UDC` 均在 | PASS |
| DTB：iommus 存在、字节 `00000047…`、phandle→apps-smmu、`#iommu-cells=2` | PASS |
| DTB：apps-smmu `qcom,skip-init`、`dr_mode=otg`、`/firmware/qcom_scm` | PASS |
| DTB：节点集与 S1 相同，diff 只有 `+/soc/ssusb@a600000/iommus` | PASS |
| boot image：sizes 自洽、kernel/ramdisk/dtb 三段 SHA256 匹配、cmdline 匹配、header v2 | PASS |
| ABI：0 mismatch、0 untracked、`0x0222dd63` 39/39、symvers 哈希钉住 | PASS |

证据文件：

- `s2_iommus/evidence/static-checks.json`（48 项逐条 `ok` 与详情）
- `s2_iommus/evidence/module-abi-audit.json`（逐模块 imports/mismatch）
- `s2_iommus/evidence.json`（汇总）
- `s2_iommus/SHA256SUMS.txt`

---

## 6. 风险

按可能性/影响排序。

### R1（最高）arm_smmu 注册时的 attach 可能挂死

恢复 iommus 后，`ssusb` 成为 apps-SMMU 的消费者。arm_smmu 驱动注册（`iommu_device_register`）
时，IOMMU core 会重试此前 deferred 的 `ssusb` 设备，执行 `arm_smmu_attach_dev`，写
SMR0/S2CR0 与上下文寄存器。

- `qcom,skip-init` 只跳过 probe 阶段的全量 SMR/CB 复位循环（`arm-smmu.c:3180`），**不跳过 attach**；
- 这段发生在 early 块内、`FX3S1: early_arm_smmu before_gcc=1` 打印之前；
- 历史 D1 正是挂在 SMMU 的 MMIO 上（当时没有 skip-init），所以这是同一类风险；
- breadcrumb 补丁只覆盖 probe，不覆盖 attach，因此日志锚点是"有没有打印下一行"。

### R2 首个被翻译的 DMA（pullup 后 EP0 TRB）

`dwc3@a600000` 带有 `linux,sysdev_is_parent`，`dwc3->sysdev` 指向 ssusb 父设备，
因此 TRB/缓冲区 DMA 会走父设备的 `iommu_dma_ops`（`qcom,iommu-dma="atomic"`）→ 真正经过
apps-SMMU 的 SID 0 翻译。这是 D3（无 iommus、直通物理地址）失败的同一时间点，但机制不同：
现在有 Linux 侧映射。若 CB/页表/TCU 状态不一致，表现为 context fault 或总线挂死。

### R3 `dr_mode=otg` 且无 extcon：可能"不崩溃但也不枚举"

若 OTG 状态机停在 host/idle，UDC bind 仍成功，但 pullup 可能不生效。区分方法：
日志能走到 kexec、`capture_ok=1`、`GADGET result=BOUND`，但主机侧看不到新设备。

### R4 双变量同时改变

S2 同时改了 DT（iommus）和 pullup。若失败，无法一次区分是 attach、翻译还是 OTG。
回退阶梯与单变量隔离实验见第 8 节。

### R5 skip-init 依赖 bootloader 现场

`qcom,skip-init` 保留 XBL 配置的 SMMU 状态。冷启动/热重启路径若不同，行为可能不同。
本包与 S1 走同一 `fastboot boot` 路径，风险可控但未证明。

### R6 arm_smmu 注册失败 → dwc3 defer（非崩溃）

若 early `arm_smmu.ko` 加载失败或 probe 返回 `-517/-22`，`ssusb` 会保持 deferred，
`dwc3-msm` 加载后 `a600000.ssusb` 不绑定、无 UDC，但系统应继续运行到 kexec。
这与 R1 的"挂死"可通过是否走到 kexec 区分。

### R7 取证能力有限

无 UART；`PANIC_ON_OOPS=y`、`reboot=panic_warm`，软 oops 与硬挂死在外部表现上可能相同；
只能依赖 FFS reader 与 kexec 前的日志。S1 运行 `capture_ok=1` 证明该链路当前可用。

---

## 7. 设备运行前检查清单（供授权会话执行；本任务不执行）

> 以下动作全部属于设备操作，**必须由外层明确授权后执行**。本报告不构成授权。

### 7.1 运行前

1. 确认授权范围与超时（S1 使用 300 s + 自动回 stock）。
2. 校验镜像：`sha256(s2-iommus.img) == 3aacacb2c6323a596da96300d505ba1e3ad4520a82ed44ca138782eade901a6d`，
   大小 77,488,128 B。
3. 回退镜像已就位并可校验：
   - S1：`…/s1_early/s1-early.img` = `e15ef163c58763576e43c15229945cdd8233732cdba0ea88a983fc5b99726b55`（77,533,184 B）
   - D3-NP：`…/d3/d3np-no-pullup.img` = `bd81d603f44c8022c4f68d471449e0580c89861d6cf7fc7e929d9f1ed2026495`（76,959,744 B）
4. FFS/reader 通道可用（上一次 S1 run 已 `capture_ok=1`）。
5. 记录 pre-boot id、电量、温度；确认设备能被 stock 正常识别。
6. 明确本次只跑一次，不做自动重试。

### 7.2 运行后按顺序核对的日志锚点

| # | 锚点 | 含义 |
|---|---|---|
| 1 | `FX3S2: dt_ssusb_iommus=000000470000000000000000 … apps_smmu_skip_init=1 arm_smmu_module=PRESENT` | 新 DT 生效、arm_smmu 已加载 |
| 2 | `FX3S1: early_arm_smmu before_gcc=1` | early 块跑完，**attach 没有挂死** |
| 3 | `SMMU-PROBE-BREADCRUMB … step=probe_success_exit ret=0` | apps-SMMU probe 成功 |
| 4 | `IOMMU-STAGEA-BOUNDARY … apps_smmu_driver=…/arm-smmu` | apps-smmu 已绑定 |
| 5 | `SSPHY-WAIT result=BOUND` | SSPHY 绑定（与 S1 一致） |
| 6 | `DWC3-PROBE … udc=PRESENT` | dwc3 绑定并创建 UDC |
| 7 | `GADGET step=write_UDC rc=13` → `verify_UDC rc=0` → `result=BOUND` | pullup 已发出 |
| 8 | 主机侧出现 `1d6b:0104`（Linux Foundation composite/ACM） | 真实枚举成功 |
| 9 | `final=normal capture_ok=1 diagnostic_chain_ok=1` | 取证完成并回 stock |

### 7.3 失败定位表（最后看到的锚点 → 判断 → 动作）

| 现象 | 判断 | 下一步 |
|---|---|---|
| 锚点 1 之前就停 | init 未跑/镜像或 DT 未加载 | 查 boot header、bootloader 日志；不要重试 S2 |
| 1 之后、2 之前停 | **arm_smmu 注册期 attach 挂死（R1）** | 立即回 S1；SMMU attach 需单独取证 |
| 2 有、3 无 | arm_smmu probe 失败（`-517/-22`） | 看 breadcrumb 最后一步；对照 S1 同项 |
| 3/4 有、6 为 `NOT-BOUND` | dwc3 defer（R6） | 见 7.4 |
| 6 有、7 的 `write_UDC` 后立刻复位 | 首个被翻译的 EP0 DMA 失败（R2/M3） | 回 S1；需要 USB 无关取证 |
| 7 成功、8 无、但 9 正常 | pullup 未真正生效（R3，OTG） | 下一变量：`dr_mode=drd` 或强制 peripheral |

### 7.4 如果 DWC3 probe defer，先看什么

1. `a600000.ssusb` 的 driver 符号链接是否存在：
   `/sys/bus/platform/devices/a600000.ssusb/driver` → 不存在即未绑定。
2. apps-SMMU 是否绑定：`/sys/bus/platform/drivers/arm-smmu/15000000.apps-smmu`。
3. dmesg 关键字（按优先级）：
   - `Failed to set up IOMMU for device`（`iommu_setup_dma_ops` 失败，保留平台 DMA ops）；
   - `arm-smmu 15000000.apps-smmu: … probe failed` / breadcrumb 末尾 ret；
   - `-EPROBE_DEFER` / `deferred probe pending`（iommu 未就绪）；
   - `dwc3 … failed to initialize core` / `unable to enable usb3 gdsc`。
4. early 块各模块 `rc=`：`qcom-scm`、`iommu-logger`、`qcom_iommu_util`、`arm_smmu` 是否为 0。
5. 是否有 `FX3S1` 行：有 → arm_smmu 已加载，defer 来自 attach/DMA 配置；无 → early 加载本身失败。

---

## 8. 回退

**原则：任何异常立即回 S1，不在 S2 上自动重试。**

| 级别 | 镜像 | SHA256 | 说明 |
|---|---|---|---|
| 0（当前实验） | `s2_iommus/s2-iommus.img` | `3aacacb2…` | 未验证 |
| 1（首选回退） | `…/s1_early/s1-early.img` | `e15ef163…` | 已验证：arm_smmu probe ret=0、DWC3 绑定、UDC 存在、pullup 被抑制、`capture_ok=1` |
| 2（安全基线） | `…/d3/d3np-no-pullup.img` | `bd81d603…` | M1：configfs/composite/UDC start 稳定，40 模块 |
| 3（最终兜底） | 设备 stock boot 分区原镜像 | — | 由外层授权会话按其流程恢复 |

**如果 pullup 仍然复位（S2 表现与 D3 相同）**：

1. 回 S1（保留 arm_smmu 早加载成果，只放弃 iommus + pullup）；
2. 若要继续定位，下一次只改一个变量：
   - **S2-DT-only**：S1 代码（仍用 no-pullup 模块）+ d1e DTB → 单独验证 attach 是否安全；
   - 或 **S2-pullup-only**：S2 代码 + d2 DTB（无 iommus）→ 已在 D3 证明会复位，不必重复；
3. 若 S2-DT-only 也挂 → 问题在 attach/TCU，与 pullup 无关，应转向 M3（SMMU/TCU 硬件状态）。

**如果只是"不枚举但不崩"**：优先查 OTG/extcon 与 `dr_mode`，不要先怀疑 SMMU。

---

## 9. 未证明事项

- ssusb 在带 iommus 的 DT 下，attach 与首次翻译 DMA 的运行时行为；
- 真实 pullup 后主机侧能否枚举（S2 的核心未知）；
- `qcom,skip-init` 与 attach 组合是否安全；
- `dr_mode=otg` 在无 extcon 时是否允许 pullup；
- 任何启动/运行时行为（本任务未做设备操作）。

---

## 10. 复现

```bash
cd /home/bruce/kernel_build/fx3_device_analysis/s2-iommus-20261130
python3 builder/build_s2_iommus.py
python3 builder/audit_s2.py
```

详见 `REBUILD.md`。

---

## 11. 中文总结（约 200 字）

S2 已在主机侧离线构建完成。选定 d1e DTB（`33e261e6`），它与 S1 的 d2 结构化对比仅多一条
`/soc/ssusb@a600000/iommus = <0x47 0 0>`，phandle 指向 apps-SMMU、`#iommu-cells=2`、
stream-id/sid 均为 0，与 live DT 字节一致，且 `qcom,skip-init`、SCM、SSPHY、IOMMU CMA、
GDSC 全部未动。构建脚本由 S1 派生：换用真实 pullup 的 `d3_insert.c` 路径、删除
`dwc3-no-pullup.ko`、保留早加载 skip-init arm_smmu，产出 `s2-iommus.img`
（`3aacacb2`，77,488,128 B）。39 个模块 ABI 全通过（2067 imports、0 mismatch、
`module_layout 0x0222dd63`），48 项静态检查全过。最大风险是恢复 iommus 后 arm_smmu
注册期 attach 可能挂死，其次是 pullup 后首个翻译 DMA；运行前须备好 S1（`e15ef163`）与
D3-NP（`bd81d603`）回退镜像。
