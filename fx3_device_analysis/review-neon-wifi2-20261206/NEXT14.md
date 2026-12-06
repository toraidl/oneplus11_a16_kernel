# SM8250 / QCA6390 Android 原生 WiFi 集成方案（5.15 内核 + `/data` 模块）

## 1. Stock 4.19 原生启动链条（源码与 init 依据）

1. **驱动加载时机**：
   - 4.19 内核内建 `pci-msm` 与 `cnss2`，开机即 probe `b0000000.qcom,cnss-qca6390`。
   - `on post-fs-data`（`vendor_meta/init.target.rc:137`）：`write /sys/devices/platform/soc/b0000000.qcom,cnss-qca6390/fs_ready 1` → 调 4.19 `cnss2/main.c:2463-2501` `fs_ready_store()` 投递 `CNSS_DRIVER_EVENT_COLD_BOOT_CAL_START`，完成冷启动校准。
   - `on boot`（`vendor_meta/init.target.rc:205-206`）：`exec_background u:r:vendor_modprobe:s0 -- /vendor/bin/modprobe -a -d /vendor/lib/modules/ qca_cld3_qca6390 qca_cld3_qca6490`，调 `wlan_hdd_main.c:16774,18208` `hdd_module_init()` 注册 `wlan0`。
2. **服务先后顺序**：
   - `core`：`vendor.qrtr-ns`（`init.qcom.rc:626`）、`cnss-daemon` 先启动，提供 QMI IPC 与校准存储。
   - `post-fs-data`：`mkdir /data/vendor/wifi/...`（`init.qcom.rc:334-341`）、`setprop wifi.interface wlan0`（`init.qcom.rc:215`）、写 `fs_ready 1`。
   - `on boot` / `class main`：`modprobe qca_cld3_qca6390` → `wificond`、`android.hardware.wifi@1.0-service`（`vendor.wifi_hal_legacy`）、`oplus_wifi_aidl_service`、`wifiserver`（由 `init.qcom.rc:69` import 的 `/odm/etc/init/hw/init.oplus.wifi.rc` 管理）。
   - UI 打开 WiFi：`WifiService` → `android.hardware.wifi@1.0-service`（`DriverTool::IsDriverLoaded/LoadDriver`）→ `wificond` → 按需拉起 `wpa_supplicant`（`init.qcom.rc:659-677`，`disabled oneshot`，HIDL `ISupplicant`）。
3. **固件/校准谁来取（MHI 直读 vs QMI vs `cnss-daemon`）**：
   - **MHI 主固件（`amss.bin`/`m3.bin`）**：内核 `cnss2` + MHI **直读** `request_firmware()`（4.19 `cnss2/pci.c:3575`），不经 `cnss-daemon`。
   - **BDF/regdb（`bdwlan.bin`/`regdb.bin`）**：内核 `cnss2` 调 `request_firmware[_no_cache]()`（4.19 `cnss2/qmi.c:690,782-784`）经 QMI WLFW 下发。
   - **校准文件（`wlfw_cal_01.bin`）与 QDSS**：才走 `cnss-daemon`（5.15 `cnss2/main.c:1075-1081` `cnss_plat_ipc_qmi_file_upload/download` 与 4.19 `cnss2/genl.c:157`），落盘在 `/data/vendor/wifi/`。
4. **Stock `WLAN_INI_FILE` 命中机制**：
   - 4.19 `qcacld-3.0/core/hdd/inc/wlan_hdd_misc.h:45-49`：`OPLUS_BUG_STABILITY` 宏下为 `"wlan/WCNSS_qcom_cfg.ini"`（否则 `"wlan/qca_cld/" PREFIX "WCNSS_qcom_cfg.ini"`，`PREFIX` 来自 `Kbuild:3365` `MULTI_IF_NAME`），由 `wlan_hdd_main.c:11822` `cfg_parse()` 调 `request_firmware()`。
   - 4.19 `drivers/base/firmware_loader/main.c:285-295` 静态 `fw_path[]` 依次搜索 `"/data/misc/firmware/active"` → cmdline `firmware_class.path` → `"/lib/firmware"`。

## 2. 当前 UI 打不开 WiFi 的 5 个根因与判别命令

| # | 根因 | 依据 | 判别命令 |
|---|---|---|---|
| 1 | **加载时序晚于 `on boot`**：`init.target.rc:206` 在 `on boot` 先 `modprobe` 4.19 旧 `.ko`（vermagic 失败），此时 `capture.sh` (~13s) 尚未加载 5.15 模块，HAL/Framework 首次初始化直接失败 | `init.target.rc:137,206` | `logcat -d \| grep -iE "WifiHAL\|WifiNative\|WifiService\|vendor_modprobe"` |
| 2 | **模块名与 HAL `IsDriverLoaded()` 不匹配**：HAL 编入 `WIFI_DRIVER_MODULE_NAME=qca_cld3_qca6390`（`vendor-file-list.txt:41`）并查 `wlan.driver.status=ok` / `/proc/modules`；当前加载的是 `qca_cld3_wlan` 且未置属性，UI 打开时 HAL 仍试图 `insmod /vendor/lib/modules/qca_cld3_qca6390.ko` 报 `ENOEXEC` | `vendor-file-list.txt:41`; AOSP `wifi_hal_common.cpp` | `getprop wlan.driver.status`; `ls /sys/module \| grep qca`; `logcat -d \| grep -i "Failed to load WiFi driver"` |
| 3 | **`wifiserver` 为 `stopped`**：Oplus 专有服务在 `on boot` 阶段因 `wlan0`/`qca_cld3`/HAL 未就绪而启动失败退出（或依赖未满足的 `wlan.driver.status` 触发器），13s 晚加载不会重新拉起它 | `init.qcom.rc:69` (`init.oplus.wifi.rc`) | `grep -rn "wifiserver" /odm/etc/init/ /vendor/etc/init/`; `logcat -d \| grep -i wifiserver` |
| 4 | **`/data/local/tmp/fw` 路径与 SELinux 域违规**：`shell_data_file` 非合法固件域，且手工覆盖全局 `firmware_class.path` 会波及非 WiFi 子系统 | `dmesg` AVC | `getenforce`; `dmesg \| grep -i "avc:.*denied" \| grep -iE "wifi\|wlan\|cnss\|tmp"` |
| 5 | **缺失 `fs_ready 1` 与 idle shutdown 风险**：`post-fs-data` 时 `cnss2` 未就绪导致 `fs_ready` 写失败；未关 `gInterfaceChangeWait`/`gRuntimePM` 时，接口 `down` 10s（4.19 `hdd_config.h:154` 默认 `10000` ms，非 250ms）后触发 `hdd_psoc_idle_shutdown` 断电，因 `cnss_suspend_pci_link()` 为空 stub 再次开启即挂死 | `init.target.rc:137`; `hdd_config.h:154` | `dmesg \| grep -E "fs_ready\|COLD_BOOT_CAL\|Psoc idle timeout\|psoc idle timer"` |

## 3. 原生集成方案（模块放 `/data`，不改 `/vendor`）

### 3.1 DT 改动：加 `qcom,same-dt-multi-dev;`（不要用 `qcom,converged-dt`！）
- 5.15 `cnss2/main.c:4844-4853`：`cnss_use_fw_path_with_prefix()` 对 `qcom,same-dt-multi-dev` 返回 `true` → `pci.c:6277-6280` 自动加 `qca6390/` 前缀，直接复用 `/vendor/firmware_mnt/image/qca6390/`。
- **避坑**：不要加 `qcom,converged-dt`，否则 `cnss_dt_type()`（`main.c:5056-5070`）返回 `CNSS_DTT_CONVERGED`，会进入 `cnss_get_dev_cfg_node()`（`main.c:4992-5035`）强制要求 `wlan_sw_ctrl` GPIO 和 `chip_cfg` 子节点导致 probe 失败。

### 3.2 固件与 INI 标准放置表（不改 `/vendor`，不建 flat 软链）
5.15 `firmware_loader/main.c:471-520` 支持逗号分隔多搜索路径，统一设为：
`/data/vendor/wifi/fw,/vendor/firmware_mnt/image,/vendor/firmware`

| 文件 | 放置路径 | 权限 / SELinux 域 | 说明 |
|---|---|---|---|
| `amss.bin` / `m3.bin` / `bdwlan.bin` / `regdb.bin` | 原厂 `/vendor/firmware_mnt/image/qca6390/*` | 只读原厂 | DT 加 `qcom,same-dt-multi-dev;` 后直连命中 |
| `WCNSS_qcom_cfg.ini` | `/data/vendor/wifi/fw/wlan/qca_cld/qca_cld3_wlan/WCNSS_qcom_cfg.ini` | `0644 wifi wifi` (`wifi_vendor_data_file`) | 从原厂复制，并在 `END` 前加 `gInterfaceChangeWait=0` 与 `gRuntimePM=0` |
| `wlfw_cal_01.bin` | `/data/vendor/wifi/` | `0660 wifi wifi` | `cnss-daemon` 原生路径，勿改动 |
| 5.15 WiFi `.ko` | `/data/vendor/wifi/modules/*.ko` | `0644 root root` | 替代 `/data/local/tmp`，开机自动加载 |

- **`gInterfaceChangeWait` / `gRuntimePM` 结论**：**必须保留自建 INI 覆盖为 `0`**。即使在原生框架下，用户关闭 WiFi 后 `wlan0` 变 `down` 仍会在 10s 后触发 `hdd_psoc_idle_shutdown`；在补齐 `!CONFIG_PCI_MSM` 的 `cnss_suspend_pci_link/resume` 之前，禁用两者是防止“关开 WiFi 挂死”的硬前提。
- **HAL 模块名兼容性**：先用第 2 节命令确认 `vendor.wifi_hal_legacy` 是查 `wlan.driver.status` 还是硬查 `/proc/modules` 里的 `qca_cld3_qca6390`。若硬查模块名，需将 `90-qca_cld3_wlan.ko` 以 `MODNAME=qca_cld3_qca6390` 重编（同步调整 INI 子目录为 `qca_cld3_qca6390`）。

### 3.3 Ramdisk Init `.rc` 片段（放入 `/init.wifi515.rc` 并由 `init.rc` import）
```rc
# /init.wifi515.rc — 在 post-fs-data（/data 就绪且早于 on boot HAL 启动）同步完成加载
on post-fs-data
    mkdir /data/vendor/wifi/fw 0755 wifi wifi
    write /sys/module/firmware_class/parameters/path /data/vendor/wifi/fw,/vendor/firmware_mnt/image,/vendor/firmware
    exec_start vendor_wifi515_load

service vendor_wifi515_load /system/bin/sh /init.wifi515_load.sh
    class core
    user root
    group root system wifi
    seclabel u:r:vendor_init:s0
    oneshot
    disabled

on property:vendor.wifi515.loaded=1
    write /sys/devices/platform/soc/b0000000.qcom,cnss-qca6390/fs_ready 1
    setprop wlan.driver.status ok
    setprop vendor.wlan.driver.status ok
    restart vendor.wifi_hal_legacy
    start wifiserver
```
`/init.wifi515_load.sh` 核心步骤：按全绿顺序 `insmod /data/vendor/wifi/modules/{00-pci-msm-drv,05-cfg80211,10-qrtr-mhi,20-cnss_prealloc,30-cnss_utils,40-cnss_plat_ipc_qmi_svc,45-wlan_firmware_service,50-cnss_nl,60-cnss2}.ko` → 等待 `/sys/bus/platform/devices/b0000000.qcom,cnss-qca6390/driver` 出现（<=3s）→ `insmod /data/vendor/wifi/modules/90-qca_cld3_wlan.ko` → 等待 `/sys/class/net/wlan0` → `setprop vendor.wifi515.loaded 1`。

## 4. 验收判据（开机 → UI 打开 WiFi → 扫描到 AP）

| 阶段 | 必看日志 / 属性 / 服务状态 | 失败典型现象与定位 |
|---|---|---|
| **1. 开机加载** | `getprop vendor.wifi515.loaded`=`1`；`getprop wlan.driver.status`=`ok`；`dmesg` 见 `Platform driver probed successfully.`、`psoc idle timer is disabled`；`ip link show wlan0` 存在 | 找不到 `amss.bin` → DT 缺 `qcom,same-dt-multi-dev;` 或 `firmware_class.path` 被覆盖；10s 后见 `Psoc idle timeout` → INI 未放对路径或写在 `END` 后 |
| **2. 服务就绪** | `init.svc.{cnss-daemon,wificond,vendor.wifi_hal_legacy,oplus_wifi_aidl_service,wifiserver}` 均为 `running`；无 `avc: denied` | `wifiserver` 仍 `stopped` → 查 `/odm/etc/init/hw/init.oplus.wifi.rc` 触发条件；HAL 报 `Failed to load WiFi driver` → 需改 `MODNAME=qca_cld3_qca6390` |
| **3. UI 打开 WiFi** | `cmd wifi status` → `Wifi is enabled`；`init.svc.wpa_supplicant`=`running`；`logcat` 无 `Wifi HAL start failed` / `One of the native daemons died` | 开关自动弹回关闭 → `logcat` 查 `DriverTool`/`WifiVendorHal`（多为 `IsDriverLoaded` 或 `con_mode` 节点权限/SELinux） |
| **4. UI 扫描 AP** | `cmd wifi list-scan-results` 与 Settings UI 均列出周边 SSID；关闭再打开 WiFi 2 次不挂死 | UI 空白但 `iw scan` 有结果 → `wificond`/`wpa_supplicant` socket (`/data/vendor/wifi/wpa/sockets`) 权限或 SELinux 问题；关开挂死 → 确认 `gInterfaceChangeWait=0` & `gRuntimePM=0` 生效 |
