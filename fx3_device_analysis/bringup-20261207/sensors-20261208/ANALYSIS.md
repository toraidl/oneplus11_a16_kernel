# Find X3 (PEDM00 / SM8250 / 5.15.197) 光感/距感/CCT 缺失分析

日期：2026-12-08  
设备证据：`192.168.144.247:5555`，boot51/Android 17 移植，SELinux Enforcing；全程只读（未 insmod/rmmod/reboot/flash/写 sysfs）。

---

## 0. 结论先行

**“boot51 缺 `oplus,sensor-devinfo` / `oplus,sensor-feedback` DT 节点”这个前提不成立。**

boot51 的 live effective DT 里两个节点都存在，路径在 `/soc` 下：

- `/sys/firmware/devicetree/base/soc/oplus_sensor`
- `/sys/firmware/devicetree/base/soc/sensor_fb`

并且 `oplus_sensor.ko` 已经实际 probe 成功：live 上存在 `/proc/sensor/als_cali/{als_type,row_coe,cali_coe,...}` 和 `/proc/sensor/pressure_cali`。这些 proc 节点只有 `oplus_sensor_devinfo` probe 到 `oplus,sensor-devinfo` 后才会创建。因此：

1. **根因不是 devinfo DT 缺失，也不是 `oplus_sensor.ko` 没 probe。**
2. **AP 侧 Linux `i2c-5` 没有 TCS3408/STK33502 是设计使然，不是 bug。**Find X3 的 ALS/prox/CCT/mag 都挂在 SLPI/SSC sensor hub 后端，不由 AP Linux i2c 驱动 probe；`bus-number=<5>` / `irq-number=<129>` 是 OPLUS SMEM metadata 里的 SSC 总线/中断编号，不是 Linux `i2c-5` 或 GIC SPI。
3. 当前真实故障层级是：**SLPI/SSC 已运行、QCOM SSC 枚举链已通，但 SSC 上的 I2C 物理传感器驱动没有实例化/发布传感器**。直接证据是 21 个传感器里唯一真实物理器件是 SPI 的 `lsm6dso`，其余全是 motion/virtual；所有缺失项（TCS3408 ALS、STK33502 prox、mmc5603/ak0991x mag、tcs3408 CCT/RGB、rear CCT）都是 SSC I2C 器件。
4. 这不是单一“缺一个 DT 属性”能解释的现象；boot31 曾重建 registry 后仍然同样缺失，已排除 registry 内容缺失作为充分原因。AP 侧 SSC rails (`pm8150a_l10` 3.0V、`pm8150a_l8` 1.8V) 已打开，QUP wrapper/core clocks 也处于 enabled。下一步决定性证据只能来自 **SLPI/SSC 自身日志（I2C probe NAK/PMIC client/AOP power vote）**，当前 build 没有 `ssc/sns/slpi` IPC logging context。
5. `vendor.oplus.hardware.oplusSensor@1.0-service` 的 persistent-header FastRPC 失败仍存在，但它是 OPLUS calibration/feature HAL 的问题，**不是 QCOM sensors HAL 枚举空缺的根因**；它会影响后续 lux 校准/特性，应作为并行次要问题处理。

因此：**不要刷入任何“补 `oplus_sensor` DT”的 boot 图像来修 boot51 光感；它不会改变结果。**本目录仍提供一个 fallback overlay，但只用于未来不再使用 stock dtbo 的 base-DT 流程或离线比对。

---

## 1. live boot51 证据

### 1.1 DT 节点和关键属性

只读命令（root 仅用于读取）：

```sh
adb -s 192.168.144.247:5555 shell \
  'su -c "ls /sys/firmware/devicetree/base/soc/oplus_sensor"'
```

实际输出包含：

```text
als-row-coe  cctrsensor@0  cctsensor@0  compatible  fp_display  free_fall
gsensor@0  gsensor@1  lsensor@0  lux_aod  msensor@0  msensor@1
pickup_detect  psensor@0
```

读取到的关键值（live dump 的字节序已换算）：

| 属性 | live 值 | 原厂期望 |
|---|---:|---:|
| `oplus_sensor/compatible` | `oplus,sensor-devinfo` | 同左 |
| `oplus_sensor/als-row-coe` | 110 (`0x6e`) | 110 |
| `lsensor@0/sensor-type` | 3 | 3 / LIGHT |
| `lsensor@0/als-type` | 1 | 1 / normal ALS |
| `psensor@0/bus-number` | 5 | 5 / SSC bus id |
| `psensor@0/irq-number` | 129 (`0x81`) | 129 / SSC irq id |
| `psensor@0/sensor-reg` | `01 31 db 00` | 同左 |
| `sensor_fb/compatible` | `oplus,sensor-feedback` | 同左 |
| `sensor_fb/master-id` | 3 | 3 |
| `sensor_fb/smem-id` | 608 (`0x260`) | 608 |

证据文件：

- `live/root-runtime.txt`
- `live/live-state.txt`

注意：`/tmp/opencode/boot48b-dtb.dts` 是 boot image **raw base DTB**，确实没有这些节点；但它们由 stock `dtbo.0` 的 `fragment@65` 在启动时叠加进来。判断“设备实际 DT”必须看 live `/sys/firmware/devicetree/base` 或 raw DTB + dtbo merge 后的 effective DT，不能只看 boot image 内 raw DTB。

### 1.2 `oplus_sensor` probe 成功

live：

```text
/proc/sensor/als_cali/
  als_type blue_max_lux cali_coe green_max_lux red_max_lux row_coe white_max_lux
/proc/sensor/pressure_cali/
```

5.15 源码 `oneplus11_a16/vendor/oplus/sensor/kernel/qcom/sensor/oplus_sensor_devinfo.c` 中，probe 成功的路径是：

- match `compatible = "oplus,sensor-devinfo"`；
- `qcom_smem_get(..., SMEM_SENSOR, ...)`；
- `oplus_sensor_parse_dts()`；
- `proc_mkdir("sensor")` + ALS/pressure proc 初始化。

所以 proc 节点的存在比 `lsmod` 更强：它证明 DT match 和 probe 主体已经完成。

### 1.3 SLPI/SSC 链路已经活着

live remoteproc：

```text
remoteproc0 17300000.qcom,lpass  adsp.mdt   running
remoteproc1 5c00000.qcom,ssc    slpi.mdt   running
remoteproc2 8300000.qcom,turing cdsp.mdt   running
```

`sensors_ssc`、`frpc_adsprpc`、`oplus_sensor` 均 loaded。`dumpsys sensorservice` 有 21 个传感器，说明 SSC fastrpc/PDR/QMI 大链路和 sensor HAL 不是整体死亡；问题缩小到“SSC 传感器驱动实例发布”。

### 1.4 当前传感器清单的关键模式

`live/dumpsys-sensorservice.txt` 中 21 项包括：

- `lsm6dso Accelerometer/Gyroscope`（物理，SPI）；
- gravity / linear acceleration / game rotation / significant motion / pedometer / device_orient / stationary / motion / elevator / activity / context awareness 等虚拟或算法传感器；
- **没有** `android.sensor.light`；
- **没有** `android.sensor.proximity`；
- **没有** `android.sensor.magnetic_field`；
- **没有** RGB/CCT/rear RGB/rear CCT。

`dumpsys display` 因而保持：

```text
mRegisteredLightSensor: null
mLightSensor: null
mAmbientLux: -1.0
BrightnessEvent ... lux=-1.0
```

这就是自动亮度和贴耳灭屏失效的直接 Android 侧表现。

### 1.5 AP 侧供电/时钟表面状态正常

live debugfs（只读）：

```text
pm8150a_l10  enabled 3000mV
  soc:qcom,msm-ssc-sensors-vdd   200mA 3000mV
pm8150a_l8   enabled 1800mV
  soc:qcom,msm-ssc-sensors-vddio 200mA 1800mV
```

QUP wrapper core clocks enabled；部分 SE clocks enabled，例如：

```text
gcc_qupv3_wrap2_core_clk    Y
gcc_qupv3_wrap2_s2_clk      Y
gcc_qupv3_wrap1_s3_clk      Y
gcc_qupv3_wrap0_s5_clk      Y
gcc_qupv3_wrap0_s2_clk      Y
```

这不能完全证明 SSC firmware 看到的 rail/clock/power-domain 状态正确（尤其 AOP/PMIC client 视角），但足以排除“AP 完全没开 SSC rails”这种简单解释。

---

## 2. 为什么不是 AP i2c/DT 子节点问题

原厂 4.19 `kona-mtp.dtsi` 里也只有 `oplus_sensor` metadata，**没有** TCS3408/STK33502 的 AP Linux i2c client node。`lsensor`/`psensor`/`cctsensor` 节点不是 Linux i2c device node：

- 没有 `reg`；
- 不是 `&qupv3_seX_i2c` 的 child；
- 没有 AP-side compatible，例如 `ams,tcs3408` 或 `sensortek,stk33502`；
- 不会被 `/sys/bus/i2c/drivers` 下的 Linux driver probe。

`psensor@0` 的：

```dts
bus-number = <5>;
irq-number = <129>;
sensor-reg = <0x01 0x31 0xDB 0x00>;
```

只是写入 OPLUS `SMEM_SENSOR` metadata，供 ColorOS/SSC sensor stack理解 sensor-hub 后端拓扑。Linux AP 侧 `i2c-5` 只有 pmic device 并不能说明 ALS/prox 未接；原厂 stock 也应如此。

同理，`irq-number=129` 不应“适配”为 5.15 AP GIC IRQ；一改反而会破坏 metadata。也不需要补 AP pinctrl/clock/supply/i2c child node。

---

## 3. 5.15 驱动 compatible / 属性核对

5.15 源：`oneplus11_a16/vendor/oplus/sensor/kernel/qcom/sensor/oplus_sensor_devinfo.c`

核对结果：

- compatible 仍是 `oplus,sensor-devinfo`；
- child 名称匹配仍是 `gsensor` / `msensor` / `psensor` / `lsensor` / `cctsensor` / `cctrsensor` 等前缀；
- 仍解析 `sensor-name`、`bus-number`、`irq-number`、`sensor-direction`、`sensor-type`、`sensor-index`；
- proximity 仍解析 `ps-type`、`sensor-reg`、calibration parameter 属性；
- light 仍解析 `als-type`、`als-factor`、`is-als-dri`、`als_buffer_length`、`is-unit-device`；
- CCT 仍解析 `decoupled-driver`、`publish-sensors`、`is-ch-dri`、`timer-size`、`fac-cali-sensor`；
- 顶层仍解析 `als-row-coe`。

所以 4.19 Find X3 的这块 metadata **可以原样沿用**，不需要按 5.15 改属性名。live boot51 的值已经与原厂一致。

构建侧：

- legacy Kbuild：`oneplus11_a16/vendor/oplus/sensor/kernel/qcom/sensor/Makefile` 组成 `oplus_sensor.o = oplus_sensor_devinfo.o + oplus_press_cali_info.o + oplus_pad_als_info.o`；
- Bazel DDK 名：`oplus_sensor_deviceinfo`（`oplus_local_modules.bzl`），但当前 boot51 使用/显示的是 legacy 模块名 `oplus_sensor`。

`sensor_feedback` 的 compatible 也仍是 `oplus,sensor-feedback`。该驱动主要做 OPLUS sensor feedback/telemetry，不是 ALS/prox 枚举链的必需驱动；boot51 未看到它 loaded 不是当前根因。

---

## 4. 最小 fallback DT overlay（仅备用，不建议刷）

文件：

- `dt/oplus-sensor-devinfo-fallback-overlay.dts`
- 已离线编译验证：`dt/oplus-sensor-devinfo-fallback-overlay.dtbo`
- readback：`dt/oplus-sensor-devinfo-fallback-overlay.readback.dts`
- 构建脚本：`build-sensor-overlay.sh`
- 构建日志：`build-overlay.log`

内容完整复制 Find X3 20061 4.19 stock metadata：`sensor_fb`、`oplus_sensor`、gsensor/msensor/lsensor/psensor/cctsensor/cctrsensor 以及 pickup/lux_aod/fp_display/free_fall virtual sensors。

离线构建：

```sh
cd /home/bruce/kernel_build
fx3_device_analysis/bringup-20261207/sensors-20261208/build-sensor-overlay.sh
```

输出 hash（本次构建）：

```text
dts  5e8c06e4959036e12f6b531679e5e6101492a32adcb101bc0f4157dcc6f6c9dd
dtbo a7cf876791506e697c03ef7e39db48e7ea4ba6e47abfe902d9ee13481db6dd08
```

`dtc` 对 `gsensor@0` 等节点报 `unit_address_vs_reg` warning 是原厂 metadata 节点风格（不是 reg 型硬件节点），不影响 overlay 语法/生成。

**再次强调：boot51 live DT 已经包含这些内容；该 overlay 对当前问题无修复价值。**只有在未来彻底放弃 stock `dtbo.0`、改为自建完整 base DTB 时，才应把此 fragment 合并进 base/effective DT。

---

## 5. 当前真正应修的方向

### 5.1 已排除/弱化的候选

| 候选 | 结论 | 证据 |
|---|---|---|
| 缺 `oplus,sensor-devinfo` | **排除** | live DT 存在，属性正确 |
| `oplus_sensor.ko` 未 probe | **排除** | `/proc/sensor/als_cali` 存在 |
| 缺 AP i2c client node/driver | **非问题** | stock 设计就是 SSC 后端传感器 |
| `irq-number` 需要按 5.15 GIC 重编号 | **排除** | 这是 SSC metadata id，live 已是 129 |
| SLPI 未启动 | **排除** | `5c00000.qcom,ssc` running |
| sensors HAL/QMI/PDR 整体断裂 | **基本排除** | 21 个 SSC/virtual/IMU sensors 已发布 |
| SSC AP rails 全关 | **排除** | L10/L8 enabled |
| registry 内容单独导致 | **不足以解释** | boot31 重建 registry 后仍缺 ALS/prox/mag |

### 5.2 主嫌疑

按优先级：

1. **SSC firmware 对 I2C sensor bus/power island 的控制未成功**（AOP/PMIC client/load-state/power vote 或 SE ownership）。这能解释“SPI IMU 工作、所有 I2C 传感器失败”。
2. **SLPI sensor registry/config 在 boot51 当前状态下没有正确生成或被 sensorspd 读取**。这是并行/次级嫌疑；需要完整目录证据。boot31 曾手工重建但未修复，说明即便存在也不是充分修复。
3. **OPLUS/Android 17 vendor 配置与 ColorOS 12/14 SSC firmware 期望不匹配**（例如 `/odm/etc/sensor/config` 与 `/vendor/etc/sensors/config` 分裂、registry version），但从症状模式看仍更像底层 I2C probe 失败。
4. `oplusSensor@1.0-service` persistent-header failure：真实但偏 calibration/feature，不是枚举主因。

### 5.3 缺少的决定性证据

当前 `/sys/kernel/debug/ipc_logging` 只有 usb/qrtr/esoc/pdc/tsens/regulator/glink 等 context，**没有 `ssc`/`sns`/`slpi` context**。没有该日志时无法区分：

- DSP PMIC client rail vote failure；
- I2C bus NAK/timeout；
- chip-id mismatch；
- GPIO/IRQ mux failure；
- registry file open failure。

---

## 6. 建议 coordinator 执行的下一阶段（含写操作清单）

以下未由本研究代理执行。除标明“只读”的命令外，写操作必须按项目审批流程执行并保留首跑证据。

### 6.1 先补全只读证据（无需刷机）

```sh
SERIAL=192.168.144.247:5555

# 1) 完整 persist registry 状态（不要用 grep 掩盖空目录/错误）
adb -s $SERIAL shell '
  ls -la /mnt/vendor/persist/sensors;
  ls -la /mnt/vendor/persist/sensors/registry;
  ls -la /mnt/vendor/persist/sensors/registry/registry;
  cat /mnt/vendor/persist/sensors/sensors_list.txt 2>&1;
  cat /mnt/vendor/persist/sensors/registry/sns_reg_version 2>&1
'

# 2) 启动早期 sensor/SSC logcat（不要只 tail 最近 5000 行）
adb -s $SERIAL shell 'logcat -d -b all' > boot51-logcat-all.txt

# 3) live DT/runtime 复核
adb -s $SERIAL shell 'su -c "ls /sys/firmware/devicetree/base/soc/oplus_sensor"'
adb -s $SERIAL shell 'su -c "ls -la /proc/sensor /proc/sensor/als_cali"'
adb -s $SERIAL shell 'dumpsys sensorservice' > boot51-sensorservice.txt
```

### 6.2 如果 registry 为空：做一次受控 registry rebuild（写操作）

可复用/审查现有脚本：

```text
fx3_device_analysis/bringup-20261207/sensors-fix/als-registry-rebuild.sh
```

要求：

- 先 `adb pull` 备份 `/mnt/vendor/persist/sensors`（若可）；
- 记录操作前后 `ls -la`、hash、logcat；
- 只执行一次；不能把 rebuild 当作无限 retry；
- 预期：如果只有 registry 问题，重启 sensors HAL/下一次启动后会看到 alsps/cct/mag 进入 list；若无变化，则进一步支持底层 SSC I2C probe failure。

### 6.3 获取 SLPI/SNS IPC log（需要一次小型内核/DT 诊断工作，非直接刷本报告 overlay）

目标不是修 DT metadata，而是让 SLPI/SNS 日志可读。可选路线：

1. 查 Qualcomm SSC/SNS 端 IPC logging context 的创建条件，补内核配置/DT/模块（上下文名通常为 sns/ssc/slpi 相关）；
2. 或启用 SLPI diag/logging image（若 stock 固件包已有）；
3. 或在 `sensors_ssc`/remoteproc 侧增加只读诊断，确认 SLPI boot 后的 QMI service/PCR state。

拿到 IPC log 后再决定是否需要 AOP/QMP load-state 修复。**不要提前只加 `qcom,signal-aop`**：之前报告已指出，在没有正确 `aoss-qmp`/QMP phandle 时会导致 PAS probe 失败并拖垮 SLPI。

### 6.4 并行修 `oplusSensor` persistent-header（次优先级）

已有候选 patch：

```text
fx3_device_analysis/bringup-20261207/sensors-fix/patches/adsprpc-persistent-headers-fallback.patch
```

作用是把 `fastrpc_create_persistent_headers` 的 DSP rejection 变为非 fatal fallback。它不解决枚举，但可停止 `oplusSensor@1.0-service` crash loop，为后续 lux calibration/ALS feature 做准备。应单独验证，不要与 SSC I2C 修复混为一次刷机。

---

## 7. 上机验证命令（修复后只读验收）

按顺序验收：

```sh
SERIAL=192.168.144.247:5555

# DT metadata 仍应存在（不是本次修复对象）
adb -s $SERIAL shell 'su -c "ls /sys/firmware/devicetree/base/soc/oplus_sensor"'

# remoteproc 必须保持 running
adb -s $SERIAL shell 'su -c "for r in /sys/class/remoteproc/remoteproc*; do echo \$r \$(cat \$r/name) \$(cat \$r/state); done"'

# 传感器列表
adb -s $SERIAL shell 'dumpsys sensorservice' | tee sensorservice-after.txt
```

通过标准：

- 出现 `type: android.sensor.light(5)`；
- 出现 `type: android.sensor.proximity(8)`；
- 最好同时出现 `android.sensor.magnetic_field(2)` 和 RGB/CCT 系列；
- `dumpsys display`：

```sh
adb -s $SERIAL shell 'dumpsys display | grep -E "mLightSensor|mRegisteredLightSensor|mAmbientLux"'
```

期望：

```text
mRegisteredLightSensor: non-null
mLightSensor: non-null
mAmbientLux >= 0（遮挡/手电照射时变化）
```

通话贴近灭屏验收：

```sh
adb -s $SERIAL shell 'logcat -d -b all | grep -Ei "ProximityEvent|proximity sensor" | tail -80'
```

期望能注册 proximity listener，并有 near/far 状态变化；不再出现 `proximity sensor had unregistered, or not registered`。

dmesg/SSC 侧：

```sh
adb -s $SERIAL shell 'su -c "dmesg"' | grep -Ei "slpi|ssc|adsprpc|sensor_pd|pdr|fastrpc|sns" | tail -160
```

不应再出现持续 crash loop；若保留 persistent-header fallback patch，`fastrpc_create_persistent_headers` 不再每 5 秒重复。

---

## 8. 给协调者的最终建议

1. **不要安排“补 sensor_fb/oplus_sensor DT”的刷机。**这是伪修复；boot51 live 已经具备这些节点，且 driver 已 probe。
2. 下一阶段主线应转为 **SSC I2C sensor instantiation 调试**：先补全 persist registry/logcat 证据，再获取 SNS/SLPI IPC log。
3. 本目录 overlay 保留为未来 base-DT 重构备用，不进入当前 boot52/boot53 候选。
4. 如果必须排优先级：先解决“所有 I2C sensor 不发布”的 SSC 根因；然后处理 `oplusSensor` persistent-header calibration HAL；最后再做 lux curve/ColorOS 校准细节。

