# Find X3 (PEDM00 / SM8250 / 5.15.197) 自动亮度 / SSC 光感失效根因分析与最小修复方案

日期：2026-12-09 00:50–01:02 CST  
设备：`192.168.144.247:5555`（PEDM00 `7f95dee9`，内核 `5.15.197-o-g5f6c469e916c-dirty`，电量 27%→30% 充电中）  
证据目录：`fx3_device_analysis/bringup-20261207/auto-brightness-neon-20261209/evidence/`

---

## 1. 根因结论

1. **4.19 与 5.15 都是 QCOM SSC/SLPI 路径，不存在 AP 侧 TCS3408/ALSPS 驱动**：
   - 设备正在运行的 SLPI 固件为 Find X3 (`20061`) 原厂固件 `SLPI.HY.3.0-00262-SM8250AZL-1`（`8250.slpi.prodQ`），`slpi.b16` 内建 `sns_devinfo_sensor.c`、`sns_cct_sensor.c` + `oplus_cct_tcs3408_island.c`、`sns_cct_rear_sensor.c` + `oplus_cct_rear_tcs3408_island.c`（含 `20061 enable sensors`）、`sns_alsps_sensor.c`（`stk33502`）、`sns_mmc5603x_sensor.c`、`sns_lsm6dso_sensor.c`（证据：`evidence/06_tools_and_early_logs.txt`、`15_slpi_cct_strings.txt`、`19_slpi_devinfo_context.txt`）。
   - 4.19 原厂同一套 ODM/vendor 也是通过 SLPI 枚举出 37 个传感器（含 `tcs3408 Ambient Light`、`stk33502 Proximity`），AP 侧并无 TCS3408/STK33502 DT/I2C 驱动。因此 5.15 **必须修 SSC/SLPI 链路，不应重写 AP 侧驱动**。

2. **主根因：`SMEM_SENSOR` (item 130) 在启动早期被 `/vendor/lib/modules/5.15/oplus_sensor.ko` 以 `SOURCE_NUM=2`（5236 B）永久分配并写入错位结构，而 KSU `oplus_sensor4.ko`（`SOURCE_NUM=3`，7492 B）既来得太晚又存在 2256 B SMEM 越界写**：
   - **二进制实证**（`evidence/28_smem_alloc_disasm.txt`）：
     - `/vendor/lib/modules/5.15/oplus_sensor.ko` 在 `on post-fs`（`init.fx3-5.15.rc:1`）首先加载，调用 `qcom_smem_alloc(-1, 130, 0x1474 /* 5236 */)` 并按 `SOURCE_NUM=2`（`sizeof(struct sensor_vector)=380`）写入 `SMEM_SENSOR`。
     - Find X3 SLPI 固件按 `SOURCE_NUM=3`（`sizeof(struct sensor_vector)=568`，`sizeof(struct sensor_info)=0x1d44=7492`）解析 `SMEM_SENSOR`。
     - **为什么只有 `lsm6dso` 成功而 MAG/ALS/PROX/CCT/CCT_REAR 全部缺失**：`gsensor` 是 `s_vector[0]`（`sensor-type=0`），在 `SOURCE_NUM=2` 和 `3` 下偏移量都是 `4`（紧跟 `magic_num`）；其余物理传感器 `sensor-type >= 2` 全部偏移错位：
       | 传感器 | `sensor-type` | `SOURCE_NUM=2` 写入偏移 | `SOURCE_NUM=3` 期望偏移 |
       |---|---:|---:|---:|
       | `gsensor` (`lsm6dso`) | 0 | `4` | `4`（**一致，因此成功**） |
       | `msensor` (`mmc5603`/`ak0991x`) | 2 | `764` | `1140`（错位 +376 B） |
       | `lsensor` (ALS) | 3 | `1144` | `1708`（错位 +564 B） |
       | `psensor` (`stk33502`) | 4 | `1524` | `2276`（错位 +752 B） |
       | `cctsensor` (`tcs3408` 前) | 6 | `2284` | `3412`（错位 +1128 B） |
       | `cctrsensor` (`tcs3408` 后) | 7 | `2664` | `3980`（错位 +1316 B） |
   - **为什么当前运行时已加载 `oplus_sensor4.ko` 仍无光感，且现有 KSU 模块冷启动也有严重隐患**：
     1. **当前启动**：`on early-boot`（`init.vendor.sensors.rc:34` `write /sys/kernel/boot_slpi/boot 1`）时 SLPI 已按 `SOURCE_NUM=2` 启动并完成探测；00:38 手动加载 `oplus_sensor4.ko` 后从未重启 SLPI。
     2. **致命结构缺陷（含下次冷启动）**：`init.fx3-5.15.rc` 在 **`on post-fs`** 加载旧 `/vendor/lib/modules/5.15/oplus_sensor.ko`，早于 KSU `post-fs-data.sh`（**`on post-fs-data`**）。QCOM SMEM 一旦在本次启动内以 **5236 B** 分配 item 130，**不重启无法扩容**。后续 `oplus_sensor4.ko` 调用 `qcom_smem_alloc(-1, 130, 7492)` 返回 `-EEXIST`（代码忽略），`qcom_smem_get` 拿到的是 **5236 B 缓冲区**且驱动未校验 `smem_size`，随后直接 `memset(chip, 0, 7492)`（`oplus_sensor_devinfo.c:1505`）——**向 item 130 之后越界清零/覆写 2256 字节**（破坏相邻 SMEM 项或 SMEM 分区 canary）。
     3. **实测复现**（`evidence/23_slpi_ssr_test.txt`、`25_post_ssr_dmesg_slpi.txt`、`26_post_ssr_ipc_logs.txt`）：在 `oplus_sensor4.ko` 已覆写 SMEM 后尝试 `echo 1 > /sys/kernel/boot_slpi/ssr` 重启 SLPI，SLPI 正常收到 `STOP_ACK` 下线，但重新上电时 **`5c00000.qcom,ssc READY wait failed: -110`**（SMP2P 未收到 READY，随后 `boot` 重试因 `glink-edge` 未清理报 `-17/-EEXIST`，当前 `remoteproc1` 处于 `offline`，下次正常重启可恢复）。

3. **已排除的嫌疑（只读实证）**：
   - **Persist registry / ODM config 完好**：`/mnt/vendor/persist/sensors/registry/registry/` 中 `cct_platform.config`（I2C bus 5, slave `57/0x39`, irq 122, 2 rails）、`cct_rear_platform.config`（I2C bus 4, slave `57/0x39`, irq 121）、`alsps_platform.config`（I2C bus 5, slave `70/0x46`, irq 122, 2 rails）、`mmc5603x_0_platform.config`（I2C bus 1, slave `48/0x30`, 1 rail）均完整存在，且含 Find X3 原厂出厂校准值（`cct_platform.ch_scale.fac_cal`、`alsps_platform.prox.fac_cal`）。注：前置 `tcs3408_platform.config` / `cct_platform.config` 都是 **bus 5 / 0x39**，只有后置 `tcs3408r_platform.config` / `cct_rear_platform.config` 是 bus 4 / 0x39，与 DT `cctsensor@0` (bus 5) / `cctrsensor@0` (bus 4) 完全一致；`psensor@0` DT 的 `irq-number=129` 与 4.19 原厂 DT 一致（证据：`evidence/04_registry_contents.txt`、`09_dt_oplus_sensor.txt`、`16_cct_registry_and_odm.txt`）。
   - **AP 侧供电与 GPIO 无冲突**：`pm8150a_l10`（3000 mV, `sensor_vdd`）与 `pm8150a_l8`（1800 mV, `sensor_vddio`）均 `enabled`；TLMM GPIO 113/121/122/123/129 在 AP 侧全部为 `(MUX UNCLAIMED) (GPIO UNCLAIMED)`（证据：`evidence/17_rails_gpios_ssc_dt.txt`）。

4. **次级待验证风险（仅在修复 SMEM 首次分配并冷启动后若 I2C 仍缺时排查）**：
   - 对比 4.19 原厂 DT（`live-dt/soc/qcom,ssc@5c00000/`）与 5.15 实机 DT（`evidence/18_ssc_dt_and_ksu.txt`）：5.15 已有 `qcom,qmp-aop@c300000`，但 `qcom,ssc@5c00000` 缺少 `mboxes`、`mbox-names`、`qcom,signal-aop`。这可能影响 SLPI 的 AOP load-state 通知（以及 SLPI SSR 重启能力）。待干净的 7492 B `SMEM_SENSOR` 冷启动验证后再决定是否补回。

---

## 2. 最小、可回滚的修复方案

**核心原则**：必须在旧 `/vendor/lib/modules/5.15/oplus_sensor.ko`（`SOURCE_NUM=2`）**之前**完成唯一一次 `SMEM_SENSOR`（7492 B）分配，彻底消除 5236→7492 越界写，并且让 `SMEM_SENSOR` 在 `on early-boot`（SLPI 启动）前就绪。

### 推荐方案 A（最干净、符合 `MODULE_LAYOUT.md`）：直接替换 vendor 分区中的 `oplus_sensor.ko`
1. 用 `sensors-source-num4-padals/src` 源码（`SOURCE_NUM=3` + `pad_als_data_init()`，恢复原模块名 `oplus_sensor` 与驱动名 `sensor_devinfo`，并加上防御性校验：`if (smem_size < sizeof(struct sensor_info)) return -ENOSPC;`）编译 `oplus_sensor.ko`。
2. 替换 `/home/bruce/coloros_port/build/portrom/images/vendor/lib/modules/5.15/oplus_sensor.ko`，通过 `mk_erofs.sh vendor` 重新打包 `vendor.img` 并在用户批准后通过 `fastbootd` 刷入 `vendor`。
3. 禁用/移除 KSU 模块 `/data/adb/modules/fx3-sensor-num3`（避免重复 unbind/insmod）。
4. **回滚方式**：保留原 `oplus_sensor.ko` 备份或刷回上一版 `vendor.img`。

### 备选方案 B（不刷 `vendor`，复用 `boot54` 思路）：在 `boot.img` ramdisk 中预加载 `oplus_sensor.ko`
- 类似已验证的 `sensors-source-num-20261208/pack-boot54.py`，把编译好的 `oplus_sensor.ko`（`SOURCE_NUM=3` + `pad_als_data_init()` + `smem_size` 校验）放入 ramdisk `lib/modules/5.15/` 并追加到 `modules.load` / `modules.dep`（依赖 `smem.ko`）。
- 这样第一阶段就会先加载 `SOURCE_NUM=3`（7492 B）模块；到了 `on post-fs`，`vendor_modprobe` 尝试加载旧 `oplus_sensor.ko` 时内核因同名模块已存在直接返回 `-EEXIST` 跳过，**零 SMEM 越界写**，且在 `on early-boot` 启动 SLPI 前 `SMEM_SENSOR` 已完全正确。
- 同时禁用 `/data/adb/modules/fx3-sensor-num3`。
- **回滚方式**：刷回 `boot53`（`boot-dmic-fix.img`）即可一键回滚，不触碰 `vendor.img`。

> [!WARNING]
> **强烈建议在下一次重启前先禁用或移除 `/data/adb/modules/fx3-sensor-num3`**（或确保它不会在 `SOURCE_NUM=2` 的旧 `oplus_sensor.ko` 之后运行），因为 `oplus_sensor4.ko` 在 `smem_size=5236` 上执行 `memset(..., 7492)` 会越界破坏 2256 字节 SMEM 内存。

---

## 3. 验收命令（冷启动修复后只读执行）

```sh
SERIAL=192.168.144.247:5555
adb -s $SERIAL shell 'su -c "cat /sys/class/remoteproc/remoteproc1/state"'
# 期望: running

adb -s $SERIAL shell 'dumpsys sensorservice | grep -E "Total |android.sensor.light|android.sensor.proximity|android.sensor.magnetic_field|tcs3408|stk33502"'
# 期望: Total > 21，出现 android.sensor.light(5)、android.sensor.proximity(8)、android.sensor.magnetic_field(2)

adb -s $SERIAL shell 'dumpsys display | grep -E "mLightSensor|mRegisteredLightSensor|mAmbientLux"'
# 期望: mLightSensor != null, mAmbientLux >= 0
```

---

## 4. 证据索引与当前设备状态

- `evidence/01_persist_and_configs.txt`、`04_registry_contents.txt`、`16_cct_registry_and_odm.txt`：persist registry、ODM/vendor JSON、factory cal 完好性实证。
- `evidence/06_tools_and_early_logs.txt`、`15_slpi_cct_strings.txt`、`19_slpi_devinfo_context.txt`、`20_slpi_devinfo_funcs.txt`：SLPI 固件 `20061` 内建 `sns_devinfo_sensor` / `sns_cct_sensor` (`tcs3408`) / `sns_alsps_sensor` (`stk33502`) / `sns_mmc5603x` 实证。
- `evidence/09_dt_oplus_sensor.txt`、`17_rails_gpios_ssc_dt.txt`、`18_ssc_dt_and_ksu.txt`：DT `oplus_sensor`、`pm8150a_l10/l8`、TLMM GPIO 110–135、`qcom,ssc@5c00000` 与 `qcom,qmp-aop@c300000` 对比。
- `evidence/28_smem_alloc_disasm.txt`：旧 `oplus_sensor.ko`（`0x1474=5236`）vs `oplus_sensor4.ko`（`0x1d44=7492`）的 `qcom_smem_alloc` 反汇编实证。
- `evidence/23_slpi_ssr_test.txt`、`25_post_ssr_dmesg_slpi.txt`、`26_post_ssr_ipc_logs.txt`、`27_slpi_boot_retry.txt`：SLPI SSR 测试记录。
- **当前设备状态备注**：未重启、未刷机、未修改 persist registry（仅在 `/data/local/tmp/sensors_list.txt.bak-20261209` 留了一份只读备份）；因触发 `/sys/kernel/boot_slpi/ssr` 后 SLPI 启动超时（`-110`），当前 `remoteproc1` 处于 `offline`，下次正常重启恢复。

---

## 5. 实现与部署记录（2026-12-09 01:05–01:08 CST）

### 5.1 SMEM 越界防护补丁（同时用于今晚 KSU 测试与明天正式刷机）
- 关键算术验证：在 `SOURCE_NUM=3`（`sizeof(struct sensor_vector)=568`）下，所有物理传感器 `s_vector[0..8]`（ACCEL/GYRO/MAG/LIGHT/PROXIMITY/SAR/CCT/CCT_REAR/BAROMETER）的末字节偏移为 `4 + 9*568 = 5116 B`，**完全落在旧 `oplus_sensor.ko` 分配的 `5236 B` SMEM 缓冲区内**；真正造成 2256 B 越界的是无边界的 `memset(chip, 0, 7492)` 和 `a_vector[0..7]` 写入。
- 补丁修改（`build_ksu/src/oplus_sensor_devinfo.c` & `build_vendor/src/oplus_sensor_devinfo.c`）：
  1. `memset(chip, 0, min_t(size_t, smem_size, sizeof(struct sensor_info)))`；
  2. `oplus_sensor_parse_dts(pdev, smem_size)` 对每个 `s_vector[sensor_type]` 与 `a_vector[sensor_type]` 校验 `end_off <= smem_size`，越界则打 `pr_warn` 并跳过，彻底杜绝 SMEM 踩踏。
- 产物与 SHA-256（`vermagic: 5.15.197-o-g5f6c469e916c-dirty SMP preempt mod_unload modversions aarch64`，证据：`evidence/29_build_verification.txt`）：
  - **今晚 KSU 测试模块**：`build_ksu/oplus_sensor5.ko`（驱动名 `sensor_devinf5`，SHA-256 `0542656072099d8806ae380793bc116570ebc86460b1a2c098fe29bb50d1730f`）
  - **明天正式刷机模块**：`build_vendor/oplus_sensor.stripped.ko`（标准模块名 `oplus_sensor`、驱动名 `sensor_devinfo`，SHA-256 `131669b5e96e235c92c109c5be0c541e5927864b9f9b1e9c5ec98b60d5e37797`）

### 5.2 今晚 KSU 部署状态与回滚
- 已将原 `/data/adb/modules/fx3-sensor-num3`（v2.0，`oplus_sensor4.ko`）完整备份至设备 `/data/local/tmp/fx3-sensor-num3-v2.0-backup/`。
- 已升级部署 `/data/adb/modules/fx3-sensor-num3` 至 **v2.1**（`oplus_sensor5.ko` + 更新的 `post-fs-data.sh`、`module.prop`）。
- 实机 `insmod` 验证：`oplus_sensor5.ko` 加载 `rc=0`（ABI/CFI/vermagic 完全通过）；由于本次启动早前 `oplus_sensor4.ko` 越界及 SLPI SSR 超时导致 SMEM hwspinlock 处于卡死状态（`qcom_smem_alloc` 1000 ms 超时返回 `-14`），**需要一次正常冷重启**让 `post-fs-data.sh` 在 `on early-boot`（SLPI 启动）之前以零越界方式写入 `s_vector[0..8]` 并验证自动亮度。
- **今晚 KSU 回滚命令**（如需退回 v2.0 或禁用）：
  ```sh
  # 禁用模块（恢复纯原厂）
  adb -s 192.168.144.247:5555 shell 'su -c "touch /data/adb/modules/fx3-sensor-num3/disable"'
  # 或还原 v2.0 备份
  adb -s 192.168.144.247:5555 shell 'su -c "rm -rf /data/adb/modules/fx3-sensor-num3 && cp -a /data/local/tmp/fx3-sensor-num3-v2.0-backup /data/adb/modules/fx3-sensor-num3"'
  ```

### 5.3 明天正式刷机步骤（完整 7492 B，含 `a_vector` 虚拟传感器）
```sh
# 1. 备份并替换 vendor 暂存区模块
cp -a /home/bruce/coloros_port/build/portrom/images/vendor/lib/modules/5.15/oplus_sensor.ko \
      /home/bruce/coloros_port/build/portrom/images/vendor/lib/modules/5.15/oplus_sensor.ko.bak
cp /home/bruce/kernel_build/fx3_device_analysis/bringup-20261207/auto-brightness-neon-20261209/build_vendor/oplus_sensor.stripped.ko \
   /home/bruce/coloros_port/build/portrom/images/vendor/lib/modules/5.15/oplus_sensor.ko
chmod 644 /home/bruce/coloros_port/build/portrom/images/vendor/lib/modules/5.15/oplus_sensor.ko

# 2. 打包 vendor.img（确认 staging 目录与手机当前 /vendor/lib/modules/5.15 的 43 个模块一致后再打包）
cd /home/bruce/coloros_port && bash mk_erofs.sh vendor

# 3. 禁用 KSU 临时模块并 fastbootd 刷入 vendor
adb -s 192.168.144.247:5555 shell 'su -c "touch /data/adb/modules/fx3-sensor-num3/disable"'
adb reboot fastboot
fastboot -s 7f95dee9 flash vendor <new_vendor.img>
fastboot -s 7f95dee9 reboot
```

---

## 6. 今晚冷启动验收结果（KSU v2.1 `oplus_sensor5.ko`，2026-12-09 01:09 CST）

证据：`evidence/31_coldboot_ksu_v21_verify.txt`、`32_coldboot_early_logs.txt`、`33_coldboot_snsfeature_check.txt`。

- **验证通过项**：
  - `post-fs-data.sh` 在 `on post-fs-data`（`on early-boot` 启动 SLPI 之前）无报错完成：`unbind sensor_devinfo` → `insmod oplus_sensor5.ko rc=0`，`sensor_devinf5` 正常绑定 `soc:oplus_sensor`，`/proc/sensor/pad_als/row_coe = 110 110`。
  - 四个子系统（`lpass`、`ssc`、`turing`、`esoc0`）全部正常 `running`；`oplusSensor@1.0-service`、`oplus_sensor_fb`、`sscrpcd`、`sensors.qti` 均正常运行，**彻底消除了 v2.0 `oplus_sensor4.ko` 的 2256 B SMEM 越界写风险**。
- **仍未解决项**：
  - `dumpsys sensorservice` 仍为 `Total 21 h/w sensors`（仅有 SPI `lsm6dso` + 虚拟传感器），`mLightSensor=null`、`mAmbientLux=-1.0`。
- **由此锁定的明天实机刷机二分目标（仅剩两个候选）**：
  1. **首选（明天先刷 `vendor.img` 替换 `oplus_sensor.stripped.ko`）**：排除 SLPI 在 `smem_get_addr(130, &size)` 中因 `size == 5236 < 7492`（由旧 `oplus_sensor.ko` 在 `on post-fs` 首次分配定长导致）直接拒收 `SMEM_SENSOR` 的可能。
  2. **若刷入完整 7492 B `oplus_sensor.ko` 后仍为 21 个传感器**：则根因锁定为 `qcom,ssc@5c00000` DT 缺失 4.19 原厂的 **`mboxes` + `mbox-names` + `qcom,signal-aop`**（指向已有节点 `qcom,qmp-aop@c300000`），导致 AOP 未收到 SLPI load-state / sensor island 电源投票（旁证：`logcat` 出现 `vendor.oplus.hardware.rpmh-V1-service: get SLPI_ISLAND data failed!`）。


