# 下一构建复用说明（离线草稿；不含任何待执行设备命令）

基线：沿用 `hsphy-dpdm-smb5-20261129` 两 arm 已实机通过的组合——
Image（内核组件 SHA-256 `0ff4cfba48ec933b9aa5683a3ccd0240e0f1640ea1cd1c544fc261e29448de0d`，vmlinux `8d05d746…`）、mask-baseline DTB（`0839955a…`）+ stock DTBO entry0、cmdline（含 `ignore_loglevel`，**勿加 `deferred_probe_timeout`**，理由见 report.md §3 链 2）、既有 29 模块 CPIO 打包路径与 FFS/ramoops 只读采集链。所有新模块来自 `oneplus11_a16/kernel_platform/out/kona-thinlto/staging/lib/modules/5.15.197-g8b939bbf6d30-dirty/kernel/`（vermagic 与精确 Image 一致）。

## 与前序阶段（PDPHY，另行负责）的关系
PDPHY（`usbpd.ko`→`qpnp-pdphy.ko`）绑定是 P1 的前置：ssphy 节点的 extcon（DTBO fragment@10）是 fw_devlink 强制供应商；PDPHY 绑定会自动重试 `88e8000.ssphy` 与 `a600000.ssusb` 的 deferred probe，无需手工 bind。

## 每阶段新增模块（其余一律不动）
- **P1（SSPHY provider）**：`kernel/drivers/usb/phy/phy-msm-ssusb-qmp.ko`（modinfo depends：空）。
- **P2（EUD supplier；实现与内审归 DeepSeek）**：`kernel/drivers/soc/qcom/eud.ko`（depends：qcom-scm——包内已有）。保持 `/sys/module/eud/parameters/enable` 默认，不写值。
- **P3（DWC3 glue/core）**：`kernel/drivers/usb/redriver/redriver.ko`（先）→ `kernel/drivers/usb/dwc3/dwc3-msm.ko`（depends：qcom_ipc_logging、clk-qcom、redriver——前两者包内已有）。若评审选 SMMU-backed DMA，则在最前追加 `kernel/drivers/iommu/iommu-logger.ko` → `kernel/drivers/iommu/qcom_iommu_util.ko`（depends：secure_buffer——包内已有）→ `kernel/drivers/iommu/arm/arm-smmu/arm_smmu.ko`（depends：qcom-scm、qcom_iommu_util、iommu-logger）。
- 可选（首试不建议）：`sps_drv.ko`+`usb_bam.ko`（usbbam child 非_UDC 依赖）。

## ABI 审计口径（复用既有方法）
对新增模块沿用 adc5 任务的 `audit_module_abi.py` 口径：kernel-first 用 SHA-256 `b728e000…`（`kernel_platform/common/Module.symvers`），peer 用 `925ddca2…`（`out/kona-thinlto/msm-kernel/Module.symvers`）；本任务已离线预审通过（`evidence/module-import-audit.json`：9 模块 0 untracked，`dwc3-msm.ko` 唯一新增硬依赖=redriver）。**注意**：`kernel_platform/common/.config` 磁盘文件已失效（x86/gcc 污染），内核配置一律以 `evidence/exact-vmlinux-ikconfig.txt`（IKCONFIG 提取）为准；`dist-kernel.config` 与精确内核不符，勿用于判据。

## 每阶段判据采集（只读；具体脚本由集成方按既有 reviewed_run 模式实现）
1. 模块 insmod rc 与 `dmesg`/kmsg 中对应驱动名行（`msm-usb-ssphy-qmp` / `qcom,msm-eud` / `msm-dwc3` / `dwc3`）。
2. `…/devices_deferred`（debugfs）快照——本内核 `dd.c:242-255` 打印 device + reason 两列；预期演进：PDPHY 后 ssphy 行消失；P2 后 ssusb 行不再指 eud；P3 后清空或给出新 reason。
3. 设备 `driver` symlink：`88e8000.ssphy`、`88e0000.qcom,msm-eud`、`a600000.ssusb`、`a600000.dwc3`。
4. P3 分层 kmsg 标记：`unable to get ssphy device`/`no extcon device found`（应无）；`XCVR:*`/`%s state` dbg 行（sm_work 入口）；`failed to init HS/SS PHY`（应无）；**`Configuration mismatch. dr_mode forced to gadget`（IP 版本分支标记，有=分支 A/UDC 预期出现；无=分支 B/UDC 预期缺失并归因 role-switch 缺口）**；`Adding to IOMMU failed: %d`（SMMU 选项判定）。
5. UDC 层：`/sys/class/udc/`（分支 A 或缺口修复前，分支 B 的空结果是**预期判据**而非失败）。
6. 每阶段保存 pre/post reserve5 与 `/proc/boot_dmesg`（沿用 reviewed_run.py 自动化）。

## 补丁衔接（须先评审后构建，本次未应用）
`patch/drd-alias-glue-only.patch`（glue 层 `"drd"`→`"otg"` 字符串规范化）建议与"child `usb-role-switch;` 有效树新增属性"作为**同一批评审**的两个独立项：前者只修 VBUS/restart 门语义；后者才是 OTG 分支下 UDC 出现的前提（见 report.md §2.3/§2.5）。两者都未进任何共享树；构建带补丁候选前需按既有私有 Kbuild 流程复现 `dwc3-msm.ko` 并重跑 import 审计。
