# Find X3 / SM8250 Linux 5.15 最小内核启动移植计划书

日期：2026-11-27  
状态：草案 v0.1，随实验进度更新  
范围：仅在独立实验树/实验分支中进行；不污染 `~/android_kernel_oneplus_sm8250` 当前 4.19 工作树。

---

## 1. 目标定义

### 1.1 第一阶段目标：最小内核启动

第一目标设备：OPPO Find X3，project `20061`，代号/设备属性中可见 `OP4E5D`、`PEDM00`。

第一阶段验收不追求 Android 完整启动，只要求：

1. bootloader 能加载新 kernel/DTB；
2. Linux 5.15 内核完成解压、入口、MMU/内存初始化；
3. CPU topology、GIC、timer、pinctrl、clock、RPMh 至少进入初始化；
4. 能通过以下至少一种方式获得可诊断证据：
   - earlycon/串口日志；
   - ramoops/pstore；
   - PMIC PON reset reason；
   - adb/USB gadget；
   - 可复现的 panic/reboot 行为；
5. 最好进入简单 initramfs 或 Android first-stage init。

### 1.2 非第一阶段目标

以下内容明确不放入第一刀：

- SurfaceFlinger/HWC；
- 完整 display panel 驱动；
- GPU/KGSL 图形功能；
- Modem；
- Camera；
- 完整充电/VOOC/无线充电；
- ColorOS 完整 vendor 服务；
- Wi-Fi/BT 完整功能。

---

## 2. 已验证事实

### 2.1 一加官方 SM8550 Android 16 源码树

源码树：`/home/bruce/kernel_build/oneplus11_a16`

按 OnePlus 官方 manifest、depth=1 同步完成。关键仓库：

- `kernel_platform/common`：Linux 5.15.197；
- `kernel_platform/msm-kernel`：Linux 5.15.197；
- root overlay：`kernel_platform/oplus`、vendor 模块、devicetree。

该树仍保留 SM8250/Kona 支持：

- `build.config.msm.kona`
- `modules.list.msm.kona`
- `arch/arm64/configs/vendor/kona_GKI.config`
- `drivers/pinctrl/qcom/pinctrl-kona.c`
- `drivers/pinctrl/qcom/pinctrl-sm8250.c`
- `drivers/clk/qcom/gcc-sm8250.c`
- `drivers/interconnect/qcom/kona.c`
- `drivers/interconnect/qcom/sm8250.c`
- `drivers/phy/qualcomm/phy-qcom-ufs-qmp-v4-kona.c`
- `sound/soc/qcom/sm8250.c`

### 2.2 实机 Find X3 当前状态

设备：`PEDM00 / OP4E5D`，Android 17 userspace，当前内核：

```text
Linux 4.19.325-perf+ #155 SMP PREEMPT
```

设备分区不是 `_a/_b` 后缀形式，实机分区名为：

```text
/dev/block/by-name/boot
/dev/block/by-name/dtbo
/dev/block/by-name/super
```

已提取资料位置：`/home/bruce/kernel_build/fx3_device_analysis/`

- `images/boot.img`
- `images/dtbo.img`
- `live/device-tree.tar`
- `live/cmdline.txt`
- `live/config.gz`
- `boot-unpack/boot-dtb.dts`
- `dtbo/dtbo.0.dts`
- `vendor_meta/`
- `extracted-nodes/`

### 2.3 实机 boot 结构

`boot.img` 解包结果：

```text
boot image header version: 2
kernel load address: 0x00008000
ramdisk load address: 0x01000000
dtb address: 0x0000000001f00000
dtb size: 1594993
os version: 12.0.0
```

因此第一版打包策略不能照搬 OnePlus 11/SM8550 的 boot header v4。实验 boot 镜像应优先保持：

- boot header v2；
- 原 ramdisk；
- 原 dtbo；
- 原 bootloader cmdline；
- 只替换 kernel 与必要 DTB。

### 2.4 实机关键 cmdline

实机 bootloader cmdline 中关键参数：

```text
console=ttyMSM0,115200n8
earlycon=msm_geni_serial,0xa90000
androidboot.hardware=qcom
androidboot.console=ttyMSM0
androidboot.usbcontroller=a600000.dwc3
androidboot.bootdevice=1d84000.ufshc
androidboot.fstab_suffix=default
androidboot.boot_devices=soc/1d84000.ufshc
androidboot.prjname=20061
androidboot.platform_name=SM8250
androidboot.dtbo_idx=0
androidboot.dtb_idx=0
msm_drm.dsi_display0=qcom,mdss_dsi_oplus20061_samsung_1440_3216_dsc_cmd_dvt_id07:
printk.disable_uart=1
```

5.15 上游式 earlycon 可能使用 `qcom_geni` 而不是 `msm_geni_serial`，这是明确的适配点。

### 2.5 实机 live DT / dtbo 事实

1. boot 内置 DTB 根：
   ```text
   model = "Qualcomm Technologies, Inc. kona v2.1 SoC"
   compatible = "qcom,kona"
   qcom,msm-id = <0x164 0x20001>
   oplus,dtsi_no = <0x4e5d>  # 20061
   ```

2. `dtbo.img` 只有一个 overlay entry，`dtbo_idx=0`，其 `oplus,dtsi_no` 也是 `0x4e5d`。

3. Find X3 的真实面板节点位于 dtbo，而非 boot 内置 DTB：
   ```text
   qcom,mdss_dsi_oplus20061_samsung_1440_3216_dsc_cmd_dvt_id07
   ```

4. 实机核心地址：
   ```text
   UART earlycon: 0xa90000
   UFS controller: 0x1d84000
   UFS PHY: 0x1d87000
   USB controller: 0xa600000
   ramoops: 0xb0000000 size 0x400000
   ```

### 2.6 4.19 downstream DTS 与 5.15 upstream-style DTS 的结构差异

Find X3 4.19 boot DTB 使用 downstream 风格：

```text
qcom,qup_uart@a90000
qcom,ufshc
qcom,dwc-usb3-msm
pinctrl@f000000
```

SM8550 树中的 5.15 `sm8250.dtsi` 使用更接近 upstream 的风格：

```text
serial@a90000
qcom,sm8250-ufshc
qcom,sm8250-dwc3
pinctrl@f100000 west/south/north
```

因此不能机械复制 4.19 DTS 节点，必须做“硬件事实 → 5.15 upstream-style binding”的映射。

---

## 3. kebab/8T 6.18 项目的定位

参考仓库：`/home/bruce/kernel_build/armbian-oneplus-kebab`

该项目是 Armbian/mainline Linux 硬件 bring-up，不是 Android 成功证明。它的价值：

1. SM8250/OnePlus 硬件初始化实机证据；
2. UFS、PMIC、UART、USB、QCA6390、display 的 upstream-style DTS 参考；
3. ABL 与 Linux DPU/DSI 寄存器差异的调试方法；
4. QCA6390 PMU power sequencing 补丁；
5. panel driver 生成和 DSC/PPS 初始化方法。

限制：

- Linux fbcon ≠ Android SurfaceFlinger；
- Adreno upstream DRM 初始化 ≠ KGSL/Android 图形栈；
- Armbian boot image 打包方式不等于 Find X3 Android boot；
- kebab 的 AMB655X 1080x2400 面板不能直接用于 Find X3 1440x3216 panel。

---

## 4. 总体技术路线

### 路线选择

采用三层来源：

1. **代码基座**：OnePlus SM8550 Android 16 Linux 5.15.197；
2. **upstream-style 硬件参考**：kebab 6.18/mainline DTS；
3. **Find X3 设备事实来源**：实机 boot/dtbo/live DT/vendor 与现有 4.19 下游树。

### 不采用的路线

第一阶段不直接采用：

- Linux 6.18 mainline 作为 Android 基座；
- Armbian boot image；
- OnePlus 11 SM8550 Kalama DTS；
- 纯 vendor-DLKM 启动方式；
- 完整 ColorOS vendor 启动作为第一验收。

---

## 5. 实施阶段

## Phase 0：编译系统验证

目的：确认 SM8550 5.15 树中的 Kona target 能否原样编译。

正在执行/验证的命令：

```bash
cd /home/bruce/kernel_build/oneplus11_a16/kernel_platform
OUT_DIR=out/kona \
DIST_DIR=out/kona/dist \
BUILD_CONFIG=msm-kernel/build.config.msm.kona \
VARIANT=gki \
./build/build.sh -j12
```

日志：`/home/bruce/kernel_build/kona515-build.log`

验收：

- `out/kona/gki_kernel/common` 能生成 GKI kernel；
- `out/kona/msm-kernel` 能生成 SM8250/Kona 模块与 DTB；
- 若失败，先修构建系统，不进入设备适配。

## Phase 1：实验分支与最小 DTS

在 `kernel_platform/msm-kernel` 建立实验分支，不触碰 `~/android_kernel_oneplus_sm8250`。

计划新增：

```text
arch/arm64/boot/dts/qcom/sm8250-oneplus-findx3.dts
```

初版来源：`sm8250-mtp.dts`，但做以下修改：

1. 修改 model/compatible：
   ```text
   model = "OPPO Find X3 (20061)"
   compatible = "oplus,findx3", "oneplus,op4e5d", "qcom,sm8250"
   ```
   具体 compatible 可随实验调整。
2. 保留/打开：
   - `uart12` (`0xa90000`)
   - `ufs_mem_hc`
   - `ufs_mem_phy`
   - `usb_1` / `usb_1_dwc3` / USB PHY
   - PM8150/PM8150B/PM8150L 基础 regulator
   - ramoops `0xb0000000`
3. 关闭：
   - adsp/cdsp/slpi；
   - modem；
   - camera；
   - video/venus；
   - npu；
   - display/mdss/dispcc/dsi；
   - gpu/gmu；
   - Wi-Fi/BT。
4. USB 初版设为 peripheral/device，而不是 MTP 默认的 host：
   ```dts
   &usb_1_dwc3 {
       dr_mode = "peripheral";
   };
   ```

## Phase 2：构建配置策略

`kona_GKI.config` 中关键启动项大量为模块：

```text
CONFIG_PINCTRL_KONA=m
CONFIG_SCSI_UFS_QCOM=m
CONFIG_PHY_QCOM_UFS=m
CONFIG_SERIAL_MSM_GENI=m
CONFIG_USB_DWC3_MSM=m
```

第一版最小启动不建议完全依赖 vendor-DLKM。计划建立实验 config fragment，优先把以下改成 built-in：

- pinctrl；
- GCC/clock；
- RPMh clock/regulator/power domain；
- interconnect；
- UFS controller/PHY；
- GENI serial/console；
- USB DWC3/PHY/configfs 基本项；
- pstore/ramoops；
- reboot/watchdog。

可选策略：

1. 复制/新增 `vendor/kona_findx3_GKI.config`；
2. 或使用额外 `BUILD_CONFIG_FRAGMENTS`；
3. 暂时接受非 GKI/KMI 严格约束，因为第一目标是硬件启动，不是 KMI 合规发布。

## Phase 3：boot 镜像实验

原则：先不重打包 dtbo，不修改 super/vendor，不刷写前不破坏原 boot。

第一版实验包：

- 使用实机原 `boot.img` 解出的 ramdisk；
- 使用实机原 `dtbo.img`；
- 使用实验 kernel；
- 使用实验 DTB；
- boot header v2；
- 保留原 cmdline，必要时只改 earlycon 诊断参数；
- 保留原 boot 备份。

禁止在未确认前执行：

- `dd` 写入 `boot`；
- `fastboot flash boot`；
- 修改 `dtbo`；
- 修改 `vbmeta`；
- 清除数据或 metadata。

## Phase 4：最小启动诊断

诊断优先级：

1. earlycon/串口；
2. ramoops/pstore；
3. PMIC PON reset reason；
4. USB gadget/adb；
5. bootloader/ABL 可见行为。

实机已确认 4.19 配置开启：

```text
CONFIG_PSTORE=y
CONFIG_PSTORE_CONSOLE=y
CONFIG_PSTORE_PMSG=y
CONFIG_PSTORE_RAM=y
```

实机 ramoops 地址：

```text
0xb0000000-0xb03fffff
```

注意：kebab 实验证明 ramoops 后端能工作，但普通 PS_HOLD/ABL reboot 不一定保留 DRAM；因此不能把 ramoops 作为唯一证据。

## Phase 5：硬件分层 bring-up

推荐顺序：

1. CPU/timer/GIC/pinctrl/clock/RPMh；
2. ramoops/pstore；
3. USB peripheral/ADB 或 USB gadget；
4. UFS/block device；
5. PMIC/fuel gauge 基础读取；
6. simple framebuffer 或至少不破坏 bootloader splash；
7. QCA6390 Wi-Fi；
8. display fbcon；
9. GPU power-up；
10. Android init/adbd；
11. SurfaceFlinger/HWC。

---

## 6. 关键接入点矩阵

| 子系统 | 第一阶段是否启用 | 5.15 基座现状 | 实机/kebab 参考 | 风险 |
|---|---:|---|---|---|
| CPU topology | 是 | `sm8250.dtsi` 已有 | 实机 boot DTB | 低 |
| GIC/timer | 是 | 已有 | 实机 boot DTB | 低 |
| pinctrl | 是 | `pinctrl-sm8250/kona` 已有 | upstream/实机地址差异 | 中 |
| GCC | 是 | `gcc-sm8250` 已有 | 实机 `qcom,gcc-kona` | 中 |
| RPMh | 是 | `sm8250-rpmh-*` 已有 | PM8150 系列 | 中 |
| UART12 | 是 | `serial@a90000` 已有 | 实机 earlycon `0xa90000` | 低 |
| UFS | 是 | `sm8250-ufshc` + QMP PHY 已有 | 实机 `1d84000/1d87000` | 中高 |
| USB device | 是 | `sm8250-dwc3` 已有 | 实机 `a600000.dwc3` | 中 |
| ramoops | 是 | 通用驱动 | 实机 `0xb0000000` | 低 |
| Wi-Fi | 否 | vendor/主线差异大 | kebab QCA6390 PMU | 高 |
| display | 否 | upstream DPU/DSI 有基础 | kebab 6.18 + Find X3 4.19 panel | 很高 |
| GPU | 否 | upstream/KGSL 分裂 | a650 firmware 实机存在 | 很高 |
| charger | 否 | 主线 SMB5 可参考 | 实机/kebab | 中高 |

---

## 7. 主要风险与对策

### 7.1 GKI 模块化导致无法早期启动

对策：第一阶段使用实验 config，将启动必需驱动 built-in。

### 7.2 earlycon 名称/驱动不兼容

对策：同时检查 5.15 `qcom_geni` earlycon 注册名，必要时调整 cmdline 或添加兼容。

### 7.3 boot header 不匹配

对策：初版沿用实机 header v2，不使用 SM8550 默认 header v4。

### 7.4 UFS 初始化失败

对策：对照 5.15 `sm8250-mtp.dts`、kebab 6.18 DTS 和实机 boot DTB 的 regulator/clock/reset 差异，逐项缩小。

### 7.5 display 破坏启动

对策：第一阶段完全关闭 display 相关节点；不单独打开 `dispcc`。

### 7.6 Android vendor ABI 不兼容

对策：第一阶段不要求 ColorOS userspace 启动；后续单独处理 KGSL、Binder、DMA-BUF、SELinux、vendor module ABI。

---

## 8. 当前决策

1. 使用 5.15.197 SM8550 树作为基座。
2. 使用 `sm8250-mtp.dts` 作为初版骨架，而不是直接复制 kebab 或 4.19 DTS。
3. 先验证 unmodified Kona build，再做 Find X3 DTS。
4. 第一版设备树以 minimal boot 为目标，关闭所有非必要硬件。
5. 不刷机；所有 boot 写入必须单独确认。

---

## 9. 待验证问题清单

- [ ] unmodified Kona 5.15 是否能完整编译成功；
- [ ] 是否生成 `sm8250-mtp.dtb`、Image、modules；
- [ ] `VARIANT=gki` 的最终产物布局；
- [ ] `VARIANT=consolidate` 是否更适合第一版最小启动；
- [ ] `qcom_geni` earlycon 在 5.15 中的准确注册名；
- [ ] Find X3 bootloader 是否接受手工 header v2 重打包 kernel；
- [ ] 原 dtbo 是否能与新 upstream-style base DTB 共存，还是必须暂时不用 dtbo；
- [ ] UFS 是否在无 Android vendor modules 情况下可初始化；
- [ ] ramoops 在失败启动路径中是否可取证。

---

## 10. v0.2 增补：零售机无 UART 的诊断架构（硬约束）

Find X3 实机不是工程机，不能假设可以接触或引出 UART。第一阶段诊断设计必须调整为：

### 主要诊断链

1. **OPLUS kernel_log / oplusreserve5**：优先级最高。当前 4.19 实机 config 已确认：
   ```text
   CONFIG_OPLUS_FEATURE_KERNEL_LOG_V2=y
   CONFIG_OPLUS_FEATURE_UBOOT_LOG=y
   CONFIG_OPLUS_FEATURE_QCOM_MINIDUMP_ENHANCE=y
   CONFIG_QCOM_MINIDUMP=y
   ```
   5.15 最小实验内核应尽量早期移植/启用 kernel_log 写盘能力，但这依赖 UFS 和分区识别，因此不能覆盖最早的 crash。

2. **Qualcomm minidump / crashdump**：用于 early panic/hang 的底层证据收集。需要确认 5.15 树是否仍有 `msm_minidump`、memory dump table 和 OPLUS enhance 可移植实现。

3. **ramoops/pstore DRAM 保留日志**：作为早期启动日志补充，但必须验证 reboot 后是否保留；不能作为唯一证据。

4. **PMIC/ABL reboot reason + bootcount 变化**：用于判断设备是未加载、早期死亡、看门狗重启还是正常进入下一阶段。

5. **自定义 initramfs 持久化标记**：当内核至少能运行到块设备可写阶段后，主动把 boot milestone 写入 oplusreserve 或 userdata 中的实验标记文件，形成可重复验证的证据。

### UART 的定位

UART/earlycon 仅保留为有条件硬件调试时的辅助项，不作为第一阶段的必要验收路径，也不因为无串口日志而判定内核未启动。

### 第一阶段验收修正

最小启动验收不再以 UART 输出为核心，而改为：

- bootcount/kernel_log slot 是否新增；
- kernel_log 中是否出现 5.15 kernel banner/init log；
- pstore/ramoops 是否捕获 panic/console；
- initramfs 是否成功写入 `FINDX3_515_INIT_OK` 持久标记；
- adb/USB gadget 是否出现；
- 设备是否停留在 fastboot/循环重启/黑屏的不同状态。

---

## 11. v0.3 修订：构建资源、downstream Kona DTS 路线与 DTBO 策略

### 11.1 构建资源策略

full LTO 的 `ld.lld` 单进程曾达到约 16 GiB RSS，在 22 GiB 物理内存机器上会导致桌面不可用。第一阶段实验构建统一采用：

```bash
OUT_DIR=out/kona-thinlto DIST_DIR=out/kona-thinlto/dist \
BUILD_CONFIG=msm-kernel/build.config.msm.kona VARIANT=gki \
LTO=thin nice -n 15 ./build/build.sh -j4
```

已验证结果：

- `LTO=none` 可生成 kernel Image，但会破坏 CFI/KMI symbol list，不适合作为默认验证路径；
- `LTO=thin -j4` 已通过 GKI common kernel、KMI symbol list comparison，并生成：
  ```text
  Image / Image.gz / Image.lz4 / vmlinux
  kernelrelease: 5.15.197-android13-8-o-g5f6c469e916c
  ```
- 当前不优先增加 swap；只有当 ThinLTO 后续 vendor/module 阶段仍内存不足时，才考虑增加 swap 或限制链接并发。

### 11.2 首个 Kona residual-support 构建缺口

GKI common kernel 通过后，mixed-build 的 `msm-kernel` strict merged-defconfig 检查失败：

```text
ERROR! Defconfig fragment did not apply as expected
-R8712U n
```

根因是 `CONFIG_R8712U` 在当前 5.15 树中已不存在，`kona_GKI.config` 中保留 `# CONFIG_R8712U is not set` 后不会落入最终 `.config`，strict 检查将其误判为 fragment 未生效。

已在 `msm-kernel` 新建实验分支：

```text
findx3-sm8250-515-exp
```

并删除该陈旧配置行。后续所有 Kona residual 修复和 Find X3 实验改动都应放在该分支，不污染原 detached HEAD，也不触碰现有 4.19 工作树。

### 11.3 DTS 主路线修正

此前 v0.1/v0.2 倾向以 upstream-style `arch/arm64/boot/dts/qcom/sm8250-mtp.dts` 为第一骨架。进一步审计后该判断需要修正：

SM8550 Android 16 / Linux 5.15.197 树中的 Kona target 仍使用 Qualcomm downstream 风格 DTS：

```text
arch/arm64/boot/dts/vendor/qcom/kona*.dtsi
```

证据：

```text
build.config.msm.common: DTB_DIR=vendor/qcom
vendor/qcom/Makefile:
  KONA_BASE_DTB += kona-iot.dtb kona-iot-v2.dtb kona-iot-v2.1.dtb kona-7230-iot-v2.1.dtb
```

因此第一阶段主路线调整为：

```text
5.15 downstream vendor/qcom/kona core
+ 移植/裁剪 Find X3 4.19 vendor/20061 kona MTP/mobile overlay
```

upstream-style `sm8250-*` 和 kebab mainline DTS 仍作为长期主线化参考，但不再是第一启动实验的默认骨架。

### 11.4 stock boot DTB/DTBO 架构

实机 `boot.img` 的 DTB 区域不是 Qualcomm DTB Table，也不是单一 FDT，而是 3 个直接连续拼接的 FDT：

```text
dtb.0: kona v2.1, qcom,msm-id=<0x164 0x20001>, size=533738
dtb.1: kona v1,   qcom,msm-id=<0x164 0x10000>, size=527521
dtb.2: kona v2,   qcom,msm-id=<0x164 0x20000>, size=533734
```

`androidboot.dtb_idx=0` 表示实机选择第 0 项，即 kona v2.1 base。

`dtbo.img` 是标准 DTBO Table，只有 1 个 overlay entry，`oplus,dtsi_no=0x4e5d`（20061）。overlay 反编译后有 80 个 fragment，79 个依赖 `__fixups__/__symbols__` 解析，没有 `target-path`。因此 overlay 是否可应用取决于 base DTB 的 label/symbol 名称，而不是单纯节点路径。

### 11.5 DTBO 不再是“只影响 panel”的组件

DTBO fragment 索引显示它是一个完整移动设备硬件 overlay：

- 0/2/4/6/7：PM8150/PM8150B/PM8150L/PM8009/PMXPRAIRIE PMIC；
- 12-43：display/panel，41 是实机 `oplus20061 ... dvt_id07`；
- 44：display PMIC/ext-disp 供电；
- 47-49：camera；
- 50-57：音频/LPI/Bolero；
- 62：NFC；
- 63/64：UFS PHY/UFS controller；
- 65：NFC/fingerprint/gpio keys；
- 66：touch；
- 67：QCA6390/BT、battery-data、extcon_usb1；
- 69/75/76/77/78：charging/VOOC/battery。

所以第一阶段必须谨慎处理原 DTBO：它不只是面板补丁，也不能假定可以安全应用到任意新 DTS。

### 11.6 DTBO label 兼容性判断

原 `dtbo.0` 可离线应用到原 boot `dtb.0`，`ufdt_apply_overlay` 返回 0。

对照 187 个 overlay 依赖 label：

- upstream-style `sm8250.dtsi/mtp.dts` 只匹配极少数，基本不可行；
- 5.15 downstream `vendor/qcom/kona-*` 已匹配约 77 个，包括：
  ```text
  spmi_bus thermal_zones usb2_phy0 tlmm usb0 eud usb_qmp_dp_phy
  ufsphy_mem ufshc_mem ufs_phy_gdsc msm_gpu qupv3_se*
  ```
- 缺失 label 主要集中在 PMIC regulator、display、camera、audio、charging、touch、NFC、VOOC 和板级 pinctrl state。

第一阶段要关闭 display/camera/audio/charging 等复杂硬件，但必须避免 bootloader 应用原 DTBO 时破坏基础启动链。后续需要实测原 DTBO 对 5.15 downstream Kona base 的应用结果，并决定是否制作裁剪版 Find X3 overlay。

### 11.7 DTS 实施顺序修订

第一阶段不建议直接复制完整 4.19 `kona-mtp-overlay.dts`，因为它包含 display/camera/audio/charging/VOOC/NFC/touch 等高风险硬件。修订后的顺序：

1. 在实验分支中让原 Kona 5.15 mixed-build 先完整通过；
2. 创建或恢复 generic `kona-v2.1.dts`/Find X3 base wrapper；
3. 以 5.15 downstream Kona core 为基础；
4. 只引入第一阶段必要硬件：
   - memory/reserved-memory；
   - SPMI/PMIC 基础 regulator；
   - pinctrl；
   - UFS/UFS PHY；
   - USB device/gadget；
   - watchdog/minidump/ramoops；
5. 保留足够的 downstream label，降低原 DTBO 应用失败风险；
6. 确认 kernel_log/oplusreserve5/minidump 诊断链可用后，再逐步加入外设。

### 11.8 零售机无 UART 的验收修正

Find X3 实机不是工程机，不能通过 UART 抓日志。第一阶段验收不得以串口输出为前提。诊断优先级：

1. OPLUS kernel_log/oplusreserve5；
2. Qualcomm minidump/crashdump；
3. ramoops/pstore；
4. bootcount/reboot reason/设备重启行为；
5. initramfs 持久化 milestone；
6. USB gadget/adbd 出现。

UART/earlycon 只保留为辅助，不作为第一阶段必要验收路径。

---

## 12. v0.4 增补：首个 stock-DTB compatibility-shim 实验镜像

### 12.1 首个 boot 镜像策略

第一阶段不再等待 native 5.15 Kona DTS/DTBO 移植完成，而是先采用二进制兼容 shim：

1. boot.img 使用 build8 生成的 5.15 ThinLTO `Image`；
2. DTB 使用 stock `boot-dtb-split/dtb.0`；
3. 不修改设备现有 stock DTBO；
4. bootloader 按原机路径把 stock DTBO 应用到 stock base，形成完整原机硬件描述；
5. initramfs 只验证“5.15 内核已执行到 initramfs”和日志持久化，不挂载 Android。

该策略的理由：stock base + stock DTBO 离线应用成功；5.15 downstream `kona-iot-v2.1.dtb` + stock DTBO 则因 `clock_rpmh` 等 87 个 label 缺失而失败。native DTS 移植仍继续，但不再是首个启动验证的硬阻塞。

### 12.2 当前已生成 artifact

```text
fx3_device_analysis/exp-boot1/out/findx3-515-exp-boot.img
```

本地验证结果：

- Android boot magic/header v2 正确；
- kernel/ramdisk/dtb 三段 SHA-256 与输入源完全一致；
- `os_version/patch_level` 与 stock header 一致：`0x180001a7`；
- stock `dtb.0` 身份为 `kona v2.1`，`qcom,msm-id = <0x164 0x20001>`；
- stock `dtb.0` 自带 `/reserved-memory/ramoops@0xB0000000`；
- initramfs gzip 可解压，包含 `/init`、`/dev/console`、`/dev/kmsg`、`/dev/null`；
- `/init` 是 aarch64 static ELF，无动态链接器依赖。

### 12.3 initramfs milestone

`/init` 写入以下 `/dev/kmsg` 标记后受控重启：

```text
FINDX3_515_INIT_START
FINDX3_515_INIT_PSTORE_MARKER
FINDX3_515_INIT_REBOOT
```

由于 `CONFIG_DEVTMPFS` 关闭，设备节点已静态放入 cpio。

### 12.4 刷写/启动前剩余风险

1. 镜像尚未在任何设备上启动，bootloader 是否接受仍未知；
2. stock boot 尾部 1 MiB 未发现 `AVB0` magic，但 AVB/解锁限制仍以实机 fastboot 反馈为准；
3. 使用 `fastboot boot` 一次性测试优先于直接 flash；
4. 若 kernel 在 initramfs 前崩溃，应依赖 ramoops/minidump，而不是 init 标记；
5. 若设备直接重启回 stock，也不能单独证明失败，必须结合 pstore/oplusreserve5/bootcount 证据；
6. stock DTBO 的应用发生在 bootloader 内，无法离线保证其结果与 5.15 下游绑定完全兼容，但它是第一阶段最贴近原机硬件描述的可用输入。
