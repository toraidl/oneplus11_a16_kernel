# 相机模块首次实机测试（2026-12-08）

## 结论

相机「包」（6 个内核模块）已首次在实机上加载并跑通大半条链路：

- 加载前：`/dev/video*` 不存在、`lsmod` 无相机模块、vendor 里也没有；
  相机 provider 每 ~5 s 在 `CameraModule::init()` 里 SIGABRT（同时是发热来源之一）。
- 加载后：`/dev/video0`、`/dev/video1` 出现；**5/5 物理 sensor probe 成功**；
  provider 稳定运行、枚举到 **8 个相机设备**、不再崩溃；相机 App 能起，
  IFE 已 acquire、CSIPHY 已配置、sensor 已 stream on。
- 仍有一个阻断点：IFE 启动时 VFE 拒绝命令 58，`cam_ife_mgr_start_hw` 返回
  `-EINVAL`，因此预览无法出图。

## 加载的模块（哈希与本地清单一致）

| 模块 | SHA-256 |
|---|---|
| `camera.ko` | `b1646858dff0f0018665450e8258da3e18ce77c3b8b6be056f9a3479f56b0699` |
| `camcc-sm8250.ko` | `761bae46793a0c69c9325beb50da5ff831de2c530bd091cbd1ac8bc1b72a3987` |
| `qcom-i2c-pmic.ko` | `5bc60447d2d08576a3fc970afbe833804baf46a92ef7fa8a747b5b2acf1f13dc` |
| `qcom_pm8008-regulator.ko` | `128cd4570370fbd8c9c1d8c5e26ab9dd1e33dcac9521025f7f965a6b7e9811a0` |
| `pm8008-pinctrl-gpio.ko` | `6e11f5157290f2bd82868ffab72266d187f90307178c88470748c8e17aafd607` |
| `leds-qpnp-flash-v2.ko` | `c67db513461e7cda5f3dd6e1c01a975f48c026eb3234991a9555de86fce92449` |

按依赖顺序 `insmod` 全部 `rc=0`：
`qcom-i2c-pmic → qcom_pm8008-regulator → pm8008-pinctrl-gpio →
camcc-sm8250 → leds-qpnp-flash-v2 → camera`。

## Sensor probe（5/5）

```
slot:0 addr:0x20 sensor_id:0x766   主摄 IMX766
slot:1 addr:0x34 sensor_id:0x766f  超广 IMX766
slot:2 addr:0x20 sensor_id:0x615   GC5035
slot:3 addr:0x5a sensor_id:0x30d5  长焦/微距
slot:4 addr:0x7e sensor_id:0x5035  前摄
```

## Provider

| 阶段 | 结果 |
|---|---|
| 加载前 | `restarting`，每 ~5 s SIGABRT（`CameraModule::init`） |
| 加载后重启 | `running`，`Number of camera devices: 8`，crash 计数 0 |

## 打开相机时的链路进展

```
CAM-CRM: cam_req_mgr_workq_create ... 线程创建
CAM-ISP: cam_ife_hw_mgr_print_acquire_info: Acquired Single IFE[1] with [12 pix] [0 pd] [3 rdi] ports for ctx:4
CAM-CSIPHY: cam_csiphy_core_cfg: CAM_START_PHYDEV: 3, Type: DPHY, slot: 0, Datarate: 2457600000
CAM-SENSOR: CAM_START_DEV Success for sensor_id:0x766
CAM-FLASH: CAM_START_DEV for dev_hdl: 0x8e0106
CAM-ICP: cam_icp_v1_download_fw: Downloading firmware CAMERA_ICP.elf → FW download done successfully
```

## 阻断点

```
CAM_ERR: CAM-ISP: cam_vfe_top_ver3_process_cmd: 720: Error, Invalid cmd:58
CAM_ERR: CAM-ISP: cam_ife_mgr_start_hw: 7197: VFE process cmd failed for rsrc_id:0, rc:-22
```

- 枚举 `enum cam_isp_hw_cmd_type`（`drivers/cam_isp/isp_hw_mgr/isp_hw/include/cam_isp_hw.h:150`）
  中索引 58 = `CAM_ISP_HW_CMD_GET_PATH_PORT_MAP`。
- `cam_vfe_top_ver3_process_cmd` 把该命令与其他若干命令一起归入 `default`，
  打印 `Invalid cmd` 并返回 `-EINVAL`。
- 另有一条 `CAM-ICP: cam_icp_v1_power_collapse: WFI poll timed out: status=0x00000200`
  警告（固件已成功下载，暂未判断影响）。

## 附带收益

相机 provider 不再崩溃循环，Neon 热分析里的第二大热源（50.1 次/秒进程创建、
`vendor.camera-provider-2-4` 每 5 s SIGABRT）已消除。需注意当前模块是手动
`insmod`，**重启后失效**；要持久化需放进 `/vendor/lib/modules/5.15/` 并在
`modules.load`/`modules.dep` 中登记。

## 下一步

1. 定位 `CAM_ISP_HW_CMD_GET_PATH_PORT_MAP` 在该 VFE 版本上的正确处理路径
   （是缺 case，还是 hw 版本/DT 映射不匹配导致 cmd 被错发）。
2. 修复后重测：预览出图、拍照、5 路 sensor 切换。
3. 稳定后把 6 个模块固化进 vendor 镜像。

## 证据

- `loaded-and-start-20261208.txt`（lsmod、video 节点、dmesg 相机段）
- `provider-state-20261208.txt`（设备数、服务状态、崩溃计数）

## 与 4.19 techpack（`~/android_kernel_oneplus_sm8250/techpack/camera-oneplus`）对照

### 命令表规模不同

| 版本 | `enum cam_isp_hw_cmd_type` |
|---|---|
| 4.19 OnePlus | 到 `CAM_ISP_HW_CMD_MAX` 约 25 项，**没有任何 `IFE_DEBUG_CFG`** |
| 5.15 移植 | 90+ 项，`IFE_DEBUG_CFG` 为**索引 58** |

即 5.15 用的是**更新一代 camera 驱动**，Kona 的 VFE top 仍是 `ver3`，新命令没有对应实现。

### cmd 58 的确切身份

用脚本对枚举逐项编号确认（不是靠数行）：

```
 55  CAM_ISP_HW_NOTIFY_OVERFLOW
 56  CAM_ISP_HW_CMD_IS_PDAF_RDI2_MUX_EN
 57  CAM_ISP_HW_CMD_GET_PATH_PORT_MAP
 58  CAM_ISP_HW_CMD_IFE_DEBUG_CFG      ← 日志里的 Invalid cmd:58
```

- 5.15 `cam_vfe_top_ver3.c` **没有** `CAM_ISP_HW_CMD_IFE_DEBUG_CFG` 分支 → 落到
  `default` 打印 `Invalid cmd:58` 并返回 `-EINVAL`。
- 同一个命令在 `cam_vfe_top_ver4.c:1081` 有完整实现（把 perf counter 值写进
  `top_priv->perf_counters[]`），`cam_vfe_bus_ver3.c:4370` 实现了总线那一半
  （`disable_ife_mmu_prefetch`）。
- 发送方是 `cam_ife_hw_mgr_set_hw_debug_config()`（`cam_ife_hw_mgr.c:7034`），
  对每个已 acquire 的 VFE 资源无条件发送；该处失败只打 `CAM_DBG`，**不致命**。

### SET_CAMIF_DEBUG 在两边都在

- 4.19：`cam_vfe_camif_ver3.c:743` 处理。
- 5.15：`cam_vfe_camif_ver3.c:878` 同样处理，逻辑一致（保存 `camif_debug`）。
- 因此 `cam_ife_mgr_start_hw: VFE process cmd failed rsrc_id:0 rc:-22` 这条
  仍需进一步定位到底打到哪个 rsrc（top 还是 camif），目前证据不足以定论。

### 结论

- VFE debug 命令缺失属于**日志噪声级**问题（发送点失败不致命），不是黑屏/无图的
  直接原因，但应当补齐 `ver3` 的 `IFE_DEBUG_CFG` 分支以消除误判。
- 真正影响画质的是 CCI 侧：`CCI0_I2C_M0_Q1 NACK`（Slave `0x18`）与
  `oplus_shift_sensor_mode: Invalid ov32c slave address`，指向 AF/执行器或
  EEPROM 的从机地址映射沿用了别的机型（`ov32c`），不是 Kona 的配置。

## 第二次实机（2026-12-08 11:18）

### 现象

- 相机 App 能启动，但窗口 `wms_surface_not_drawn`（OPPO freeze 检测
  `type=freeze`），即预览始终没有第一帧。
- Provider 正常：`Camera provider legacy/0 ready with 8 camera devices`，
  OEM 控制器枚举 `/dev/v4l-subdev11..15` 并把 camera id 0..4 映射到 fd。
- 内核侧：只有 sensor 探测（5/5 `Probe success`），**没有任何 IFE/CSIPHY/
  stream-on 记录**，即 HAL 从未向内核发起会话。
- 相机进程与 provider 进程的所有线程都在 `epoll`/`futex` 空闲，
  没有阻塞在相机 ioctl 上 → 卡在用户态等待 HAL 回调。

### 同轮抓到的真实错误

```
CAM-OIS: cam_actuator_parse_dt: get actuator,name failed rc:-22   ×6
CAM-FLASH: cam_get_source_node_info: flash-type read failed rc:-22 ×4
CAM-ICP: cam_icp_v1_power_collapse: WFI poll timed out: status=0x00000200
CAM-SMMU: cam_smmu_get_region_info: FW uncached region not supported
CAM-MEM: cam_mem_mgr_get_dma_heaps: qcom,display unavailable
```

对应 5.15 驱动读取的 DT 属性（4.19 DT 中没有）：

- `drivers/cam_sensor_module/cam_actuator/cam_actuator_soc.c:70,149`
  → `actuator,name`
- `drivers/cam_sensor_module/cam_flash/cam_flash_soc.c:83` → `flash-type`

### 判断

- 预览起不来的直接原因不在内核时序（没有会话请求），而在 HAL 侧的会话建立；
  但 `ICP WFI poll timed out` 很可能让 HAL 等待 ICP 就绪时超时/挂起。
- `actuator,name` / `flash-type` 缺失会导致 AF 与闪光灯不可用（也解释早前
  截图里画面偏虚、对焦不动）。
- 模块目前靠手动 `insmod`，provider 必须先于模块加载 → 每次都要重启 provider，
  状态不可复现；应先固化进 vendor，让开机顺序固定。

## 第三次交接分析（2026-12-08 深夜，与基带线程）

### `media device enumerate entities failed` 判定为预期噪声

CAMX 日志：

```
camxoemhwcontroller.cpp:90  media devices found on /dev/media0 and name = cam-req-mgr-devnode
camxoemhwcontroller.cpp:105 media device enumerate entities failed -2147483558
camxoemhwcontroller.cpp:113 Find sensor CamSubDeV[0] /dev/v4l-subdev11 ... Map camera id 0 --> fd 68
```

源码对照：`cam_req_mgr` 的 media 实体在 4.19 与 5.15 中都以 **0 个 pad** 注册：

| 版本 | 位置 |
|---|---|
| 5.15 | `drivers/cam_req_mgr/cam_req_mgr_dev.c:862` `media_entity_pads_init(..., 0, NULL)` |
| 4.19 | `drivers/cam_req_mgr/cam_req_mgr_dev.c:565` 同一行 |

`/dev/media0` 本来就没有可枚举 entity，CAMX 打 DEBUG 后回退扫描 `/dev/v4l-subdev*`，
日志紧接着把 camera id 0..4 映射成功，说明回退生效。错误码 -2147483558
（0x8000005A）是 CAMX 侧"无实体"，不是内核失败，**不是 0 devices 的阻断点**。

### 0 devices 的成因（待实机 10 秒验收）

模块加载与 provider 启动顺序问题：测试镜像 `ed2c4d93` 的 `modules.dep` 缺 4 条
（`qcom-i2c-pmic` / `qcom_pm8008-regulator` / `pm8008-pinctrl-gpio` /
`leds-qpnp-flash-v2`），开机时该组加载失败；之后手动 `insmod` 成功，但 provider
已用空列表初始化并缓存。

判定方法（只读、10 秒）：`setprop ctl.restart vendor.camera-provider-2-4` 后
`dumpsys media.camera` 若出现 8 个设备，则证明链路正常，`acf1c905`（dep 已补）
开机即可自然拿到 8 设备。

### 归属

- `modules.dep` 缺 4 条是协调方（本人）的疏漏，基带线程已补齐；vroot2 已核对完整。
- 基带线程负责刷写与双侧回归；本线程只做离线分析与改树。
- 设备实测窗口由基带线程协调（当前被 PDN/VoLTE 排查占用），重启用
  `sysrq b`，禁用 `adb reboot`（会触发熄屏 LP1 死锁）。

## 收口（2026-12-08 晚）：0 devices 根因 = modules.dep 缺 4 条

### 根因

重打包镜像的 `modules.dep` 只补了 2 条（`camcc-sm8250.ko:`、
`camera.ko: leds-qpnp-flash-v2.ko`），缺 4 条：

```
qcom-i2c-pmic.ko:
qcom_pm8008-regulator.ko:
pm8008-pinctrl-gpio.ko:
leds-qpnp-flash-v2.ko:
```

`modprobe` 对**没有 dep 条目**的模块直接拒绝加载（`insmod` 可以），于是开机那一组
只有 camcc 成功，camera.ko 因硬依赖缺失 ENOENT。相机模块因此根本没进内核，
provider 一直 crash-loop；`dumpsys media.camera` 采样落在重试窗口里就是 0。

### 修复（已并入 vendor 树）

1. `modules.dep` 补齐 4 条（基带线程完成）。
2. 新增 `service fx3_camera_modules`（`vendor_modprobe.sh -a ...`，seclabel
   `u:r:vendor_modprobe:s0`），由 `on property:sys.boot_completed=1` 触发
   —— 实测 `post-fs-data` 太早（i2c/pm8008 未就绪）。
3. 本线程把 6 个相机条目从 `modules.load` 移除，避免开机早期先失败一次；
   文件、`modules.dep`、`fs_config`/`file_contexts` 均保留。

### 实机验证（同一 boot，uptime 380 s）

- `Number of camera devices: 8`、provider ready（`Camera Provider HAL legacy/0-1
  (v2.5, remote) static info: 8 devices`），Device 0..7 已 ADD。
- ICP：`Downloading firmware CAMERA_ICP.elf` → `FW download done successfully`
  （CICP.FW.1.0-09-OPPOSHDR）。
- `cam_smmu_get_region_info: FW uncached region not supported` ×2，非致命。
- 节点齐全：`/dev/video0/1`、`/dev/media0/1`、`/dev/v4l-subdev0..24`。
- 5 个物理 camera id 映射属正常；8 是逻辑相机数。

### 仍未验证

- **预览是否真正出帧**。8 devices 只证明 provider 注册成功；`0001` 的 C-PHY
  修复（`lane_enable` 0x95 → 0x2a）尚未在实机验证。回归需包含：开相机看画面、
  `dmesg` 无 SOF freeze / 无新 CAM_ERR。
