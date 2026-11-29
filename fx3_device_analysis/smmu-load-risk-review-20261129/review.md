# arm_smmu 模块加载风险审查（静态分析）

日期：2026-11-29  
工作区：`/home/bruce/kernel_build`  
范围：仅审查 5.15 `arm_smmu.ko` 加载、最小 USB consumer 链和随后 kexec 到 stock 4.19 reader 的静态风险。没有运行设备验证；D0 文件是本审查所读的既有记录，不是本次实测。

## 结论摘要

D1 加载 `arm_smmu.ko` 会产生全局硬件副作用：probe 调用 `arm_smmu_device_reset()`，在本 dist 的 `CONFIG_QTI_QUIN_GVM` 未启用分支里重写每个 stream-mapping entry，并清除旧 TLB；目标 DT 的 `qcom,skip-init` 没有在这份驱动源中被读取，不能当作保留 bootloader 映射的保证。对未由内核重新建立 domain 的 stream，默认 dist 值是 **FAULT**；对仍可能由 bootloader/display/UFS 等发起的流量，这会造成 fault/停顿。首次受控 D1 建议显式 `disable_bypass=0`，以降低未知、未建模 stream 被直接 fault 的风险；代价是这些未匹配 stream 可绕过 SMMU，DMA 隔离变弱，而且已经被 bus IOMMU probe 分配到 DMA domain 的设备仍可能因旧地址不在新 domain 映射中而失败。这个参数不是安全保证，也不能挽回全部 bootloader DMA。

**在没有证明 apps-smmu 绑定、`a600000.ssusb` 已有 DMA domain、并核实两只 USB 控制器及其余活动 DMA master 前，不加载 `msm-dwc3`。** 任一 SMMU fault、SError、oops/WARN、卡在 kexec 或 reader 未到达既定标记，立即 STOP；不启动 gadget/USB DMA，保留原始日志并返回 stock 的既有恢复路径。

## 1. dist 配置、初始 stream 策略

- dist `.config`：`CONFIG_ARM_SMMU_DISABLE_BYPASS_BY_DEFAULT=y`（`oneplus11_a16/kernel_platform/out/kona-thinlto/dist/.config:5844-5849`，准确值在 5846）。同一配置为 `CONFIG_ARM_SMMU=m`、`CONFIG_ARM_SMMU_QCOM=m`，默认 passthrough 未启用，DMA domain 走 translated 路径；`CONFIG_IOMMU_DEFAULT_DMA_STRICT=y` 指的是 DMA domain 的 TLB invalidation 用 strict mode，不是 domain 类型（`5838-5848`；`oneplus11_a16/kernel_platform/common/drivers/iommu/iommu.c:33-34,125-151`）。
- 模块的 `disable_bypass` 初值取该 Kconfig（`arm-smmu.c:77-85`）。没有 domain 的新/未初始化 S2CR 初始类型为 `S2CR_TYPE_FAULT`；`arm_smmu_device_reset()` 将其写入硬件（`arm-smmu.c:3150-3187`，`1812-1838`）。`sCR0.USFCFG` 同时置位，未匹配 Stream ID 被报告为 fault（`3202-3207`）。
- 日志区分包含 `Blocked unknown Stream ID 0x...` 与 GFSR/GFSYNR（`arm-smmu.c:1085-1101`）。该打印受 ratelimit；并且分支条件看 Kconfig 而非模块参数，因此不能仅凭没有这句日志证明没有 fault。

## 2. USB-only 初始化之外的 DT IOMMU 客户端

DT 中共有 **60 个 `iommus` 声明**，完整逐项清单及行号在 `evidence.json`。按用途汇总如下；这里的“USB-only 未加载”是相对于 design §6.2 的最小 USB 模块链，不代表已运行时检查 driver symlink：

- 直接设备/master 节点：SLIM-NGD（2112）、QCEDEV（7237）、QCRYPTO（7279）、3 个 GPI-DMA（7726、7743、7760）、TSPP（7948）、4 个 IOMMU 测试节点（11647、11654〔disabled〕、11661、11667）、第二个 DWC3 `ssusb@a800000`（17295）、USB audio QMI（17280）、TMC（17675）、3 个 QUP GENI SE（22732、23262、23517）、audio-ion（24264）、NPU（25042）。目标 `ssusb@a600000` 在 17170；它是加载 `msm-dwc3` 时目标 consumer。
- DT context-bank/config 节点：IPA 4 个（6693–6719）、FastRPC 15 个（7085–7213）、QCE context bank 2 个（7244、7250）、display SDE 2 个（20885、20894）及 rotator（21066）、camera 5 个（21724、21743、21768、21822、21847）、VIDC 4 个（24919–24956）、CVP 3 个（25006–25023）、KGSL 2 个（25672、25681）、GMU 2 个（25709、25716）。这些是 40 个 DT context-bank/configuration 节点，不应简单计作 40 个独立平台 driver。
- `qcom,mdss_mdp@ae00000` display master 本身没有 `iommus` 属性，但其子 SDE context-bank 节点有（`combined-v3e.dts:20698-20700,20883-20897`）。所以“当前 DT 未把 iommus 写在 MDP master 上”不等于 bootloader 发起的显示 DMA 不会经过 apps-smmu。
- UFS 节点 `ufshc@1d84000` 在 DTS 标为 `status = "disabled"`，且该节点没有 `iommus`（`combined-v3e.dts:5482-5508`）。这只说明本 DT 不会按普通 OF 路径创建该 UFS master；不能由此排除 bootloader/遗留硬件事务仍在飞行。
- 两个 USB 节点都兼容 `qcom,dwc-usb3-msm`，第二节点 `ssusb@a800000` 在 17291–17295；加载该 platform driver 可能也触发它的 probe，必须把它纳入 gate，不能只盯 `a600000`。

**影响判断：**`arm_smmu_device_reset()` 对 apps-smmu 的每个 mapping group 写 S2CR/SMR（`3150-3187`、`1812-1838`），清 global FSR 和 TLB（`3155-3157,3189-3191`），之后才注册 bus ops/probe 已存在设备（`4012-4038`）。因此 bootloader 映射会被这个 reset 路径覆盖/失效；任何仍用旧 Stream ID / 旧 IOVA 的活动 DMA 都不能被视为安全。未匹配 stream 在 `disable_bypass=1` 下 fault；`disable_bypass=0` 时可 bypass。若设备已因 DT/fwspec 被 bus probe 纳入 group 并 attach 到新默认 DMA domain，则旧页表不随之迁移，仍可能发生 translation fault 或设备功能中断，即使参数是 0。IOMMU core 确实会在 `bus_set_iommu()` 时扫描全 bus 设备、建 group、分配默认 domain 并 attach（`msm-kernel/drivers/iommu/iommu.c:1841-1882,1885-1905`）；设备是否已注册/fwspec 完整须运行时检查。

apps-smmu DT 节点为 `/soc/apps-smmu@15000000`，`compatible="qcom,qsmmu-v500"`，`qcom,skip-init` 在 11474（`combined-v3e.dts:11469-11487`）。绑定文档对属性的文字是“Disable resetting configuration for all context banks”（`qcom/proprietary/devicetree/bindings/iommu/arm,smmu.txt:121`），但在本次审查的 `arm-smmu.c` / `arm-smmu-qcom.c` 中无 `skip-init` 属性读取；实际 probe 无条件调用 `arm_smmu_device_reset()`（`arm-smmu.c:4012-4015`）。据此不可把 DTS 注释作为保留 bootloader 映射的实证。

## 3. s2cr 与 bus ops 清理

- 软件 S2CR 数组逐项设为 `s2cr_init_val`（`arm-smmu.c:3527-3534`）；随后 reset 分支按 dist `CONFIG_QTI_QUIN_GVM` 未设置走普通 `#else`，逐个 `arm_smmu_write_sme()`，不跳过 pinned 项（`out/kona-thinlto/dist/.config:380`；`arm-smmu.c:3174-3187`）。`arm_smmu_handoff_cbs()` 即便识别 handoff 项也不能抵消这个普通分支的全表写入；目标 DTS 同时没有 `qcom,handoff-smrs`（函数解析路径 `arm-smmu.c:3289-3375`）。
- shutdown 中的 `arm_smmu_bus_init(NULL)` **不清 bus ops**：该函数只有 `!iommu_present(bus)` 时才调用 `bus_set_iommu(bus, ops)`（`arm-smmu.c:3818-3848`）；`iommu_present()` 在 ops 已注册时为 true（`msm-kernel/drivers/iommu/iommu.c:1954-1957`），所以这次调用不进入任何 bus 清理分支。通用 `bus_set_iommu(bus,NULL)` 本来会把 `bus->iommu_ops=NULL`（同文件 `1931-1938`），但此路径不会调用它。remove 随后注销 IOMMU device 和 sysfs（`arm-smmu.c:4065-4068`），不能把它误述为清除了平台总线 ops。

## 4. kexec shutdown 与 4.19 reader 边界

普通（非 `KEXEC_JUMP` preserve-context）路径：`kernel_kexec()` 设置 `kexec_in_progress`，调用 `kernel_restart_prepare("kexec reboot")` → `device_shutdown()`，之后迁移 CPU、`machine_shutdown()`、`machine_kexec()`（`kernel/kexec_core.c:1168-1187`；`kernel/reboot.c:77-83`）。SMMU platform driver 注册了 `.shutdown = arm_smmu_device_shutdown`（`arm-smmu.c:4285-4295`）；该回调直接调用 remove（`4085-4088`）。remove 次序是：bus_init(NULL) → iommu unregister/sysfs remove → QCOM impl remove → 写 `sCR0=CLIENTPD` → runtime force suspend 或 power off（`4054-4080`）。QCOM `qsmmuv500_device_remove()` 只 `cancel_work_sync(&outstanding_tnx_work)`（`arm-smmu-qcom.c:2462-2467`），没有自行保存/恢复旧 mapping。

结果是 5.15 在交接 4.19 前主动把 SMMU client port 置为 power-down，SMMU bus ops 也没有在这个 helper 内清掉。若仍有设备 DMA，client port 关闭和此前 mapping reset 都可能让事务 fault、停滞或设备失效；硬件对特定遗留事务的最终响应、是否升级成 SError 或造成 kexec hang，源码不足以断言。4.19 reader 能否继续启动取决于它是否在任何依赖 DMA 的早期路径前重新初始化 apps-smmu，以及设备是否停止/重新配置；本审查没有 4.19 reader 初始化源码证据，所以结论是**有明确交接风险、成败未知**，不得宣称不受影响或已验收。

## 5. D1 参数建议

推荐 D1 首次受控探测显式用 **`disable_bypass=0`**（insmod/modprobe 参数名；boot 命令行写法见驱动日志 `arm-smmu.disable_bypass=0`，`arm-smmu.c:1093-1095`）。原因是当前状态允许存在不属于已加载 USB 链的活动 master，且加载 reset 会替换映射；`0` 避免把所有未匹配/旧 stream 默认变为 fault，从而降低显示黑屏、旧设备停摆及 fault 风暴风险。

安全取舍：`0` 清掉 `USFCFG`，未匹配流可 bypass SMMU，隔离显著变弱；如果政策优先要求拒绝未知 DMA，`disable_bypass=1` 更强，但当前 DTS/模块集合下必须预期未知流被拒绝并可能触发全局 fault。`0` 不改变 strict DMA default-domain，不会保留被 bus probe attach 的设备原有页表，因此只能作为“先验证 provider/USB domain 的受控 bring-up 参数”，不是安全配置或继续做 DMA 的许可。待所有既有活动 master 都由新内核正确建 domain/mapping、并有独立安全验证后，才可再讨论 1。

`force_stage` 不要设置（默认 0）：源码说明该参数只接受 1 或 2 强制 stage，并会禁用 nested translation（`arm-smmu.c:73-76,3454-3459`）。当前没有硬件 capability 与 DT 不匹配证据，强制 stage 会增加风险。不要使用 `arm_smmu.disable_bypass` 作为模块参数名；模块加载时应按 `disable_bypass=0` 传参。也不要通过改 DT 删除 `iommus` 绕开问题；那改变 USB DMA 隔离契约。

## 6. 计划中的只读 gate（不是本次运行结果）

所有命令仅供后续获准运行时只读采样；本审查未运行它们，也没有读取设备状态。

1. **apps-smmu 绑定：**检查 `/sys/bus/platform/drivers/arm-smmu/15000000.apps-smmu` 是否存在并指向 `/sys/devices/.../15000000.apps-smmu`；driver 名来自 `arm-smmu.c:4285-4295`，DT 节点/地址在 `combined-v3e.dts:11469-11475`。辅看 `/sys/class/iommu/` 中 `smmu.<IOVA>` 实例（注册格式 `arm-smmu.c:3999-4007`）及 `dmesg` 中 `SMMUv...` / `Handoff smr`。没有 symlink、probe defer、错误或 supplier 未就绪：STOP。
2. **ssusb 绑定与 domain：**只对目标及第二控制器分别检查 `/sys/bus/platform/drivers/msm-dwc3/a600000.ssusb` 与 `.../a800000.ssusb`；目标 driver symlink存在才算 probe 绑定。再读 `/sys/bus/platform/devices/a600000.ssusb/iommu_group` 指向的 group，确认其 `devices/` 下含该设备，并读 `/sys/kernel/iommu_groups/<N>/type`。期望 `DMA`，且 Linux bus-IOMMU probe 已完成 attach（默认类型 `CONFIG_IOMMU_DEFAULT_DMA_STRICT=y`）；缺 `iommu_group`、`type=unknown/identity/blocked`、supplier/deferred list 仍有目标设备，STOP。接口语义见 `common/drivers/iommu/iommu.c:564-601,1841-1882`。不要写 group `type`。
3. **global fault：**从本次启动开始完整保留 kernel log，检查 `Blocked unknown Stream ID`、`Unexpected global fault`、`GFSR ... GFSYNR...`、`arm-smmu global fault`、SMMU translation/context fault、`SError`、external abort、oops/WARN。驱动的具体打印在 `arm-smmu.c:1090-1101`。当前没有通用只读 sysfs/debugfs 属性提供“全局 fault 从未发生”的持久计数；`/sys/kernel/debug/iommu` 只是通用 debugfs 根目录（`common/drivers/iommu/iommu-debugfs.c:17-34`），本配置也没有 `CONFIG_ARM_SMMU_CAPTUREBUS_DEBUGFS`（dist `.config:5850`）。因此无日志只能作为观测窗口内未见已打印 fault，不能证明永远无瞬态 fault；禁止通过 MMIO dump补证。
4. **继续条件：**以上 SMMU provider、`a600000` group/domain、无错误日志同时 PASS 后，才评估加载 `msm-dwc3`；加载后必须再次检查两控制器 symlink、deferred list、IOMMU group/type、GDSC consumer vote（design §5），并保持 UDC/gadget/DMA 数据路径关闭。单凭 `driver symlink` 或 GDSC `state=enabled` 不足以证明 domain/vote 完整。

## 7. 止损表

| 阶段 | 停止条件 | 处理边界 |
|---|---|---|
| 加载 arm_smmu 前 | D1 ABI/symbol/vermagic 未完成离线审核；活动 DMA master/第二 USB 节点未纳入清单；reader 自恢复机制未知 | 不加载新模块，不试运行。
| arm_smmu probe | probe error/defer、platform driver symlink缺失、global fault / translation fault / SError / external abort / oops / WARN | 不加载 msm-dwc3；保留 raw log/capture，按既有流程返回 stock。
| 加载 msm-dwc3 前 | `a600000` 无 iommu_group 或 group `type` 不是 `DMA`；a800000 意外绑定/报错；deferred list 未清 | 停止 consumer stage，不启动 PHY/gadget/USB DMA。
| consumer probe 观察 | 任意 SMMU fault、clock/GDSC/PHY init error、GDSC vote证据缺失；UDC出现偏离目标 | 不进入下一步；如驱动已正常绑定，仅走其正常 remove 路径；不手写寄存器/电源状态。
| kexec reader 交接 | 5.15 shutdown 到 `CLIENTPD` 后 reader 卡住、SError/oops，或 reader 未到预定 marker | STOP_ALL_TESTS；保留两侧日志/原始 capture，回 stock；不得把 D1 provider/domain gate 当作 reader DMA readiness。

## 静态证据索引

关键路径与行号也逐项列在 `evidence.json`。主要输入：

- `oneplus11_a16/kernel_platform/msm-kernel/drivers/iommu/arm/arm-smmu/arm-smmu.c`
- `oneplus11_a16/kernel_platform/msm-kernel/drivers/iommu/arm/arm-smmu/arm-smmu-qcom.c`
- `oneplus11_a16/kernel_platform/out/kona-thinlto/dist/.config`
- `fx3_device_analysis/combined-armb-scm-r1-stagea-r1-20261129/candidate/combined-v3e.dts`
- `fx3_device_analysis/msm-dwc3-consumer-stage-design-20261129/design.md`
- `fx3_device_analysis/exp-boot1/device-logs/usbfix-msm-dwc3-d0-20261129/d0-runtime-20261129.md`
