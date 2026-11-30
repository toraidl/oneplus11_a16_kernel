# 配置残余复核：REGULATOR_QCOM_SPMI / GENI I2C·SPI / QMP·QUSB2

日期：2026-11-30  
角色：Linux 内核配置与消费者分析（研究分线）  
性质：**纯静态审计**。未做设备操作、未提交 git、未修改任何既有文件。
本目录只新增 `report.md` 与 `matrix.tsv` 两个文件。

对象配置：`oneplus11_a16/kernel_platform/out/kona-thinlto/msm-kernel/.config`
（sha256 `1be9c51b559fc69d0110954ddebfc6e0996b2ea74f973a3754538c4d16212ec1`，7864 行）

---

## 0. 结论速览

**这 5 个 "not set" 里没有一个是 UFS / first-stage 的真实缺口。**

| 符号 | merged .config | stock 4.19 配置 | 本树真实绑定 kona DT 的驱动 | 真实消费者 | 结论 |
|---|---|---|---|---|---|
| `CONFIG_REGULATOR_QCOM_SPMI` | not set（:3762） | not set（:3357） | 无（驱动不支持 PM8150） | **0** | 无影响，零 delta |
| `CONFIG_I2C_QCOM_GENI` | not set（:3079） | =y（:2768） | `i2c-msm-geni.c` + `CONFIG_I2C_MSM_GENI=m`（:3080） | 20 节点 / 7 使能 / 21 子设备，全部 post-boot | 符号改名，已等价覆盖；first-stage 不需要 |
| `CONFIG_SPI_QCOM_GENI` | not set（:3141） | =y（:2815） | `spi-msm-geni.c` + `CONFIG_SPI_MSM_GENI=m`（:3142） | 20 节点**全部 disabled**，0 子设备 | 零消费者 |
| `CONFIG_PHY_QCOM_QMP` | not set（:6767） | not set（:5807） | 无消费者（UFS 用 `PHY_QCOM_UFS_V4=m`，USB 用 `USB_MSM_SSPHY_QMP=m`，PCIe 用 `PCIE_QCOM=y`） | **0** | 无影响，零 delta |
| `CONFIG_PHY_QCOM_QUSB2` | not set（:6768） | not set（:5808） | 无消费者（HS PHY 用 `MSM_HSUSB_PHY=m`） | **0** | 无影响，零 delta |

UFS 供电的真实结论：

- vcc/vccq/vccq2/vdd-hba/vdda-phy/vdda-pll **全部是 RPMh VRM regulator + GDSC**，
  对应的符号是 `CONFIG_REGULATOR_RPMH=m`（:3788）与 `CONFIG_QCOM_GDSC_REGULATOR=m`（:5741），**两者均已启用**。
- **与 `CONFIG_REGULATOR_QCOM_SPMI` 无关**：kona DT 里没有任何 SPMI regulator 消费者，
  且 `qcom_spmi-regulator.c` 的 11 个 compatible 里根本没有 PM8150/PM8150A/PM8009。
- 缺 provider 的效果是 `devm_regulator_get()` 返回 `-EPROBE_DEFER`（`ufshcd.c:8449`），
  属**模块加载顺序**问题，而不是配置缺失；现有 `modules.load` 顺序已满足。
- 本次 5.15 镜像里 UFS 根本没 probe，原因不是配置：该镜像的 `modules.load` 只有 41 个模块，
  **不含任何 ufs\*/phy-qcom-ufs\***（见 §4.4）。

---

## 1. 输入、哈希与口径

| 输入 | 路径 | 行数 | sha256 |
|---|---|---|---|
| 合并配置 | `oneplus11_a16/kernel_platform/out/kona-thinlto/msm-kernel/.config` | 7864 | `1be9c51b…c16212ec1` |
| stock 配置（解压后） | `fx3_device_analysis/android-firststage-inputs-20261130/configs/stock-config.gz` | 6775 | `2c62eb69…ca18f0b8` |
| dist/GKI 配置 | 同上 `configs/dist-kernel.config` | 6998 | `1be3fe4f…8ab20d2177` |
| 受控重建树配置 | `fx3_device_analysis/ufs-firststage-20261130/kernel/.config` | 6998 | `2fd02f99…225d01a1a` |
| kona base DT（本移植 DTB 的反编译） | `fx3_device_analysis/phase2-icc-r2-20261130/dtb/phase2-icc-r2.dts` | 27860 | `69ca6f3a…9fc1b5f8c` |
| stock DTBO 反编译 | `fx3_device_analysis/dtbo/dtbo.0.dts` | 17931 | — |
| 运行时合并 DT（stock 启动采集） | `fx3_device_analysis/live-dt/`（devicetree.tar） | — | `af67ceb9…dc81192a` |
| 本移植 5.15 启动日志 | `exp-boot1/device-logs/usbfix-msm-dwc3-phase2-icc-r2-20261130/ffs-capture.bin` | — | — |
| stock 4.19 启动日志 | 同目录 `proc-boot_dmesg-post.raw` | — | — |

口径说明（重要）：

1. `dist-kernel.config` 是 GKI 面，**不含 vendor 符号**（例如没有 `REGULATOR_RPMH`），
   不能当作"UFS 供电是否缺失"的依据——PROGRESS 里已记录过这个误判（`VENDOR_ABI_AUDIT_20261130`）。
2. `stock-config.gz` 来自设备 `/proc/config.gz`，是 **4.19.157/325** 树；
   与 5.15 树存在**符号改名**（见 §3.2），逐个符号做布尔对比会得出假缺口。
3. `live-dt/` 采集自 **stock 启动**（bootargs 无 5.15 才有的 `stack_depot_disable`/`kvm-arm.mode`），
   但它代表"base DTB + stock DTBO"叠加后的**真实运行时结果**，是本报告核对 phandle 的基准。

---

## 2. 判定方法（三线核对，缺一不可）

对每个符号必须同时回答：

1. **Kconfig/Makefile 线**：这个符号是否真的门控了某个 `.o`？（`obj-$(CONFIG_X)`）
2. **驱动匹配线**：该驱动 `of_device_id` 表里有没有 DT 实际使用的 compatible？
3. **DT 消费者线**：DT 里是否存在 `status=ok` 的消费者节点，并真正 `devm_regulator_get()` / `of_*` 引用它？

只做 (1) 会把"符号改名"误判成缺口；只做 (3) 会把"同名不同驱动"误判成缺口。

构建产物侧的对称证据（`out/kona-thinlto/msm-kernel/` 下）：

| 存在的 .ko（=m 生效） | 不存在的 .ko（not set 生效） |
|---|---|
| `drivers/i2c/busses/i2c-msm-geni.ko` | `drivers/i2c/busses/i2c-qcom-geni.ko` |
| `drivers/spi/spi-msm-geni.ko` | `drivers/spi/spi-geni-qcom.ko` |
| `drivers/regulator/rpmh-regulator.ko` | `drivers/regulator/qcom_spmi-regulator.ko` |
| `drivers/clk/qcom/gdsc-regulator.ko` | `drivers/phy/qualcomm/phy-qcom-qmp.ko` |
| `drivers/phy/qualcomm/phy-qcom-ufs-qmp-v4-kona.ko` | `drivers/phy/qualcomm/phy-qcom-qusb2.ko` |

右列缺产物与"not set"完全对应，说明这 5 个符号在本构建里确实没有编出任何驱动——
问题只在于"它们本来就不该有消费者"。

---

## 3. 五个 "not set" 符号逐项

### 3.1 `CONFIG_REGULATOR_QCOM_SPMI` — 无消费者，无影响

- 门控：`drivers/regulator/Makefile:110` → `qcom_spmi-regulator.o`。
- 驱动匹配表（`drivers/regulator/qcom_spmi-regulator.c:2096+`）共 11 项：
  `pm8004 / pm8005 / pm8841 / pm8916 / pm8941 / pm8950 / pm8994 / pmi8994 / pm660 / pm660l / pms405`
  —— **不含 PM8150 / PM8150A / PM8009**（全文 grep `pm8150` 无命中）。
- kona DT 的 regulator / 供电类 provider 实际只有（`phase2-icc-r2.dts` compatible 统计）：

  | compatible | 数量 | 绑定驱动 | 配置 |
  |---|---|---|---|
  | `qcom,rpmh-vrm-regulator` | 40 | `rpmh-regulator.c:1963` | `REGULATOR_RPMH=m` ✅ |
  | `qcom,rpmh-arc-regulator` | 7 | `rpmh-regulator.c:1967` | 同上 ✅ |
  | `qcom,pm8008-regulator` | 1 | `qcom_pm8008-regulator.c` | `REGULATOR_QCOM_PM8008` ✗（见 §6 R4） |
  | `qcom,refgen-kona-regulator` / `qpnp-lcdb` / `qpnp-amoled` / `pm8150l-spmi-wled` | 各 1 | refgen / lcdb / amoled / wled | 各自已启用 |

- stock 同为 `# CONFIG_REGULATOR_QCOM_SPMI is not set`（stock:3357）→ **零 delta**。
- 结论：**打开它不会让任何一路电出现**；维持 not set。

### 3.2 `CONFIG_I2C_QCOM_GENI` — 符号改名，功能已由 `I2C_MSM_GENI` 覆盖

- 本树有两个 GENI I2C 驱动（`drivers/i2c/busses/Makefile`）：

  | 驱动 | 门控 | of_match | 对应 DT compatible |
  |---|---|---|---|
  | `i2c-qcom-geni.c` | `CONFIG_I2C_QCOM_GENI`（:93） | `"qcom,geni-i2c"`（`i2c-qcom-geni.c:725`） | 无 |
  | `i2c-msm-geni.c` | `CONFIG_I2C_MSM_GENI`（:94） | `"qcom,i2c-geni"`（`i2c-msm-geni.c:2766`） | **kona DT 用的就是这个** |

  合并配置里 `CONFIG_I2C_MSM_GENI=m`（:3080）、`CONFIG_QCOM_GENI_SE=y`（:5954，`I2C_MSM_GENI` 的依赖，`drivers/i2c/busses/Kconfig:925`）。
- 真实消费者（`live-dt/soc/i2c@*`，20 个节点，7 个使能，21 个子设备）：

  | 总线 | 子设备 | 用途 | first-stage |
  |---|---|---|---|
  | `i2c@884000` | `tfa98xx@34/35`、`fsa4480@42`、`smb1390_slave@18`、`rtc6226@64`、`hl6111r@25` | 音频功放、USB 模拟开关、电荷泵、RTC | 否 |
  | `i2c@888000` | `bq27541-battery@55`、`da9313-divider@68`、`rk826_fastcg@0a` | 电量计、分压、快充 | 否（充电由 bootloader + SMB5/SPMI 负责） |
  | `i2c@984000` | `nq@28`（nq-nci） | NFC | 否 |
  | `i2c@988000` | `pm8008@8`、`pm8008@9` | 摄像头 PMIC | 否 |
  | `i2c@994000` | `mp2650-charger@5c`、`nu1619-charger@61` | 充电 | 否 |
  | `i2c@a8c000` | `aw8697_haptic@5A` | 马达 | 否 |
  | `i2c@a94000` | `s6sy791_19065@48`、`synaptics20061@4B` | 触摸 | 否 |

  （`i2c@980000` 下挂 `nu1619-charger@61`，但总线本身 `status=disabled`。）
- 结论：**first-stage 不需要任何一个 I2C 子设备**；驱动本身已 =m，
  第二阶段（Android `vendor_dlkm`）加载 `i2c-msm-geni.ko` 即可。
- 遗留观察（低）：`i2c-msm-geni.c:2204` 用 `gi2c->wrapper_dev = dev->parent`，
  期望 i2c 节点是 geniqup 的**子节点**；kona DT 里 i2c 节点与
  `qcom,qupv3_0_geni_se@9c0000`（`phase2-icc-r2.dts` 内 phandle 0x273）是**兄弟**。
  该指针只用于 test-bus/DMA 设备路径（`:459`、`:1291`），不影响基本传输，但需实测确认（见 §6 R3）。

### 3.3 `CONFIG_SPI_QCOM_GENI` — 零消费者

- 同样成对存在：`spi-geni-qcom.c`（`CONFIG_SPI_QCOM_GENI`，匹配 `qcom,geni-spi`）与
  `spi-msm-geni.c`（`CONFIG_SPI_MSM_GENI`，匹配 `qcom,spi-geni`，`spi-msm-geni.c:2768`）。
  合并配置 `CONFIG_SPI_MSM_GENI=m`（:3142）。
- 运行时 DT：20 个 `qcom,spi-geni` 节点，**enabled = 0，子设备 = 0**。
- 结论：无论哪个符号，都没有真实消费者；零影响。

### 3.4 `CONFIG_PHY_QCOM_QMP` — 与 UFS 无关

- 门控：`drivers/phy/qualcomm/Makefile` → `phy-qcom-qmp.o`；
  of_match 是上游风格 `qcom,{msm8996,sm8150,sm8250,…}-qmp-{ufs,usb3,pcie}-phy`（`phy-qcom-qmp.c:5543+`）。
- kona DT 中**没有任何** `qcom,qmp-phy` / `qcom,sm8250-qmp-*` 节点；所有 "qmp" 字样来自：

  | DT 节点 | compatible | 实际驱动 | 配置 |
  |---|---|---|---|
  | `ufsphy_mem@1d87000` | `qcom,ufs-phy-qmp-v4`（**由 DTBO f63 提供**） | `phy-qcom-ufs-qmp-v4.c:317` | `PHY_QCOM_UFS=m`+`PHY_QCOM_UFS_V4=m`（:6769/:6770）✅ |
  | `ssphy@88e8000` | `qcom,usb-ssphy-qmp-dp-combo` | `drivers/usb/phy/phy-msm-ssusb-qmp.c:162` | `USB_MSM_SSPHY_QMP=m`（:5008）✅ |
  | `ssphy@88eb000` | `qcom,usb-ssphy-qmp-v2` | 同上 `:159` | 同上 ✅ |
  | `qcom,pcie@1c00000` | `qcom,pci-msm`（PHY 集成） | `drivers/pci/controller` | `PCIE_QCOM=y`（:1787）✅ |

- stock 也是 not set（:5807）→ 零 delta。
- 结论：只可能影响"若把 DT 换成上游 QMP 绑定"的未来场景；**当前不影响 UFS，也不影响 USB/PCIe**。

### 3.5 `CONFIG_PHY_QCOM_QUSB2` — 与 UFS 无关

- of_match（`phy-qcom-qusb2.c:909+`）全是 `qcom,*-qusb2-phy` / `qcom,qusb2-v2-phy`；
  kona DT 中 **0 个** `qusb2` compatible。
- HS PHY 实际是 `qcom,usb-hsphy-snps-femto` → `drivers/usb/phy/phy-msm-snps-hs.c:1053`，
  门控 `CONFIG_MSM_HSUSB_PHY=m`（:5009，`drivers/usb/phy/Makefile:31`）。
- stock 也是 not set（:5808）→ 零 delta。零影响。

---

## 4. UFS 供电专项（vcc / vccq / vccq2 / vdd-hba）

### 4.1 stock DTBO fragment@63/64 的 phandle 引用链

`dtbo.0.dts` 的 `__fixups__`（:16967–16975）给出符号名，fragment 本体在 :15287 / :15301：

| fragment | target | 属性 | fixup 符号 | 解析到的 base 节点（`base-dtb-symbols.tsv` / `phase2-icc-r2.dts`） | 运行时 phandle（`live-dt`） |
|---|---|---|---|---|---|
| f63 | `&ufsphy_mem` | `vdda-phy-supply` | `pm8150_l5` | `/soc/rsc@18200000/drv@2/rpmh-regulator-ldoa5/regulator-pm8150-l5`（:212 / dts:26415） | `0x7b` |
| f63 | `&ufsphy_mem` | `vdda-pll-supply` | `pm8150_l9` | `…/rpmh-regulator-ldoa9/regulator-pm8150-l9`（:220 / dts:26423） | `0x7c` |
| f63 | `&ufsphy_mem` | `compatible` | — | `qcom,ufs-phy-qmp-v4`（base 节点原本**没有** compatible） | — |
| f64 | `&ufshc_mem` | `vdd-hba-supply` | `ufs_phy_gdsc` | `/soc/qcom,gdsc@177004`（:153 / dts:26356，`regulator-name="ufs_phy_gdsc"` dts:3216） | `0x375` |
| f64 | `&ufshc_mem` | `vcc-supply` | `pm8150_l17` | `…/rpmh-regulator-ldoa17/regulator-pm8150-l17`（:238 / dts:26441） | `0x382` |
| f64 | `&ufshc_mem` | `vccq-supply` | `pm8150_l6` | `…/rpmh-regulator-ldoa6/regulator-pm8150-l6`（:216 / dts:26419） | `0x37d` |
| f64 | `&ufshc_mem` | `vccq2-supply` | `pm8150_s4` | `…/rpmh-regulator-smpa4/regulator-pm8150-s4`（:200 / dts:26403） | `0xa9` |
| f64 | `&ufshc_mem` | `qcom,vddp-ref-clk-supply` | `pm8150_l6` | 同 ldoa6 | `0x37d` |
| f64 | `&ufshc_mem` | `qcom,vccq-parent-supply` | `pm8150a_s8` | `…/rpmh-regulator-smpc8/regulator-pm8150a-s8`（:255 / dts:26458） | `0xab` |

**三源交叉一致**：DTBO fixup 符号名 = base DTB `__symbols__` = 设备运行时 DT 的实际 phandle 指向。
运行时 DT 的 phandle 是用脚本把 `live-dt` 全部节点 `phandle` 属性反查得到的（见 §8 复现命令）。

### 4.2 provider 驱动与 Kconfig（关键：不是 SPMI）

| 电源 | provider 节点 | 驱动 | 符号 | merged 取值 |
|---|---|---|---|---|
| LDOA5/LDOA6/LDOA9/LDOA17/SMPA4/SMPC8 | `rpmh-regulator-*`（`compatible="qcom,rpmh-vrm-regulator"`） | `drivers/regulator/rpmh-regulator.c:1963` | `CONFIG_REGULATOR_RPMH` | **=m**（:3788） |
| `ufs_phy_gdsc` | `/soc/qcom,gdsc@177004`（`compatible="qcom,gdsc"`） | `drivers/clk/qcom/gdsc-regulator.c:1170`（读 `regulator-name`，:755） | `CONFIG_QCOM_GDSC_REGULATOR` | **=m**（:5741） |
| 消费者 | `ufshc@1d84000` | `ufshcd-pltfrm.c:169-190` 解析 → `ufshcd.c:8449` `devm_regulator_get()` | `CONFIG_SCSI_UFSHCD`/`SCSI_UFS_QCOM` | **=y / =m**（:2164/:2171） |
| 消费者 | `ufsphy_mem@1d87000` | `phy-qcom-ufs.c:351` `devm_regulator_get()`（:396-423 顺序取 vdda-pll/vdda-phy） | `CONFIG_PHY_QCOM_UFS(_V4)` | **=m**（:6769/:6770） |

`CONFIG_REGULATOR_QCOM_SPMI`（`qcom_spmi-regulator.c`）在这条链上**一次都没出现**。
另一个容易误判的符号 `CONFIG_REGULATOR_QCOM_RPMH`（:3761，not set）也不影响：
它门控的是上游聚合驱动 `qcom-rpmh-regulator.c`，只匹配 `qcom,pm8150-rpmh-regulators`
这类聚合节点；kona DT 用的是**逐资源**的 `qcom,rpmh-vrm-regulator`，走 `rpmh-regulator.c`。

### 4.3 是否影响 UFS first-stage

- **配置面**：不影响。6 路 rail 的 provider 全部有符号且已 =m；缺 provider 时
  `devm_regulator_get()` 返回 `-EPROBE_DEFER`（`ufshcd.c:8449`），属于可恢复的时序问题。
- **DT 面**（比 config 更前置）：base DT 里 `ufshc@1d84000`/`ufsphy_mem@1d87000` 都是
  `status="disabled"` 且**没有**任何 supply 属性（dts:5471–5512）；`compatible="qcom,ufs-phy-qmp-v4"`
  也**只由 f63 提供**。也就是说：**UFS 的可启动性完全依赖 stock DTBO 被叠加**。
- **叠加已证实**：base dts `model = "kona v2.1 SoC"`（dts:4），而本移植 5.15 启动日志打印
  `Machine model: Qualcomm Technologies, Inc. kona MTP`（`ffs-capture.bin` 0.000000 行），
  且日志里 5 个只存在于我们 DTB 的 qnoc provider 全部注册（`ffs-capture.bin:1354-1361`）
  → 运行时的确是我们的 base DTB + stock DTBO。
- **stock 侧对照**：stock 4.19 启动日志（`proc-boot_dmesg-post.raw:1654-1660`）显示
  ufshcd 链接 4 个 regulator、PHY 链接 2 个，随后跑到
  `gear=[4,4] lane[2,2] pwr[FAST MODE] rate=1`（同文件 :1859）
  → 六路 rail 在 stock 上真实存在且被消费。

### 4.4 为什么本次 5.15 镜像里"看不到 UFS"

`ffs-capture.bin` 中 `/modules/*.ko` 共 **41** 个，**没有任何 ufs\*/phy-qcom-ufs\***：
`rpmh-regulator.ko`、`gdsc-regulator.ko`、`cmd-db.ko`、`qcom_rpmh.ko` 都加载了（9.6 s，日志 :1145–1187），
但 UFS 链没进镜像 → `ufshcd` 一行都没有。这是**打包含量**问题，不是配置缺失，
也不能据此推断"REGULATOR_QCOM_SPMI 缺失导致 UFS 不启动"。

参考加载顺序（`exp-boot1/out/m5tree/modules.load`，69 行）：
`qcom_rpmh(13) → rpmh-regulator(23) → gdsc-regulator(24) → clk-rpmh(25) → clk-qcom(27) → cmd-db(28) → … → ufs_qcom(46) → phy-qcom-ufs(47-49)`
——**已满足**"provider 先于 consumer"。

---

## 5. GENI I2C/SPI 是否 first-stage 必需

判据：first-stage 只需"挂载真实 rootfs + 拉起必要时钟/供电/存储"。

- **I2C**：21 个子设备全部是 UI/音频/马达/触摸/NFC/摄像头 PMIC/充电计，
  都在 Android userspace 起来之后才需要；充电的早期路径由 bootloader charger 固件与
  SMB5（SPMI/RPMh，`qpnp-smb5-main.ko` 已在 41 模块内）承担，不经过 GENI I2C。
- **SPI**：0 个使能节点。
- **结论**：GENI I2C/SPI 都**不是 first-stage 必需**；第二阶段加载 `i2c-msm-geni.ko`
  （依赖 `qcom_ipc_logging`、`boot_mode`，见 `modinfo`）即可。

---

## 6. 残余风险（按优先级）

**R1（medium）受控重建树的配置面不可复现。**
`ufs-firststage-20261130/kernel/.config`（`2fd02f99…`，6998 行）里
`SCSI_UFS_QCOM` 是 not set，且**没有** `REGULATOR_RPMH`/`QCOM_GDSC_REGULATOR` 行，
但 `logs/build-ufs.log` 显示 `ufs_qcom.ko` 实际编译成功 → 构建靠 `make CONFIG_*=m` 变量覆盖，
`.config` 不是生效配置。建议把 `1be9c51b…` 冻结进受控树并 diff，否则后续任何"配置面"结论都无法复现。

**R2（medium）UFS 链尚未进入镜像。**
当前 `modules.load` 41 项无 ufs\*；一旦加入，必须保持 `rpmh-regulator.ko`/`gdsc-regulator.ko`
在 `ufs_qcom.ko` 之前（现有 m5tree 顺序已满足）。

**R3（low）`i2c-msm-geni` 的 wrapper 父子假设与 kona DT 布局不一致。**
`i2c-msm-geni.c:2204` 取 `dev->parent` 作 wrapper；kona DT 中 i2c 与
`qcom,qupv3_0_geni_se@9c0000` 是兄弟。仅影响 test-bus/DMA 设备路径，需 second-stage 实测。

**R4（low，超范围但同族）`CONFIG_REGULATOR_QCOM_PM8008` not set（:3760），
但 DT 有 `qcom,pm8008@9/qcom,pm8008-regulator`。** 影响摄像头供电，不影响 first-stage；
如需要只单独开这一项（不是全量 stock）。

**R5（info）配置与产物身份不一致。**
`.config` mtime 15:51 晚于 `out/*.ko` 的 15:39，且这些 `.ko` 的 vermagic 是
`5.15.197-g8b939bbf6d30-dirty`（donor 身份），而受控内核是 `o-g5f6c469e916c`。
本报告的符号取值以 `.config` 为准；若要复用 `out/` 下的 `.ko`，必须重编并复核 ABI。

---

## 7. 最小验证动作（有界、可执行）

1. **配置面（主机，秒级）**：
   `grep -nE 'I2C_MSM_GENI|SPI_MSM_GENI|REGULATOR_RPMH|QCOM_GDSC_REGULATOR|REGULATOR_QCOM_SPMI' .config`
   —— 预期 `=m`/`=m`/`=m`/`=m`/not set，与本报告一致。
2. **DT 面（主机，秒级）**：用 §8 的 phandle 反查脚本对 `live-dt` 复核 6 个 supply 的指向；
   另确认 `live-dt/soc/ufshc@1d84000/status` = `ok`。
3. **UFS probe（设备，需另行授权，单变量）**：仅把 UFS 链（10 模块）+ 现有 41 模块打包，
   保持顺序，`dmesg | grep -E 'ufshcd|ufs_qcom|vfio'` 预期出现
   `Linked as a consumer to regulator.*` 共 6 条（4 host + 2 phy），随后 `/dev/block/sd*` 出现；
   失败时看 `-EPROBE_DEFER(-517)` 还是 `-ENODEV`，即可区分"顺序问题"与"DT 缺属性"。
4. **I2C（设备，second-stage，需另行授权）**：加载 `i2c-msm-geni.ko` 后
   `i2cdetect -l` 应列出 7 条总线；`dmesg | grep geni_i2c` 无 `-EPROBE_DEFER`。

---

## 8. 复现命令（本报告用到的）

```bash
# 1) 五个符号在两个配置里的取值
grep -nE 'REGULATOR_QCOM_SPMI|I2C_QCOM_GENI|SPI_QCOM_GENI|PHY_QCOM_QMP|PHY_QCOM_QUSB2' \
  oneplus11_a16/kernel_platform/out/kona-thinlto/msm-kernel/.config
gzip -dc fx3_device_analysis/android-firststage-inputs-20261130/configs/stock-config.gz \
  | grep -nE 'REGULATOR_QCOM_SPMI|I2C_QCOM_GENI|SPI_QCOM_GENI|PHY_QCOM_QMP|PHY_QCOM_QUSB2'

# 2) 驱动门控与 of_match
grep -n 'GENI\|RPMH\|SPMI' oneplus11_a16/kernel_platform/msm-kernel/drivers/{i2c/busses,spi,regulator}/Makefile
grep -n 'qcom,i2c-geni\|qcom,geni-i2c' oneplus11_a16/kernel_platform/msm-kernel/drivers/i2c/busses/*.c

# 3) DTBO fixup → base __symbols__
grep -n 'ufsphy_mem = \|ufshc_mem = \|pm8150_l5 = \|pm8150_l17 = ' \
  fx3_device_analysis/dtbo/dtbo.0.dts
grep -nE '\b(pm8150_l5|pm8150_l6|pm8150_l9|pm8150_l17|pm8150_s4|pm8150a_s8|ufs_phy_gdsc)\b' \
  fx3_device_analysis/base-dtb-symbols.tsv

# 4) 运行时 DT phandle 反查（对 live-dt）
python3 - <<'EOF'
import os,struct
tg={}
for p in ['soc/ufshc@1d84000/vcc-supply','soc/ufshc@1d84000/vccq-supply',
          'soc/ufshc@1d84000/vccq2-supply','soc/ufshc@1d84000/vdd-hba-supply',
          'soc/ufsphy_mem@1d87000/vdda-phy-supply','soc/ufsphy_mem@1d87000/vdda-pll-supply']:
    tg[struct.unpack('>I',open(p,'rb').read()[:4])[0]]=p
for root,_,files in os.walk('.'):
    if 'phandle' in files:
        v=struct.unpack('>I',open(os.path.join(root,'phandle'),'rb').read()[:4])[0]
        if v in tg: print(hex(v), tg[v], '->', root)
EOF
```

---

## 9. 明确不建议的动作

1. **不要**为了这 5 个符号动配置：SPMI/QMP/QUSB2 零消费者且 stock 同样关闭；
   GENI I2C/SPI 已有 `I2C_MSM_GENI`/`SPI_MSM_GENI` 覆盖。
2. **不要**全量导入 stock 4.19 config，或用 `dist-kernel.config` 做缺口判断
   （前者符号名不同树不同名，后者根本没有 vendor 符号）。
3. **不要**在未验证 DT 叠加的前提下继续加模块——若 overlay 未生效，
   `ufsphy` 连 `compatible` 都没有，模块再多也不会 probe。

---

## 10. 200 字总结

结论：这 5 个 not set 都不是缺口。`REGULATOR_QCOM_SPMI` 在 kona 上零消费者，驱动连 PM8150
都不支持，stock 同样关闭；`PHY_QCOM_QMP` 与 `PHY_QCOM_QUSB2` 亦零消费者，UFS PHY 走
`PHY_QCOM_UFS_V4`，USB 走 `USB_MSM_SSPHY_QMP`/`MSM_HSUSB_PHY`，PCIe 用 `PCIE_QCOM` 集成 PHY。
`I2C_QCOM_GENI`/`SPI_QCOM_GENI` 属 5.15 树的符号改名，真正绑定 DT 的是 `I2C_MSM_GENI`/
`SPI_MSM_GENI`，两者已 =m；SPI 无使能节点，21 个 I2C 子设备全为 post-boot，first-stage 不需要。
UFS 六路供电的真实依赖是 `REGULATOR_RPMH=m`（LDOA5/6/9/17、SMPA4、SMPC8）与
`QCOM_GDSC_REGULATOR=m`（ufs_phy_gdsc），均已启用且在 `modules.load` 中前置，与 SPMI 无关。
剩余风险是受控树配置面不可复现、UFS 链未进镜像，而不是缺少配置选项。
方法上用"符号门控—驱动 `of_match`—DT 消费者"三线核对，避免把 stock 4.19 的符号名差异误判成缺口；
后续只做有界验证：加载 UFS 链后确认 6 条 regulator 链接，再加载 `i2c-msm-geni` 确认 7 条总线即可。
