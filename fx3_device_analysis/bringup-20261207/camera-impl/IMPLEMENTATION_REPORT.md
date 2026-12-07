# Find X3 Option C Phase 1

目标为 OPPO Find X3 PEDM00 / OP4E5D，SM8250 Kona，project 20061。boot-20 的既有实机记录显示原厂 provider 已枚举 **4 个 CameraService 设备**，ICP 固件下载成功，物理探测为 **3/5**（IMX766 主摄、IMX766 超广和 GC5035）。CameraService 的逻辑设备计数与物理探测数量分别验收。本轮交付 PM8008、Kona CSIPHY 和绑定清理，验证在主机离线完成。

## Boot-28-r3 · CDM 客户端映射修复

[boot-28-r3 现场日志](sigpipe-capture-boot28-r3/dmesg.before) 在 provider 退出前记录 `cam_cdm_acquire` 找不到 `ife`, index 1，继而 `cam_ife_mgr_acquire_hw` 失败；这是 IFE acquire 返回失败的直接内核原因。源码追踪确认 IFE 管理器传入 `identifier="ife"`、`cell_index=ife_ctx->base[0].idx`。

生成脚本此前把 Neon4 的 `cdm-client-names="ife2"…"ife6","dualife"` 和 CDM 1.2 compatible 拷到 Find X3 的 CDM0。Find X3 Kona 4.19 DTS 的定义是 CDM0 `qcom,cam170-cpas-cdm0`、客户端 `"ife"`；CDM1/2 分别标为 `"ife0"`、`"ife1"`，并且在 stock 树中禁用。Find X3 使用启用的共享 CDM0 为 `ife`、索引 0/1/2 和 IFE-Lite 服务。旧匹配器没有 `"ife"` 后，无法为 live `ife1` 找到可用节点。对照见 [此前保存的有效 DT](out/boot21-flash-effective.dtb) 与 [原厂 Kona DTS](../../../../oplus_kernel_sm8250/android_kernel_modules_and_devicetree_oppo_sm8250-oppo-sm8250_u_14.0.0_oppo_find_x3/vendor/qcom/proprietary/devicetree-4.19/21623/camera/kona-camera.dtsi:1129)。

- `cam_cdm_intf.c` 现在先查精确索引名（如 `ife1`），再退回共享别名（`ife`）；空节点会跳过，查找失败直接返回错误，不再依赖 `hw_index` 初值决定是否越界访问。将来若启用独立 `ife0`/`ife1` CDM，精确别名会优先选中对应设备；当前 Find X3 stock 配置则回落到 CDM0。
- `patch-camera-dt.py` 不再把 Neon4 的 CDM0 compatible/client 列表覆盖到 Kona；保留原厂 CDM0/1/2 映射及 CDM1/2 disabled 状态。有效 DT 校验新增 IFE 0/1/2 和 virtual CDM `vfe/jpegdma/jpegenc/fd` 路由断言。
- 源码路径审计：IFE-Lite 和 full IFE 共用 IFE acquire 名称；JPEG DMA、JPEG encoder、FD、VFE 由 virtual CDM 名称表承载。Find X3 Kona 的 BPS/IPE 由 ICP/HFI 路径提供，不调用 `cam_cdm_acquire`；通用内核中虽有 TFE/LRME 客户端代码，但目标 DT 没有对应启用硬件节点。`dualife` 是另一条通用代码路径，Find X3 4.19 stock CDM0 未公布该别名；当前现场失败请求不是它，因此没有把 Neon4 的别名列表带回 Kona。

离线验收：Clang r450784e、CFI、ThinLTO 构建成功；六枚模块的 vermagic 均为 `5.15.197-o-g5f6c469e916c-dirty SMP preempt mod_unload modversions aarch64`，均含 `__cfi_check`，未解析符号与 CRC 不匹配均为 0。`camera.ko` 有 416 项强导入/417 项 modversion。修正后的 DT dry-run 与 [packable DTB](out/phase1-packable.dtb) SHA 均为 `301e1e0887915ee319d2cf2c8473cbb075e5b6083f93162c6393dafd4d76c557`；IFE 0/1/2 均解析到 `/soc/qcom,cpas-cdm0@ac4d000`，4 个 virtual CDM 客户端仍解析到 `/soc/qcom,cam-cdm-intf`；合成映射也确认 `ife0/ife1` 精确项优先于共享 `ife`。camera 源码统一补丁对 Stage 1 基线的 `patch --dry-run -p1` 通过。既有 IFE QUERY_CAP、L7、cam_clk 和硬件表离线回归均通过。构建仍有既有 `EEPROM_Sem1217sWrite` 2,240 字节栈帧告警。

复现构建与验收命令：

```sh
cd /home/bruce/kernel_build/fx3_device_analysis/bringup-20261207/camera-impl
./build-modules.sh > logs/build-cdm-fix.log 2>&1
./verify-modules.py > logs/module-validation-cdm.log
python3 patch-camera-dt.py --dry-run > logs/dt-cdm-dry-run.log 2>&1
python3 patch-camera-dt.py > logs/dt-cdm-packable.log 2>&1
patch --dry-run --batch -p1 -d /home/bruce/kernel_build/fx3_device_analysis/review-camera-20261204/stage1/camera-kernel < patches/camera-kernel-phase1.patch
./verify-ife-query-cap.py
./verify-l7-vote.py
./verify-hardware-tables.py
sha256sum -c SHA256SUMS
(cd out && sha256sum -c SHA256SUMS)
```

新 [camera.ko](out/camera.ko) SHA-256：`43b45b8a02a2dff529cb9917e25415e53eb04e69164b9dd8a09f3a97cbe68ab0`。本轮严格离线，没有重打包或触碰设备；因此尚未验证修正 DT 与新模块组合后的 live preview。记录见 [构建](logs/build-cdm-fix.log)、[模块验证](logs/module-validation-cdm.log)、[DT 路由 dry-run](logs/dt-cdm-dry-run.log)、[补丁 dry-run](logs/patch-cdm-check.log)。

## Phase 2 · Boot-28 同轮证据与 acquire 诊断模块

Boot-28 使用上一交付 SHA `656d8afd46742162ac4d6b4931677f9af73c4041e877ea6d72f445066130de4a`，`debug_mdl=4456858`。本轮 SIGPIPE 指向 `crash_dump64-17760`，发信栈为 `unix_stream_sendmsg → send_sig`，tracepoint 记录为 ignored。Provider `15681/17623` 在 `1796624078.689` 因 `SIGABRT` 退出。tombstone 再次给出 `IFENode::AcquireResources+4780 → CSLAcquireHardwareHW+1216`。较早轮次关于 CSL pipe 的推断无法解释 Boot-28 的 provider 退出。

- `launch.epoch` 和 `launch.uptime` 把 SIGABRT 映射到启动后约 245.00 秒。`dmesg.after` 第一行已是 245.268815 秒的 CAM-MEM 退出清理，槽位从 959 开始。内核缓冲覆盖了故障窗口。该文件最早的 CORE ioctl 在 245.372922 秒，新 provider 的 `QUERY_CAP`。因此这轮资料无法判断原 provider 有无发出 `0x151`，也无法恢复 ioctl 的返回值或内层 payload。目录中没有 strace 日志。
- 在同一轮的另一个线程 `17678`，`1796624078.632` 的 `open("/dev/cvp")` 返回 `ENOENT`，随后 `1796624078.652` 的 CHI `CreateOfflineYUVSession` 失败。这个缺失已有直接证据，但未建立它与线程 `17623` 的 IFE 失败之间的因果关系。
- 修改 `cam_req_mgr/cam_mem_mgr.c` 的 `cam_mem_mgr_cleanup_table()`，直接跳过空槽并保留活动槽的清理日志，消除退出时最多约 2,047 条空槽信息。修改 `cam_core/cam_node.c`，在 acquire 退出记录设备名、版本、`cam_control.size` 和 rc。两处行为改动限于日志。保留前一轮 ISP caps 协议和资源处理。

诊断版 `out/camera.ko` SHA-256 为 `6c264b27d10ae3bd0d6d90bc18d478287fd57d8feb9deb029ede00185d553be5`。六枚模块均通过固定 vermagic 和 `__cfi_check`，未解析符号和 CRC 不匹配均为 0。ISP 保护页测试、L7 与 cam_clk 回归、三份补丁 dry-run 和两份 SHA256 清单均通过。构建保留已有 EEPROM 栈帧告警。新版仅用于保留故障证据，预览故障仍待定位。采集手册已补充持续日志和内核 ioctl 入口/出口探针。

[Boot-28 dmesg](sigpipe-capture-boot28/dmesg.after) · [Boot-28 logcat](sigpipe-capture-boot28/logcat.txt) · [signal trace](sigpipe-capture-boot28/sigpipe.trace) · [采集命令](SIGPIPE_CAPTURE.md) · [构建日志](logs/build-boot28-acquire-observe.log) · [模块验证](out/module-validation.json)

## Phase 2 · Boot-27 SIGPIPE 排查

Boot-27 enforcing 的记录显示主摄 Sensor、CSIPHY、Actuator、Flash 均已 acquire，CameraService 已公布 8 路逻辑相机。该轮出现的是 provider 因 SIGPIPE 退出。Boot-25 的另一次复现也出现相同退出信号，Boot-25 首次 IFE SIGABRT 的栈不能解释这次退出。

- Flash acquire 位于启动后 304.772618 秒，CRM release 位于 305.325561 秒，ICP WFI 超时位于 305.339400 秒，init 在 305.361137 秒报告 SIGPIPE。CRM release 会调用 subdev shutdown。ICP WFI 超时发生在该清理区间。cameraserver 的 `sendRequestsBatch Broken pipe (-32)` 属于调用端错误记录，缺少 provider 触发信号的 syscall 和 fd。
- `CAM_ACQUIRE_HW` 入口使用 `CAM_DBG(CAM_CORE)`，需要 `debug_mdl` bit 1、debug priority 0 和内核日志输出。当前记录缺少模块参数快照，且其标题注明经过筛选。缺少入口行不足以判定 ioctl 是否执行。
- 4.19 与 5.15 的 ICP acquire/cap、sync v1 控制与事件头，以及 CRM v1 alloc/map/release/cache 命令的字段布局在归一化整数类型后相同。现有证据没有指向其中某个 ioctl 的参数拒绝，也没有把它们关联到发信路径。
- 匹配 Boot-25 crash Build ID 的 CamX 文件在 `0x867b24` 创建 CSL 控制 pipe，存储两个 fd 的字段偏移为 `0xeff358` 和 `0xeff35c`。在 `0x8639e0`、`0x863b30` 和 `0x86404c`，CamX 从后一个字段取 fd，写入 8 字节的轮询线程控制消息。若读端已关闭，这些调用能触发 SIGPIPE。这是静态定位出的候选路径，当前日志缺少运行时 fd 或栈确认。

本轮保留已验证的 camera 模块。下一次获准复现应保存旧 provider 的 `signal_generate` 内核栈、带 fd 解码的 strace 和 CORE/ISP/CRM/SYNC/ICP/HFI/MEM 日志。该组合可区分 CamX 内部 pipe、socket 和显式信号，并定位信号前最后一个错误 ioctl。本轮未运行采集命令。

[单次采集命令](SIGPIPE_CAPTURE.md) · [Boot-27 时间窗](../enforcing-fix/live-boot27-camera-sigpipe-window.txt) · [CSL pipe 反汇编](logs/ife-sigpipe-csl-calls.asm)

## Phase 2 · Boot-25 IFE 预览排查与 ISP 能力兼容修复

Boot-25 Rev 2 的已存档记录确认 5 个物理传感器、8 个逻辑相机和 29 个 V4L2 subdev 注册成功。打开主摄预览时，CamX 在 `IFENode::AcquireResources` 的调用点 `0x32beb4` 进入 `CSLAcquireHardwareHW`，后者在 `0x857ad0` 主动执行 `raise(6)`。分析使用与 tombstone 匹配的 `camera.qcom.so` Build ID `f25d56734838c2ff7094721f2792690b` 及 bionic `libc.so` Build ID `5971f98bd97f93c0837a34b40c65c96c`。现场寄存器与 CamX 的 acquire 清理路径吻合。记录表明 acquire 失败进入了 CamX 的主动终止路径，尚缺该轮对应的 ioctl 调用和返回值，无法区分缺少回调与回调返回失败。已存档的内核日志中没有对应的 ISP acquire 错误。

两套 CamX helper 都使用 `VIDIOC_CAM_CONTROL=0xc01856c0`、`CAM_ACQUIRE_HW=0x151` 和用户指针。ELF `0xc560` 和 `0xc570` 的控制头分别为 `{0x151, 0x20, 1, 0}` 和 `{0x151, 0x78, 1, 0}`。4.19 和 5.15 的外层布局一致，新增断言固定 32/120 字节大小、24 字节资源指针偏移和 32 字节回填区偏移。本轮保留内层 IFE 端口解析。

已证实的 ABI 缺陷位于更早的 IFE `QUERY_CAP`。原兼容路径仍按 216 字节读入一个只有 144 字节的旧版输出缓冲区，额外读取 72 字节。若缓冲区紧邻未映射页，查询会返回 `-EFAULT`。它还直接回填 5.15 的 IFE/CSID 分类与 `num_hw`，覆盖旧版保留字段。Find X3 4.19 的返回契约为两个 `CAM_ISP_HW_IFE` 条目，版本均为 1.7.0。此缺陷会改变 CamX 看到的 IFE 能力，本轮修复了这处可复现的偏差。它与 Boot-25 终止的因果关系仍需一轮实机预览及 ioctl 证据确认。

| 文件 | 改动 |
|---|---|
| `drivers/cam_isp/isp_hw_mgr/cam_ife_hw_mgr.c` | 选择明确的旧版输出分支，仅回填 144 字节，保留四个 IOMMU handle，按 stock 填写两个 IFE 能力条目。原生 216 字节分支继续报告实际 IFE/CSID 及 Lite 数量。两种结构均零初始化。 |
| `drivers/cam_utils/cam_uapi_compat.h` | 定义旧版 ISP 能力条目的保留字段，新增旧版条目和 Acquire v1/v2 断言。 |
| `drivers/cam_core/cam_node.c` | 新增 opt-in `CAM_ACQUIRE_HW` 入口日志和三个用户空间拷贝失败阶段的日志。 |
| `verify-ife-query-cap.py` | 调用从实际源码提取的两个查询函数，使用不可访问的后继页检查 144/216 字节边界，验证旧版字段、长度和原生分类。 |

```sh
./build-modules.sh > logs/build-phase2-ife.log 2>&1
./verify-modules.py > logs/module-validation.log
./verify-ife-query-cap.py > logs/ife-query-cap-validation.log
./verify-l7-vote.py
sha256sum -c SHA256SUMS
(cd out && sha256sum -c SHA256SUMS)
```

Clang Android 14.0.7 `r450784e`、CFI、ThinLTO 构建通过，30 条 `BUILD_BUG_ON` 断言通过。保留已有的 `EEPROM_Sem1217sWrite` 2240 字节栈帧警告。六枚模块的 vermagic 均为 `5.15.197-o-g5f6c469e916c-dirty SMP preempt mod_unload modversions aarch64`，均定义了 `__cfi_check`，未解析符号和 CRC 不匹配均为 0。`camera.ko` 有 416 个强导入和 417 个版本条目。其余五枚模块与上一交付的 SHA-256 一致。三份 unified diff 通过 `patch --dry-run`。ISP 保护页测试及 L7、`cam_clk` 回归检查通过。

`out/camera.ko` SHA-256 为 `656d8afd46742162ac4d6b4931677f9af73c4041e877ea6d72f445066130de4a`。若后续获准启动一轮预览验证，可启用相机模块 `debug_mdl=10`（CORE/ISP）并联采 CamX 完整日志及 ioctl 返回值，确认是否到达 `CAM_ACQUIRE_HW` 入口。本轮仅离线构建与验证。

[原始 tombstone](../boot25/live-camera-preview-crash.txt) · [对应内核日志](../boot25/live-camera-ife-acquire-err.txt) · [CamX acquire 反汇编](logs/ife-csl-acquire.asm) · [ioctl helper 反汇编](logs/ife-csl-device-acquire.asm) · [bionic raise 反汇编](logs/ife-libc-raise.asm) · [查询测试](logs/ife-query-cap-validation.log) · [构建日志](logs/build-phase2-ife.log) · [模块验收](out/module-validation.json) · [相机补丁](patches/camera-kernel-phase1.patch)

## Phase 2 · PM8150L 闪光灯子设备

[boot-21 实机枚举](../boot21/live-camera-5of5-SUCCESS.txt) 已确认 **5/5 物理传感器、8 个逻辑设备、2 个 API1 公开设备**。在 Camera 0 预览时，provider 的 SIGABRT 堆栈落在 `CamX::Flash::Create → CSLAcquireDeviceHW`。上一版的 camera 模块虽然编入了 flash UAPI 处理，却没有打开 `IS_REACHABLE(CONFIG_LEDS_QPNP_FLASH_V2)` 门控，因此未注册 flash platform driver，也未把 flash 子设备加入 CRM component 匹配。现场堆栈未携带具体 ioctl errno。[Phase 2 崩溃记录](../boot21/live-camera-phase2-flash-crash.txt)

从 boot-21 原始 DTB 加载原厂 DTBO 得到的有效设备树中，`camera-flash0/1/2` 共用 PM8150L `qcom,leds@d300` 的通道 0 和 `switch0_trigger`，`camera-flash3` 使用同一控制器的通道 1/2 和 `switch3_trigger`。环灯有实体后端。控制器有原有热降额、VPH droop 和闪光持续时间配置。boot-21 ramdisk 提供 `spmi-pmic-arb.ko`、`regmap-spmi.ko`、`qcom-spmi-pmic.ko`。[DT 审计](logs/flash-dt-validation.log)

- 使用 5.15 vendor `leds-qpnp-flash-v2.c` 构建独立供应模块。补齐 OF alias，按实际注册数量回退 probe 失败时的 LED 子设备。
- Kona E5 构建打开 `CONFIG_SPECTRA_FLASH` 和 QPNP flash 模块可达性。camera 直接导入 `qpnp_flash_led_prepare`，恢复 platform flash 子设备及 CRM 匹配，沿用 `ACQUIRE/INIT/RELEASE/ON_OFF` 和 40/28/20 字节兼容处理。QTI 专属限流接口仅在 QTI 后端启用时编译。
- 共享触发器按使用者计数。后端未绑定时，查询能力不公布相关发光通道，点灯请求返回 `-ENODEV`，枚举和初始化控制路径仍可使用。原厂 DT 未列电池 IIO 输入；缺失电池输入时，动态可用电流查询返回 0，不捏造额度。FX3 使用 CamX 的 ioctl 路径，未公开旧的 OPLUS 工厂 proc 闪光灯控制。

六枚模块均通过 `5.15.197-o-g5f6c469e916c-dirty SMP preempt mod_unload modversions aarch64`、`__cfi_check`、未解析符号和 CRC 校验。

| 模块 | 强导入 | CRC 条目 | 未解析 / CRC 不符 |
|---|---:|---:|---:|
| `camera.ko` | 416 | 417 | 0 / 0 |
| `leds-qpnp-flash-v2.ko` | 53 | 54 | 0 / 0 |
| `camcc-sm8250.ko` | 28 | 29 | 0 / 0 |
| `qcom-i2c-pmic.ko` | 37 | 38 | 0 / 0 |
| `qcom_pm8008-regulator.ko` | 33 | 34 | 0 / 0 |
| `pm8008-pinctrl-gpio.ko` | 27 | 28 | 0 / 0 |

已有 EEPROM 栈帧告警仍存在。补丁 dry-run、加载包校验和、L7 与 cam_clk 回归均已通过。[构建日志](logs/build-phase2-flash.log) · [模块校验](out/module-validation.json) · [相机补丁](patches/camera-kernel-phase1.patch) · [LED 供应模块补丁](patches/leds-qpnp-flash-v2.patch)

后续获准的 boot-21 实机轮次，沿用 ramdisk SPMI 供应模块。原 5/5 供应链按 `pm8008-pinctrl-gpio.ko → qcom-i2c-pmic.ko → qcom_pm8008-regulator.ko → 七路 LDO 就绪` 加载，再执行以下顺序，并确认 LED class 与 flash 子设备出现。

```sh
insmod ./camcc-sm8250.ko
insmod ./leds-qpnp-flash-v2.ko
insmod ./camera.ko compat_profile=auto
```

本轮未操作设备或修改 boot20/boot21；实体点灯、实际电池限流、provider 稳定性及 Camera 0 实时预览仍待验证。

## Phase 1e · IMX615/616 读 ID

[Phase 1d 实机日志](../boot20/live-camera-slot2-after-camclk.txt) 中，IMX615/616 上电成功，读到 `0x06`，另四路传感器探测成功。原厂 4.19 的 `cam_sensor_match_id()` 使用 probe 寄存器地址及其寻址宽度，读取 WORD 数据，两个前摄 ID 均未走按字节探测的特例。Phase 1d 的 FX3 分支沿用 packet 数据宽度。Phase 1e 对 FX3 的 `0x0615` 和 `0x0616` 恢复 WORD 读取，保留 packet 地址与寻址宽度，继续使用真实读回值判定 ID。

新 [camera.ko](out/camera.ko) SHA-256 为 `7791431d0b425fca37ae482810bc5910bca060d43b8519babfdd60625ddec57d`。构建、CFI、vermagic、CRC 校验和补丁 dry-run 已通过。前摄读回完整 ID 与 5/5 探测待实机复测。[构建日志](logs/build-imx615-word-id.log) · [模块检查](out/module-validation.json)

## Phase 1d · cam_clk 开关供电

[Phase 1c 实机日志](../boot20/live-camera-slot2-after-l7fix.txt) 中，IMX615 已越过 `cam_vana`，随后多路传感器在给 `cam_clk` 投票 `0..0` µV 时返回 `-22`。camera regulator helper 对 `0..0` µV 的开关供电跳过电压设置，正常执行 enable/disable。下电时仅对配置了非零电压上限的供电项释放投票，L7 仍使用 `0..INT_MAX`。

主机回归中，修复前 `cam_clk` enable 返回 `-22` 且 on/off 共尝试投票 2 次。修复后 enable/disable 均返回 0，电压投票 0 次。L7 下电后 IMX615 投票仍返回 0。新 [camera.ko](out/camera.ko) SHA-256 为 `4371df6dbbe781f9e6d6b069ab5e81ef7e63780dff8e53b59a82e7bca1a01516`。五枚模块离线检查通过，只有 camera.ko 的哈希更新。本轮未操作设备或修改 boot20。[构建日志](logs/build-cam-clk.log) · [回归日志](logs/cam-clk-vote-after.log) · [校验和](out/SHA256SUMS)

## Phase 1c · IMX615 slot 2 供电投票修复

Phase 1b 冷启动已探测四个后摄 `0x766`、`0x766f`、`0x30d5`、`0x5035`，CameraService 枚举 7 个逻辑设备。IMX615 和备选 `0x616` 在 CCI 读 ID 前，均于 `cam_vana` 投票返回 `-EINVAL`。原厂 App 的 `CameraIdType.split()` NPE 同期出现。该堆栈确认了空对象异常，尚无新模块的前摄探测或 App 复测证据。[物理探测](../boot20/live-camera-phase1b-5of5.txt) · [逻辑枚举](../boot20/live-camera-phase1b-7logical.txt) · [slot 2 dmesg](../boot20/live-camera-slot2-dmesg.txt) · [App crash buffer](../boot20/live-camera-crash-buffer.txt)

| 检查项 | 数值 |
|---|---|
| slot 2 `cam_vana-supply` | phandle `0x5bf`，`pm8008_l7`，LDO 寄存器基址 `0x4600` |
| slot 2 sensor 与 EEPROM DT 请求 | min = max = 2,900,000 µV |
| slot 3 sensor 与 EEPROM DT 请求 | 同一 L7，min = max = 2,800,000 µV |
| L7 provider | DT 1,500,000…2,900,000 µV，Phase 1b selector 可提供 1,504,000…2,900,000 µV 标称值，物理步长 8,000 µV，顶档 VSET 为 2,904,000 µV |
| L7 上游 | `pm8150a_bob`，DT 3,008,000…3,960,000 µV，L7 dropout 10,000 µV |

`VALIDATE_VOLTAGE()` 只接受消费者 DT 区间内的 CamX packet 电压。slot 2 对 `cam_vana` 的区间是单点 2,900,000 µV，因此 packet 值被采用时与 DT fallback 一致，进入 regulator core 的请求确定为 `2900000..2900000` µV。现存日志未记录 CamX packet 的原始 `config_val`。本次增加失败日志，打印设备名、管理器 errno、原始 packet 值和实际电压投票。[电压选择与诊断](camera-kernel/drivers/cam_sensor_module/cam_sensor_utils/cam_sensor_util.c#L2274)

已复现的根因是共享 L7 的**下电投票仍携带消费者电压上限**。Phase 1b 将长焦或长焦 EEPROM 下电后的持久句柄投为 `0..2800000`，core 将其夹为 `1504000..2800000`。5.15 `regulator_check_consumers()` 仍将已下电句柄的窗口纳入交集，前摄的 `2900000..2900000` 因交集为空返回 `-EINVAL`。当前现场日志只记录了 camera 返回码，未保留同一失败时刻的 L7 投票列表，因此具体残留句柄来自长焦 sensor 还是 EEPROM 尚无法从现场证据区分。[摄像头下电实现](camera-kernel/drivers/cam_utils/cam_soc_util.c#L2540) · [5.15 消费者投票实现](kernel-out/drivers/regulator/core.c#L526)

下电成功后现在投 `0..INT_MAX`，由 regulator core 夹回供应商窗口。这样会释放闲置句柄的消费端限制，并保留已上电消费者的电压约束。电压驱动和 DT 保持原先的 Phase 1b 设置。后续实际开启两路时，2.800 V 和 2.900 V 固定请求的冲突仍由 core 拒绝。

| 主机回归 | 长焦下电后的投票 | IMX615 请求 |
|---|---|---|
| Phase 1b helper | 1,504,000…2,800,000 µV | `-22` |
| Phase 1c helper | 1,504,000…2,900,000 µV | `0` |
| 长焦保持上电，修复前后 | 2,800,000 µV 固定 | `-22` |

回归在主机执行摄像头下电 helper 与固定 5.15 消费者交集函数，VSET 的 Phase 1b 主机测试仍独立有效。[测试脚本](verify-l7-vote.py) · [修复前](logs/l7-vote-before.log) · [修复后](logs/l7-vote-after.log)

唯一变化的加载产物为 [camera.ko](out/camera.ko)，SHA-256 为 `a2918b4f21ab8104496c429f2d47f62a32db08899b629e9552a10bb10c6718c7`。现有 Phase 1b CAMCC 和三枚 PM8008 模块哈希一致。Clang r450784e、CFI、ThinLTO 构建通过，camera vermagic 为 `5.15.197-o-g5f6c469e916c-dirty SMP preempt mod_unload modversions aarch64`，具有 `__cfi_check`，413 项强导入、414 项 CRC，未解析和 CRC 不符均为 0。既有 EEPROM 栈帧警告仍存在。补丁 dry-run 和两份 manifest 校验通过。[构建日志](logs/build-slot2-l7.log) · [模块检查](out/module-validation.json) · [加载包校验和](out/SHA256SUMS)

本轮未操作手机、重打包或编辑 boot20。下一次单轮实际验证需记录 slot 2 `0x615` probe、5/5 物理计数及 App 打开结果。

## Boot-20 现场证据与后续修复

- [CCI trace](../boot20/live-camera-cci-trace.txt) 记录 CCI pinctrl `-EINVAL`，随后申请资源失败路径对从未 enable 的 `titan_top_gdsc` 调用了 disable。[Run 2](../boot20/live-camera-phase1-run2.txt) 记录 CSIPHY v1.2.1 兼容匹配失败和 PM8008 `5-0009` 等待 `pinctrl@c000)。[PM8008 unblock](../boot20/live-pm8008-unblock.txt) 显示 pinctrl 注册后七路 LDO 就绪。
- [探测原始记录](../boot20/live-camera-phase1-sensors.txt) 记录 IMX615 `cam_vana` 和 S5K3M5 `cam_vdig` 的 `-EINVAL`。[枚举 logcat](../boot20/live-camera-logcat-enum.txt) 和 [CameraService 读回](../boot20/live-camera-phase1-verified.txt) 给出 4 个已注册设备。此记录使用的是上一轮模块。

| 文件 | 后续改动 |
|---|---|
| `pm8008/qcom_pm8008-regulator.c` | 将 Find X3 PM8008 L1 的 1,104,000 µV VSET、L3/L7 的 2,904,000 µV VSET 仿照原厂编码，以 1,100,000 / 2,900,000 µV 的标称点向 regulator core 登记。只在 PM8008 内、根 project ID 20061、轨位和 DT 标称上限同时匹配时生效。选择器、readback 和缓存一致，逻辑窗口双向检查，物理点受既有硅片电压表限制。其余 PM8008/PM8010 电压按 8 mV 步进校验。 |
| `cam_csiphy/{cam_csiphy_core.c,cam_csiphy_dev.h,cam_csiphy_soc.c,cam_csiphy_soc.h,include/cam_csiphy_1_2_1_hwreg.h}` | `qcom,csiphy-v1.2.1` 返回 0x121，使用 OnePlus SM8250 4.19 的原始 Kona D-PHY、D-PHY combo、C-PHY、通用、复位、IRQ 和三个速率段寄存器。按选中的 lane 写 2D 表，再应用 C-PHY 速率覆盖。保留 stock 5 ms reset 延时。5.15 BIST 与混合 combo 需要不同硬件表，v1.2.1 的 Phase 2 路径采用 D-PHY/C-PHY 单链路或已有 D-PHY combo 表。 |
| `cam_req_mgr_dev.c`、`cam_cci_dev.c` | 在 CRM 枚举组件前使用实际 CCI platform device 作为子设备 parent，跳过已 populate 的总线。CRM devres 在失败或退出后释放其持有的子节点和设备引用。 |
| `cam_soc_util.c` | 保留 stock `cam_default/cam_suspend` 回退，多 master 共用状态时最后一个用户才切到 suspend。缺少供应商时保留 `-EPROBE_DEFER`。时钟错误指针、pinctrl、部分 GPIO、IRQ、regulator 引用及 MMIO 按已取得资源回退，申请出错路径取消不配对的 regulator disable。 |
| `pm8008/Kbuild`、`build-modules.sh`、`verify-modules.py` | 将三个 PM8008 模块纳入同一套构建、strip 和 ELF/CRC 检查。新增主机验证重放实际 C 电压选择函数、核对 boot-20 的 DT 请求及参考寄存器元组。 |

DT 读回确认 sensor2 的 `cam_vana` 为 L7 2.900 V，sensor3 的 `cam_vdig` 为 L1 1.100 V。原厂 4.19 在写入前将标称请求向上量化到最邻近的 8 mV 档；两个 VSET 比标称电压各高 4 mV。上一轮日志也已读回 L1 的 1,104,000 µV。此处依赖原厂软件对该板的编码行为，板级电压实测和两路并发供电仍待后续。在 IMX615 与 S5K3M5 同时请求 L7 的 2.900 V 和 2.800 V 时，regulator core 仍处理固定电压窗口冲突。

## 源码改动

基线是 `review-camera-20261204/stage1/camera-kernel`。完整逐文件差异见 [camera-kernel-phase1.patch](patches/camera-kernel-phase1.patch)，对 Stage 1 源码执行 `patch --dry-run -p1` 通过。

| 文件 | 改动 |
|---|---|
| `Kbuild`、`config/kona.mk`、`drivers/camera_main.c` | Kona E5 启用 `CONFIG_SPECTRA_OPLUS` 和 `OPLUS_FEATURE_CAMERA_COMMON`，接入初始化与兼容层。Stage 1 已编入 ICP v1，保留原生 ICP/IPE/BPS 调用链。编入 flash 兼容代码供 OPLUS 调用，flash 驱动注册仍由实际 LED 驱动配置决定。 |
| `drivers/cam_utils/cam_uapi_compat.{c,h}` | 只读模块参数 `compat_profile=auto\|fx3_419\|op_sm8250_419\|native_515`。自动模式读取根节点 project ID，由机型匹配补充，未知机型使用原生模式。编译时断言九个旧布局的尺寸及关键偏移。 |
| `drivers/cam_req_mgr/cam_mem_mgr.c` | `qcom,display` 缺失只告警。普通路径原样使用系统 heap，依赖安全 display heap 的请求返回 `-EOPNOTSUPP`。 |
| `drivers/cam_req_mgr/cam_req_mgr_dev.c` | 按 CRM 入口解释 FX3 `0x10a…0x117` 和 OnePlus `0x115…0x122`。Link v2 从 524 字节转为 native，输出句柄回到偏移 520。24 字节 Link Control 将句柄搬到 native 偏移 24、超时设为零。CRM 事件仅发旧版三种 ID，错误事件的 `resource_size` 转为旧 64 位字段，48 字节事件之外清零。 |
| `drivers/cam_isp/isp_hw_mgr/cam_ife_hw_mgr.c` | 4.19 IFE 查询只拷 144 字节，最多报告五个能力项。native 查询沿用 216 字节布局。 |
| `drivers/cam_sensor_module/cam_sensor/{cam_sensor_core,cam_sensor_dev}.c`、`drivers/cam_sensor_module/cam_sensor_utils/cam_sensor_cmn_header.h`、`drivers/oplus/cam_sensor_module/cam_sensor/oplus_cam_sensor_core.c` | Sensor probe 和 FX3 DPC opcode 转译。GC5035 用 `0xf0/0xf1` 按字节读取。IMX766 的版本字在 `0x0018`，例如 `0x100b` 映射为版本 3，按旧 ABI 回填 `cam_control.reserved`。双来源通过 EEPROM `0x0a` 和 `0xe9` 区分。仅 EEPROM QSC flag 为 3 时应用原厂 `0x86a9=0x4e` 写入。 |
| `drivers/cam_sensor_module/cam_actuator/{cam_actuator_core.c,cam_actuator_dev.h,cam_actuator_soc.c}` | 识别 FX3 `need-check-pid` 和参考驱动的 `need-check-data`，CCI0/M1 只对参考 SID 读取并检查 PID。标记的马达不进 5.15 自动更新线程。完整 PID 表校验及持久化重写未移植。 |
| `drivers/cam_sensor_module/cam_ois/cam_ois_core.c` | FX3 Hall opcode `0x8001` 转到 `0x10d`。BU63169 固件和 Hall 数据实现仍待 Phase 3。 |
| `drivers/cam_sensor_module/cam_flash/{cam_flash_core.c,cam_flash_dev.c,cam_flash_dev.h,cam_flash_soc.c}` | 兼容 40 字节能力、28 字节 RER 和 20 字节 on/off，内部容纳三路 LED。旧 on/off 无纳秒定时字段。原生结构使用原有布局和两路上限。 |
| `drivers/oplus/cam_sensor_module/cam_eeprom/oplus_cam_eeprom_core.c` | 从旧 1709 字节布局的偏移 20 取校准数据，填入 1781 字节 native 结构。使用 stock WRP 默认字节 `0x00/0x0e`。OnePlus EEPROM 兼容 opcode `0x110…0x112`。通用写入路径在数据写失败后仍尝试恢复写保护。 |

## 构建与离线检查

```sh
./build-modules.sh > logs/build-pm8008-csiphy.log 2>&1
./verify-modules.py > logs/module-validation.log
PYTHONUNBUFFERED=1 ./verify-hardware-tables.py > logs/hardware-table-validation.log
sha256sum -c SHA256SUMS
```

编译环境为 Clang Android 14.0.7 `r450784e`，`ARCH=arm64 LLVM=1 LLVM_IAS=1`，CFI 和 ThinLTO。三个 PM8008 模块经 clean 后重新编译。九种 UAPI 布局的 22 条断言编译通过。5 枚模块均定义 `__cfi_check`，vermagic 均为 `5.15.197-o-g5f6c469e916c-dirty SMP preempt mod_unload modversions aarch64`。

| 模块 | 强导入 | CRC 条目 | 未解析 / CRC 不匹配 |
|---|---:|---:|---:|
| `camera.ko` | 413 | 414 | 0 / 0 |
| `camcc-sm8250.ko` | 28 | 29 | 0 / 0 |
| `qcom-i2c-pmic.ko` | 37 | 38 | 0 / 0 |
| `qcom_pm8008-regulator.ko` | 33 | 34 | 0 / 0 |
| `pm8008-pinctrl-gpio.ko` | 27 | 28 | 0 / 0 |

CAMCC 的 `qcom,camcc-kona-v2` OF alias 检查通过。构建保留一条已有链接告警，`EEPROM_Sem1217sWrite` 的栈帧为 2240 字节。主机测试覆盖五路 sensor 的十项 PM8008 供电请求、L3 上限和七种拒绝用例；校验 384 项 stock CSIPHY 寄存器元组与顺序。重新输出两份可应用补丁并执行 `patch --dry-run`。

[构建日志](logs/build-pm8008-csiphy.log) · [模块检查](out/module-validation.json) · [电压与寄存器检查](logs/hardware-table-validation.log) · [相机补丁](patches/camera-kernel-phase1.patch) · [PM8008 补丁](patches/pm8008-voltage.patch) · [校验和](SHA256SUMS)

## Boot-19d DT dry-run

[patch-camera-dt.py](patch-camera-dt.py) 校验 boot-19d 镜像 SHA-256，提取其原始 DTB，生成仅作用在指定路径的 overlay，并逐属性比较补丁应用前后的 raw/effective 树。CPAS 保留 Neon4 验证过的时钟映射，删除 `gcc_ahb_clk` 和对应时钟项及八行速率列。合入 CAMCC/GDSC、CPAS ICC/CDM、cam-sync、SMMU 标签，恢复 ICP v1 / IPE / BPS、ICP firmware 和 context bank。

- 原始 DTB 为 576,316 字节，生成结果为 577,086 字节，增加 770 字节，两者的 4096 字节对齐长度均为 577,536 字节。
- stock DTBO 叠加后再次验证了 ICP compatible、`CAMERA_ICP.elf`、保留区 phandle、`0xdff00000 + 0x300000` discard、cam-sync、SMMU 和两个 CCI 下的 5 个 sensor、5 个 EEPROM、3 个 actuator 和 1 个 OIS。
- [DT 检查 JSON](out/dt-validation.json)、[raw DT diff](patches/camera-dt-raw.diff)、[effective DT diff](patches/camera-dt-effective.diff)。

## Boot-20 既有镜像上的加载顺序

后续轮次沿用既有 boot-20 DT-only 镜像。其 ramdisk 余量小于 camera 模块的压缩大小，五枚 `out/*.ko` 和 `out/SHA256SUMS` 继续通过外置模块路径交接。下列命令供已获准的实机测试在设备 root shell 执行，预设外置目录为 `/data/local/tmp/fx3mods/camphase1-next`。

前置状态为 boot-20 干净启动、旧的五枚模块未加载，且现有 `clk-qcom`、`qcom-scm`、`qcom_iommu_util`、`mem_buf_dev` 等供应商就绪。先注册 pinctrl 驱动，避免 `5-0009` 等待 `5-0008` 的 GPIO 子驱动。insmod 的顺序包含 DT 供应关系。

```sh
set -e
cd /data/local/tmp/fx3mods/camphase1-next
sha256sum -c SHA256SUMS
stop vendor.camera-provider-2-4
insmod ./pm8008-pinctrl-gpio.ko
insmod ./qcom-i2c-pmic.ko
insmod ./qcom_pm8008-regulator.ko
```

查看 `/sys/class/regulator/regulator.*/name`，确认 `pm8008_l1` 至 `pm8008_l7` 全部出现，并核对 L1 上限 1100000、L3/L7 上限 2900000。若仍有 `5-0009` 的 deferred supplier，先保存日志并停止该轮，避免把未供电误判为 PHY 或传感器错误。LDO 门禁通过后继续。

```sh
set -e
cd /data/local/tmp/fx3mods/camphase1-next
insmod ./camcc-sm8250.ko
insmod ./camera.ko compat_profile=auto
start vendor.camera-provider-2-4
```

同轮保存 dmesg 和 logcat，验收五个实际 probe ID `0x766`、`0x766f`、`0x615`、`0x30d5`、`0x5035`，同时确认 ICP 下载成功与 CameraService 枚举。按原范围逐个打开主摄和前摄预览，检查实画面连续 60 秒、无重复 CSID/IFE overflow 和 IOMMU fault。5/5 物理 probe、逻辑枚举及有效预览分别记录。

本轮未操作手机、热卸载模块、打包或刷写 boot20。实机的五路探测、MIPI 帧流和资源卸载仍待验证。BU63169、GC5035 OTP DPC、星环灯与 actuator 持久化 PID 修复保留在后续范围。
