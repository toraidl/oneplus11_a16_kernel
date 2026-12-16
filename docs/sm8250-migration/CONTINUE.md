# SM8250 5.15 双机移植进度与后续完整计划

**2026-12-16 已恢复并确立为最高优先级。** 完整回归取证（通话上行 DMIC `boot52` 继承回归、Find X3 户外高亮 `S6E3HC3` `GLOBAL_HBM_CASE_4` 缺失致 11-bit DBV 溢出瞬黑缓亮、KSU `baseband_r8` overlay 漂移）、`~/kernel_sm8250_5.15` 双线分叉核验及 **Phase A–C 原子提交执行队列** 见 **[11-sync-20261216.md](11-sync-20261216.md)**。原始[迁移计划、命名、拆分和发布检查](README.md)、[构建前置分析](BUILD.md)、[四份归档基准与后期对照](snapshot.json) 和各阶段证据全部保留。

> **2026-12-16 双仓状态刷新（记录库 `d218e2fbc` / 内核仓 `main@ab3f4ef11` & `topic/sm8250-chronological@1c4f89fbc`）**：
> 1. 原先记录的“停在 `08`、09/09a 未提交”已过时：`topic/sm8250-chronological@1c4f89fbc` 在 12-14 已完成 **01–10 全部 13 笔提交** 并通过干净核心全编（`5.15.197-o-g1c4f89fbce50`，`vmlinux.symvers` `88cb4810` 逐字节一致）与双机离线 extract/pack/vendor 回读，但未合入 `main` 上新增的 2 笔提交（`9044ffdc7` `dt_migrate.py` 400kHz/QSEED/`project-id`、`ab3f4ef11` `oplus_kmsg_wb` 分页 CRC 恢复）；且 `main` 工作区另有未提交的 `oplus_kmsg_wb.c` reboot-flush 改动（保留不动）。
> 2. **唯一新集成主线**：基于 `main@ab3f4ef11` 新建干净 worktree `/home/bruce/kernel_sm8250_5.15-sync`（分支 `topic/sm8250-sync-20261216`），先按 Phase A1 重放 01–10（统一 `Bruce Teng` 署名），再按 Phase A2 原子合入可选 PSCI `cpuidle` DT、`S6E3HC3` `GLOBAL_HBM_CASE_4` DT 注入与统一 boot strip/LKM/8-gate 规则，随后依次推进 Phase B（核心 13 项差异）与 Phase C1–C7（全部外置驱动与基带/Vendor 固化）。
> 3. **禁止回归红线**：停止在 `kernel_build` 中以历史 `.img` donor 热补丁方式追加新打包器；8T 与 Find X3 硬件差异严格按 DT / 面板 / 板级清单门控（尤其严禁对 8T `AMB655X` 启用 `GLOBAL_HBM_CASE_4`，严禁丢失 Find X3 `machine_dlkm` DMIC 供电重连）。

## 历史暂停点留档（2026-12-12）

记录库在 `~/kernel_build`。内核库主工作区 `~/kernel_sm8250_5.15` 的 `main@7231617de` 保留原有 DT 修改和缓存。实际集成线是 `~/kernel_sm8250_5.15-build` 的 `topic/sm8250-build@e0e25f48f`，工作区干净。没有推送、合并进 main、公开发布、刷机或设备测试。实施模型为原生 `gpt-6-luna`，`max`，无 T3 链接。

| 序号 | 提交和证据 | 暂停时状态 |
| --- | --- | --- |
| 01、02 | [1322586e5](01-scheduler-storage.md)、[7a2308d82](02-abi.md) | 调度、存储和 ABI 输入已进入集成线 |
| 03a、03b | [693b689ea](03a-whitelist.md)、[984d79b3c](03b-core.md) | 已完成一次干净核心构建，保留[旧模块 CRC 风险](03b-archive-crcs.md) |
| 04、04b | [2fc119a0e](04-modules.md)、[dd188296c](04b-scmversion.md) | 两机分开构建 kmsg_wb，已验证模块源码版本 |
| 05 | [3b5c21272](05-identity.md) 和 [stock 核验](05a-stock.md) | 两机真实 DT 迁移通过。4.19 stock 与历史 5.15 donor 分开校验 |
| 06、07 | [c5b3483bc](06-manifests.md)、[d747dcfed](07-touch.md) | 核对 380 个目录文件，Synaptics 共享组默认顺序不变 |
| 08 | [e0e25f48f](08-image.md) | 显式 Image 与 donor 二选一。7 项主机用例通过，尚有过渡参数 |
| 09、09a | 见下方两个工作区 | 编写中，未提交，未完成联合验证 |
| 10 | [6448e3488](10-vendor.md) | vendor 主题分支已提交，101 项离线回读已核。尚未拣入集成线 |

### 未提交文件与恢复点

| 目录与分支 | HEAD | 原地保留的修改 |
| --- | --- | --- |
| `~/kernel_sm8250_5.15-boot` · `topic/sm8250-boot` | `8ba67e4dc` | 09 修改 README.md、build.sh、tools/sm8250/pack_boot.py，新增未跟踪的 tools/sm8250/test_pack_boot_modules.py |
| `~/kernel_sm8250_5.15-manifests` · `topic/sm8250-manifests` | `b535e2936` | 09a 修改 tools/sm8250/MODULE_MANIFEST.md，新增未跟踪的 tools/sm8250/extract_boot_modules.py |
| `~/kernel_sm8250_5.15-vendor` · `topic/sm8250-vendor` | `6448e3488` | 干净。只取最后一笔 10，前面的 06 已有等效集成提交 |

**VERIFIED** 六个在途文本文件均已按原相对路径另存至记录库本机忽略目录 `.kernel-sources/sm8250-pause-20261212/{boot,manifests}/`，附原 HEAD、状态与 SHA256SUMS。未把半成品提交成已完成的内核补丁。备份仅在本机，克隆记录库不能恢复这六个文件。不要清理或重建这些 worktree。临时验证目录 `/tmp/sm8250-offline-ZwfXrzIv` 可辅助复核，可能失效。完整原始输入位置见 [inventory.py](inventory.py)。

恢复时先只读核对。工作区若已有后续改动，保留新改动，逐文件比较。无需重复执行原计划里的 worktree add。

```bash
for lane in build boot manifests vendor; do
  git -C "$HOME/kernel_sm8250_5.15-$lane" status --short --branch -uall
  git -C "$HOME/kernel_sm8250_5.15-$lane" log -1 --oneline
done
(cd "$HOME/kernel_build/.kernel-sources/sm8250-pause-20261212" && sha256sum -c SHA256SUMS)
```

## HYPOTHESIS · 恢复后的提交队列

按下列顺序逐项执行。每个编号内多个独立变更继续拆为小提交。机型代号固定为 `findx3`（PEDM00、20061、A-only）和 `kebab`（KB2000、19805、A/B）。共用内核、ABI 和确有相同语义的驱动，板级身份和物料独立。新代码按硬件和子系统命名，外部模块名、DT 绑定、固件目录、rc 和 sysfs 名称先核实消费者。详见[原命名表与 13 项核心差异](README.md)。

### 首先完成 09 到 10

1. **09 · 按显式清单装入 boot 模块。** 继续原 boot 工作区。保留 08 的两种内核入口，要求 `--module-root` 和 `--module-manifest`，删除过渡 `--modules-boot`、隐式覆盖、截断和重排。锁定目标、分区、整镜像来源和文件集哈希。独立核验草稿时两机分别有 148 / 143 个常规文件，含目录共 150 / 144 项，与原 CPIO 路径、字节、权限和属主一致。仍须完成最终 CLI、写出路径的合成样本、双机负例和文档。保留原路径的 6 个 override，禁止将它们映射到顶层加载。对缺项、残留、相互冲突的目标、篡改锁或改权限逐一验证拒绝。
2. **09a · 从归档生成 boot 目录和锁。** 先解决已知接口差异。暂停时提取器导入 `normalized_module_set(entries)`，09 草稿使用 `normalized_manifest_module_set(files)`。对齐后直接比较原 CPIO 与提取树的路径、mode、内容哈希，再对照 profile。成功时只在新目录创建 module-root 和 module_manifest.json。两份真实归档正例、跨机、已有目录和异常路径拒绝均需验证。用 09a 的输出直接驱动 09，避免依赖手工解包目录。
3. **按序集成 09、09a、10。** 两个草稿分别在各自工作区完成验证再单独提交。仅将新提交按顺序拣入 build，随后取 vendor 的 `6448e3488`。不要带入重复前置或 boot 分支中误加署名的 08。只在贡献者本人确认后加 DCO 署名。每笔检查完整差异、`git diff --cached --check` 和另一目标的影响。
4. **全链主机复验。** 先跑 shell 语法、Python 主机用例、双机 info、提取与迁移、模块锁与 vendor 包独立回读。按 [04b 命令](04b-scmversion.md) 在最终干净提交以 Clang r450784e 和新 KERNEL_OUT 全编，再分别构建两机外置模块。核对 7 项核心哈希、配置、KMI、CFI、ThinLTO、MODVERSIONS、vermagic、scmversion 和符号 CRC。保留严格来源校验，旧 KDIR 不能证明新提交已构建。比较 kernel、ramdisk、load/dep、DTB、footer、96 MiB 上限。记录 r5 的 156 字节尾部与新默认 136 字节差异。整包等价性和最终全编在暂停时尚未完成。
5. **10b · 完成 09–10 集成后再单笔刷新冻结快照与基线锁（严禁在 09/09a 草稿期中途换样本）。** 先用原冻结样本（`r5` 与 `v61/v3`）跑通 09 → 09a → 10 全链验证，再单独开一笔将 `snapshot.json`、`05-donors.json`、`10-vendor.json` 刷新到已提交的 `20261213`/`20261214` 基线（8T `boot` `a5d1ef97` / `vendor` `a873a324`；Find X3 候选 `boot` `c38a9476` / `vendor` `ce17541e`），并显式登记三项已变化的硬元数据与一处输入卫生缺陷：
   - 8T `boot` 的 `#BOOTCONFIG` 已由 136 B / 592 B 演进为 **612 B**；
   - 两份 `WCNSS_qcom_cfg.ini` 已更新为 `gEnableLpassSupport=0 / gSuspendMode=2 / gRuntimePM=0`（`cddc8bcf`、`e0226e5e`），不再匹配旧锁 `04877f4b`、`202fbf62`；
   - `vendor` 模块数已增至 8T **45 个**（新增 `smp2p_sleepstate`、`sm8250_bt_wakeup_fix`、`sm8250_cnss_s2idle_fix`、`nxp-nci`）与 Find X3 **41 个**（含 3 个 s2idle 模块，但尚未烘焙 12-11 KSU 相机五件套）；
   - 先将 `sm8250_s2idle_fixes/pack-baseline-20261213/manifest-20261213.json` 中指向易失路径 `/tmp/build-cnss-fix/sm8250_cnss_s2idle_fix.stripped.ko` 的输入收口至仓内可复现构建输出，再更新基线锁。

### 源码替换、逐机验收和发布

| 后续阶段 | 独立变更及退出条件 |
| --- | --- |
| 11 · 清除已知阻断 | 按[符号差异](03b-archive-crcs.md)查明 q6_dlkm 与 mhi 的 4 个 CRC 冲突，统一来源重建并重验闭包。两机 vendor_modprobe.sh 只匹配旧的 `5.15.197-o-g5f6c469e916c-dirty`，以验证过的 kernel.release 对齐 ROM 侧加载条件。核对 25 个 load 与 init 交集的真实调度。保留 ABI 检查、Enforcing 及 `vmlinux` 已导出的全部 **OPLUS GKI Vendor Hooks**（不得破坏 `docs/sm8250-5.15-optimization/EXECUTION_PLAN.md` 与 `sm8250_515_opt/` 的 KMI 依赖） |
| 12 · 把归档锁逐项替换为源码输出 | 分开清点两机 boot 板级简表漏掉的 125 / 126 个普通 ko 和 vendor 的 10 / 13 个（刷新基线后同步核对 8T 45 个 / Find X3 41 个 vendor 模块）。区分加载、按需、孤立、历史残留。为新来源生成可审阅的显式锁，保留上一版可回退组合。先在双机验证 kmsg_wb 写回与读取，再单独处理重启原因 |
| 13 · 核心与启动依赖 | 按原表逐项审 GENI/ICC、I²C/QUP、USB PHY、UFS/DWC3 电源、双卡 manifest 和 SELinux 差异；必迁 `sm8250_s2idle_fixes/patches/0001-iommu-arm-smmu-skip-device-reset-when-retention-intact.patch`、`smp2p_sleepstate` 与 `sm8250_bt_wakeup_fix`。逐组复建时钟、SPMI、pinctrl、存储、GPU、heap、QSEE、DSP。将 5.15 PSCI `cpuidle`（`/cpus/idle-states`、`/cpus/domain-idle-states`、`power-domains`）与 `qcom_stats` 纳入 `dt_migrate.py` 迁移范围，并单独审阅 `main` 工作区未提交的 5 行 `oplus,project-id` 回填。分离公共上游导入、板级适配和具体问题修复，排除诊断旁路与全局强制开关 |
| 14 · 交互与多媒体 | 触控按面板能力，传感器按协议，三段键仅 kebab（当前为 KSU 模块 `oplus_bsp_tri_key` + `oplus_bsp_ist_up/down`，迁入源码构建）。纳入双机共享 NFC 驱动 `sm8250_nfc_nq_nci/nxp-nci.ko`（SN100T，8T 已验）。拆分背光字节序、VIG、FOD 及通知（同步核查 8T `fingerprint_dev_init_fault=3` 回归与未提交 `panel_event_fix` 实验项）。两机分别验亮度、刷新率、模糊、灭亮屏、指纹录入解锁、音频播放录音、通话与振动 |
| 15 · 相机 | 先复建 PM8008、时钟、SYNX、CVP、闪光灯依赖，再拆 UAPI、芯片 ID、供电和 C-PHY；合入 `0003-cam-ois-lc898124-sm8250-fix.patch`（按传感器/模组门控，保留 Find X3 `camera.ko` 语义）。逐机验证预览、切换、拍照、录像、回放；Find X3 需先补齐 12-13 候选 `vendor` 尚未烘焙的 12-11 相机五件套并做无覆盖层原生回归 |
| 16 · 电源与网络 | 拆 aw8697、SMB5、快充、USB PD、DWC3 和休眠。纳入已验证的 `usbpd` 自动绑定 SMB5 14 路 IIO + 干净 `dwc3-msm`，以及 `0004`（清 `PD_SUSPEND_SUPPORTED_VOTER` 泄漏 + 外部 OTG 回调）和 `0005`（2S MP2650 5V OTG 升压，严格按 `oplus,mp2650-charger` DT compatible 隔离单/双电芯机型）。`s2idle` 稳定性已通过 `arm_smmu` retention + `sm8250_cnss_s2idle_fix` + `fx3_mhi_net` PM notifier + `WCNSS` WoW + `smp2p_sleepstate` + `sm8250_bt_wakeup_fix` 闭环，后续聚焦待机功耗根因（`cpuidle=none`、QCA6390 L0/M0 与 PCIe0/2 时钟常开、`mhi1 -16`、`msm_irqbalance` 循环）。SDX55M 按 ESOC、PCIe/MHI、rmnet 数据、控制协议逐个替换。验证充电、角色切换、恢复、蜂窝负载、Wi-Fi、蓝牙。来源不清的工厂 WLAN 输入只保留本地哈希 |
| 17 · 逐机系统回归 | 每次切换仅一个行为，锁定源码、配置、工具链、symvers、boot/vendor、所有模块与两份 WCNSS、覆盖层及回退点。Find X3 按[布局](../../fx3_device_analysis/MODULE_LAYOUT.md)、[清单](../../IMAGE_MANIFEST.md)、[回归矩阵](../../REGRESSION_MATRIX.md)执行 G0 和适用门槛。8T 依[本机记录](../../kebab_device_analysis/PROJECT_STATE.md)另定 A/B 回退和验收。失败保留首次证据和 STOP，独立复核后再决定 |
| 18 · 开源交付 | 新路径干净重建，文档列明外部输入、设备支持表及已知限制。逐笔复核所有可达历史、来源、许可证、署名和隐私，移除私有绝对路径、设备数据、凭据、签名材料及不可分发二进制。区分可构建、可启动、功能通过、可发布。依[发布检查单](../../fx3_device_analysis/review-opensource-plan-20261202/RELEASE-CHECKLIST.md)核查后再按用户授权发布 |

每次完成一项，内核库提交单一目的的代码和相关说明，记录库另提交证据与 PROGRESS 引用。已共享的提交需要撤回时按依赖逆序 revert。没有新授权前不执行推送、合并、刷机或发布。
