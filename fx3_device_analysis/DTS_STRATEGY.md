# Find X3 / SM8250 Linux 5.15 DTS 路线审计（本地工作文档）

## 1. 路线修正结论

SM8550 Android 16 / Linux 5.15.197 树中的 Kona target 仍使用 Qualcomm downstream 风格 DTS：

```text
arch/arm64/boot/dts/vendor/qcom/kona*.dtsi
```

而不是 mainline/upstream-style：

```text
arch/arm64/boot/dts/qcom/sm8250*.dts(i)
```

证据：`build.config.msm.common` 设置 `DTB_DIR=vendor/qcom`，`vendor/qcom/Makefile` 的 Kona 目标是 `kona-iot*.dtb` 和 `kona-*-overlay.dtbo`。

因此第一阶段 Find X3 bring-up 应优先考虑：

```text
5.15 downstream vendor/qcom/kona core
+ 移植/裁剪 Find X3 4.19 vendor/20061 kona MTP/mobile overlay
```

upstream-style `sm8250-*` 和 kebab mainline DTS 仍作为长期主线化参考，但不应作为第一启动实验主骨架。

## 2. Find X3 stock boot DT 架构

实机 `boot.img` 的 DTB 区域包含 3 个直接连续拼接的 FDT，不是 Qualcomm DTB Table：

```text
dtb.0: kona v2.1, qcom,msm-id=<0x164 0x20001>, size=533738
dtb.1: kona v1,   qcom,msm-id=<0x164 0x10000>, size=527521
dtb.2: kona v2,   qcom,msm-id=<0x164 0x20000>, size=533734
```

`androidboot.dtb_idx=0` 表示 bootloader 选择第 0 项，即 kona v2.1 base。

`dtbo.img` 是标准 DTBO Table，只有 1 个 overlay entry，约 644 KiB，`oplus,dtsi_no=0x4e5d`（20061）。overlay 反编译后有 80 个 fragment，其中 79 个依赖 `__fixups__/__symbols__` 解析，没有 `target-path`。因此 overlay 是否可应用取决于 base DTB 的 label/symbol 名称，而不是单纯路径。

## 3. overlay 兼容性结论

- 原 `dtbo.0` 可离线应用到原 boot `dtb.0`：`ufdt_apply_overlay` 返回 0。
- 对 upstream-style `sm8250.dtsi/mtp.dts`：187 个依赖 label 中仅极少数匹配，不具备可行性。
- 对 5.15 downstream `vendor/qcom/kona-*`：约 77/187 个 label 已有匹配，包括 `spmi_bus/thermal_zones/usb2_phy0/tlmm/usb0/eud/usb_qmp_dp_phy/ufsphy_mem/ufshc_mem/ufs_phy_gdsc/msm_gpu/qupv3_se*`。

缺失 label 主要集中在：

- PMIC regulator label：`pm8150_l*`、`pm8150a_l*`、`pm8150_s*`、`L2C/L9C/...`；
- SDE display：`sde_dp/mdss_dsi*/panel_vout_*`；
- camera/audio/charging/touch/NFC/VOOC；
- 部分板级 pinctrl state label。

这些缺失并不全是问题：第一阶段要关闭 display/camera/audio/charging 等复杂硬件，只需要确保 bootloader overlay 应用不破坏基础启动链。

## 4. 4.19 与 5.15 downstream Kona 文件对应关系

关键文件两侧都存在，但内容不完全相同：

```text
kona.dtsi              4.19 5180 行 / 5.15 4147 行
kona-v2.dtsi           4.19 445 行  / 5.15 144 行
kona-regulators.dtsi   4.19 966 行  / 5.15 937 行
kona-usb.dtsi          4.19 629 行  / 5.15 563 行
kona-qupv3.dtsi        4.19 1059 行 / 5.15 1217 行
kona-pinctrl.dtsi      4.19 5190 行 / 5.15 4624 行
kona-thermal.dtsi      4.19 1690 行 / 5.15 1717 行
```

Find X3 stock 4.19 的 base wrapper：

```text
kona-v2.1.dts -> kona-v2.1.dtsi -> kona-v2.dtsi -> kona.dtsi
```

5.15 已有 `kona-v2.1.dtsi`，但没有 generic `kona-v2.1.dts` 移动设备 wrapper；官方 Kona 5.15 目标主要是 IoT：

```text
kona-iot-v2.1.dts -> kona-iot-v2.1.dtsi -> kona-v2.1.dtsi
```

## 5. 初步实施判断

第一版实验不应直接复制整个 4.19 `kona-mtp-overlay.dts`，因为它包含 display/camera/audio/charging/VOOC/NFC/touch 等高风险下游硬件。更合理的是：

1. 创建 generic `kona-v2.1.dts` 或 Find X3 base wrapper；
2. 以 5.15 downstream Kona core 为基础；
3. 只引入第一阶段必要硬件：memory/reserved-memory、UFS、USB、pinctrl、SPMI/PMIC 基础 regulator、watchdog/minidump/ramoops；
4. 尽量保留原 overlay 所需关键 label，避免 bootloader 应用原 dtbo 时出现灾难性失败；
5. 后续再评估是否用裁剪版 `kona-mtp-overlay` 替代 stock dtbo。

## 6. 零售机无 UART 硬约束

第一阶段诊断不能依赖 UART。必须以 kernel_log/oplusreserve5、Qualcomm minidump、ramoops/pstore、bootcount/reboot reason 和 initramfs 持久化 milestone 为主。
