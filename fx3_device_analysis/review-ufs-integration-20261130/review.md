# UFS / first-stage 集成独立评审

日期：2026-11-30。范围为静态审阅，不构建、不操作设备、不修改输入。评审目录仅新建本报告和 matrix.tsv。

## 结论

CONDITIONAL PASS（静态模块闭包）/ NOT READY（first-stage 运行验收）。模块 ABI 报告给出的 10 个产物中，9 个核心 UFS 相关模块依赖关系可以拓扑闭合；boot_mode.ko 不属于 UFS ELF 硬依赖，最小 UFS 加载链可省略。还应从目标设备最小链中省略 phy-qcom-ufs-qmp-v4-kona.ko：已审阅的有效 DT/stock DTBO compatible 是 qcom,ufs-phy-qmp-v4，与 Kona 专用驱动的 qcom,ufs-phy-qmp-v4-kona 不相等。实际 R4P live DT 只证实 host/PHY 节点 status=ok，没有证实模块 bind、UFS link 或存储枚举。

phase2-ufs-firststage-20261130/ 尚不存在。因此下面是集成审查意见，不是对 UFS 镜像、cpio 或 init diff 的验收。

## 1. 模块顺序、闭包和匹配

out/modules.dep.ufs-firststage 的方向一致：minidump -> smem，crypto-qti-tz -> qcom-scm，crypto-qti-common -> crypto-qti-tz，ufshcd-crypto-qti -> crypto-qti-common，通用 UFS PHY -> minidump，QMP-v4 / Kona PHY -> 基础 phy-qcom-ufs，最后 ufs_qcom 依赖 SCM、common crypto、device_info、PHY、clk、IPC logging、minidump 和 UFS crypto。提供者先于消费者即可闭合；当前 modules.load 行序符合这些内部依赖，且假定 R3 已预载的外部模块包括 smem、SCM、IPC logging、GDSC regulator、clk-qcom。

对目标 live DT 的最小建议顺序：device_info；minidump；crypto-qti-tz；crypto-qti-common；ufshcd-crypto-qti；phy-qcom-ufs；phy-qcom-ufs-qmp-v4；ufs_qcom。实际调用前须确认模块文件已被打进 ramdisk，且外部供应者已加载。boot_mode 没有被 ufs_qcom 或其依赖列入 depends，ABI 审计也显示其 imports 仅 2 个、编译面相对 donor 降级。因此从 UFS 专用链剔除是合理的；这不证明其它 stock init/脚本不会读取 boot_mode 功能，不能据此做整个产品启动链的全局删除结论。

minidump 的 115/116 imports 差异单独不构成已发现的 UFS 装载阻塞：重建模块的 ABI 审计为 0 mismatch、0 untracked，PHY 需要的 minidump 导出闭包仍在。离线 nm -u 对比发现 donor 多一个 jiffies 未定义符号，新模块没有该引用；它不是 ufs_qcom 的直接依赖。UNKNOWN：这项编译面差异是否影响 minidump 某个非 UFS 诊断行为；不应用 donor imports 数量差异推断 UFS 已实机可用。

Crypto 顺序必须保持 qcom-scm → crypto-qti-tz → crypto-qti-common → ufshcd-crypto-qti → ufs_qcom。不要把 crypto-qti-common 放到 TZ 前。device_info 必须在 ufs_qcom 前；minidump 必须在基础 PHY 前。boot_mode 不参与这一闭包。

PHY 选择上，stock DTBO fragment@63 对应 PHY 节点 compatible=qcom,ufs-phy-qmp-v4；源码通用驱动匹配此字符串，Kona 文件只匹配 qcom,ufs-phy-qmp-v4-kona。所以当前候选两个变体都加载虽不构成 ELF 闭包错误，但 Kona 模块对该节点不应绑定，且不是所需项。不能仅因 SoC 被称作 Kona 就把 DT compatible 当成 Kona 专用 compatible。ufs_qcom host compatible=qcom,ufshc，与该 host 节点相符。基础 phy-qcom-ufs 是两个 QMP 变体的共同底座，仍需先加载。

## 2. init 插入点与等待

R3 的供应者顺序：IPC logging 在 init_kexecfull.c:2919；SPMI/PMIC 在 2920–2924；smem/cmd-db/RPMh、GDSC/RPMh regulator、clk-qcom 在 2930–2936；qcom-scm 在 2937，随后经过 SCM runtime/postload gate；GCC 在 2943。故正确窗口应放在这些模块已加载且 SCM gate 成功之后、R3 的 qnoc 模块（2995–2996）、DWC3（3112）和 ADB 启动（3185–3188）之前。门失败时 R3 会跳到 capture/handoff（2944–2963），新 UFS 序列应留在成功分支内，不能绕过 gate。

device_info/crypto 不要求早于上述基础 provider；它们须早于 ufs_qcom。TZ 需 SCM，common 需 TZ，UFS crypto 需 common；提前于 qcom-scm 会破坏闭包。device_info 独立，但 UFS host 依赖它，故也只需在 host 前加载。

qnoc 顺序：从当前静态有效 DT 来看 host 有 legacy qcom,msm-bus,* 字段，而审阅的 5.15 ufs-qcom.c 只在 qcom,ufs-bus-bw,* 数据存在时调用 of_icc_get("ufs-ddr"/"cpu-ufs")；无此数据时该函数将 bus 注册跳过并返回成功。因此在这份 DT/source 配对下，没有证据要求 UFS 等 qnoc bind 后才能 probe，插在 qnoc 前可接受；但 legacy bus-vote 字段是否带来目标性能不应被当作已验证。若实际 live DT 与此有效 DT 不同、加入了 qcom,ufs-bus-bw/ICC provider 引用，则应先加载并确认 qnoc provider，再加载 UFS。

UFS devm_phy_get() 明确把 PHY 未 probe 转为 -EPROBE_DEFER；控制器也会对 PHY 版本信息未就绪返回 defer。时钟、regulator、PHY/GDSC provider 未就绪同样可能推迟 probe。故会发生 deferred probe，排序只能降低概率，不能消除它。3–5 秒适合作为初次有界观察；证据不足以说足够覆盖最慢 link startup、deferred retry 和 SCSI 扫描。等待应只轮询、超时记录并继续，不应在失败分支无限等。它会让串行 init/ADB 最多额外延迟该等待时长；若 finit_module 内的同步 probe 本身耗时，单纯给后置轮询设 5 秒不能限制它。R3 的后续 ADB window 是 60 秒，ADB 只有在到达其启动点后才开始。

## 3. 主要失败点（按优先级）

1. regulator / provider readiness — HYPOTHESIS，高。DTBO 为 PHY 提供 vdda-phy/vdda-pll，为 host 提供 vdd-hba、vcc、vccq、vccq2。有效 DT 指向 ufs_phy_gdsc、PM8150 LDO/SMPS rails；R3 已加载 qcom-spmi-pmic、RPMh regulator 和 GDSC provider，但文件加载成功不等于 regulator object 已注册或电压/enable 成功。重点观察 regulator get/enable errno、supplier driver symlink 和 probe-deferred 列表。
2. clock/reset/PHY power — HYPOTHESIS，高。controller 有多组 GCC clocks、PHY 有 ref clocks，PHY init 会取时钟/电源、解除 reset、启动 SerDes 并检查 PCS ready。clk-qcom/GCC 驱动就绪不代表每个 DT clock name/ID 和 reset 都有效。观察 failed get clock、regulator、reset、PCS/PLL ready 错误。
3. PHY compatible / PLL/calibration — HYPOTHESIS，高。静态 compatible 指向 generic QMP-v4；应以 generic PHY 实际 bind 为判据。若只看到 Kona module loaded 而 ufsphy_mem 无 driver symlink，不能认为 PHY ready。PHY bind 后仍可能因 PLL/SerDes/PCS 或实际链路训练失败而没有 SCSI disk。
4. ICE/crypto/SCM — HYPOTHESIS，中。模块依赖顺序齐全只证明 ELF provider closure。ICE MMIO/keys、SCM 调用和 storage inline crypto 初始化仍需看 runtime errno；crypto-qti-tz 在 SCM ready 后加载。不能用 ufs_qcom.ko load rc=0 代替 ICE 成功。
5. TCSR — UNKNOWN，未见直接 UFS 节点引用。审阅的 host/PHY effective DT 节点没有 TCSR phandle/property，也没有模块依赖到 TCSR provider；因此当前不列为首要 UFS blocker。若后续 live dump 显示 UFS reset/PHY 实际引用 TCSR，需另行确认 provider，当前证据不支持预先改动它。
6. defer / block node — HYPOTHESIS，高。PHY/GDSC/clock/regulator 任何 provider 未完成都可能导致 deferred probe；即使 host probe 返回后，link startup、SCSI scan/udev node 仍可能未完成。/sys/bus/platform/devices/1d84000.ufshc/driver、/sys/class/scsi_host/host*/、/sys/class/block/sd* 与分区枚举应分别观察。单独检查 /dev/block 会混入 ueventd/ramdisk 规则缺失问题。

## 4. 上机观察、通过/证伪与回退

上机前提：使用独立候选，冻结并比对 kernel、DTB、stock DTBO、cpio 与所选模块 SHA256；每次记录目标序列号、型号/SoC、slot、build 和 live UFS DT status。现有 live 记录只证明 ufshc/ufsphy status=ok，不证明驱动或存储工作。不得改 DTBO、不得强制 probe。

按阶段保留同一次启动的原始 dmesg/kmsg 与 devices_deferred：模块 syscall rc/errno；/sys/bus/platform/devices/1d87000.ufsphy/driver 和 /sys/bus/platform/devices/1d84000.ufshc/driver；PHY/host 日志；regulator、clock、reset、SCM/ICE 错误；/sys/class/scsi_host、/sys/class/block、分区 major:minor/name；最终是否有 metadata 和 super 对应节点。使用系统实际节点名，不把 loadrep rc=0、DT status=ok 或 3–5 秒超时本身判为通过。

通过至少分层记录：模块加载成功且 driver symlink 已绑定；link/SCSI disk 实际出现；目标分区正确枚举。需要声称 first-stage 可用，还须在完整 Android first-stage ramdisk/ueventd/fs_mgr 中成功解析 metadata/super 并完成预期挂载。若 host/PHY 未 bind、deferred 项持续存在、没有 block device，或 probe/ICE/PLL 报错，即证伪对应阶段；保留日志，不做强制 bind/probe。

回退采用独立候选：停止使用含 UFS 变更的测试镜像，恢复原 R3 镜像/ramdisk 与原 DTB + stock DTBO 配对；不回写设备分区、不改 stock DTBO。R3 镜像 SHA256 2c75576b…，完整值见 phase2-icc-r3-20261130/report.md:13-18。本评审不生成或刷写候选。

## 证据索引

- 模块计划/依赖/校验：ufs-firststage-20261130/REPORT.md:17-42；out/modules.load.ufs-firststage:1-11 SHA256 f86ec4d29d40a095a3a87e17d6a22fda5eaac56e6da2afb33b431306e0a8e3ff；out/modules.dep.ufs-firststage:1-10 SHA256 c175dcf3c4c7eba9b46d2ad7a6c219a2018df8b811fb476ba6e7abd94d5ec2db；ABI JSON SHA256 8009e2b3015e493883d5dc6be5072553f41887f0aac8f01603a3c50404dce4f0。
- Live DT status：exp-boot1/device-logs/usbfix-msm-dwc3-ufs-dtbo-20261130/ufs-dtbo-live-status.txt:1-9，SHA256 a7d872c6cf9155225478f3031fa779f04c466869f5205703b608ba9b6181d7b4；修正记录 android-firststage-audit-20261130/init-fstab/G1-LIVE-DT-CORRECTION.md:15-48。
- DTBO supplies / node status：有效合并 DT ssphy-provider-candidate-20261129/source/dt/candidate-base-plus-stock-dtbo-effective.dts:3843-3849,6101-6158，SHA256 32eeb2ce81ea687bb6503126e257d2b7357cd854851c068af5d7e27a6a4ffef9。base disabled + stock overlay enable corrected in android-firststage-audit-20261130/SUMMARY.md:21-45。
- R3 插入点/跳转/ADB：phase2-icc-r3-20261130/candidate/init_kexecfull.c:2919-2963,2990-3009,3112-3123,3185-3192；源 SHA256 71fac46724d9e6e88a4794e12b86a51b1b9d4479ef1fcb9ec3b657c6eaad3101。R3 离线报告称只读仪表版本且非 UFS 验收：phase2-icc-r3-20261130/report.md:7-25。
- defer/ICC/module match：ufs-firststage-20261130/kernel/drivers/scsi/ufs/ufs-qcom.c:2141-2181,4568-4628；generic/Kona compatible 表分别在 phy-qcom-ufs-qmp-v4.c:316-320 和 phy-qcom-ufs-qmp-v4-kona.c:303-307。
- first-stage 的实际分区要求与边界：android-firststage-audit-20261130/init-fstab/report.md:31-72,199-204；综合审计明确 vendor_boot/ueventd/vbmeta 未冻结：android-firststage-audit-20261130/SUMMARY.md:63-68,129-133。

## 约 200 字总结

静态依赖链可闭合，但需按 DT compatible 删除 Kona 专用 PHY 模块，保留通用 QMP-v4；boot_mode 可从 UFS 最小链剔除，minidump 少一个 jiffies import 未显示为 UFS ABI 阻塞。R3 的推荐窗口在 GCC/SCM/电源和时钟供应者就绪后、qnoc/DWC3/ADB 前；本 DT 不显示 UFS ICC 路径。live DT 仅证实节点 enabled，regulator、PHY PLL、ICE、defer、SCSI/block 和 first-stage mount 尚未验证。3–5 秒只作软超时，超时继续 ADB；保留日志，失败回退原 R3+stock DTBO，不改 DTBO、不强制 probe。
