# OPPO Find X3 (PEDM00 / SM8250) 5.15 GKI 相机子系统架构决策与工程实施方案

- **日期：** 2026-12-07
- **目标设备与基线：** OPPO Find X3（`PEDM00` / `OP4E5D` / Project `20061`，SM8250-AC `kona v2.1`），运行 Linux `5.15.197-o-g5f6c469e916c-dirty` GKI/ACK 内核（`CONFIG_CFI_CLANG=y` 严格 CFI + ThinLTO，`boot-19d` 基线）+ 原厂 ColorOS 14 (`u_14.0.0`) 4.19 时代用户态闭源相机栈（`camera.qcom.so` BuildId `f25d5673` / CamX / CHI-CDK）
- **远期多机目标：** 同源单一 `camera.ko` + `camcc-sm8250.ko` 支撑 SM8250 统一五机型平台（OPPO Find X3、OnePlus 8T `kebab`、OnePlus 9R `lemonades`、OnePlus 8 `instantnoodle`、OnePlus 8 Pro `instantnoodlep`，见 [SM8250_UNIFIED_PORTING_ARCHITECTURE.md](/home/bruce/kernel_build/fx3_device_analysis/bringup-20261207/SM8250_UNIFIED_PORTING_ARCHITECTURE.md)）
- **审计范围：** 纯离线源码/头文件/编译期 ABI 实测/原厂日志/历史产物审计（未改动任何源码、未接触实机）
- **权威证据基线：**
  - 原厂 Find X3 ColorOS 14 (`u_14.0.0`) 4.19 相机源码：`/home/bruce/oplus_kernel_sm8250/android_kernel_modules_and_devicetree_oppo_sm8250-oppo-sm8250_u_14.0.0_oppo_find_x3/kernel/msm-4.19/techpack/camera/`（经 `diff -rq` 证实其 `include/uapi/media/*.h` 与 `/home/bruce/android_kernel_oneplus_sm8250/techpack/camera-oppo/include/uapi/media/` 100% 字节一致）
  - 原厂 OnePlus 9R / 8 4.19 相机源码：`/home/bruce/oplus_kernel_sm8250/android_kernel_modules_and_devicetree_oneplus_sm8250-oneplus-sm8250_{u_14.0.0_op9r,t_13.1_op8}/kernel/msm-4.19/techpack/camera/`
  - 5.15 相机源码：`/home/bruce/kernel_build/oneplus11_a16/vendor/qcom/opensource/camera-kernel/`
  - 原厂 Find X3 真实开机日志与固件清单：`/home/bruce/kernel_build/fx3_device_analysis/stock-noise-baseline-20261203/dmesg-stock-150s.txt`、`/home/bruce/kernel_build/fx3_device_analysis/vendor_meta/vendor-file-list.txt`
  - 历史 Stage-1 / `neon3` / `neon4` 产物：`/home/bruce/kernel_build/fx3_device_analysis/review-camera-20261204/`
  - 当前 `boot-19d` 基线：`/home/bruce/kernel_build/fx3_device_analysis/bringup-20261207/boot19/`

---

## 1. 核心结论（Executive Verdict）

### 最终推荐：**方案 C（混合架构：以 5.15 `camera-kernel` 为核心框架与 Kona 硬件基座 + 轻量级多配置 4.19 UAPI 兼容层 + 从 4.19 选择性移植 OPLUS/Find X3 传感器/OIS/EEPROM/闪光灯增量）**

**一句话决策依据：**
1. **为什么否决方案 A（直接整树移植 4.19 `techpack/camera`）：**
   - 4.19 `techpack/camera/drivers/` 体量庞大（**154 个 `.c` + 220 个 `.h`，236,410 行代码**），深度绑定 4.19 已删除的内核子系统（ION、`msm_bus`、4.19 `arm-smmu`/`cam_smmu_api.c` 3,921 行、`do_gettimeofday`/`timespec`、`set_fs`/`get_fs`、`scm_call2`、旧 `proc_create`、`synx_api.h`、内建 `obj-y` 无 `component` 框架），且未经 `CONFIG_CFI_CLANG=y` 严格 CFI 适配（运行期极易触发间接调用 CFI Panic）。
   - 更致命的是：**方案 A 甚至无法一劳永逸解决 SM8250 多机型兼容**——本次编译期实测发现，4.19 OPPO Find X3（`CAM_COMMON_OPCODE_MAX = 0x109`）与 4.19 OnePlus 8/8T/9R/8Pro（`CAM_COMMON_OPCODE_MAX = 0x114`）的 UAPI opcode 本身就相差 **+11**！直接移植 `camera-oppo` 会让 OnePlus 8 系列相机全部失效。
2. **为什么否决纯方案 B（不改 UAPI/OPLUS 代码，直接用 5.15 `camera-kernel` + DT 适配，即当前 `stage1`/`neon4` 路线）：**
   - **本次通过真实编译器（`gcc` 对全部 136 个 UAPI struct 及 388 个关键宏逐字节求值）发现了此前所有报告均未察觉的致命二进制 ABI 断裂：**
     - **断裂 1（全部 CRM & Sensor opcode 整体偏移 +1）：** 5.15 在 `cam_defs.h:24` 插入 `CAM_QUERY_CAP_V2`，使 `CAM_COMMON_OPCODE_MAX` 从 `0x109` 变为 `0x10a`。导致 `CAM_REQ_MGR_CREATE_DEV_NODES`（`0x10a -> 0x10b`）至 `CAM_REQ_MGR_LINK_V2`（`0x117 -> 0x118`）共 **14 个 CRM 核心 opcode** 以及 `CAM_SENSOR_PROBE_CMD`（`0x10a -> 0x10b`）**全部整体右移 +1**！原厂 4.19 `camera.qcom.so` 发出的每一个控制命令都会被 5.15 错当成另一个命令或直接 `-EINVAL` 拒绝。
     - **断裂 2（9 个核心 UAPI 结构体尺寸变化，含 72 字节用户态栈溢出！）：** 最致命的是 `struct cam_isp_query_cap_cmd` 从 4.19 的 **144 字节**（`CAM_ISP_HW_MAX=5`）膨胀至 5.15 的 **216 字节**（`CAM_ISP_HW_MAX=8`），而 5.15 `cam_ife_hw_mgr.c:613-615` **不校验用户缓冲区大小**直接 `copy_to_user(..., 216)`，必定踩踏 `camera.qcom.so` 栈/堆内存 72 字节导致即时崩溃！此外 `cam_req_mgr_link_info_v2`（`524 -> 1036 B`）、`cam_req_mgr_link_control`（`24 -> 32 B`，字段偏移后移 8 字节）、`cam_flash_set_on_off`（`20 -> 32 B`）、`cam_flash_query_cap_info`（`40 -> 28 B`，触发器上限从 3 缩为 2）、`cam_write_eeprom_t`（`1709 -> 1781 B`）均触发硬拒绝或错位。
     - **断裂 3（`open("/dev/videoX")` 立即被缺失的 `qcom,display` DMA-Heap 阻断）：** 5.15 `cam_req_mgr_open()` (`cam_req_mgr_dev.c:164`) → `cam_mem_mgr_get_dma_heaps()` (`cam_mem_mgr.c:629-636`) 强制要求 `dma_heap_find("qcom,display")`，失败即返回错误；而当前 `boot-19d` 的 `qcom_dma_heap_probe.c` 采用无 DT 触发，只创建 `qcom,system` / `qcom,system-uncached`，**从未创建 `qcom,display`**。
     - **断裂 4（CCI 子设备未 populate + OPLUS 硬件扩展缺失/漂移）：** 5.15 `cam_req_mgr_probe()` 仅对 I3C master 调用 `of_platform_populate()`，导致 `qcom,cci` 下 5 颗传感器/EEPROM/马达/OIS 全部不会被创建为 platform device；且 5.15 `drivers/oplus/` 缺失 Find X3 的 `bu63169` OIS、Find X3 专属 `IMX766` EEPROM VCM-ID (`0x0A`) 与 QSC 版本处理、`GC5035` 60× 显微镜 1 字节寻址与 DPC 逻辑，同时将 `CAM_GET_OIS_EIS_HALL` (`0x8001 -> 0x10d`) 与 `CAM_GET_DPC_DATA` (`0x153 -> 0x8007`) 改号。
3. **为什么方案 C（5.15 基座 + 4.19 UAPI 兼容层 + 4.19 OPLUS 硬件增量）最优：**
   - **100% 复用已验证的 5.15 内核与 Kona 硬件栈：** 5.15 `camera-kernel` 已经完整支持 Kona 全套硬件（CPAS v4.x、CSIPHY v1.2.1、CSID/VFE 480 + Lite、ICP v1/IPE/BPS + `CAMERA_ICP.elf` HFI v2、JPEG、FD600、CCI），并且已经在 `stage1` 中**零错误通过 5.15.197 严格 CFI + ThinLTO 编译（351/351 符号 CRC 全绿，零未解析符号，真 5.15 ICC 与 DMA-Heap/SMMU 全部原生就绪）**。
   - **UAPI 差异高度收敛：** 全部 136 个 UAPI 结构体中 **127 个（93.4%）字节尺寸完全一致**，仅需约 **400–600 行**干净的运行期 UAPI 兼容转换层（支持 `fx3_419` / `op_sm8250_419` / `native_515` 三套 profile，按 DT `oplus,project-id` 自动切换），即可同时完美对接 Find X3 与 OnePlus 8/8T/9R/8Pro 的闭源 4.19 `camera.qcom.so`！
   - **OPLUS 硬件增量体量极小且边界清晰：** 4.19 `techpack/camera/drivers/cam_sensor_module/oplus/` 全部 9 个 `.c` 文件合计仅 **3,900 行**（其中 5.15 `drivers/oplus/` 已具备大部分框架），实际需回迁的 Find X3 差异代码仅约 **800–1,200 行**（`bu63169` OIS、双 `IMX766` 探测/QSC、`GC5035` 显微镜探测/DPC、`need-check-pid`、`CAM_FLASH_MAX_LED_TRIGGERS=3`）。

---

## 2. 原厂 Find X3 (20061) 相机硬件真值盘点

通过核验原厂 4.19 实机启动日志（[dmesg-stock-150s.txt](/home/bruce/kernel_build/fx3_device_analysis/stock-noise-baseline-20261203/dmesg-stock-150s.txt)）、有效设备树（[final-effective.dts:16024-16520](/home/bruce/kernel_build/fx3_device_analysis/bringup-20261207/boot19/work/pack/final-effective.dts)）与 vendor 固件清单（[vendor-file-list.txt:46](/home/bruce/kernel_build/fx3_device_analysis/vendor_meta/vendor-file-list.txt)），确认 Find X3 的真实相机拓扑如下（纠正此前文档中依据 DTS 注释猜测的传感器型号）：

| 槽位 | 角色 | 原厂实测芯片 ID / 型号 | I²C 从地址 | CCI 总线 / Master | CSIPHY | 附属器件与 OPLUS 特殊属性 |
|---|---|---|---|---|---|---|
| **Slot 0** | 后置主摄（50MP 广角） | **Sony `IMX766`** (`0x0766`, `sensor_version=0x100b -> 3`) | `0x20` | `cci0` (`ac4f000`) / M0 | `3` | `actuator0` + `eeprom0` + `led_flash_rear` (`camera-flash0`) + **`ois0` (`bu63169`, `ois,fw=1`, gyro pos/type=3)** + `pwm-switch` + QSC tool v3→0 |
| **Slot 1** | 后置超广角（50MP） | **Sony `IMX766`** (`0x766f`, VCM ID `0xe6` @ EEPROM `0x0A`) | `0x34` | `cci0` (`ac4f000`) / M1 | `0` | `actuator1` (**`need-check-pid`**) + `eeprom1` + `led_flash_rear_aux` (`camera-flash1`) + `pwm-switch` + QSC tool v3→0 |
| **Slot 2** | 前置（32MP） | **Sony `IMX615`** (`0x0615`) | `0x20` | `cci1` (`ac50000`) / M0 | `2` | `eeprom2` + `pwm-switch` |
| **Slot 3** | 后置 2× 长焦（13MP） | **Samsung `S5K3M5`** (`0x30d5`) | `0x5a` | `cci1` (`ac50000`) / M1 | `1` | `actuator2` + `eeprom3` + `led_flash_rear_tele` (`camera-flash2`) |
| **Slot 4** | 后置 60× 显微镜（3MP） | **GalaxyCore `GC5035`** (`0x5035`, 1 字节读 `0xf0/0xf1`) | `0x7e` | `cci1` (`ac50000`) / M0 | `4` | `eeprom4` + **`led_flash_rear_mono` (`camera-flash3`, 双通道显微镜星环补光灯 `flash-source=<0x73a 0x73b>`, `torch-source=<0x73c 0x73d>`)** + `sensor_gc5035_{get,write}_dpc_data()` |
| **ICP** | 影像协处理器（A5 + IPE + BPS） | **`/vendor/firmware/CAMERA_ICP.elf`** (`CICP.FW.1.0-09-OPPOSHDR`, `T480:API_V2:USE_CDM_1_1`, API `0x2000058`) | — | `ac00000.qcom,a5` | — | `pil_camera_region@8dc00000` (5 MiB) + SMMU `msm_cam_smmu_icp` (discard `[0xdff00000 0xe0200000]`) |
| **无外设** | 激光对焦 / 辅助 PMIC | **无 `VL53L1`**、**无 `PM8008`** | — | — | — | `vl53l1_daemon_main` 崩溃循环纯属 ODM 共享 init 启动（Find X3 无该芯片） |

**关键原厂启动时序证据（`dmesg-stock-150s.txt:4487-5446`）：**
- `t=23.283s`：`vendor.camera-provider-2-4` 启动后第一时间对 5 路 sensor 调用 **`oplus_cam_sensor_driver_cmd`**、对 5 路 eeprom 调用 **`oplus_cam_eeprom_driver_cmd`**。
- `t=23.288s`：**在探测任何一颗物理摄像头之前**，provider 就通过 `cam-a5` 加载 `/vendor/firmware/CAMERA_ICP.elf` 并完成 `cam_hfi_init` + `cam_icp_mgr_hw_open: FW download done successfully`（`t=23.335s`）。这意味着 **ICP/A5 很可能是原厂 CamX `HwEnvironment::GetInstance()` 或早期初始化链路的硬前置条件**。
- `t=24.15s–26.08s`：依次上电并 `Probe success` 全部 5 颗传感器（`slot 0: 0x766` → `slot 2: 0x615` → `slot 1: 0x766f` → `slot 3: 0x30d5` → `slot 4: 0x5035`）。

---

## 3. 历史进度审计：`review-camera-20261204/`（`stage1` / `neon3` / `neon4`）vs 当前 `boot-19d`

### 3.1 各阶段实际构建内容与验证状态

| 阶段 / 目录 | 源码来源 | 构建内容 | 运行期实测结果 | 与 `boot-19d` 的关系 |
|---|---|---|---|---|
| **`stage1`** ([STAGE1-HEAVY-REPORT.md](/home/bruce/kernel_build/fx3_device_analysis/review-camera-20261204/stage1/STAGE1-HEAVY-REPORT.md)) | `oneplus11_a16/vendor/qcom/opensource/camera-kernel`（Kona 模式，**关闭** `CONFIG_SPECTRA_OPLUS` / `OPLUS_FEATURE_CAMERA_COMMON`、关闭 TOF/Flash/Synx）+ `msm-kernel/drivers/clk/qcom/camcc-sm8250.c`（新增无 GDSC 描述符的 `qcom,camcc-kona-v2` 匹配） | 编译出 `camera.ko` (`46,413,152 B`, SHA `c7fe85a0…`) 和 `camcc-sm8250.ko` (`509,584 B`, SHA `11151a18…`)；启用 5.15 真 ICC (`cam_soc_icc.o`)；351 + 29 个符号 CRC 0 错配；**已验证含 `__cfi_check`** | 仅离线构建 | `vermagic` 为 `5.15.197-o-g5f6c469e916c-dirty SMP preempt mod_unload modversions aarch64`，且 `vmlinux` 与 `boot-19d` 内核 `Image`（SHA `6f1c834c…`）ABI 完全兼容 |
| **`neon1` / `neon2` / `neon3`** ([FINDINGS.md](/home/bruce/kernel_build/fx3_device_analysis/review-camera-20261204/runtime-20261205-neon3/FINDINGS.md)) | 复用 `stage1` 两枚 `.ko` + `kona-pedm00-camera-stage1.dtbo`（添加 `qcom,cam-sync`、SMMU `simple-bus` + 5 个 CB label、CPAS `qcom,cam-cpas-cdm1_2` + ICC 路径、修复 CAMCC/GCC 时钟 ID；**禁用了 ICP/A5/IPE/BPS**） | 打包在旧基线 `boot-stage13-touch-neon4-ksu-v3.2.2-kgsl-abi-fix.img`（早于 `boot-18` WiFi 和 `boot-19d`） | **`neon3` 实机已测：** `camcc-sm8250.ko` 成功绑定；`camera.ko` 成功 `insmod`；但 `cam-cpas` 绑定失败：`get failed for gcc_ahb_clk` (`rc=-2`)，导致 CRM `master bind failed: -2`，未生成 `/dev/media*` 与 `/dev/video*` | 根因已锁定：5.15 `gcc-sm8250.c` 不注册 `GCC_CAMERA_AHB_CLK (10)`（改为 `probe()` 写 `0x0b008 BIT(0)` 常开） |
| **`impl-neon4`** ([REPORT.md](/home/bruce/kernel_build/fx3_device_analysis/review-camera-20261204/merge-20261205/impl-neon4/REPORT.md)) | 同 `neon3` + `patch-cpas-clocks.py` 原子移除 `/soc/qcom,cam-cpas@ac40000` 的 `gcc_ahb_clk`（`clock-names`、`clocks` `<0x16 0x0a>` 及 `clock-rates` 首列 8 个 0） | 产出 `boot-stage13-camera-neon4.img` (`98,844,672 B`, SHA `c9a9bc65…`)，离线验证 PASS | **从未实机运行过！**（`review-camera-20261204/` 中无 `runtime-*-neon4`，`PROGRESS.md` 无实测记录） | **未合入 `boot-19d`！** `boot19/pack-boot19.py` 中 0 处相机 DT 修改，且 `boot-19d` 仍保持 4.19 原始相机节点 |

### 3.2 `impl-neon4` 能否直接在 `boot-19d` 上验证？—— **可以，且非常适合作为 0 成本的 Phase 0 冒烟验证！**

经过离线核验：
1. `boot-19d`（`35115e58…`）与 `impl-neon4`（`c9a9bc65…`）使用**字节完全一致的内核 `Image`**（SHA-256 `6f1c834c48037d43175b3632437ddc2bf80ec042d2c0438ba2fa2c5cad2247f5`）。
2. `impl-neon4/camera-stage1-20261205/` 下的 `camera.ko` 与 `camcc-sm8250.ko` 均经 `nm` 实测具备严格 CFI 符号 `0000000000000000 T __cfi_check`，且所依赖的 4 个模块提供者（`clk-qcom.ko`、`qcom-scm.ko`、`qcom_iommu_util.ko`、`mem_buf_dev.ko`）及 `qnoc-kona.ko`、`arm_smmu.ko`、`gdsc-regulator.ko` 均已在 `boot-19d` ramdisk 中就绪。
3. 将 `kona-pedm00-camera-stage1.dtbo` + `patch-cpas-clocks.py` 合入 `boot-19d` 的 DTB 仅增加约 **650 B**（`boot-19d` 当前余量 `708,608 B`，完全容纳），两枚 `.ko` 从 `/data/local/tmp/fx3mods/` 加载，零空间压力。

### 3.3 修复 `gcc_ahb_clk` 之后的**真正下一批阻塞点**（按触发顺序排列）

即使 `neon4` 在 `boot-19d` 上顺利通过 `All components bound successfully` 并拉起 `/dev/media*` + `/dev/video*` + `/dev/v4l-subdev*`，**紧接着会依次撞上以下 7 个已被源码证实的硬阻塞点**：

1. **阻塞点 1（`open("/dev/videoX")` 瞬间失败）—— `qcom,display` DMA-Heap 缺失：**
   - `cam_req_mgr_dev.c:164` → `cam_mem_mgr_init()` → `cam_mem_mgr_get_dma_heaps()`（`cam_mem_mgr.c:629-636`）：
     ```c
     tbl.secure_display_heap = dma_heap_find("qcom,display");
     if (IS_ERR_OR_NULL(tbl.secure_display_heap)) {
         rc = PTR_ERR(tbl.secure_display_heap);
         CAM_ERR(CAM_MEM, "qcom,display heap not found, rc=%d", rc);
         goto put_heaps; /* FATAL */
     }
     ```
   - `boot-19d` 依赖 `qcom_dma_heap_probe.c` 注册无 DT 的 `"qcom-dma-heap"` 设备，`qcom_dma_heap.c:32-43` 只创建 `qcom,system` / `qcom,system-uncached` / `qcom,secure-{pixel,non-pixel}`，**不会创建 `qcom,display`**。因此 `camera.qcom.so` 首次 `open` CRM 设备即失败！
2. **阻塞点 2（第一条 CRM ioctl 错位/失败）—— 14 个 `CAM_REQ_MGR_*` opcode 与 `CAM_SENSOR_PROBE_CMD` 整体偏移 +1：**
   - 4.19 `camera.qcom.so` 发送 `0x10a`（`CAM_REQ_MGR_CREATE_DEV_NODES`），5.15 期望 `0x10b`；发送 `0x10b`（`CREATE_SESSION`）会被 5.15 误当成 `CREATE_DEV_NODES`；发送 `0x112`（`ALLOC_BUF`）被误当成 `SYNC_MODE`！
3. **阻塞点 3（首次 `CAM_QUERY_CAP` 引发用户态栈溢出崩溃）—— `struct cam_isp_query_cap_cmd` 216 B vs 144 B：**
   - 5.15 `cam_ife_hw_mgr.c:508-615` 无视 `query->size`，直接向用户态写入 `216` 字节（`CAM_ISP_HW_MAX=8`），而 4.19 `camera.qcom.so` 仅分配了 `144` 字节（`CAM_ISP_HW_MAX=5`），**越界 72 字节直接触发 SIGABRT / stack-protector 崩溃**。
4. **阻塞点 4（早期 provider 初始化失败）—— ICP/A5/IPE/BPS 在 `stage1` 中被禁用：**
   - 原厂日志 `dmesg-stock-150s.txt:4507-4519` 证明 `camera.qcom.so` 启动即请求打开 `cam-icp` 并下载 `/vendor/firmware/CAMERA_ICP.elf`。`stage1` DT 禁用了 ICP 与 `msm_cam_smmu_icp`，需在 Phase 1 恢复（已核验 5.15 `cam_icp_v1_dev.c:252` 支持 `qcom,cam-icp_v1`、`cam_icp_v1_core.c:73` 默认加载 `"CAMERA_ICP.elf"`、且 `hfi_sys_defs.h` 与 4.19 `API_V2` 向后兼容）。
5. **阻塞点 5（`get_number_of_cameras() == 0`）—— CCI 子节点未 populate：**
   - 5.15 `cam_req_mgr_dev.c:1113-1121` 仅对 `CAM_I3C_MASTER_COMPAT` 调用 `of_platform_populate()`，对 `qcom,cci@ac4f000` 与 `qcom,cci@ac50000` 下的 `cam-sensor0..4` / `eeprom0..4` / `actuator0..2` / `ois0` 均未创建 platform device。
6. **阻塞点 6（Link / Flash / EEPROM ioctl `-EINVAL`）—— 其余 8 个结构体尺寸/布局差异：**
   - `cam_req_mgr_link_info_v2`（`524 -> 1036 B`，`cam_req_mgr_dev.c:429` 硬检查）、`cam_req_mgr_link_control`（`24 -> 32 B`，插入 `init_timeout[2]`，`cam_req_mgr_dev.c:693` 硬检查）、`cam_flash_set_on_off`（`20 -> 32 B`，`cam_flash_core.c:1622/1730/1823` 硬检查）、`cam_flash_query_cap_info`（`40 -> 28 B`，`CAM_FLASH_MAX_LED_TRIGGERS` 3→2）、`cam_write_eeprom_t`（`1709 -> 1781 B`）。
7. **阻塞点 7（传感器探测失败、OIS/显微镜异常）—— OPLUS 扩展未开启且 5.15 `drivers/oplus/` 存在板级漂移：**
   - `stage1` 未开启 `CONFIG_SPECTRA_OPLUS`；即使开启，5.15 `drivers/oplus/` 缺少 `bu63169` OIS、Find X3 的 `IMX766` VCM-ID (`0x0A`) / QSC v3→0、`GC5035` 1 字节读 ID (`0xf0/0xf1`) 与 DPC OTP、`need-check-pid`，以及 `CAM_GET_OIS_EIS_HALL` (`0x8001` vs `0x10d`) / `CAM_GET_DPC_DATA` (`0x153` vs `0x8007`) opcode 错位。
   - **关于其他时钟与 `leds-qpnp-flash-v2` 的额外核验：** 通过脚本比对 5.15 `gcc-sm8250.c` 与 `camcc-sm8250.c` 的全部时钟注册表，确认 `GCC_CAMERA_HF_AXI_CLK (11)`、`GCC_CAMERA_SF_AXI_CLK (12)`、`GCC_CAMERA_XO_CLK (13)` 以及 5.15 `camcc-sm8250.c` 中除 `CAM_CC_GDSC_CLK (37)`（由 `gdsc-regulator.ko` 接管）外的所有 CAMCC 时钟均已完整注册——**不存在除 `gcc_ahb_clk` 外的隐藏时钟缺失**；但在启用闪光灯/显微镜星环灯（`camera-flash0..3`）时，需同步合入 `leds-qpnp-flash-v2.ko` 并在 `camera.ko` 中移除 Stage-1 对 `cam_flash` 的屏蔽。

---

## 4. 三大方案深度量化对比（Option A vs Option B vs Option C）

### 4.1 方案 A（直接移植 4.19 `techpack/camera` 到 5.15）内核 API 改造量实测

对原厂 4.19 Find X3 `techpack/camera/drivers/`（**154 `.c` / 220 `.h` / 236,410 LOC**）扫描内核接口依赖：

| 内核子系统 | 4.19 `techpack/camera` 实际使用接口 | 5.15.197 GKI 现状与改造难度 |
|---|---|---|
| **ION / DMA-Buf** | `<linux/ion.h>`, `<linux/msm_ion.h>`, `<linux/ion_kernel.h>`, `ion_alloc()`, `dma_buf_kmap()`/`kunmap()` (`cam_mem_mgr.c`, 1,411 LOC) | **全部删除。** 必须重写为 `dma_heap_find()` + `dma_heap_buffer_alloc()` + `dma_buf_vmap()` (`struct dma_buf_map`) + `mem_buf_lend()` |
| **SMMU / IOMMU** | `cam_smmu_api.c` (3,921 LOC)：`iommu_dma_reserve_iova()`, `iommu_dma_enable_best_fit_algo()`, 4.19 `msm_dma_iommu_mapping.h`, `scm_call2` | **极高风险重写。** 5.15 `arm_smmu.ko` + `qcom_iommu_util.ko` + `mem_buf_dev.ko` 接口与安全上下文映射语义均不同，手改 3,921 行 SMMU 胶水层极易引发静默页表错误与 IOVA 泄露 |
| **总线带宽投票** | `<linux/msm-bus.h>`, `msm_bus_scale_register_client()` / `update_request()` / `pdata_from_node()` | **彻底废弃。** 5.15 `boot-19d` 使用 `qnoc-kona.ko` + 内核 ICC (`icc_get/put/set_bw/set_tag`)，必须整体替换为 ICC 投票层并改写 CPAS DT |
| **SCM 安全调用** | `<soc/qcom/scm.h>`, `scm_call2()` | **已移除。** 需改为 5.15 `qcom-scm.ko` 导出的 6 个 `qcom_scm_*` API |
| **时间 / ProcFS / Uaccess** | `struct timespec`, `do_gettimeofday`, `get_monotonic_boottime`, `getnstimeofday`; `proc_create` + `file_operations`; `get_fs()`/`set_fs()` | **全部编译失败。** 需全部改为 `ktime_get_*` / `timespec64`、`struct proc_ops`、移除 `set_fs()` |
| **V4L2 / Media / 模块化** | 4.19 为 `obj-y` 内建驱动，无 `camera_main.c`、无 `component` 主从绑定、无 `MODULE_DEVICE_TABLE` 完整别名 | **架构级重构。** 5.15 `boot-19d` 要求纯外置 `.ko`（不改 `Image`）；4.19 靠 `initcall` 顺序隐式依赖，模块化后极易产生 probe 竞态与卸载崩溃 |
| **严格 CFI (`CONFIG_CFI_CLANG=y`)** | 基于 Clang 10（无 CFI）编写，跨子系统函数指针强转遍布 `cam_core`/`cam_isp`/`cam_icp`/`cam_sensor_module` | **高隐蔽崩溃风险。** 任一回调签名不匹配（如 `void *` vs 具体结构体指针、`v4l2_ioctl_ops` 签名变化）均在运行期触发 Kernel CFI Panic（且只能在实机走到该代码路径时暴露） |
| **其他私有依赖** | `<soc/qcom/cx_ipeak.h>`, `<synx_api.h>`, `<linux/leds-qpnp-flash.h>`, `clk_set_flags()` | 均需适配 5.15 对应实现或剥离 |

### 4.2 方案 A vs 方案 B vs 方案 C 综合对比表

| 评估维度 | 方案 A：整树移植 4.19 `techpack/camera` | 方案 B：纯 5.15 `camera-kernel` + DT（不加 UAPI 兼容层） | **方案 C：5.15 `camera-kernel` 基座 + 多配置 4.19 UAPI 兼容层 + 4.19 OPLUS 增量（推荐）** |
|---|---|---|---|
| **内核 API 移植工作量** | **极高**（重写 SMMU 3.9K LOC + MemMgr 1.4K LOC + ICC + 模块化 + CFI 审计，预计数千行高危改动） | **已基本完成**（`stage1` 已编译出严格 CFI 绿灯 `camera.ko`） | **极低**（直接继承 `stage1` 的 5.15 框架/ICC/SMMU/DMA-Heap/CFI 成果） |
| **4.19 闭源 CamX (`camera.qcom.so`) 二进制兼容** | **Find X3 100% 原生匹配**；但对 OnePlus 8 系列**不兼容**（opcode 差 +11） | **确认不可用（FATAL）**：14+1 个 opcode 偏移 +1，`cam_isp_query_cap_cmd` 越界写 72 B 必崩，8 个结构体尺寸不符 | **100% 精确兼容**（~400–600 LOC 查表+结构体转译层，同时支持 `fx3_419`、`op_sm8250_419`、`native_515`） |
| **Find X3 全量硬件支持**（双 IMX766、IMX615、S5K3M5、GC5035 显微镜、BU63169 OIS、星环双闪光灯） | 100% 原生自带 | **严重残缺**：缺 `bu63169`、IMX766 VCM-ID/QSC 漂移、GC5035 1 字节探测/DPC 缺失、Flash 触发器上限 3→2、CCI 子节点未 populate | **100% 完整支持**：开启 `CONFIG_SPECTRA_OPLUS=y` + 仅回迁 ~800–1,200 LOC 4.19 Find X3 增量 + CCI populate |
| **ICP / IFE / CPAS / SMMU 稳定性** | **低**（手改 SMMU/ION/ICC/CFI 风险极高，易页表错误与内存损坏） | **高**（5.15 原生硬件层、Kona VFE/CSID 480、ICP v1 + HFI v2、真 ICC 均已适配 5.15） | **最高**（内核硬件驱动 100% 用 5.15 原生高稳定代码，仅在用户态边界做薄转译） |
| **SM8250 五机型统一复用**（FX3 + OP8T/9R/8/8Pro） | **差**：须维护 `camera-oppo` 与 `camera-oneplus` 两套 4.19 树，或额外写兼容层 | **不可用**：两套 4.19 用户态均不兼容 5.15 UAPI | **极佳**：**单份 `camera.ko`**，通过 DT/`oplus,project-id` 自动切换 `fx3_419` / `op_sm8250_419` UAPI profile，传感器/OIS/PM8008 全部 DT 驱动 |
| **长期维护与未来升级（含 AOSP/GSI 5.15 CamX）** | **差**：永远锁死在 4.19 旧架构，无法对接新版 HAL | 中（仅能对接新 HAL，无法跑原厂 ColorOS） | **极佳**：保留 `native_515` 模式，既跑原厂 ColorOS 14，未来也可无缝切换新版 5.15 相机 HAL |
| **综合结论** | 投入产出比差，高危重写过多 | **已被 ABI 实测证伪，不可行** | **唯一兼顾低风险、高稳定性、全硬件还原与多机型复用的最优解** |

---

## 5. 4.19 vs 5.15 UAPI & OPLUS 扩展精确差异审计（编译器实测证据）

所有数据均由脚本调用 `gcc` 对三套真实头文件集合（LP64 ABI，与 AArch64 UAPI 定长类型布局完全一致）逐一展开宏与 `sizeof()` 获得：
- **4.19 FX3**：`.../android_kernel_modules_and_devicetree_oppo_sm8250-oppo-sm8250_u_14.0.0_oppo_find_x3/kernel/msm-4.19/techpack/camera/include/uapi/`
- **4.19 OP9R/8T/8**：`.../android_kernel_modules_and_devicetree_oneplus_sm8250-oneplus-sm8250_u_14.0.0_op9r/kernel/msm-4.19/techpack/camera/include/uapi/`
- **5.15 + OPLUS**：`.../oneplus11_a16/vendor/qcom/opensource/camera-kernel/include/uapi/camera/`（含 `oplus/media/oplus_cam_{defs,sensor}.h`）

### 5.1 结构体尺寸差异全集（136 个共检结构体中，127 个一致，精确 9 个变化）

| # | 结构体名称 | 头文件 | 4.19 FX3 `sizeof` | 5.15 `sizeof` | 差值 | 根因与实际破坏后果 | 方案 C 兼容层处理策略 |
|---|---|---|---:|---:|---:|---|---|
| 1 | **`struct cam_isp_query_cap_cmd`** | `cam_isp.h` | **144 B** | **216 B** | **+72 B** | `CAM_ISP_HW_MAX` 从 `5` 扩至 `8`（每项 `cam_isp_dev_cap_info` = 24 B）。`cam_ife_hw_mgr.c:613` **不检查 `query->size` 无条件写 216 B → 必踩用户态 72 B 栈/堆！** | 按 `compat` 模式（或 `query->size == 144`）仅读写前 `5` 项（144 B）；Kona 实际仅用 4 项（IFE/IFE-Lite/CSID/CSID-Lite），零信息损失 |
| 2 | **`struct cam_req_mgr_link_info_v2`** | `cam_req_mgr.h` | **524 B** | **1036 B** | **+512 B** | `CAM_REQ_MGR_MAX_HANDLES_V2` 从 `128` 扩至 `256`（`dev_hdls[]` 多 128×4 B）。`cam_req_mgr_dev.c:429` 强判 `size != 1036` 返 `-EINVAL` | 接受 `size == 524`，按 v1/4.19 布局拷入前 128 句柄并正确读写偏移 `520` 处的 `link_hdl` |
| 3 | **`struct cam_req_mgr_ver_info`** | `cam_req_mgr.h` | **528 B** | **1040 B** | **+512 B** | 内嵌 `union { link_info_v1; link_info_v2; }` 随 #2 膨胀（仅内核内部传递） | 随 #2 在 ioctl 入口转换 |
| 4 | **`struct cam_req_mgr_link_control`** | `cam_req_mgr.h` | **24 B** | **32 B** | **+8 B** | 5.15 在 `reserved` 与 `link_hdls[2]` 之间**插入 `__s32 init_timeout[2]`**，导致 `link_hdls` 偏移从 `16` 移至 `24` 且 `cam_req_mgr_dev.c:693` 返 `-EINVAL` | 接受 `size == 24`，将用户态偏移 16 的 `link_hdls[2]` 搬运至内核结构体 `cmd.link_hdls[2]`，并将 `init_timeout[]` 置 0 |
| 5 | **`struct cam_req_mgr_message`** | `cam_req_mgr.h` | **48 B** | **64 B** | **+16 B** | `union u` 新增 `frame_msg_v2` / `custom_msg` / `node_msg` / `pf_err_msg`；通过 `v4l2_event.u.data[64]` 上报，原有 `err_msg` 与 `frame_msg` 偏移不变 | 4.19 兼容模式下仅发送原有 3 类事件（`SOF`/`ERROR`/`SOF_BOOT_TS`），天然兼容 |
| 6 | **`struct cam_flash_query_cap_info`** | `cam_sensor.h` | **40 B** | **28 B** | **-12 B** | `CAM_FLASH_MAX_LED_TRIGGERS` 从 `3` 缩为 `2`（3 个数组各少 4 B） | 在 Kona/4.19 构建中保持 `CAM_FLASH_MAX_LED_TRIGGERS = 3` 或在 `cam_flash` 中按 compat 尺寸拷贝 |
| 7 | **`struct cam_flash_set_rer`** | `cam_sensor.h` | **28 B** | **24 B** | **-4 B** | `led_current_ma[CAM_FLASH_MAX_LED_TRIGGERS]` 3→2 | 同 #6 |
| 8 | **`struct cam_flash_set_on_off`** | `cam_sensor.h` | **20 B** | **32 B** | **+12 B** | `led_current_ma` 3→2（-4 B）且尾部新增 `__u64 time_on_duration_ns` + `__u64 led_on_wait_time_ns`（+16 B）。`cam_flash_core.c:1622/1730/1823` 硬判 `remain_len < 32` 导致闪光灯/显微镜星环灯全部拒收 | 兼容模式下按 20 B 解析 4.19 `cam_flash_set_on_off`（`time_on_duration_ns = 0`） |
| 9 | **`struct cam_write_eeprom_t`** | `cam_sensor.h` / `oplus_cam_sensor.h` | **1709 B** | **1781 B** | **+72 B** | 5.15 在 `WRPaddr` 后新增 `CloseWRP`/`OpenWRP` (8 B) 及末尾 `eepromName[64]` (64 B) | `oplus_cam_eeprom_core.c` 按 `cmd->size == 1709` 识别 4.19 布局，将 `calibData` 从正确偏移拷出 |

> **正面验证（确认无变化的重型路径）：** `struct cam_control`（24 B）、`VIDIOC_CAM_CONTROL` ioctl 号、`cam_sync` 全部 7 个 opcode（`0..6`）与 `cam_sync_info`、`cam_mem_mgr_alloc_cmd` / `cam_mem_mgr_map_cmd`、`cam_packet`、`cam_cmd_probe`、`cam_cmd_power`、`cam_csiphy_query_cap`、`cam_cpas_query_cap`、`cam_icp_query_cap_cmd`、`cam_icp_acquire_dev_info`、`cam_isp_vfe.h`（0 行差异）以及 `CAM_SENSOR_PACKET_OPCODE_*` / `CAMERA_SENSOR_CMD_TYPE_*` 基础命令号**均 100% 一致**！

### 5.2 Opcode 偏移与 OPLUS / OnePlus 三方对照表（决定多机型统一设计）

| 宏 / Opcode 名称 | 4.19 OPPO Find X3 (`fx3_419`) | 4.19 OnePlus 8/8T/9R/8Pro (`op_sm8250_419`) | 5.15 `camera-kernel` (`native_515`) | 说明 |
|---|---:|---:|---:|---|
| `CAM_COMMON_OPCODE_BASE` | `0x100` | `0x100` | `0x100` | 共同基址（`0x100..0x108` 完全一致） |
| `CAM_COMMON_OPCODE_MAX` | **`0x109`** | **`0x114`** | **`0x10a`** | **万恶之源**：5.15 插入了 `CAM_QUERY_CAP_V2 (0x109)`；OP 4.19 内联插入了 11 个自定义码 `0x109..0x113` |
| `CAM_REQ_MGR_CREATE_DEV_NODES` | **`0x10a`** | **`0x115`** | **`0x10b`** | `CAM_COMMON_OPCODE_MAX + 1` |
| `CAM_REQ_MGR_CREATE_SESSION` | **`0x10b`** | **`0x116`** | **`0x10c`** | `CAM_COMMON_OPCODE_MAX + 2` |
| `CAM_REQ_MGR_DESTROY_SESSION` | **`0x10c`** | **`0x117`** | **`0x10d`** | `CAM_COMMON_OPCODE_MAX + 3` |
| `CAM_REQ_MGR_LINK` | **`0x10d`** | **`0x118`** | **`0x10e`** | `CAM_COMMON_OPCODE_MAX + 4` |
| `CAM_REQ_MGR_UNLINK` | **`0x10e`** | **`0x119`** | **`0x10f`** | `CAM_COMMON_OPCODE_MAX + 5` |
| `CAM_REQ_MGR_SCHED_REQ` | **`0x10f`** | **`0x11a`** | **`0x110`** | `CAM_COMMON_OPCODE_MAX + 6` |
| `CAM_REQ_MGR_FLUSH_REQ` | **`0x110`** | **`0x11b`** | **`0x111`** | `CAM_COMMON_OPCODE_MAX + 7` |
| `CAM_REQ_MGR_SYNC_MODE` | **`0x111`** | **`0x11c`** | **`0x112`** | `CAM_COMMON_OPCODE_MAX + 8` |
| `CAM_REQ_MGR_ALLOC_BUF` | **`0x112`** | **`0x11d`** | **`0x113`** | `CAM_COMMON_OPCODE_MAX + 9` |
| `CAM_REQ_MGR_MAP_BUF` | **`0x113`** | **`0x11e`** | **`0x114`** | `CAM_COMMON_OPCODE_MAX + 10` |
| `CAM_REQ_MGR_RELEASE_BUF` | **`0x114`** | **`0x11f`** | **`0x115`** | `CAM_COMMON_OPCODE_MAX + 11` |
| `CAM_REQ_MGR_CACHE_OPS` | **`0x115`** | **`0x120`** | **`0x116`** | `CAM_COMMON_OPCODE_MAX + 12` |
| `CAM_REQ_MGR_LINK_CONTROL` | **`0x116`** | **`0x121`** | **`0x117`** | `CAM_COMMON_OPCODE_MAX + 13` |
| `CAM_REQ_MGR_LINK_V2` | **`0x117`** | **`0x122`** | **`0x118`** | `CAM_COMMON_OPCODE_MAX + 14` |
| `CAM_SENSOR_PROBE_CMD` | **`0x10a`** | **`0x115`** | **`0x10b`** | `CAM_COMMON_OPCODE_MAX + 1` |
| `CAM_GET_DPC_DATA` | **`0x153`** | — | **`0x8007`** | 5.15 将 `0x153` 分配给了 `CAM_DUMP_REQ` |
| `CAM_GET_OIS_EIS_HALL` | **`0x8001`** | **`0x10d`** | **`0x10d`** | 三者中 FX3 独用 `0x8001` |
| `CAM_WRITE_CALIBRATION_DATA` | `0x8002` | `0x110` | `0x8002` | FX3 与 5.15 一致，OP9R 用 `0x110` |
| `CAM_CHECK_CALIBRATION_DATA` | `0x8003` | `0x111` | `0x8003` | FX3 与 5.15 一致，OP9R 用 `0x111` |
| `CAM_WRITE_AE_SYNC_DATA` | `0x8004` | `0x112` | `0x8004` | FX3 与 5.15 一致，OP9R 用 `0x112` |
| `CAM_OEM_IO_CMD` / `CAM_OEM_GET_ID` | `0x8005` / `0x8006` | — | `0x8005` / `0x8006` | FX3 与 5.15 一致 |
| `VIDIOC_CAM_SENSOR_STATR` / `_STOP` | `0x9000` / `0x9001` | — | `0x9000` / `0x9001` | FX3 与 5.15 一致 |

**架构意义：** 上表清晰证明，**只要在 `cam_req_mgr_dev.c` 和 `cam_sensor_module` 的 ioctl 入口加入一个约 120 行的 `cam_uapi_translate_opcode()` 统一分发函数**（通过模块参数 `uapi_compat=auto|fx3_419|op_sm8250_419|native_515`，`auto` 根据 DT `oplus,project-id` 自动判定：`20061`→`fx3_419`，`19805/20828/19821/19811`→`op_sm8250_419`），就能让**同一份 5.15 `camera.ko`** 同时无损驱动 OPPO Find X3 和 OnePlus 8/8T/9R/8Pro 的原厂 4.19 相机用户态！

### 5.3 OPLUS 硬件扩展差异清点（4.19 `camera-oppo` vs 5.15 `drivers/oplus/`）

| 能力项 | 4.19 Find X3 原厂实现（`techpack/camera/drivers/cam_sensor_module/oplus/`） | 5.15 `camera-kernel/drivers/oplus/` 现状 | 需回迁工作量 |
|---|---|---|---|
| **主摄 `BU63169` OIS** | `oplus_cam_ois_core.c` (592 LOC)：`bu63169_pll_settings`、`oplus_cam_ois_fw_download()`（加载 `bu63169.prog` / `bu63169.coeff`）、`cam_ois_bu63169_getmultiHall()` | **完全缺失**（全文 0 处 `bu63169`） | **必迁（~300 LOC）**，直接并入 `drivers/oplus/cam_sensor_module/cam_ois/` |
| **双 `IMX766` 主/超广区分与 QSC** | `oplus_cam_sensor_core.c:534-687, 895-940`：读取 `0x100b` 芯片版本映射 `sensor_version=3`；从 EEPROM `0x0A` 读 VCM ID（`0xE9` vs 其他）区分 `0x766E`/`0x766F`；QSC tool v3→0 更新 | 5.15 已有 `imx766` 框架，但 EEPROM VCM-ID 偏移被改成了 `0x11`（OnePlus 11 规格），且缺少 Find X3 的 `0x100b` 与 QSC v3 逻辑 | **必迁（~150 LOC）**，按项目/DT 属性分支，不破坏 5.15 原逻辑 |
| **60× 显微镜 `GC5035`** | `oplus_cam_sensor_core.c:568-595, 1032-1220` + `CAM_GC5035_SPC_SENSOR_SETTINGS.h`：1 字节寻址读 `0xf0/0xf1 -> 0x5035`；OTP DPC 读取与 SRAM 写入 | 5.15 仅保留了 `gc5035_setting` 寄存器表，缺少 1 字节 probe 逻辑与 DPC OTP 函数 | **必迁（~250 LOC + 头文件）** |
| **超广角马达 `need-check-pid`** | `oplus_cam_actuator_core.c` (395 LOC)：解析 `need-check-pid`，避免异常 PID 初始化 | 5.15 `drivers/oplus/` 缺失 `need-check-pid` | **建议迁（~100 LOC）** |
| **电源/GPIO 辅助** | `cam_v_custom1` / `cam_v_custom2` / `pwm-switch` | **5.15 已原生保留！**（`cam_sensor_util.c:1221/1243`、`cam_sensor_soc.c:195`） | **0 LOC** |
| **EEPROM / Flash OPLUS 钩子** | `oplus_cam_eeprom_core.c` (603 LOC) + `oplus_cam_flash_dev.c` (186 LOC) | 5.15 已具备对应文件，但需对齐 `cam_write_eeprom_t` (1709 B)、`CAM_FLASH_MAX_LED_TRIGGERS=3` 与 20 B `cam_flash_set_on_off` | **小修（~120 LOC）** |
| **CCI 子节点 populate** | 4.19 由平台总线/CCI probe 自动创建子节点 | 5.15 `cam_req_mgr_dev.c:1113` 仅 populate I3C master | **必加（~30 LOC）**：在 `cam_req_mgr_probe()` 中同步对 `qcom,cci` 调用 `of_platform_populate(np, cam_sensor_module_dt_match, NULL, NULL)` |

---

## 6. 分阶段可执行 Camera Bring-up 路线图（基于 `boot-19d`）

> 严格遵守“每阶段单变量变更、离线全门禁校验、实机可量化验收、绝不修改已稳定 `Image`”原则。所有改动均在 **外置 `.ko`（`camera.ko` + `camcc-sm8250.ko` + `leds-qpnp-flash-v2.ko`）+ DTB** 内闭环完成。

### Phase 0：在 `boot-19d` 上实测 `neon4` CPAS 时钟修复（验证内核媒体拓扑建图）
- **目标：** 零代码重写，用现成 `impl-neon4` 产物在当前 `boot-19d` 上一举越过 `neon3` 的 `gcc_ahb_clk` 失败，点亮 `/dev/media*`、`/dev/video*` 与 `/dev/v4l-subdev*`。
- **具体改动：**
  1. 将 `kona-pedm00-camera-stage1.dtbo` + `patch-cpas-clocks.py` 移植合入 `boot-19d` DTB（预计净增 ~650 B，在 `708,608 B` 余量内）。
  2. 推送现成 `impl-neon4/camera-stage1-20261205/{camcc-sm8250.ko,camera.ko}` 至 `/data/local/tmp/fx3mods/camera-phase0/`，沿用 `neon3/neon4` 校验加载脚本按 `camcc-sm8250.ko → camera.ko` 顺序加载。
- **验收门禁（PASS 标准）：**
  1. `dmesg` 出现 `Registered CAM CC clocks`、`Camera-Banner:` 及 `All components bound successfully, Spectra camera driver initialized`；无 `get failed for gcc_ahb_clk` 或 `master bind failed`。
  2. `/dev/media*`（`cam-req-mgr-devnode`、`cam_sync_device`）、`/dev/video*`（`cam-req-mgr`、`cam_sync`）及 `cam-isp`/`cam-jpeg`/`cam-fd`/`cam-csiphy-driver0..5` subdev 稳定常驻。
  3. **预期观察（非本阶段失败）：** `vendor.camera-provider-2-4` 此时将从旧的无节点崩溃，推进到 `open("/dev/videoX")` 报 `qcom,display heap not found` 或首个 ioctl `-EINVAL`——正好实证 Phase 1 切入点。

### Phase 1：5.15 `camera.ko` 混合改造（UAPI 兼容层 + `qcom,display` 放行 + ICP v1 + CCI 子节点）→ 通过 `HwEnvironment::GetInstance()` 与 `get_number_of_cameras() > 0`
- **目标：** 构建方案 C 的第一版 `camera.ko`，打通原厂闭源 `camera.qcom.so` 初始化、ICP 固件启动与 5 路传感器枚举。
- **具体改动：**
  1. **修复 DMA-Heap 阻断（`cam_mem_mgr.c:629-636`）：** 将 `dma_heap_find("qcom,display")` 改为**非致命**（类似 `qcom,camera` 设为可选，仅在请求 `CAM_MEM_FLAG_PROTECTED_MODE` 安全相机时才报错；常规预览/拍照全部使用已验证可用的 `qcom,system` / `qcom,system-uncached`）。
  2. **合入 `cam_uapi_compat` 兼容层（~450 LOC）：**
     - 模块参数 `uapi_compat=auto`（按 DT `oplus,project-id` 自动选 `fx3_419` / `op_sm8250_419` / `native_515`）。
     - CRM & Sensor opcode 映射表（修正 `+1` 偏移与 FX3 `0x8001`/`0x153`、OP `0x109..0x113`）。
     - 结构体尺寸/布局适配：`cam_isp_query_cap_cmd`（**144 B 防越界！**）、`cam_req_mgr_link_info_v2`（524 B）、`cam_req_mgr_link_control`（24 B 重排 `link_hdls`）、`cam_write_eeprom_t`（1709 B）、`cam_flash_*`（`MAX_LED_TRIGGERS=3` + 20 B `set_on_off`）。
  3. **启用 ICP v1 / IPE / BPS 与 `msm_cam_smmu_icp`：** 在 DT 中取消 `stage1` 对 `qcom,cam-icp` / `qcom,cam-icp_v1`（由 4.19 `qcom,cam-a5` 迁移）/ `msm_cam_smmu_icp` / `msm_cam_icp_fw` 的禁用，保留 `pil_camera_region@8dc00000` 与 discard region `[0xdff00000 0xe0200000]`，对接原厂 `/vendor/firmware/CAMERA_ICP.elf`。
  4. **开启 `CONFIG_SPECTRA_OPLUS=y` + 补齐 CCI `of_platform_populate()` + Find X3 传感器探测增量：**
     - `kona.mk` 开启 `CONFIG_SPECTRA_OPLUS=y`、`OPLUS_FEATURE_CAMERA_COMMON=y`。
     - `cam_req_mgr_probe()` 对 `qcom,cci` 调用 `of_platform_populate()`，使 5 路传感器/EEPROM/3 路马达/`ois0` 注册为 component。
     - 回迁 Find X3 `IMX766` (`0x100b` / EEPROM `0x0A` VCM-ID / QSC v3→0) 与 `GC5035` (`0xf0/0xf1` 1 字节探测)。
- **验收门禁（PASS 标准）：**
  1. `vendor.camera-provider-2-4` PID 稳定运行 ≥60 秒，**`CamX::HwEnvironment::GetInstance()` SIGABRT 彻底消失**，`lshal` 注册 `ICameraProvider/legacy/0`。
  2. `dmesg` 出现 `cam_icp_mgr_hw_open: FW download done successfully`（`CAMERA_ICP.elf` 启动成功）以及 `Probe success`（`0x766`、`0x766f`、`0x615`、`0x30d5`、`0x5035`）。
  3. `dumpsys media.camera` 报告 `Number of camera devices > 0`（预期 5 个物理传感器及对应逻辑相机 ID）。

### Phase 2：单主摄实时预览通路（Slot 0 `IMX766` + IFE 480 + CSIPHY 3 + CDM + SMMU）
- **目标：** 原厂相机 App 或 Camera2 客户端打开后置主摄，稳定输出 60 秒以上有效非黑屏预览帧。
- **具体改动与调试重点：**
  1. 验证 `CAM_REQ_MGR_ALLOC_BUF` / `MAP_BUF` 在 5.15 `qcom,system(-uncached)` DMA-Heap + `msm_cam_smmu_ife` 上的零页表错误流转。
  2. 验证 `CAM_REQ_MGR_LINK_V2` / `LINK_CONTROL` 兼容转换、SOF 事件（`V4L_EVENT_CAM_REQ_MGR_SOF_BOOT_TS`）与 `cam_sync` fence 信号无丢帧/死锁。
  3. 排查 `cam_csiphy` (lane/skew/preamble)、`cam_isp` (CSID 480 + VFE 480 + CDM 1.2) 与 ICC 实时带宽投票（`qnoc-kona.ko`）。
  4. 若主摄打开依赖 CDSP FastRPC 3A/算法库，确认 `boot-19d` 已打通的 CDSP PAS + `/dev/fastrpc-cdsp` 健康工作。
- **验收门禁：** 后置主摄与前置（Slot 2 `IMX615`）连续预览 ≥60s，零 `IOMMU fault`、零 `CSID/VFE overflow` 循环、零 provider 重启。

### Phase 3：全功能收口（多摄切换 + `BU63169` OIS + 60× 显微镜与星环灯 + JPEG/FD/闪光灯 + SM8250 五机型统一）
- **目标：** 完整恢复 ColorOS 原厂相机体验，并将 `camera.ko` 纳入 `sm8250-common` 统一模块库。
- **具体改动：**
  1. **OIS 防抖：** 完整回迁 4.19 `bu63169` OIS（`bu63169_pll_settings`、`bu63169.prog`/`.coeff` 固件加载、`cam_ois_bu63169_getmultiHall()` + `CAM_GET_OIS_EIS_HALL` 兼容映射）；确认 `bu63169.prog`/`.coeff` 在 `/vendor/firmware` 或 `/odm/firmware` 路径可读。
  2. **超广角 + 长焦 + 60× 显微镜全摄打通：** 回迁 `need-check-pid`（Slot 1 超广角马达）与 `GC5035` DPC OTP 读写；合入 `leds-qpnp-flash-v2.ko` 并恢复 `camera.ko` 内的 `cam_flash`（3 触发器兼容），点亮后置主闪光灯与显微镜双星环补光灯（`camera-flash3`）。
  3. **拍照/录像/人脸检测全链路：** 验证 JPEG 编码（`cam_jpeg`）、ICP IPE/BPS 多帧夜景/HDR 后处理、FD600 人脸检测与多摄无缝变焦切换（0.6× ↔ 1× ↔ 2× ↔ 显微镜 ↔ 前置）。
  4. **SM8250 多机型收口：** 在 `dt-migrate-sm8250.py` 固化 4.19→5.15 相机 DT 迁移规则（GCC `gcc_ahb_clk` 移除 + ID 映射、`qcom,cam-sync` 注入、SMMU `simple-bus` + label、CPAS CDM/ICC、`qcom,cam-icp_v1`），并验证同一份 `camera.ko` 在 OnePlus 8T (`kebab`, `op_sm8250_419` profile + `PM8008` 辅助 PMIC) 上零重编复用。

---

## 7. 关键风险与验证守则

1. **闭源 `camera.qcom.so` 隐性校验风险：** 除本次已实测锁定的 9 个结构体与 15+ 个 opcode 外，若 Phase 1 推进后 `camera.qcom.so` 在新位置崩溃，应直接抓取首次失败的 ioctl（在 `cam_req_mgr_dev.c` / `cam_subdev.c` 入口加临时 `CAM_INFO` 打印 `op_code` + `size`）精确比对 4.19 源码，**严禁猜测性修改或替换原厂 userspace `.so`**。
2. **安全相机 / `qcom,display` 边界：** Phase 1 将 `qcom,display` 降级为非致命后，普通拍照/预览/录像不受影响；若后续需要人脸解锁安全相机通路，再按 5.15 `qcom,dma-heaps` 绑定补齐 `qcom,display` CMA/carveout DT 节点即可。
3. **OIS 固件名与权限验证：** Phase 3 启用 `bu63169` 前，须确认实机 `/vendor/firmware/` 或 `/odm/firmware/` 下的 `bu63169.prog` / `bu63169.coeff` 文件名与 SELinux `firmware_file` 上下文，避免因固件缺失引发长时间 `request_firmware` 60 秒 sysfs fallback 超时。
4. **严格 CFI 约束：** 回迁 4.19 OPLUS 代码（`bu63169`、`GC5035`、`IMX766`、`need-check-pid`）时，必须严格使用 5.15 `camera-kernel` 已有的函数指针原型，并走 `clang-r450784e` + `LLVM=1` + `CONFIG_CFI_CLANG=y` 离线验证 `__cfi_check` 与 `0 CRC mismatches`。
