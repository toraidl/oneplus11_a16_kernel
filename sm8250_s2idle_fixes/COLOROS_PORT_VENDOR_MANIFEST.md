# SM8250 Linux 5.15 ColorOS 17 `vendor` / `boot` 固化依赖清单（供 `~/coloros_port` 采用）

> 生成日期：2026-12-14  
> 适用内核 ABI：`5.15.197-o-g5f6c469e916c-dirty SMP preempt mod_unload modversions aarch64`  
> 目标：实现 **零硬件 KSU 模块依赖（Zero Hardware-KSU）**，所有驱动、配置与启动项全部原生固化至 `boot` 与 `vendor` 分区（SELinux `Enforcing`），为后续移除内核内置 KSU、切换为 **LKM KSU** 做好准备。

---

## 1. SM8250 双机型通用 `boot` Ramdisk 固化项（`/lib/modules/5.15/`）

> **打包强约束**：重打包 `boot.img` 时 **必须完整保留 ramdisk 尾部的 `#BOOTCONFIG` trailer**（8T 为 `612 B`，Find X3 为 `156 B`，4 字节对齐）；严禁使用会剥离 `#BOOTCONFIG` 的旧版 `magiskboot repack` 直接覆盖。

| 模块路径 | SHA-256 | 来源补丁 / 作用 |
| :--- | :--- | :--- |
| `lib/modules/5.15/arm_smmu.ko` | `0b918bdbcb5a63a6cada76916f5903d8144253ee0c73fd245456df2e5395d4ae` | `arm-smmu` retention v2：修复 `s2idle` 唤醒后 SMMU 上下文丢失/崩溃 |
| `lib/modules/5.15/qpnp-smb5-main.ko` | `00764d03135178d7847768f4cb6fbc6d54ff661af93ccd1a84caf70cbe3c3e37` | [0004-qpnp-smb5-clear-pd-suspend-voter-and-2s-ext-otg.patch](patches/0004-qpnp-smb5-clear-pd-suspend-voter-and-2s-ext-otg.patch)：1) 清除 `PD_SUSPEND_SUPPORTED_VOTER` 泄漏；2) 基于 DT `oplus,mp2650-charger` 自动识别 2S 主板，禁止写 PM8150B `DCDC_CMD_OTG_REG` 并委托 MP2650 输出 5V OTG；3) 屏蔽 SVOOC 期间 0/2mA USB 挂起；4) 对齐原厂 `oplus_battery_msm8250.c:1635` 强制挂起 PM8150B USBIN + `CHG_DISABLE(EXT_MP2650_VOTER)`，彻底消除 25k/s `aicl-done` 中断风暴与 8Hz 充电状态抖动 |
| `lib/modules/5.15/oplus_fastchg.ko` | `49bc11c26b935c57a0588863bd77f111a5f833e6965fd16d06a6aa9e9a754752` | [0005-oplus-fastchg-2s-mp2650-otg-boost.patch](patches/0005-oplus-fastchg-2s-mp2650-otg-boost.patch)：8T 2S MP2650 5V OTG 升压回调与 `otg_active` 互斥保护（Find X3 `boot` 未内置此独立模块则不需额外添加） |
| `lib/modules/5.15/usbpd.ko`（8T） | `7e0ff44a436baf607d259b64777e120a07e55caa7965e1651da2eb054c457e4c` | 打通 `usbpd` ↔ `qpnp-smb5-main` 14 个 IIO 通道，支持 PD/Type-C 角色切换 |
| `lib/modules/5.15/dwc3-msm.ko`（8T） | `4d022ed658b51457a03fc8bdddf154dfc70e0582c1b5bce752613909faacef58` | SM8250 DWC3 角色切换/OTG 适配 |

---

## 2. SM8250 双机型通用 `vendor` 固化项（8T 与 Find X3 共用）

### 2.1 内核模块（`/vendor/lib/modules/5.15/`，权限 `0 0 0644`，SELinux `u:object_r:vendor_file:s0`）

| 文件名 | 操作 | SHA-256 | `modules.dep` 依赖 | 作用 |
| :--- | :--- | :--- | :--- | :--- |
| `fx3_mhi_net.ko` | 替换 | `41636b6b3910fc3418f0c75564f297742a1c18ad4242e23911a708e5c3662768` | （保持原有） | 增加 PM notifier，修复 SDX55M MHI 休眠/唤醒网络挂起 |
| `smp2p_sleepstate.ko` | 新增 | `108c2e896b3ae74bff23ff78da6a68b7b53f9cad2e61284d866199fcb57e0506` | `smp2p_sleepstate.ko:` | 绑定 `soc:qcom,smp2p_sleepstate`，休眠时向 SLPI 发送 `AP_SUSPEND`，消除 200ms `glink-native-slpi`/`qrtr_ws` 唤醒风暴 |
| `sm8250_bt_wakeup_fix.ko` | 新增 | `f24856e062dd42d1eec48e949b6b55bf3052dd4b17f706f04b179ca958ab0de5` | `sm8250_bt_wakeup_fix.ko:` | 通过 DT `compatible = "qcom,msm-geni-serial-hs"` 自动发现蓝牙 UART 唤醒中断（8T IRQ 459 / Find X3 IRQ 452），在 `suspend_late`/`resume_early` 对称抑制，将 `hs_uart_wakeup` 降至 0 |
| `sm8250_cnss_s2idle_fix.ko` | 新增 | `1b21899bd399f93f31f4ca857e9789e2b30d59494188fb1285499e1022ae694b` | `sm8250_cnss_s2idle_fix.ko: cnss2.ko` | 解决 QCA6390 `s2idle` PCIe 休眠/恢复异常（需在 `qca_cld3_wlan` 就绪后加载） |

### 2.2 Wi-Fi 配置文件（两处必须同步修改）
- `vendor/firmware/wlan/qca_cld/qca_cld3_wlan/WCNSS_qcom_cfg.ini`
- `vendor/etc/wifi/qca6390/WCNSS_qcom_cfg.ini`

必须确保包含以下三项（位于 `END` 之前）：
```ini
gEnableLpassSupport=0
gSuspendMode=2
gRuntimePM=0
```
> 说明：`gSuspendMode=2`（WoW）配合 `arm_smmu.ko` retention v2 与 `sm8250_cnss_s2idle_fix.ko` 可避免 5.15 `wiphy_suspend()` 主动 Deauth 断网。

### 2.3 `init` 启动编排（`etc/init/hw/init.sm8250-5.15.rc` / `init.fx3-5.15.rc`）
1. 在 `*_input_modules`（`on post-fs` 同步加载）追加：`smp2p_sleepstate sm8250_bt_wakeup_fix`
2. 在 `on property:vendor.wlan.*_compat_ready=1` 触发新增的 oneshot 服务（`seclabel u:r:vendor_modprobe:s0`）：
   ```rc
   service <dev>_s2idle_wlan_fix /vendor/bin/vendor_modprobe.sh -d /vendor/lib/modules/5.15 sm8250_cnss_s2idle_fix
       disabled
       oneshot
       seclabel u:r:vendor_modprobe:s0
   ```

---

## 3. OnePlus 8T (`kebab` / `KB2000`) 专属 `vendor` 固化项

### 3.1 专属内核模块（`/vendor/lib/modules/5.15/`）
| 文件名 | 操作 | SHA-256 | `modules.dep` 依赖 | 加载位置 (`init.sm8250-5.15.rc`) | 作用 |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `camera.ko` | 替换 | `732bead8515e2e90d07850538e1f20adf155b53927bd9f550f19ef0e3618abed` | （保持原有） | `sm8250_camera_modules` | [0003-cam-ois-lc898124-sm8250-fix.patch](patches/0003-cam-ois-lc898124-sm8250-fix.patch)：修复 `LC898124` OIS 陀螺仪识别与上电时序 |
| `nxp-nci.ko` | 新增 | `2c905c2c92afdc5ed1bf7eea95ec2d5ed01a646e880ac84e56e617278cf1c7a8` | `nxp-nci.ko:` | `sm8250_input_modules` | 5.15 NFC 驱动（生成 `/dev/nq-nci`，匹配 ODM NFC HAL） |
| `oplus_bsp_tri_key.ko` | 新增 | `922641211f73d33f5f7f77b0912eff0c245920eaa9a78e14defa4a3296966f5f` | `oplus_bsp_tri_key.ko: panel_event_notifier.ko` | `sm8250_input_modules` | 一加 8T 三段式开关核心驱动 |
| `oplus_bsp_ist_up.ko` | 新增 | `648894b1f2fc006946543b855052262eb093c05f3a9d7a168b006f019d087717` | `oplus_bsp_ist_up.ko: oplus_bsp_tri_key.ko` | `sm8250_input_modules` | 三段式霍尔传感器（上） |
| `oplus_bsp_ist_down.ko` | 新增 | `c7cb387f77b76d8ffb7e41bd729d5995e4951dd71321d66c9ab04c83deb175e1` | `oplus_bsp_ist_down.ko: oplus_bsp_tri_key.ko` | `sm8250_input_modules` | 三段式霍尔传感器（下） |

### 3.2 启动提速配置修改（`fstab.qcom` & `init.target.rc`）
1. **`vendor/etc/fstab.qcom`**：删除 3 条在 `late-fs` 阶段无法挂载且各卡超时 ~6s 的无效 `latemount` `loop@` `my_reserve` 项（共节省 `~17.5s`）。
2. **`vendor/etc/init/hw/init.target.rc`**：删除 `on late-fs` 下的重复 `mount erofs loop@/data/reserve/reserve.img /mnt/vendor/my_reserve ro`（此时 `/data` 尚未挂载），**仅保留 `on post-fs-data` 的单次挂载**（保留完整 `/my_reserve` 与音频/应用 overlay）。

### 3.3 打包参数与 Gate G0 基线
- `mkfs.erofs` 参数：`-zlz4hc,12 -C16384 -T 1648635685 --mount-point=/vendor`
- SELinux 计数不变量：`same_process_hal_file=302`、`vendor_qti_init_shell_exec=14`、`vendor_firmware_file=61`、`vendor_modinstall-sh_exec=1`
- 最新基线镜像：`vendor-kebab-5.15-noksu-20261214.img`（SHA-256 `8e8c49bee980fba1507879c1e55ee5f97adfa666a50a6787f7a1e57742231eec`，`137` boot + `48` vendor 模块全量 ABI Gate PASS）

---

## 4. OPPO Find X3 (`OP4E5D` / `PEDM00`) 专属 `vendor` 固化项

> 底座为 `r5`（`8898ff50`，已内置 Goodix FOD `goodix_optical_fp.ko`、`qcom_esoc.ko`、`mhi_pci_generic.ko`、`rmnet.ko`、`fx3_rmnet_ctl.ko`、`netmgr_config.xml` 与 `vroot2` SELinux）。在其上叠加第 2 节通用 s2idle 套件与以下专属固化项：

### 4.1 专属内核模块（`/vendor/lib/modules/5.15/`）
| 文件名 | 操作 | SHA-256 | `modules.dep` 依赖 | 加载位置 (`init.fx3-5.15.rc`) | 作用 |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `camera.ko` | 替换 | `cea2df84877f08694d55eef4383de988874919d79d9a66cd986c729c2fa3a496` | `camera.ko: leds-qpnp-flash-v2.ko synx-driver.ko` | `fx3_camera_modules` | Find X3 5.15 相机驱动（SYNX + CVP 完整版） |
| `leds-qpnp-flash-v2.ko` | 替换 | `f244ed4a9e77848114355ef645d830d6356b306b9263368fd43fbc804946d7ba` | `leds-qpnp-flash-v2.ko:` | `fx3_camera_modules` | 闪光灯驱动（与新 `camera.ko` 配套） |
| `synx-driver.ko` | 新增 | `2b25d5313828024960fd2c3d6db04ed6e4e9ea0bd5722ce8c0c4ce170d4df290` | `synx-driver.ko:` | `fx3_camera_modules` | 相机/CVP 同步栅栏驱动 |
| `videocc-sm8250.ko` | 新增 | `6afce704c906d49633db8100baafbcb091c78d387c2e05b650ae7770ac4d1fcc` | `videocc-sm8250.ko:` | `fx3_camera_modules` | SM8250 视频时钟控制器驱动 |
| `msm-cvp.ko` | 新增 | `801be9612f61d31fe7fdad74869cb36a225a70149c79c788510bccefc424a17c` | `msm-cvp.ko: synx-driver.ko` | `fx3_camera_modules` | CVP 视觉协处理器驱动 |
| `oplus_sensor.ko` | 替换（原 `oplus_sensor6.ko`） | `da8d0a80332bf4dbe9221320549d45b2f243d3da8c2e9af58ef3cac205be3f83` | `oplus_sensor.ko:` | `fx3_input_modules` | 6792B 4.19 ABI 兼容传感器信息驱动（替代 `fx3-sensor-num3` KSU 模块的 unbind+insmod 方案） |
| `mhi_dev_satellite.ko` | 新增 | `91ba9fcfe185f1b4baed6390e9ac19d9fc0e9ecdeae711f5ad67a6a8919fa062` | `mhi_dev_satellite.ko:` | `fx3_modem_mhi` | MHI satellite 通道驱动（替代 `service.d/fx3-satellite.sh`） |

### 4.2 打包参数与 Gate G0 基线
- `mkfs.erofs` 参数：`-zlz4hc,1 -T 1648635685 --mount-point=/vendor`
- SELinux 计数不变量：`same_process_hal_file=147`、`vendor_qti_init_shell_exec=14`、`vendor_firmware_file=61`
- 最新基线镜像：`vendor-fx3-5.15-noksu-20261214.img`（SHA-256 `89cfc34dfa4ee3b40f7528a98ef1d58a4f94b5034486c2679119cbba0c490296`，`136` boot + `45` vendor 模块全量 ABI Gate PASS）

---

## 5. `~/coloros_port` 接入与后续切换 LKM KSU 注意事项

1. **自动化打包脚本参考**：[pack_noksu_vendor_20261214.py](pack-baseline-20261213/pack_noksu_vendor_20261214.py) 与 [pack_sm8250_s2idle_baselines.py](pack-baseline-20261213/pack_sm8250_s2idle_baselines.py)，均内置全量 Boot+Vendor ABI CRC Gate、`fsck.erofs` 与 `extract.erofs` 回读校验（Gate G0）。
2. **新增 `.ko` 的 `fs_config` / `file_contexts` 模板**：
   - `vendor_fs_config` 追加：`vendor/lib/modules/5.15/<name>.ko 0 0 0644`
   - `vendor_file_contexts` 追加：`/vendor/lib/modules/5\.15/<escaped_name>\.ko u:object_r:vendor_file:s0`
3. **LKM KernelSU `v3.3.2`（`KSU_VERSION=32767`）已验证落地（2026-12-14）**：
   - 双机硬件功能已完全脱离 KSU 模块与 `/data/adb/service.d`，内核已切换为纯净无内置 KSU 的 `Image-control-noksu-v3.2.2`（`8,638/8,638` 符号 CRC 与内置 KSU 版零差异），通过 ramdisk 注入 `ksuinit-aarch64` + 同源编译裁剪的 `kernelsu.stripped.ko`（`6af26c5d`，Gate `G-LKM-1` 6/6 PASS）加载；
   - **8T 基线**：LKM `boot-kebab-5.15-ksulkm-v3.3.2-20261214.img`（`d9411581...`，`#BOOTCONFIG=612 B`）/ 纯净无 KSU `boot-kebab-5.15-noksu-20261214.img`（`ea87a9c7...`）；
   - **Find X3 基线**：LKM `boot-fx3-5.15-ksulkm-v3.3.2-20261214.img`（`6e06ba5b...`，`#BOOTCONFIG=156 B`）/ 纯净无 KSU `boot-fx3-5.15-noksu-20261214.img`（`9907bf03...`）；
   - 配套打包脚本：[pack_lkm_boot.py](../sm8250_ksu_lkm/scripts/pack_lkm_boot.py)，构建与校验脚本：[build_ksu_lkm.sh](../sm8250_ksu_lkm/scripts/build_ksu_lkm.sh)、[verify_ksu_lkm.py](../sm8250_ksu_lkm/scripts/verify_ksu_lkm.py)；
   - 注意：务必保证 `/data/adb/ksud` 为 `3.3.2 (uapi: 7)`（与 `kernelsu.ko` `32767` 一致），并在 SM8250 ColorOS 17 上将 KernelSU 管理器设置 `enable_blur=false`（或切换 Material 风格）以规避 Miuix 实时毛玻璃在 Adreno 650 KGSL 上的渲染卡死。
