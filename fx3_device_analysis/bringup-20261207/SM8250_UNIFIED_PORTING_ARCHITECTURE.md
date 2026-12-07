# SM8250 (Kona) Linux 5.15.197 统一多机型移植架构设计文档

- **日期：** 2026-12-07
- **基准内核：** Linux `5.15.197`（`e5-src` GKI + `oneplus11_a16` msm-kernel/OPLUS 5.15 模块栈，`CONFIG_CFI_CLANG=y` 严格 CFI + ThinLTO）
- **参考原型：** OPPO Find X3（`PEDM00` / `OP4E5D` / Project `20061`）`boot-integrated-19-bringup.img`（已实机验证 CPUFreq、UFS、USB、Display/GPU、Audio/TFA9874、WiFi QCA6390、BT FIFO UART、SLPI/CDSP PAS、Fingerprint、GENI I²C、ZRAM/TSENS、`oplus_kmsg_wb`）
- **目标覆盖机型（首批 5 款 SM8250 平台 OPLUS/OnePlus 手机）：**
  1. **OPPO Find X3**（`PEDM00` / `20061`）— 基准原型
  2. **OnePlus 8T**（`kebab` / `19805`，含 T-Mo `20809`）— **最优先快速移植目标**
  3. **OnePlus 9R**（`lemonades` / `20828`）— 第二顺位（几乎与 `kebab` 同构）
  4. **OnePlus 8**（`instantnoodle` / `19821`，含 T-Mo `19855`）— 第三顺位（切入 1S 充电 + 三星触控分支）
  5. **OnePlus 8 Pro**（`instantnoodlep` / `19811`）— 第四顺位（含 Pixelworks Iris5 + 无线充 P9415/BQ25970 + VL53L1 激光对焦）
- **设计目标：** 用 **1 份统一核心 `Image` + 1 套共享 `.ko` 模块队列 + 1 套自动化 4.19→5.15 DT 迁移/打包工具链** 支撑全部 5 款机型，彻底消除 `fx3_*` 硬编码，使新机型板级适配收敛为「声明式 `board.conf` + 极简板级 overlay/固件资产」。

---

## 1. 硬件矩阵对比（Find X3 vs OnePlus 8T vs OnePlus 8 vs OnePlus 8 Pro vs OnePlus 9R）

> 以下全部硬件标识、I²C/PCIe/UART 地址、compatible 字符串与分区尺寸均核验自本地 4.19 原厂多机型树 `/home/bruce/android_kernel_oneplus_sm8250/arch/arm64/boot/dts/vendor/{20061,19805,19821,19811,20828}/`、Find X3 `boot-19` 有效 DT（`bringup-20261207/boot19/work/pack/final-effective.dts`）、`armbian-oneplus-kebab/reference/stock-partition-tables*.txt` 与 `oneplus-8-mainline/packages/device-oneplus-instantnoodle/deviceinfo`。

### 1.1 全量硬件与分区对照表

| 维度 | OPPO Find X3 (`PEDM00`) | OnePlus 8T (`kebab`) | OnePlus 9R (`lemonades`) | OnePlus 8 (`instantnoodle`) | OnePlus 8 Pro (`instantnoodlep`) |
|---|---|---|---|---|---|
| **Project ID** (`oplus,dtsi_no`) | `20061` (`0x4e5d`) | `19805` (`0x4d5d`)；T-Mo `20809` | `20828` (`0x515c`) | `19821` (`0x4d6d`)；T-Mo `19855` | `19811` (`0x4d63`) |
| **SoC / 硅版本** | **SM8250-AC**（骁龙 870，`kona v2.1`，`qcom,msm-id=<356 0x20001>`；注：boot-19 `policy7` 实测 `2.84 GHz`，高频 3.19 GHz 依赖 XBL/EPSS LUT 与温控策略） | **SM8250**（骁龙 865，`kona v2.1`，`policy7` `2.84 GHz`） | **SM8250-AC**（骁龙 870，`kona v2.1`，EPSS 支持至 `3.19 GHz`） | **SM8250**（骁龙 865，`kona v2.1`，`2.84 GHz`） | **SM8250**（骁龙 865，`kona v2.1`，`2.84 GHz`） |
| **Display Panel** | **Samsung `S6E3HC3`**（E4 LTPO），`1440×3216` / `1080×2412`，`60/90/120 Hz`，**DSC CMD**（`dsi-panel-oplus20061-samsung-1440-3216-dsc-cmd*.dtsi`），无 Iris5 | **Samsung `AMB655X`**，`1080×2400`，`60/120 Hz`，**DSC CMD**（`dsi_oplus20828samsung_amb655x_1080_2400_cmd`），无 Iris5 | **Samsung `AMB655X`**，`1080×2400`，`60/120 Hz`，**DSC CMD**（与 8T 共用同一 `dsi-panel-oplus20828-samsung-amb655x-1080-2400-120fps.dtsi`），无 Iris5 | **Samsung `AMB655UV01`**，`1080×2400`，`60/90 Hz`，**DSC CMD**（`dsi_oplus19101samsung_amb655uv01_1080_2400_cmd`），无 Iris5 | **Samsung `AMS678UW01`**，`1440×3168` / `1080×2376`，`60/120 Hz`，**DSC CMD** + **Pixelworks Iris5** MEMC 桥接芯片（`pxlw/pxlw-iris5.dtsi`） |
| **Touch IC**（均挂 `qupv3_se13_i2c`、`TLMM 39 IRQ / 38 RST`、`pm8150_l13` 2.8V + `pm8150a_l1` 1.8V） | **Synaptics `S3908`**（`synaptics-s3908` @ `0x4B`；DTS 残留 `S6SY791` 兼容定义） | **Synaptics `S3908`**（`synaptics-s3908` @ `0x4B`，与 Find X3 同驱动栈 `oplus_bsp_tp_tcm_oncell`） | **Synaptics `S3908`** @ `0x4B`（主） / `S6SY791` @ `0x48`（二供节点） | **Samsung `S6SY771`**（`sec-s6sy771` @ `0x48`，需 `oplus_bsp_tp_sec_common` / `s6sy771` 模块） | **Samsung `S6SY791`**（`sec-s6sy791` @ `0x48`，DTS 另含 `S3908` 节点；需三星触控模块） |
| **Fingerprint**（均挂 `oplus,fp_common` + `goodix,goodix_fp`，`IRQ=TLMM 23`、`RST=TLMM 68`） | **Goodix Optical `G3S`**（`/proc/fp_id=G_OPTICAL_G3S`，ID 脚 `TLMM 9`，供电 `pm8150_l16` 3.3V LDO） | **Goodix Optical `G5/G6`**（`G_OPTICAL_19805_G6_7` / `G6_3`，ID 脚 `TLMM 77`，供电脚 `TLMM 125` / LDO） | **Goodix Optical `G5/G6`**（`G_OPTICAL_G6_7.0` / `G6_3.0`，ID 脚 `TLMM 77`） | **Goodix Optical `G5/G6`**（ID 脚 `TLMM 77`，`goodix_pwr = TLMM 125`） | **Goodix Optical `G5/G6`**（ID 脚 `TLMM 77`，`goodix_pwr = TLMM 125`） |
| **电池与有线快充拓扑** | **2S 双电芯 4500 mAh**（`BQ28Z610` @ `i2c@888000 0x55` + `DA9313` 分压 @ `0x68` + **`MP2650`** @ `i2c@994000 0x5c` + **`RK826`** @ `i2c@888000 0x0a` **65W SuperVOOC 2.0**） | **2S 双电芯 4500 mAh**（`BQ28Z610` @ `0x55` + `DA9313` @ `0x68` + **`MP2650`** @ `0x5c` + **`RK826`** @ `0x0a` **65W Warp Charge 65**，与 Find X3 **完全同构**） | **2S 双电芯 4500 mAh**（`BQ28Z610` @ `0x55` + `DA9313` @ `0x68` + **`MP2650`** @ `0x5c` + **`RK826`** @ `0x0a` **65W Warp Charge 65**，与 Find X3/8T **完全同构**） | **1S 单电芯 4300/4320 mAh**（`BQ27541/BQ27411` @ `0x55`，`qcom,batt_bq28z610` 禁用 + **`PM8150B SMB5`** 主充 + **`STM8S`** @ `0x26` **30W Warp Charge 30T**，无 MP2650/DA9313） | **1S 单电芯 4510 mAh**（`BQ27541/BQ27411` @ `0x55` + **`PM8150B SMB5`** 主充 + **`STM8S`** @ `0x26` **30W Warp Charge 30T**，无 MP2650/DA9313） |
| **无线充电** | **30W AirVOOC**：`SP6001`（沿用 `oppo,nu1619-charger` @ `i2c@994000 0x61`） | **无** | **无** | **无** | **30W Warp Wireless**：`IDT P9415`（`op,wlchg_rx@3b`）+ `TI BQ25970` 电荷泵（`@0x66`，`instantnoodlep.dtsi` 启用） |
| **Audio PA / Codec** | **双 NXP `TFA9874`**（`nxp,tfa98xx` @ `0x34` / `0x35`，`pm8150_s4`）+ `WCD938x` + `FSA4480`（`i2c@884000 0x42`） | **双 NXP `TFA9874`**（`@0x34` / `0x35`）+ `WCD938x` + `FSA4480`（**100% 同构**） | **双 NXP `TFA9874`**（`@0x34` / `0x35`）+ `WCD938x` + `FSA4480`（**100% 同构**） | **双 NXP `TFA9874`**（`@0x34` / `0x35`）+ `WCD938x` + `FSA4480`（**100% 同构**） | **双 NXP `TFA9874`**（`@0x34` / `0x35`）+ `WCD938x` + `FSA4480`（**100% 同构**） |
| **WiFi / BT** | **`QCA6390`**（PCIe RC0 `1c00000` + `cnss-qca6390@b0000000` + `btpower` + BT UART `qupv3_se6_4uart@998000`） | **`QCA6390`**（同 RC0 `1c00000` + `998000` UART，**100% 同构**） | **`QCA6390`**（**100% 同构**） | **`QCA6390`**（**100% 同构**） | **`QCA6390`**（**100% 同构**） |
| **5G Modem / Baseband** | 外挂 **`SDX55M`**（`qcom,ext-sdx55m` + PCIe RC2 `1c10000` + MHI `0x0306` + PMX55 SID 8） | 外挂 **`SDX55M`**（**100% 同构**） | 外挂 **`SDX55M`**（**100% 同构**） | 外挂 **`SDX55M`**（**100% 同构**） | 外挂 **`SDX55M`**（**100% 同构**） |
| **NFC** | **NXP `SN100T`**（`qcom,nq-nci@28` on `i2c@984000`） | **NXP `SN100T`**（`@0x28` on `i2c@984000`，**100% 同构**） | **NXP `SN100T`**（**100% 同构**） | **NXP `SN100T`**（**100% 同构**） | **NXP `SN100T`**（**100% 同构**） |
| **Camera / OIS / 辅助 PMIC / 激光** | 2× OIS（`kona-camera-sensor-mtp.dtsi`），无 `PM8008`，无 `VL53L1` | 2× OIS（`kona-oem-camera-lemonades_t0.dtsi`），**有 `PM8008`**，无 `VL53L1` | 2× OIS（与 8T 共用 `kona-oem-camera-lemonades_t0.dtsi`），**有 `PM8008`**，无 `VL53L1` | 2× OIS（`kona-oem-camera-instantnoodle.dtsi`），无 `PM8008`，无 `VL53L1` | **4× OIS**（`kona-oem-camera-instantnoodlep_t0.dtsi`），**有 `PM8008`**，**有 `VL53L1` 激光对焦** |
| **马达 / 三段式开关 / ALS** | `AW8697`，**无**三段式，`als-type=1` / `als-row-coe=110` | `AW8697`，**有三段式**（双霍尔 `ist8801`/`mxm1120` 挂 `qupv3_se2_i2c`），`als-type=2` / `als-row-coe=466` | `AW8697`，**有三段式**（双霍尔），`als-type=3` / `als-row-coe=116` | `AW8697`，**有三段式**（双霍尔），`als-type=2` / `als-row-coe=466` | `AW8697`，**有三段式**（双霍尔），`als-type=1` / `als-row-coe=1000` |
| **Boot 镜像格式与分区布局** | **Android Boot v2**，4 KiB 页，`boot` = **96 MiB** (`100,663,296` B)，`dtbo` = 24 MiB，**无 `vendor_boot`**；**非 A/B（A-only）**；黑盒分区 `oplusreserve5`（8×2 MiB） | **Android Boot v2**，4 KiB 页，**A/B 槽位**：`boot_a`/`boot_b` 各 **96 MiB** (`24,576 × 4096 = 100,663,296` B)，`dtbo_a`/`dtbo_b` 各 **24 MiB** (`6,144 × 4096`)，**无 `vendor_boot`**；原厂 OOS GPT 含 `kernel_log` (33.2 MB) + `reserve1..4`（无 `oplusreserve5`） | **Android Boot v2**，**A/B 槽位**（`boot_a`/`boot_b` 96 MiB，`dtbo_a`/`dtbo_b` 24 MiB，无 `vendor_boot`）；ColorOS/OOS GPT 注意核验 `kernel_log` vs `oplusreserve5` | **Android Boot v2**，**A/B 槽位**（`boot_a`/`boot_b` 96 MiB，`dtbo_a`/`dtbo_b` 24 MiB，无 `vendor_boot`，`dtb_offset=0x01f00000`） | **Android Boot v2**，**A/B 槽位**（`boot_a`/`boot_b` 96 MiB，`dtbo_a`/`dtbo_b` 24 MiB，无 `vendor_boot`；**严禁开启 MGLRU**，曾导致实机崩溃） |

### 1.2 硬件共性度与复用收益总结

- **核心平台 100% 共享（5/5 机型一致）：** SM8250(kona) SoC、PM8150/PM8150A/PM8150B/PMX55 SPMI 架构、UFS 3.x + ICE 加密、DWC3 USB + QMP PHY、Adreno 650 (KGSL/GMU)、ADSP/SLPI/CDSP PAS、QCA6390 WiFi/BT（PCIe RC0 + `qupv3_se6_4uart@998000`）、SDX55M 5G Modem（PCIe RC2 + MHI `0x0306`）、双 TFA9874 + WCD938x + FSA4480 音频链、NXP SN100T NFC（`i2c@984000`）、AW8697 线性马达、Android Boot v2 96 MiB 封顶约束。
- **二分支差异（由 DT compatible / 模块队列自动分流）：**
  - **2S 65W 分支（Find X3 / 8T / 9R）：** `BQ28Z610 + DA9313 + MP2650 + RK826`；
  - **1S 30W 分支（OnePlus 8 / 8 Pro）：** `BQ27541/27411 + PM8150B SMB5 + STM8S`；
  - **触控分支：** `Synaptics S3908`（FX3/8T/9R） vs `Samsung S6SY771/S6SY791`（8 / 8 Pro）；
  - **三段式开关：** OnePlus 全系（4 款）共有 `tri_state_key` 双霍尔，Find X3 无；
  - **无线充 & 特殊外设：** 仅 Find X3（SP6001/NU1619）与 8 Pro（P9415/BQ25970 + Pixelworks Iris5 + VL53L1）存在独立外设。

---

## 2. 三层抽象架构设计（SoC Common / OPLUS SM8250 Common / Board Overlay）

### 2.1 目录与仓库分层结构

用清晰的三层目录取代当前零散在 `fx3_device_analysis/review-*` 下的 `fx3_*` 产物与脚本，确保 **所有跨机型代码只维护一份单一事实源（SSOT）**：

```text
sm8250-515-platform/
├── sm8250-common/                        # [Layer 1: SoC Common — 100% 平台通用]
│   ├── kernel/
│   │   ├── defconfig.sm8250_515          # 唯一统一核心 Image 配置（含严格 CFI + ThinLTO）
│   │   ├── ksu.fragment                  # 可选 KernelSU 配置片段
│   │   └── patches/                      # 极少量核心 Image 补丁（若需要）
│   ├── modules/                          # 平台级 .ko 源码/构建配方（对照唯一 vmlinux.symvers）
│   │   ├── core-boot/                    # spmi, gcc-sm8250, pinctrl-kona, arm_smmu, ufs_qcom, qnoc-kona, dwc3-msm, qcom-cpufreq-hw, sched-walt
│   │   ├── display-gpu/                  # dispcc, gpucc, mdss-pll, msm_drm, msm_kgsl
│   │   ├── dsp-ipc/                      # smem, qcom_glink*, qrtr*, qcom_q6v5_pas, frpc-adsprpc, qcom_apr, sensors_ssc
│   │   ├── wlan-bt/                      # pci-msm-drv, cnss2, qca_cld3_wlan, btpower, msm_geni_serial (DT 驱动 FIFO)
│   │   ├── modem-sdx55m/                 # qcom_esoc (allow_panic=N), msm_subsys_shim, mhi(msm-host), mhi_cntrl_qcom(0x0306), mhi_dev_uci
│   │   └── audio-qcom/                   # q6_dlkm, bolero_cdc, va_macro (VA_mic_clk), wcd938x, machine_dlkm
│   └── dt-rules/
│       ├── gcc-kona-to-sm8250-map.json   # 从 4.19/5.15 头文件自动生成的 GCC Clock ID 映射表
│       └── sm8250-common-rules.yaml      # 4.19 -> 5.15 声明式通用 DT 迁移规则集
│
├── oplus-sm8250/                         # [Layer 2: OPLUS/OnePlus SM8250 共享定制层]
│   ├── modules/
│   │   ├── boot-meta/                    # oplus_project, oplusboot, boot_mode, device_info, oplus_mdmrst
│   │   ├── dfr/                          # oplus_kmsg_wb (自动发现分区), qcom_pmicwd, qcom_pmic_monitor, oplus_phoenix
│   │   ├── charger/
│   │   │   ├── gauge_bridge/             # oplus_bq_gauge_bridge.ko (由 DT 自动区分 BQ28Z610 2S vs BQ27541 1S)
│   │   │   ├── wired-2s/                 # oplus_mp2650, oplus_rk826, oplus_da9313 (FX3/8T/9R)
│   │   │   ├── wired-1s/                 # oplus_smb5_ext, oplus_stm8s (OP8/OP8Pro)
│   │   │   └── wireless/                 # oplus_nu1619_sp6001 (FX3), op_p9415_bq25970 (OP8Pro)
│   │   ├── input-bio/
│   │   │   ├── touch/                    # oplus_bsp_tp_comon + syna_tcm_oncell (S3908) + sec_s6sy7xx (S6SY771/791)
│   │   │   ├── fingerprint/              # oplus_fp_common + goodix_optical_fp (-DFINGERPRINT_GKI_DISABLE)
│   │   │   ├── haptics/                  # aw8697, haptic_feedback
│   │   │   └── tri-state-key/            # oplus_tri_state_key, hall_ist8801, hall_mxm1120 (OnePlus 4 机共用)
│   │   ├── audio-oplus/                  # audio_extend_dlkm, tfa98xx_v6_dlkm
│   │   ├── sensor-oplus/                 # oplus_sensor (SMEM_SENSOR 130)
│   │   ├── nfc-nxp/                      # nq_nci_sn100t (qcom,nq-nci)
│   │   └── mm-sched/                     # oplus_hans, zsmalloc, zram
│   └── init/
│       ├── sm8250-init.sh                # 通用 late-init 脚本（取代 fx3-persist.sh，读取 /etc/sm8250/board.conf）
│       ├── modules.early.common          # 全部机型必装的一阶段 ramdisk 模块清单
│       └── modules.late.common           # 全部机型通用二阶段模块清单（WiFi/BT/NFC/FP/Modem）
│
├── boards/                               # [Layer 3: Board Overlay — 仅保留纯板级差异]
│   ├── findx3/                           # Project 20061 (PEDM00, A-only)
│   │   ├── board.conf                    # 分区/槽位/充电拓扑/触控/黑盒分区/WiFi INI 策略声明
│   │   ├── dt-overlay.dts                # 仅放 20061 特有修复（如音量键 pinctrl / SP6001）
│   │   ├── modules.board.list            # 仅声明增量模块（mp2650/rk826/nu1619/syna_s3908）
│   │   ├── firmware/                     # 板级固件（如 tfa98xx.cnt 若 vendor 路径未就绪）
│   │   └── stock-inputs.lock.json        # 原厂 boot.img / dtbo.img SHA-256 锁定清单
│   ├── kebab/                            # Project 19805 (OnePlus 8T, A/B)
│   ├── lemonades/                        # Project 20828 (OnePlus 9R, A/B)
│   ├── instantnoodle/                    # Project 19821 (OnePlus 8, A/B)
│   └── instantnoodlep/                   # Project 19811 (OnePlus 8 Pro, A/B)
│
└── tools/
    ├── dt-migrate-sm8250.py              # 通用 4.19 Stock DTB -> 5.15 DTB 自动化迁移器
    ├── pack-sm8250.py                    # 统一多机型 boot.img 打包器 + 8 门禁离线验证器
    └── abi-check.py                      # 统一 Modversions CRC + Strict CFI (`__cfi_check`) 验证器
```

### 2.2 「单 `Image` + 共享 `.ko` 队列」覆盖 5 机型的运行机制

1. **严格单一 `Image` 与单一 `vmlinux.symvers`：**
   - 5 款手机全部基于 SM8250 ARM64，使用**完全相同的 `Image`（SHA-256 一致）** 与 **完全相同的 `clang-r450784e` + `LLVM=1` + `CONFIG_CFI_CLANG=y` + `CONFIG_LTO_CLANG_THIN=y` 构建上下文**。
   - 所有跨机型共享模块（~135 个 `.ko`）只需编译一次，经 `abi-check.py` 校验 `mism=0 miss=0 cfi_check=yes` 后进入统一制品库 `out/shared-mods/`；任何机型打包时只做**声明式挑选**，杜绝不同机型间重复编译或 ABI 漂移。
2. **96 MiB `boot` 分区容量预算分配（所有 5 机型均为 `100,663,296` B 上限）：**
   - **Boot-critical Early Cohort（驻留 ramdisk `/lib/modules/5.15/`）：** SPMI/RPMh/GCC/TLMM/SMMU/UFS/USB/Display/GPU/ADSP/SLPI/Audio/Haptics/Gauge/ZRAM/TSENS/`oplus_kmsg_wb`（约 ~35–40 MiB 压缩后，与 `Image` 合计控制在 ~96–99 MiB 内，保留 ≥1 MiB 安全余量）。
   - **Late Cohort（驻留 `/data/local/tmp/sm8250-mods/` 或后续整合进 `/vendor/lib/modules/`）：** WiFi 队列（`pci-msm-drv`、`cfg80211`、`qrtr-mhi`、`cnss2`、`qca_cld3_wlan`）、BT（`msm_geni_serial`、`btpower`）、FP（`oplus_fp_common`、`goodix_optical_fp`）、NFC（`nq_nci_sn100t`）、SDX55M Modem 队列、快充/无线充模块、三段式霍尔模块。
   - **核心原则：** Late Cohort 仅按 `boards/<board>/modules.board.list` 推送对应机型的差异驱动（例如 `instantnoodle` 只推 `s6sy771` + `stm8s`，`kebab` 只推 `s3908` + `mp2650` + `rk826` + `tri_state_key`），**即便误推全量模块，也因内核 `of_match_table` 机制只绑定本机 DT 中 `status = "okay"` 的硬件，绝不误触发其他机型芯片！**

### 2.3 核心驱动 100% 板级无关（Board-Agnostic）化方案

| 模块 / 子系统 | 现状痛点（Find X3 原型） | 统一板级无关实现方案 |
|---|---|---|
| **`qcom-cpufreq-hw`** | 原厂 4.19 DT 写死 `qcom,cpufreq-hw-epss` 与 GCC `0xd1` | DT 迁移器统一转为 `qcom,cpufreq-epss` + `GPLL0=0`；EPSS 自动从硬件 LUT 读取 865（2.84 GHz）或 870（3.19 GHz）真实频点表，**零板级代码差异** |
| **`qcom_q6v5_pas`** | 4.19 为 `qcom,pil-tz-generic`；SLPI 缺 `glink-edge` | DT 迁移器统一转 `qcom,kona-{adsp,slpi,cdsp}-pas` 并注入 `glink-edge`；驱动按 DT `memory-region` 与 `qcom,firmware-name` 加载对应固件，5 机型 100% 通用 |
| **`msm_geni_serial`** | `fx3_bt_fifo_port()` 硬编码 `uport->mapbase == 0x998000` | 改为读取 DT 布尔属性 `of_property_read_bool(dev->of_node, "qcom,force-fifo-mode")`（兼保留 module param `force_fifo_hs=1` 应急开关）；保留 4.19 `TIOCPM*` (`0x544D..0x544F`) 兼容分支供全部 5 机型 4.19 时代 BT HAL 使用 |
| **`oplus_kmsg_wb`** | 硬编码只打开 `/dev/block/by-name/oplusreserve5` | 新增模块参数 `part_name` + 自动探测链：`oplusreserve5` → `kernel_log` → `reserve4`，按分区实际扇区大小自动计算 PHOENIX2.0 ring slot 数量，兼容 Find X3 与 OnePlus OOS GPT |
| **`zram` / `msm-tsens-driver`** | `fx3-persist.sh` 硬编码 `4294967296` (4 GiB) | `sm8250-init.sh` 按 `/proc/meminfo` `MemTotal` 的 50% 计算（上限 4 GiB，兼容 8 GB/12 GB 内存版本）；`msm-tsens-driver` 纯 DT 驱动，5 机型通用 |
| **`sensors_ssc` + `oplus_sensor`** | `sensors_ssc` 曾需容忍缺失 `qcom,rproc-handle` | DT 迁移器统一分配动态 phandle 并写入 `qcom,rproc-handle`；`oplus_sensor.ko` 从本机 DT `oplus,sensor-devinfo` 自动读取 `als-type`/`als-row-coe` 写入 `SMEM_SENSOR(130)`，5 机型 100% 通用 |
| **`oplus_fp_common` + `goodix_optical_fp`** | Find X3 使用 GPIO9 + L16，OnePlus 4 机使用 GPIO77 + TLMM125 | **零代码差异**：驱动完全通过 DT `oplus,fp_gpio_0`、`goodix,gpio_{irq,reset}`、`goodix,goodix_pwr`、`power_source_1` 与子节点 `chip-name` 驱动，自动输出 `G_OPTICAL_G3S` 或 `G_OPTICAL_19805_G6_*` |
| **`audio_extend_dlkm` + `tfa98xx_v6_dlkm` + `va_macro_dlkm`** | 5 机型均是双 TFA9874 `@0x34/@0x35` + WCD938x | 同一组严格 CFI 音频模块直接通吃 5 机型；`tfa98xx.cnt` 校准文件改为优先加载设备自身 `/odm/firmware/` 或 `/vendor/firmware/`，不再在共享 ramdisk 中硬塞 Find X3 校准文件 |
| **`cnss2` + `qca_cld3_wlan` + `pci-msm-drv`** | `fx3-persist.sh` 硬编码等待 `b0000000.qcom,cnss-qca6390` | 虽然 5 机型均是 QCA6390 @ `b0000000`，脚本改为通配匹配 `/sys/bus/platform/devices/*.qcom,cnss-*` 与 PCI class 探测；`WCNSS_qcom_cfg.ini` 叠加层由 `board.conf` 按需覆盖 `gSuspendMode=1` 等参数 |
| **充电与电量计栈** | `fx3-bq28z610-bms.ko` 绑定死 Find X3 名称与 GCC 寄存器 hack | 通用化为 `oplus_bq_gauge_bridge.ko`：由 DT 布尔属性 `qcom,batt_bq28z610` 自动区分 **2S（Find X3/8T/9R）** 与 **1S（OP8/8Pro）** 电压/容量缩放；彻底移除 raw GCC syscon 时钟 hack（由 DT 时钟修正解决）；快充 IC 靠各自 `compatible` 自动独立匹配 |

---

## 3. 当前 `fx3_*` 硬编码清理与去耦清单

以下逐项盘点当前 Find X3 `boot-19` 镜像、源码及打包脚本中的所有机型专属硬编码，并给出精确的通用替换方案：

| # | 现状硬编码项 / 路径 | 所在位置（实证） | 耦合风险 | 通用化替代方案 |
|---|---|---|---|---|
| 1 | `fx3-persist.sh` 脚本名与内部路径 `/data/local/tmp/fx3log`、`/dev/.fx3-persist.pid` | `boot19/work/explore/fx3-persist.sh:6`, `pack-integrated-probefix3.py:145` | 其他机型沿用 `fx3*` 路径造成运维混淆与多设备冲突 | 重命名为 `sm8250-init.sh`；日志目录改为 `/data/local/tmp/sm8250-log`，锁文件 `/dev/.sm8250-init.pid`，并读取 `/etc/sm8250/board.conf` |
| 2 | `/data/local/tmp/fx3mods` 与 `/lib/modules/5.15/fx3_override` | `boot19/FX3-PERSIST.diff:23,31`, `pack-boot19.py:208,216,265` | 强耦合 `fx3` 目录且依赖 `15-fingerprint_spi.ko` 这类历史数字前缀替换 hack | 改为 `/data/local/tmp/sm8250-mods` 与 `/lib/modules/5.15/override`；引入声明式 `modules.late.list` 按真实模块名顺序加载，消除数字前缀与 `case "$bn"` 特判 |
| 3 | `fx3_bt_fifo_port()` 检查 `uport->mapbase == 0x998000` 及 `"fx3-diag:"` 日志 | `bt/uart/msm_geni_serial.c:1105,1110,2277-2280,3855,4340` | 硬编码物理地址在未来变体或控制台/多串口场景不安全 | 替换为 `port->force_fifo = of_property_read_bool(dev->of_node, "qcom,force-fifo-mode")`，由 `dt-migrate-sm8250.py` 在 HS-UART 节点注入该属性；日志前缀改为 `geni-hs:` |
| 4 | `phandle = <0x642>` 写死在 SLPI 与 `qcom,msm-ssc-sensors` | `boot19/pack-boot19.py:85,87,178-180` | 不同机型原厂 DTB/DTBO 的最大 phandle 不同，写死 `0x642` 在 8T/8Pro 等机型极易发生 phandle 冲突导致 `fdtoverlay` 失败或误引用 | `dt-migrate-sm8250.py` 实现 `alloc_phandle(raw_tree, dtbo_tree)`，扫描 base DTB 与 stock DTBO 全量 phandle，动态分配 `max + 1` 并自动回填 `qcom,rproc-handle` |
| 5 | `fx3-bq28z610-bms.ko` 模块名与 `FX3_GCC_QUP2_VOTE_REG` 裸写 GCC 寄存器 | `review-charging-20261205/impl/gauge-ksu/fx3-bq28z610-bms.c:43-95`, `modules.load:44` | 名称绑定 Find X3；绕过 CCF 裸写 GCC 寄存器破坏电源管理引用计数，且未区分 1S/2S | 更名为 `oplus_bq_gauge_bridge.ko`；移除 `fx3_bms_enable_qupv3_2_se2_clocks()`（I²C `888000` 时钟已由 DT 迁移规则正确修复）；读 `of_property_read_bool(np, "qcom,batt_bq28z610")` 自动适配 2S/1S |
| 6 | `fx3e5d8_observer.ko`（早期 kretprobe 观测模块，位于 `modules.load` 第 1 行） | `boot19/work/explore/lib__modules__5.15__modules.load:1`, `cpio-names.txt:150` | Find X3 E5d8 阶段遗留调试模块，浪费启动时间与 ramdisk 空间 | **从通用生产 ramdisk 移除**；仅在 `pack-sm8250.py --debug-observer` 调试档按需打入通用版 `sm8250_kprobe_observer.ko` |
| 7 | `fx3-early-adb`、`fx3-drm-test`、`fx3-drm-test-e5d9-display`、`fx3-stage4-probe` | `boot19/work/explore/cpio-names.txt:73,95,149,151` | 历史 bring-up 阶段残留的静态二进制（单 `fx3-drm-test` 占 ~2.16 MiB），严重挤压 96 MiB 分区余量 | **彻底清理出默认 ramdisk**（可回收 >2.5 MiB 宝贵空间）；仅将通用 early-init 逻辑合并进 `sm8250-init.sh`，硬件探测工具改为按 `--diag` 参数可选打入 |
| 8 | `/dev/fx3-e5bq-watchdog.cancel` 与 `fx3_bringup` 唤醒锁名 | `boot19/work/explore/fx3-persist.sh:107-112`, `REPORT.md:30` | 命名与 Find X3 E5bq 实验绑定 | 重命名为 `/dev/sm8250-boot-wd.cancel` 与 `sm8250_bringup_hold`（且随 `qca_cld3_wlan` `s2idle` 修复后默认关闭该唤醒锁） |
| 9 | `pack-boot19.py` 硬编码基线镜像路径、SHA-256、`STOCK = F / 'dtbo/dtbo.0'`、`boot-integrated-19-bringup.img` | `boot19/pack-boot19.py:17-37,132` | 只能增量修补 Find X3 `boot-18`，无法从任意新机型的原厂 `boot.img` 从零装配 | 替换为 `tools/pack-sm8250.py --board <board>`，直接从 `boards/<board>/stock-inputs.lock.json` 指定的原厂 `boot.img`（提取原厂 ramdisk/fstab/cmdline/bootconfig/header 与 `dtb.0`）+ `dtbo.img` 从零可复现构建 |
| 10 | `fx3-persist.sh` 强制写入 `/sys/bus/platform/drivers/geni_se_qup/bind` 绕过 `qcom,qupv3-geni-se` 不匹配 | `boot19/work/explore/fx3-persist.sh:33-42` | 属于运行时 sysfs 补丁，存在竞态窗口（晚于 early-init 的设备探测） | 移入 `dt-migrate-sm8250.py` R05：直接将 `qcom,qupv3-geni-se` 改写为 `qcom,geni-se-qup`（或确认驱动 `of_match_table` 兼容），根除运行时手动 bind |
| 11 | `vendor/firmware/tfa98xx.cnt` 写死在共享 ramdisk 中 | `boot19/work/explore/cpio-names.txt:159` | 不同机型的扬声器腔体声学参数 `tfa98xx.cnt` 不同，不可跨机混用 | 从共享层移除；默认由 `firmware_class.path` 读设备自身 `/odm/firmware/` / `/vendor/firmware/`，若需 ramdisk 内置则从 `boards/<board>/firmware/tfa98xx.cnt` 读取 |
| 12 | `oplus.fstab` 与 A-only `fstab.qcom`、`bootconfig` footer 复用 | `boot19/work/explore/cpio-names.txt:4,65` | Find X3 为非 A/B，OnePlus 4 机全为 A/B；混用 `fstab`/`bootconfig` 会直接导致 first-stage mount 失败无法开机 | **硬性铁律**：每个机型的 ramdisk 骨架（`init.stock`、`fstab.qcom`、`oplus.fstab`、`avb/` 公钥、boot header、cmdline、bootconfig footer）**必须从该机型的原厂 `boot.img` 提取**，仅向其中注入通用的 `5.15` 内核模块与 `sm8250-init.sh` |

---

## 4. 统一 DT 自动化转换器（4.19 Stock DTB → 5.15 Generic Patch Rules）

### 4.1 核心设计原则：就地修补原厂 Base DTB，100% 保留 `__symbols__`

Find X3 实证（`DTS_STRATEGY.md`）表明：高通 SM8250 原厂 `dtbo.img`（含 80 个 fragment、依赖 ~187 个 `__fixups__` label）完全通过符号表 `__symbols__` 叠加到 `boot.img` 内的 `kona-v2.1` base DTB 上。若直接用上游 `sm8250.dtsi` 替换 base DTB，187 个符号几乎全部断链。

因此，`tools/dt-migrate-sm8250.py` 采用**确定性规则引擎，对目标机型原厂 `boot.img` 提取的 `dtb.0`（`kona-v2.1`）执行就地 AST/属性级迁移，并以 `dtc -@` 重新编译**，保证：
1. 原厂全部 `__symbols__` **零丢失、零破坏**；
2. 无需改动设备 `dtbo` 分区，即可让 ABL 或离线 `fdtoverlay` 将原厂 `dtbo.img` 无损叠加到迁移后的 5.15 base DTB 上；
3. 支持在全部 5 款 SM8250 机型（Find X3 / 8T / 9R / 8 / 8 Pro）上**零手工改写**一键生成 5.15 DTB。

### 4.2 10 大通用迁移规则规范（R01 – R10）

> 以下全部 10 条规则均基于 Find X3 原厂 `boot-dtb-split/dtb.0` 与实机验证 `boot-19` `final-raw.dts` 的全量 diff，以及 `sensors-fix/DT-REQUIRED-EDIT.dtsi` 和 `modem/SDX55M_BASEBAND_AUDIT.md` 实证提炼。

| 规则编号 | 作用节点匹配条件 | 4.19 原厂形态 → 5.15 目标形态 | 适用范围与自动化机制 |
|---|---|---|---|
| **R01：GCC 控制器与全树 Clock ID 自动重映射** | `/soc/qcom,gcc@100000` 及全树所有引用 `&gcc` phandle 的 `clocks` 属性 | 1. `compatible`: `"qcom,gcc-kona"` → `"qcom,gcc-sm8250"`；补齐 `clocks`/`clock-names`（`bi_tcxo`, `bi_tcxo_ao`, `sleep_clk`, `usb3_phy_wrapper_gcc_usb30_pipe_clk`）并注入 `/soc/clocks/usb3-phy-wrapper-gcc-usb30-pipe-clk` 节点。<br>2. **查表重映射全树所有 `<&gcc_phandle old_id>` → `<&gcc_phandle new_id>`**：映射表由 4.19 `include/dt-bindings/clock/qcom,gcc-kona.h` 与 5.15 `include/dt-bindings/clock/qcom,gcc-sm8250.h` 按宏名自动对齐生成（覆盖 `cpufreq 0xd1→0x00`、全部 18 路 GENI I²C/UART `-1` 偏移如 `0x64/0x84/0x85→0x63/0x83/0x84`、PCIe RC0/RC2 11 路时钟、UFS、USB、GPU/GMU、DispCC、MDSS、SMMU TBU `0x03→0x04`） | **5 机型 100% 通用**；按符号宏名自动生成 JSON 映射表，杜绝手工算错偏移 |
| **R02：CPUFreq-HW / EPSS** | `/soc/qcom,cpufreq-hw`（匹配 `compatible = "qcom,cpufreq-hw-epss"`） | `compatible` → `"qcom,cpufreq-epss"`；`clocks` 第二项经 R01 自动由 `<&gcc 0xd1>` 转为 `<&gcc 0x00>`（`GPLL0`）；保留 3 组 `reg` 与 CPU `qcom,freq-domain` | **5 机型通用**（自动兼容 SM8250 2.84 GHz 与 SM8250-AC 3.19 GHz 硬件 LUT） |
| **R03：ADSP / SLPI / CDSP Remoteproc PAS** | 匹配 `compatible = "qcom,pil-tz-generic"` 且 `qcom,firmware-name` ∈ `{"adsp","slpi","cdsp"}` | 1. `compatible` → `"qcom,kona-{adsp,slpi,cdsp}-pas"`。<br>2. `interrupt-names`: `"qcom,wdog\0qcom,err-fatal\0qcom,proxy-unvote\0qcom,err-ready\0qcom,stop-ack"` → `"wdog\0fatal\0handover\0ready\0stop-ack"`。<br>3. `qcom,smem-state-names`: `"qcom,force-stop"` → `"stop"`；删除 `mboxes`、`mbox-names`、`qcom,signal-aop`。<br>4. 补齐 `reg-names` 与 `vdd_{cx,mx}-uV-uA`（直接从已有 `qcom,vdd_*-uV-uA` 复制数值）。<br>5. 为 SLPI 节点**动态分配不冲突 phandle**（见 4.3），并写入 `/soc/qcom,msm-ssc-sensors` 的 `qcom,rproc-handle = <&slpi_phandle>` | **5 机型通用**；彻底消除 `phandle = <0x642>` 硬编码 |
| **R04：SLPI/CDSP `glink-edge` 子节点注入 & ADSP APRv2** | 1. SLPI (`/soc/qcom,ssc@5c00000`) & CDSP (`/soc/qcom,turing@8300000`)<br>2. `/soc/qcom,glink/adsp` | 1. 从原厂 `/soc/qcom,glink/dsps` 自动读取 `ipcc_mproc` phandle 与 mailbox/irq tuple，在 SLPI 节点下注入 `glink-edge` 子节点（含 `qcom,remote-pid=<3>`, `label="slpi"`, `qcom,glink-label="dsps"`, `qcom,slpi_qrtr` `IPCRTR` `net-id=<2>`, `qcom,msm_fastrpc_rpmsg`, `qcom,slpi_glink_ssr`），解决 boot-19 `No Sensors on the device` 根因；同理为 CDSP 注入 `glink-edge`。<br>2. `/soc/qcom,glink/adsp` 改 `label = "lpass"`，其下 `qcom,apr_tal_rpmsg` 补齐 `compatible = "qcom,apr-v2"`、`qcom,apr-domain = <0x04>` 与 `apr-service@3..d` | **5 机型通用**；所有 `ipcc_mproc` phandle 均动态从原厂树读取 |
| **R05：GENI I²C `fw_devlink` 解阻 + QUP Wrapper + BT UART FIFO** | 1. 所有 `compatible = "qcom,i2c-geni"` 节点<br>2. 所有 `compatible = "qcom,qupv3-geni-se"`<br>3. 所有 `compatible = "qcom,msm-geni-serial-hs"` | 1. **自动扫描全树**（包含 base DTB 与合并 `dtbo` 后为 `ok/okay` 的所有 I²C SE，如 8T/8Pro/9R 额外启用的 `qupv3_se2_i2c`），删除指向 `qcom,gpi-dma` 的 `dmas` 与 `dma-names`，消除 `fw_devlink` 永久挂起。<br>2. 将 `qcom,qupv3-geni-se` 统一加/改为 `"qcom,geni-se-qup"`，彻底消除脚本手动 sysfs `bind`。<br>3. 在蓝牙高速串口节点（`qcom,msm-geni-serial-hs`，5 机型均为 `998000`）注入 `qcom,force-fifo-mode;`，驱动不再硬编码 `0x998000` | **5 机型通用**；对不同机型启用的任意 I²C SE 自动生效 |
| **R06：PCIe Host Bridge + CNSS2 WiFi + 可选 MHI ICC** | 1. `/soc/qcom,pcie@1c00000` & `1c10000`<br>2. `/soc/qcom,cnss-qca6390@b0000000`<br>3. `.../pcie2_rp/qcom,mhi@0` | 1. RC0 & RC2 注入 `device_type = "pci"; bus-range = <0x00 0x01>;`（时钟已由 R01 迁移）。<br>2. CNSS 节点注入 `qcom,wlan;` 与 `qcom,same-dt-multi-dev;`。<br>3. （启用 SDX55M Milestone A2 标志时）在 `qcom,mhi@0` 注入 `interconnects = <&aggre1_noc 49 &mc_virt 512>`、`interconnect-names`、`qcom,mhi-bus-bw-cfg` | **5 机型通用**（均是 QCA6390 RC0 + SDX55M RC2） |
| **R07：5.15 Interconnect (`qnoc-kona`) 拓扑注入** | `/soc` 根级及 UFS / USB / MDSS / KGSL / Apps-SMMU | 注入 6 个 Kona NoC 节点（`interconnect@{1500000,1620000,16e0000,1740000,2,9100000}`，动态分配 phandle），并按 5.15 契约自动挂载 `interconnects`/`interconnect-names` 与 BW 表至 `ufshc@1d84000`、`ssusb@a600000`、`qcom,mdss_mdp@ae00000`、`qcom,kgsl-3d0@3d00000`、`apps-smmu@15000000` | **5 机型通用** |
| **R08：核心 SoC 契约修复（SCM/PDC/TLMM/SMMU/RSC/WCD）** | 固定 SoC 节点 + `wcd938x_reset_{active,sleep}` | 注入 `/firmware/qcom_scm`、`/soc/dma_dev`；`interrupt-controller@b220000` 增 `"qcom,pdc"`；`pinctrl@f000000` 增 `gpio-reserved-ranges = <0x1c 0x04 0x28 0x04>`；`wcd938x_reset_{active,sleep}/mux` 改 `"func2"` → `"gpio"`；SMMU TBU 补 `qcom,iova-width` (`0x20`/`0x24`/`0x31`)；`rsc@18200000`/`af20000` 补 `qcom,drv-count` | **5 机型通用** |
| **R09：USB QMP PHY & Display/GPU 5.15 契约** | `ssphy@88e8000`, `dwc3@a600000`, `mdss_mdp@ae00000`, `dispcc`, `gpucc`, `kgsl-3d0`, `gmu` | 1. `ssphy@88e8000` 自动将 4.19 3-cell `qcom,qmp-phy-init-seq` (`<reg val delay>`) 压为 5.15 2-cell (`<reg val>`)，修正 `reg-offset`；`dwc3` `dr_mode` `"drd"` → `"otg"`。<br>2. `mdss_mdp` 改 `qcom,sde-ubwc-version = <0x40000000>`；`smmu_sde_unsec_cb` 补 `qcom,mdp-only-splash-memory`；`dispcc`/`gpucc` 补齐父时钟。<br>3. `kgsl-3d0`/`gmu` 补 `zap-shader`、`gmu` `iommus`、清理 `acd-level`/`nvmem-cells` | **5 机型通用**（纯 SoC 级属性） |
| **R10：板级增量 Overlay 钩子** | `boards/<board>/dt-overlay.dts` | 在 R01–R09 之后通过 `fdtoverlay` 施加板级专属修正（如 Find X3 PM8150 GPIO6/7 音量键 pinctrl、8 Pro 首启阶段临时 `status = "disabled"` 屏蔽 Iris5/P9415 隔离风险） | **按机型隔离**，保持核心规则零污染 |

### 4.3 动态 Phandle 分配器与 8 门禁离线自动校验

1. **动态 Phandle 分配器（取代 `0x642` 硬编码）：**
   ```python
   def alloc_phandles(raw_tree: dict, dtbo_tree: dict, count: int) -> list[int]:
       used = set()
       for tree in (raw_tree, dtbo_tree):
           for props in tree.values():
               for k in ("phandle", "linux,phandle"):
                   if k in props:
                       used.add(int(props[k].strip("<>"), 16))
       base = max(used, default=0x100) + 1
       return [base + i for i in range(count)]
   ```
   扫描范围**同时覆盖 base DTB 与该机型的原厂 `dtbo.img`**，确保新分配给 SLPI PAS、NoC interconnect、`usb3-pipe-clk` 等节点的 phandle 在 `fdtoverlay` 合并前后**绝对零冲突**。

2. **统一 8 门禁离线校验（`pack-sm8250.py` 内置，全部 PASS 才落盘镜像）：**
   - `raw_dt`：迁移后 Raw DTB 相对基线的全量 diff **严格等于** R01–R10 规则产生的预期集合（零意外改动）且 `dtc -s` 无警告反编译；
   - `effective_dt`：使用目标机型原厂 `dtbo.N` 执行 `fdtoverlay` 后，有效 DT 的 diff 与预期集合一致，**且 `__symbols__` 零丢失、phandle 零冲突**；
   - `cpio`：原厂 ramdisk 骨架（`init.stock`、`fstab.qcom`、`avb/` 等）字节级不变，仅新增/更新白名单模块与 `sm8250-init.sh`，无 inode 冲突；
   - `bootconfig_footer`：校验和与尾部 `#BOOTCONFIG\n` 保持有效（若原厂无 bootconfig 如旧 OOS 11 则自动跳过）；
   - `sh_n`：`sm8250-init.sh` 及 `board.conf` 通过 `sh -n` 静态语法检查；
   - `kernel_sha`：统一 `Image` SHA-256 严格匹配锁定的内核制品；
   - `module_crc_cfi`：每个打包与推送的 `.ko` 经 `modprobe --dump-modversions` + `llvm-readelf --symbols` 核验 `mism=0 miss=0` 且含 `__cfi_check`；
   - `size`：最终镜像 `<= 100,663,296` B（96 MiB）且打印精确 headroom 字节数。

---

## 5. 一加 8T (`kebab`) 优先快速移植实战手册（Step-by-Step Playbook）

### 5.1 为什么 OnePlus 8T (`kebab` / `19805`) 是 Find X3 之后最快的首选目标

对比第 1 节硬件矩阵，**OnePlus 8T 与 Find X3 的硬件重合度高达 ~92%，且反而省去了 Find X3 最复杂的 3 个外设**：
- **完全同构的核心链路：** 同一 SM8250 平台、同一 2S 双电芯 65W 快充链（`BQ28Z610 + DA9313 + MP2650 + RK826`）、同一 `Synaptics S3908`（`@0x4B`）触控芯片、同一双 `TFA9874` + `WCD938x` + `FSA4480` 音频链、同一 `QCA6390` WiFi/BT（`1c00000` + `998000`）、同一 `SDX55M` 基带（`1c10000`）、同一 `SN100T` NFC（`984000`）、同一 `AW8697` 马达。
- **比 Find X3 更简单：** 无无线充（无 SP6001/NU1619）、屏幕为 1080p 直屏 `AMB655X`（非 2K LTPO E4 S6E3HC3）、**且具备天然 A/B 双槽位（`boot_a`/`boot_b`）与 `fastboot boot` 零风险回退能力**！

### 5.2 `kebab` 移植必须优先处理的 6 项板级差异

1. **A/B 槽位与原厂 Ramdisk 骨架：**
   - `kebab` 为 A/B 分区（`sde11=boot_a` 96 MiB、`sde35=boot_b` 96 MiB、`sde17=dtbo_a` 24 MiB、`sde41=dtbo_b` 24 MiB）。
   - **严禁复用 Find X3 的 A-only `fstab.qcom`/`oplus.fstab`！** 必须从当前运行在 `kebab` 上的原厂 ROM（ColorOS 13/14 或 OxygenOS 13/14）提取本机 `boot_<slot>.img` 作为 ramdisk、cmdline 与 header 基线。
2. **崩溃黑盒日志分区（`oplus_kmsg_wb`）：**
   - 核验 `kebab` 实机 `/dev/block/by-name/`：原厂 OOS GPT（`armbian-oneplus-kebab/reference/stock-partition-tables.txt`）有 `kernel_log`（33.2 MB）和 `reserve1..4`，**没有 `oplusreserve5`**；部分国行 ColorOS 升级包可能有 `oplusreserve5`。
   - 在 `boards/kebab/board.conf` 中配置 `KMSG_WB_PART=auto`（优先 `oplusreserve5`，回退 `kernel_log`），确保首次启动即具备无串口黑盒取证能力。
3. **屏幕面板 `AMB655X`（`1080×2400 60/120Hz DSC CMD`）：**
   - `msm_drm.ko`（基于 `display-drivers`）需核验是否包含 `AMB655X` 的 DCS 背光/刷新率命令与 OPLUS HBM 节点；若首启遇到黑屏，可临时保留 bootloader framebuffer 路径并用 `oplus_kmsg_wb` 抓 `msm_drm` 日志定位（切忌像 mainline 那样单独开启 `dispcc`）。
4. **屏下指纹 `Goodix G5/G6`：**
   - 与 Find X3（GPIO9 + LDO L16）不同，`kebab` 使用 `oplus,fp_gpio_0 = <&tlmm 77 0x0>` 与 `goodix,goodix_pwr = <&tlmm 125 0x0>`，`/proc/fp_id` 输出 `G_OPTICAL_19805_G6_7` 或 `G_OPTICAL_19805_G6_3`。
   - `oplus_fp_common.ko` + `goodix_optical_fp.ko` 无需改代码，只需在 `goodix_optical_fp` 中核实 `vendor-chip` 枚举覆盖 G5/G6，并在 ueventd/init 保证 `/dev/goodix_fp` 权限早于 `fps_hal` 启动。
5. **三段式静音滑块（Alert Slider）与额外 I²C 总线 `qupv3_se2_i2c`：**
   - `kebab` 启用了 Find X3 未用的 `qupv3_se2_i2c`（挂载双霍尔传感器 `ist8801`/`mxm1120`）。`dt-migrate-sm8250.py` R05 会自动剥离其 GPI DMA 防止 `fw_devlink` 阻塞；从 `oneplus11_a16` 移植通用 `oplus_tri_state_key.ko` 作为 OnePlus 4 机共享模块。
6. **相机 `PM8008` 与传感器校准：**
   - `kebab` 含 `pm8008.dtsi` 相机辅助 PMIC（需在后续相机阶段编入 `pm8008` 驱动）及 `kona-19805-sensor.dtsi`（`als-type=2`, `als-row-coe=466`，直接由已编译的通用 `oplus_sensor.ko` 读取写入 `SMEM_SENSOR(130)`）。

### 5.3 `kebab` 分步移植实操流程（Step-by-Step Playbook）

#### Phase 0：只读基线提取与安全备份（零写操作）
1. 在目标 `kebab` 确认当前 ROM 版本（ColorOS / OxygenOS Android 版本与安全补丁日期）与当前活跃槽位（`getprop ro.boot.slot_suffix`，记为 `_a` 或 `_b`）。
2. 提取并锁定原厂制品到主机 `boards/kebab/stock/`：
   - 备份当前槽位 `boot_<slot>.img`（96 MiB）、`dtbo_<slot>.img`（24 MiB）、`vbmeta_<slot>.img`、`vbmeta_system_<slot>.img` 并生成 `SHA256SUMS`（写入 `boards/kebab/stock-inputs.lock.json`）。
   - 记录基线 `getprop`、`/dev/block/by-name/` 分区列表（确认 `oplusreserve5` vs `kernel_log`）、原厂 `dmesg`（重点核对实际选中的 `androidboot.dtb_idx` 与 `dtbo` entry 编号，以及 `/odm/etc/wifi/WCNSS_qcom_cfg.ini`）。
   - 核验 **已测回退路径**：确认未动用另一槽位，且原厂 `boot_<slot>.img` 完整保存在主机。

#### Phase 1：自动化 DT 迁移与离线 8 门禁打包
1. 编写极简 `boards/kebab/board.conf`（声明 `BOARD=kebab`、`PROJECT_ID=19805`、`AB_SLOTS=1`、`CHG_TOPOLOGY=2s_mp2650_rk826`、`TOUCH_IC=syna_s3908`、`HAS_TRI_STATE_KEY=1`、`KMSG_WB_PART=auto`）。
2. 运行统一 DT 迁移器：
   ```sh
   python3 tools/dt-migrate-sm8250.py \
     --board kebab \
     --stock-boot boards/kebab/stock/boot_a.img \
     --stock-dtbo boards/kebab/stock/dtbo_a.img \
     --out out/kebab/dtb/
   ```
   自动检查生成的 `DT-RAW.diff` 与 `DT-EFFECTIVE.diff`，重点确认：
   - `qcom,cpufreq-epss` + `GPLL0=0`；
   - `ADSP` / `SLPI` / `CDSP` PAS + `SLPI glink-edge` + 动态分配 `qcom,rproc-handle`；
   - 包括 `qupv3_se2_i2c` 在内的全部启用 I²C 总线 `dmas`/`dma-names` 均已剥离；
   - `qup_uart@998000` 已注入 `qcom,force-fifo-mode;`；
   - `fdtoverlay` 合并原厂 `dtbo_a.img` 返回 0 且 `__symbols__` 零丢失。
3. 运行统一打包与离线验证器（复用 Find X3 已验证的同一 `Image` 与共享 `.ko` 队列）：
   ```sh
   python3 tools/pack-sm8250.py \
     --board kebab \
     --kernel out/shared/Image \
     --shared-mods out/shared-mods/ \
     --out out/kebab/boot-sm8250-kebab-v1.img
   ```
   **强制门禁**：`out/kebab/validation.json` 必须 **8/8 门禁全绿**（尤其 `size <= 100,663,296`、`module_crc_cfi: PASS`、`effective_dt: PASS`），否则禁止上机。

#### Phase 2：首启安全试跑（仅 `fastboot boot`，不刷写分区）
1. 提前将 Late Cohort 模块推至设备 `/data/local/tmp/sm8250-mods/`（按 `boards/kebab/modules.board.list` 组装，且遵循 `s2idle` 规避项：预设 `WCNSS_qcom_cfg.ini` `gSuspendMode=1` 或首测开启 `sm8250_bringup_hold` 唤醒锁）。
2. 进入 bootloader，**首选临时引导**（重启即自动回到原厂 4.19 内核，零变砖风险）：
   ```sh
   fastboot boot out/kebab/boot-sm8250-kebab-v1.img
   ```
3. 若 ABL 因镜像大小或 cmdline 限制拒绝 `fastboot boot`，**仅在确认拥有 Orange Fox/TWRP 恢复路径且已备份原厂镜像的前提下**，将镜像写入**非活跃槽位**并单次切槽验证，失败可一键切回原活跃槽位。

#### Phase 3：分阶段实机验收清单（按依赖顺序）
- **Gate 1（核心启动 & 黑盒 & USB）：** `uname -r` = `5.15.197-*`，ADB 稳定不掉线，`oplus_kmsg_wb` 正常落盘，UFS/userdata/super 挂载正常，`sys.boot_completed=1`。
- **Gate 2（性能与热管理）：** `/sys/devices/system/cpu/cpufreq/policy{0,4,7}` 全亮（1.80 / 2.42 / 2.84 GHz `schedutil`），`/dev/block/zram0` swap 生效，`msm_tsens_driver` 在线。
- **Gate 3（显示 & 触控 & 马达 & 三段式）：** `AMB655X` 亮屏、背光可调、60/120 Hz 切换正常，`S3908` 触控响应，`AW8697` 震动正常，`tri_state_key` 拨动触发模式切换。
- **Gate 4（音频 & WiFi & BT）：** `tfa98xx_v6_dlkm=2`、`audio_extend_dlkm=1`、扬声器与麦克风（`VA_mic_clk`）正常；`wlan0` 联网且验证 `s2idle` 休眠不死机；BT 开关正常（`/dev/ttyHS0` FIFO 模式权限自动就位）。
- **Gate 5（传感器 & 指纹 & NFC & 充电 & 基带）：** SLPI `remoteproc` `running` + `glink-edge` `IPCRTR` 在线 + `dumpsys sensorservice` 非空；`/proc/fp_id` 识别 `G6` 且 HAL 不崩溃；`SN100T` NFC 服务上线；`BQ28Z610` 电量准确（随后按 `FAST_CHARGE_AUDIT.md` 阶段式开启 MP2650/RK826）；最后接入 SDX55M ESOC + MHI 队列打通 5G 基带。

---

### 5.4 其余 3 款 SM8250 机型递进移植路线（按难度由易到难）

| 顺位 | 机型 | 相对前一机型的唯一增量工作 | 预期风险点与规避策略 |
|---|---|---|---|
| **#2** | **OnePlus 9R** (`lemonades` / `20828`) | 几乎是 `kebab` 的「克隆版」（实测 `19805` 与 `20828` `kona-mtp.dtsi` 仅差异 454 行，同 `AMB655X` 120Hz 屏、同 2S `MP2650+RK826+BQ28Z610`、同 `PM8008`、同 `G5/G6` 指纹）。增量仅为：① 核验 `SM8250-AC` 3.19 GHz `policy7` 频点与温控；② 补齐二供触控 `S6SY791`（若单机装配）；③ `kona-20828-sensor.dtsi`（`als-type=3`, `als-row-coe=116`）自动由 `oplus_sensor.ko` 读取 | 风险极低；可直接复用 `kebab` 95% 的 `board.conf` 与验证流程 |
| **#3** | **OnePlus 8** (`instantnoodle` / `19821`) | 切入 **1S 单电芯 + 三星触控**分支：① `oplus_bq_gauge_bridge.ko` 按 DT 自动走 1S（`BQ27541/27411`）分支，改用 `PM8150B SMB5` 主充 + 移植 `oplus_stm8s`（Warp 30T，不加载 MP2650/RK826/DA9313）；② 向共享触控队列合入 `oplus_bsp_tp_sec_common` + `sec_s6sy771` 驱动（`@0x48`）；③ 适配 `AMB655UV01` 90Hz 曲面屏；无 `PM8008`、无无线充 | 中等风险：三星触控 `S6SY771` 固件路径与 FOD 触摸事件联动需重点核验；1S SMB5 充电反比 2S 更贴近高通原生 `qpnp-smb5-main.ko`，基础 5V/9V 更容易先打通 |
| **#4** | **OnePlus 8 Pro** (`instantnoodlep` / `19811`) | 复用 OP8 的 1S `SMB5+STM8S` 与三星触控架构（升级为 `S6SY791`），额外攻克 **3 项独有外设**：① **Pixelworks Iris5** 显示协处理器（首启先通过 `boards/instantnoodlep/dt-overlay.dts` 走直通/旁路模式点亮 `AMS678UW01` 1440×3168 120Hz，再独立移植 Iris5 驱动）；② **30W 无线充**（`IDT P9415 @ 0x3b` + `TI BQ25970 @ 0x66`，独立阶段启用）；③ **4×OIS + `VL53L1` 激光对焦** + `PM8008` | 风险最高：**严守本地安全规则——核心 `Image` 保持 `CONFIG_LRU_GEN`（MGLRU）关闭**（一加 8 Pro 曾发生 MGLRU 崩溃）；严格先禁用 Iris5 与无线充打通基础系统，再逐一解禁外设 |

---

## 6. 架构落地实施优先级（执行路线建议）

1. **P0（先收尾 Find X3 的两个平台级共性修补）：**
   - 将 `sensors-fix/DT-REQUIRED-EDIT.dtsi` 的 SLPI `glink-edge` + `oplus_sensor.ko` 与 `suspend-fp-fix/` 的 `qca_cld3_wlan` `s2idle` / FP HAL 修复合入 Find X3 `boot-20` 并实机闭环——这两项修复**直接 100% 惠及全部 5 款 SM8250 机型**。
2. **P1（落盘解耦工具链）：**
   - 落地 `tools/dt-migrate-sm8250.py`（实现 R01–R10 + 动态 phandle 分配器）与 `tools/pack-sm8250.py`，用 Find X3 原厂 `stock-boot-sde11.img` + `dtbo.0` 跑通「从零一键生成与 `boot-20` 等价镜像且 8/8 门禁 PASS」作为回归黄金基准；
   - 清理 `msm_geni_serial.c` 的 `fx3_bt_fifo_port()`、`fx3-bq28z610-bms.c` 的裸 GCC hack 以及 `fx3-persist.sh` 的硬编码，切换至 `sm8250-init.sh` + `boards/findx3/board.conf`。
3. **P2（启动 OnePlus 8T `kebab` 移植）：**
   - 按第 5.3 节手册提取 `kebab` 原厂 `boot`/`dtbo`，零改核心 `Image` 直接生成 `boot-sm8250-kebab-v1.img`，经离线 8 门禁校验后通过 `fastboot boot` 首启验证。
4. **P3（横向复制至 9R → 8 → 8 Pro）：**
   - 依次补齐 `lemonades`（几乎零增量）→ `instantnoodle`（补三星触控 + STM8S 1S 快充）→ `instantnoodlep`（补 Iris5 + P9415/BQ25970 + VL53L1），最终形成完整的 **SM8250 5.15.197 统一多机型内核平台**。
