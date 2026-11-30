# UFS first-stage 模块链重建与集成计划（离线）

日期：2026-11-30。范围：`/home/bruce/kernel_build/fx3_device_analysis/ufs-firststage-20261130/`。未执行 adb/fastboot/su/刷写/启动；未做 git 提交；未修改 R3/R4P 镜像、现有 init、共享内核树。构建写入均在任务目录私有 `kernel/` 副本。

## 1. 结论

**CONFIRMED：10 个 UFS first-stage 候选模块已在受控 ABI 下离线重建。**产物在 `out/modules/`，全部 vermagic 为 `5.15.197-o-g5f6c469e916c-dirty SMP preempt mod_unload modversions aarch64`，全部 `module_layout=0x0222dd63`。汇总 ABI：531 个 versioned imports，0 mismatch，0 untracked；机器证据：`evidence/module-abi-audit.json`，哈希：`SHA256SUMS`。

**CONFIRMED：donor UFS 模块不能直接加载。**donor `ufs_qcom/phy-qcom-ufs*/ufshcd-crypto-qti` vermagic 均为 `5.15.197-g8b939bbf6d30-dirty ...`，与受控内核 `5.15.197-o-g5f6c469e916c-dirty ...` 不同；但 donor `module_layout` 也是 `0x0222dd63`，所以阻塞首先是 vermagic/内核构建身份，不是 module_layout CRC。证据：`evidence/donor-vermagic-layout.json`、受控 kernel `kernel/include/config/kernel.release`、`kernel/Module.symvers` sha256 `b728e000817dc26692a2a6f2dd69fbd8104a47e83cbbcd764f29a23dd79ea90f`。

**CONFIRMED：受控精确构建树/输入已定位。**frozen controlled source 副本来自 `usb-phy-core-private-build-20261129/builds/src-baseline`；关键输入：`.config` sha256 `2fd02f997518680e6bb585bb2f04d22d438e38e14a8dda4abfac7b2225d01a1a`，`vmlinux` sha256 `8d05d7468729dbc47466405bed77e94f088495c974ecfc6a5ef17e21c749dfe0`，peer `Module.symvers` sha256 `925ddca2c4bde9d8c9b1e902e74e3119194cc33036a1dfe2164204394b1512ae`。msm vendor 源 HEAD `8b939bbf6d3011c609584555ff690bd1f53af696`，受控 common 源 HEAD `5f6c469e916c0443b3336eb8108554c2414e9a31`。

## 2. 重建方法与产物

采用与既有 dwc3/arm_smmu 重建一致的受控外部模块方法：把 frozen controlled tree 剥离大对象后复制到任务内 `kernel/`，overlay 当前 msm-kernel vendor 源码和最小 vendor headers，恢复 frozen `utsrelease/kernel.release`，用 Android clang r450784e、`ARCH=arm64 LLVM=1 LLVM_IAS=1`、ThinLTO、MODVERSIONS 构建。未对 donor `.ko` 做任何 vermagic 字符串改写。

产物：`boot_mode.ko device_info.ko minidump.ko crypto-qti-tz.ko crypto-qti-common.ko ufshcd-crypto-qti.ko phy-qcom-ufs.ko phy-qcom-ufs-qmp-v4.ko phy-qcom-ufs-qmp-v4-kona.ko ufs_qcom.ko`。逐项哈希见 `SHA256SUMS`；构建日志见 `logs/build-*.log`；overlay 源码哈希见 `evidence/source-overlay-hashes.txt`。

注意/限制：**HYPOTHESIS：boot_mode.ko 的编译面尚不是 donor 完全等价面。** 它可编译且 ABI 0 mismatch，但仅有 2 个 imports，而 donor 为 6 个；当按 donor `CONFIG_OPLUS_SYSTEM_KERNEL_QCOM/PROJECTINFO` 语义打开更多代码时，`boot_command_line` 在受控 symvers 中不是 exported symbol，modpost 报 undefined。因此 boot_mode 不应当作 ufs_qcom 的硬 ABI 依赖；它是 stock 顺序中的辅助/策略模块。其余 9 个核心链模块 import 面已与 donor 数量吻合或接近：`phy-qcom-ufs` 46/46、`ufshcd-crypto-qti` 13/13、`ufs_qcom` 228/228，`minidump` 115 vs donor 116。

## 3. readiness matrix

| 模块 | 目标 vermagic/layout | 运行时依赖 | 可加载性（静态） | 最小动作 |
|---|---|---|---|---|
| boot_mode.ko | controlled / 0x0222dd63 | 无硬 depends | **UNKNOWN**：ABI 通过但编译面降级 | 后续单独判定是否真需要；若需要 donor 等价，需解决 `boot_command_line` export/配置差 |
| device_info.ko | controlled / 0x0222dd63 | 无 | **CONFIRMED 可静态加载候选** | 打包进 first-stage |
| minidump.ko | controlled / 0x0222dd63 | smem | **CONFIRMED** | smem 后加载 |
| crypto-qti-tz.ko | controlled / 0x0222dd63 | qcom-scm | **CONFIRMED** | qcom-scm 后加载 |
| crypto-qti-common.ko | controlled / 0x0222dd63 | crypto-qti-tz | **CONFIRMED** | tz 后加载 |
| ufshcd-crypto-qti.ko | controlled / 0x0222dd63 | crypto-qti-common | **CONFIRMED** | common 后加载 |
| phy-qcom-ufs.ko | controlled / 0x0222dd63 | minidump | **CONFIRMED** | minidump 后加载 |
| phy-qcom-ufs-qmp-v4.ko | controlled / 0x0222dd63 | phy-qcom-ufs | **CONFIRMED** | base PHY 后加载 |
| phy-qcom-ufs-qmp-v4-kona.ko | controlled / 0x0222dd63 | phy-qcom-ufs | **CONFIRMED** | qmp-v4 后加载 |
| ufs_qcom.ko | controlled / 0x0222dd63 | qcom-scm,crypto-qti-common,device_info,phy-qcom-ufs,clk-qcom,qcom_ipc_logging,minidump,ufshcd-crypto-qti | **CONFIRMED** | 全依赖闭合后最后加载 |

`memory_dump_v2` 不是正向依赖：donor dep 方向是 `memory_dump_v2 -> minidump`，不是 phy/ufs -> memory_dump_v2；故未纳入最小链。`cqhci`/`cqhci-crypto-qti` 属 MMC，不属于此 UFS 最小链。

## 4. first-stage 集成计划（不修改现有 init）

推荐把 UFS 链插在 **USB/ADB 供应链之前**，但在基础 SoC 依赖之后：`qcom_ipc_logging/smem/cmd-db/qcom_rpmh/gdsc-regulator/clk-qcom/qcom-scm/secure_buffer` 已加载后，先加载 UFS 存储链，再进入 qnoc/PHY/DWC3/ADB。理由：UFS 是 first-stage 根存储/分区访问路径，不能在依赖 rootfs 的 init 动作之后才初始化；ADB 是诊断通道，不应阻塞存储 probe。若目标是保持 R4P USB 观测窗口完全不变，则可在 `icc-rpmh`/qnoc 之前插入 UFS；不要把 UFS 插到 `dwc3-msm` 或 `write_UDC` 之后。

交付顺序文件：`out/modules.load.ufs-firststage`；dep 文件：`out/modules.dep.ufs-firststage`。init 集成点建议新增一次性 `loadrep()` 序列，并在 `ufs_qcom` 后做有界等待：轮询 `/sys/bus/platform/drivers/ufs_qcom` 或 UFS host sysfs/`/dev/block` 出现，建议 3–5 秒上限，失败只记录不进入 ADB 阻断路径；具体代码不得直接合入当前 R4P init，需主任务评审后作为独立镜像变量。

## 5. 200 字总结

**CONFIRMED：除 boot_mode 编译面仍有未知外，UFS 核心 first-stage 链可以在受控 5.15 树中真实重建，且产物不是 vermagic 字符串改写。**最关键阻塞原本是 donor 与受控内核构建身份不一致：donor 为 `g8b939bbf6d30`，受控为 `o-g5f6c469e916c`；`module_layout` 反而一致。已完成 10 模块离线构建，核心 `ufs_qcom` 依赖闭合并通过 531 imports、0 mismatch、0 untracked 审计。下一步应由上层把 `out/modules` 与建议顺序作为独立变量打包到新测试 initramfs，先静态审 cpio，再在另行授权的设备实验中观察 UFS probe、storage node 与 ADB 是否共存；boot_mode 需单独决定是否保留或剔出最小链。
