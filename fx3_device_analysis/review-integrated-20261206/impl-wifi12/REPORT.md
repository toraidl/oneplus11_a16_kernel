# `impl-wifi12` (`boot-integrated-12-wifi.img`) 离线构建与验证报告

- **目标设备**：OPPO Find X3 (`PEDM00` / `SM8250` / Linux `5.15.197` KSU v3.2.2)
- **唯一基线镜像**：`review-integrated-20261206/impl-probefix3/gaugeonly/boot-integrated-11-gaugeonly.img`（SHA-256 `089a6742090ad2c3d6743c1161d58d57e1b11d5f301b9410b8c15543fbb47600`，`99,819,520` B）
- **WiFi 输入包**：`review-wifi-20261205/wifi-8b/`（`dt/wifi8-integrated.dtbo` SHA-256 `1b1ac00e55b58b6df042ec6954ee6c62482eb482b4200fe5f49d6d71c5ea7db5`；late-load 模块 10 个按 `wifi-modules/LOAD-ORDER.txt` 顺序放在设备 `/data/local/tmp/fx3mods`）
- **产出镜像**：`review-integrated-20261206/impl-wifi12/boot-integrated-12-wifi.img`（SHA-256 `dc7199efe6e883eb689e33042e7fc8208111ff9b8b17e6e9450d2aebadefb058`，`99,819,520` B，余量 `843,776` B）

## 1. 变更内容

1. **DTB 段（`fdtoverlay` 合入 `wifi8-integrated.dtbo`）**：
   - Raw DTB：`82ef44b3…` → `6e22728a299292ce6b4864f98e3916637cd9dcf84866015fd46af10e81ba2a10`
   - 叠加 `dtbo/dtbo.0` 后 Effective DTB：`8439dc339ec1d9f1b496291ffb8fa33336dabaf88f40f42f302c2c93065fee53`
   - Raw 与 Effective `DT diff` 均只包含 3 项预期变更（见 `DT-RAW.diff`、`DT-EFFECTIVE.diff`）：
     - `/soc/qcom,cnss-qca6390@b0000000`: 新增 `qcom,wlan;`
     - `/soc/qcom,pcie@1c00000`: `clocks` 更新为 WiFi-8b 矢量
     - `/soc/qcom,pcie@1c10000`: `clocks` 更新为 WiFi-8b 矢量
2. **CPIO 内仅修改 `fx3-persist.sh`**（`5,020` B → `5,243` B，SHA-256 `351a7d06fce2be4fb084f9e410ff1c63a66e4f15cd9610a6b6057dacaa42df5b`，见 `FX3-PERSIST.diff`）：
   - 在 `pid` 锁之后、`modload` 之前写入 `a600000.ssusb` 与 `a600000.dwc3` 的 `power/control = on` 规避 USB 重插冻结，并记录 `stage=dwc3_pm_off`、`usb_online` 与 `cap` 到 `$D/boot.txt`（并在 `=== start` 行同步记录 `usb_online` 与 `cap`）。
   - 移除 `skip WiFi module` 分支，使 `/data/local/tmp/fx3mods/*.ko` 按 `LOAD-ORDER.txt` 字典序（`00-pci-msm-drv.ko` → `05-cfg80211.ko` → `10-qrtr-mhi.ko` → 非 WiFi 模块 `16-19` → `20-cnss_prealloc.ko` → `20-qpnp-power-on*` → `30`..`60-cnss2.ko` → `90-qca_cld3_wlan.ko`）加载，保留 `stamp`/`modload.log`/`sync` 行为；加载失败仅记 `rc=$?`，不中断后续步骤。

## 2. 离线门槛实测结果（全 PASS）

- **CPIO**：**PASS** — `164` 条记录（含 `TRAILER!!!`），相对 `11-gaugeonly` 仅 `fx3-persist.sh` 1 个成员变化；其余 163 个成员（含 `msm_kgsl.ko` `a688a055…`、`fx3-bq28z610-bms.ko` `ca0df7a2…`、继承音频 cohort）逐字节一致。
- **Kernel / Bootconfig**：**PASS** — Kernel `6f1c834c48037d43175b3632437ddc2bf80ec042d2c0438ba2fa2c5cad2247f5`（`42,023,424` B）、bootconfig footer `93d7907f…`（`156` B）与 `11-gaugeonly` 逐字节一致。
- **DTB**：**PASS** — `dtc` 反编译读回通过；raw 与 effective DT diff 仅含上述 3 项预期变更。
- **模块 ABI**：**PASS** — `129/129` active 模块 `RESULT PASS`（`module-abi.log`）；全记录对比基线诊断保持 `20` 行完全一致。
- **大小**：**PASS** — `99,819,520` B ≤ `100,663,296` B（余量 `843,776` B）。
- **脚本检查**：**PASS** — `sh -n` 语法通过；包含 `/data/local/tmp/fx3mods`、`stage=dwc3_pm_off`、`usb/online`、`battery/capacity`、`module load begin/end`、`sync`；不含 `skip WiFi module`。
