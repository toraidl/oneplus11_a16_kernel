# WiFi 本启动失效记录 — 2026-12-09 09:47 启动（bootcount=2203）

状态：未修复，按用户决定先放行基带线程测试，稍后处理。蜂窝 rmnet 数据面正常。

## 症状
- `wifi_on=1`，但 `dumpsys wifi` = `Wi-Fi is disabled` / `DisabledState`，`wlan0` 不存在。
- 每次 STA 启动约 1010ms 后 `CMD_STA_START_FAILURE`，`numSetupClientInterfaceFailureDueToHal` 累计。
- HAL (pid 875→26029) 反复：`Failed to access driver state control param ... No such file or directory, 2` → `Failed to load WiFi driver` → `Wifi HAL start failed`。
- `lshal` 无法 fetch `android.hardware.wifi@1.0::IWifi/default`（manifest 有、服务未注册）；`vendor.wlan.firmware.version` 为空。

## 已排除/已试（均未恢复）
- 驱动模块已加载：`qca_cld3_wlan` + `cnss2` 齐全，PCIe `0000:01:00.0` (vendor 0x17cb) 绑定 `cnss_pci`。
- `/sys/module/qca_cld3_wlan/parameters/con_mode` 存在，值为 0；root 手动写 1 返回 rc=1 且无内核日志。
- 重启 `vendor.wifi_hal_legacy` 服务：新 pid 注册 IWifi@1.4，但下次 STA 启动仍 ENOENT。
- 重启 `cnss-daemon`：正常拉起（NL family 36），无固件/wlan0。
- `cmd wifi set-wifi-enabled` 开关循环：框架 DisabledState 不变。

## 线索
- `libwifi-hal.so` 内含旧路径 `/sys/module/wlan/parameters/fwpath` 与模块名 `wlan`（4.19 时代模块名），而 5.15 模块名为 `qca_cld3_wlan`（`/sys/module/wlan` 不存在，全机仅此一处 con_mode）。
- 上一启动（09:19，`wifi_on=0` 开机）时 `wlan0` 存在、框架 ScanOnlyMode 正常；本启动 `wifi_on=1` 持久化开机后 HAL 首次初始化即失败。疑似 HAL 初始化时序竞态与旧参数路径选择有关（待 Ember stock-vs-5.15 源码差异任务结论，任务已派发，纯源码分析）。
- 本启动早期（<91s）内核日志已被 spam 轮转丢失，无法从 dmesg 确认本启动模块加载细节；当前槽 timeline 在 `/tmp/opencode/wifi-live-timeline.txt`（未入库）。

## 计划的恢复序列（待用户确认后执行，未执行）
预置 `wifi_on=0` → 重启 → `sys.boot_completed=1` 后再开 WiFi（复现 09:19 良好时序）。
注意重启可能再次触发已知的黑屏卡死（约 1–2 分钟），需强制重启兜底。

## Resolution (2026-12-09 11:32, after merged-vendor flash)

Root cause proven from early slot (boot2215, captured at uptime ~15s):
08.685 cnss QMI WLFW connected → 09.005 `loading .../WCNSS_qcom_cfg.ini
failed with error -13` (EACCES) → `Failed to probe host driver, err=-1`
→ WLFW disconnected 09.062. The KSU fx3-wifi-suspend-fix bind mount
(post-fs-data, deployed 09:25, effective from boot2204) mounts the ini
from /data whose SELinux label is adb_data_file; kernel firmware
loading requires vendor_firmware_file, so request_firmware was denied
and HDD probe aborted before FW ready. Earlier boots worked because
the bind was not yet effective (stock erofs ini, correct label).

Fix applied live 11:33: `chcon u:object_r:vendor_firmware_file:s0` on
the bind source inode (persists in f2fs xattr across reboots) and
post-fs-data.sh updated to relabel after every bind mount. Current
boot still needs a driver reprobe (reboot or reload) to take effect.
Note: the first script rewrite via nested heredoc was mangled by outer
shell expansion; immediately replaced via host push (verified syntax).
