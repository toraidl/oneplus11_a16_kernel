# SM8250 5.15 双机源码迁移计划

> **2026-12-16 已恢复并设为最高优先级。** 近期多 Agent 二进制重打包已反复引发 DMIC 上行无声、Find X3 户外高亮 `S6E3HC3` 瞬黑缓亮（缺 `GLOBAL_HBM_CASE_4`）及 KSU overlay 漂移回归。最新回归审计、双线合流规则与 Phase A–C 全量原子迁移路线见 **[11 · 2026-12-16 同步方案](11-sync-20261216.md)** 与 [续接总览](CONTINUE.md)。集成工作树切至 `/home/bruce/kernel_sm8250_5.15-sync`（`topic/sm8250-sync-20261216`，基于 `main@ab3f4ef11`）。下文保留原始计划与历史阶段记录。

## 第一阶段实施结果 · 2026-12-12

**VERIFIED** 独立分支 `topic/sm8250-build` 已落地 01–04，主工作区保持原样。核心以 `984d79b3c` 全编，双机外置日志模块从 `dd188296c` 复跑。下方原始计划及快照保留起点信息。后续从 05 开始。

| 实施记录 | 内核提交 |
| --- | --- |
| [01 调度与存储](01-scheduler-storage.md) | `1322586e5` |
| [02 内部 ABI 清单](02-abi.md) | `7a2308d82` |
| [03a 独立生成白名单](03a-whitelist.md) | `693b689ea` |
| [03b 完整核心构建](03b-core.md) · [旧模块 CRC 风险](03b-archive-crcs.md) | `984d79b3c` |
| [04 双机隔离](04-modules.md) | `2fc119a0e` |
| [04b 源码版本修复、最终产物与构建命令](04b-scmversion.md) | `dd188296c` |

## 迁移前的规划快照

2026-12-12 · 记录库 `80b1ccf8e`，内核库 `kernel_sm8250_5.15/main@7231617de`。下文 VERIFIED 表示本轮核对的文件或归档事实，REPRODUCED 表示本轮复现的现象。所有拟议改动均为 HYPOTHESIS，需按机验收。无设备操作及发布授权变更。

**先让第三方可以独立配置和编译内核，再逐组替换 donor 输入。** 保留一个共享核心、一套 ABI 和两个独立的板级打包目标。每替换一组，就能指出其源码、消费者、验证结果和退回点。首笔源码提交见 [构建阻断和复现命令](BUILD.md)。

## VERIFIED · 先冻结可比样本

[完整 SHA-256 清单](snapshot.json) 由 [主机清点脚本](inventory.py) 生成，比较同分区、同相对路径的文件。选 Find X3 的 r5 和 8T 在 v61 G0 记录中明确配对的 vendor v3。单列 v64 以追踪后续变化。记录库存在未跟踪的 8T 后期材料，Git HEAD 无法还原全部样本。表中不推断当前在机版本、模块加载状态或设备验收情况。

| 归档 | boot / vendor SHA-256 前缀 | 对比结果 |
| --- | --- | --- |
| Find X3 PEDM00，r5 | `384705a4` / `8898ff50` | boot 143 个 ko，含 6 个 `fx3_override/` 文件。vendor 38 个 |
| 8T KB2000，v61 + v3 | `4ca1d9a2` / `fd50923c` | boot 138 个，vendor 41 个 |
| 8T v64，仅 boot | `d8ce238c` / 未配对 | 相对 v61，138 个中仅 `usbpd`、`dwc3-msm` 不同。DTB 相同，ramdisk 尾部哈希不同 |

- **VERIFIED** 三个 boot 的 kernel 段均为 `6f1c834c…`，精确匹配归档 `Image-ksu-v3.2.2`。控制版 Image 为 `5c1e7667…`，两版 vmlinux.symvers 同为 `88cb4810…`。当前 defconfig 与 e5 基础配置一致。不能据此把默认 KSU 关闭的新构建视作已测版本。基线先验证无 KSU 路径，KSU 作为独立可选变体另立清单。
- **VERIFIED** r5 对 v61，boot 同路径 137 个里 129 个相同，8 个不同。vendor 同路径 38 个里 30 个相同，8 个不同。合计 **159/175** 可优先追溯共用来源。哈希相同只证明文件相同，差异也可能来自剥离、签名或构建参数。
- **VERIFIED** Find X3 [相机九件套](../../fx3_device_analysis/bringup-20261207/camera-cvp-synx-20261211/SHA256SUMS) 与 8T vendor v3 有 8 个同哈希，只有 `camera.ko` 不同。r5 原始 vendor 的 camera 是 `71f7e8eb`，Find X3 后续验证版是 `cea2df84`，8T v3 是 `276b5f75`。按[相机报告](../../fx3_device_analysis/bringup-20261207/camera-cvp-synx-20261211/REPORT.md)分别记录覆盖层和原生安装。
- **VERIFIED** 两机 vendor 的 `etc/wifi/qca6390/WCNSS_qcom_cfg.ini` 为 `04877f4b`，`firmware/wlan/qca_cld/qca_cld3_wlan/WCNSS_qcom_cfg.ini` 为 `202fbf62`。两个文件分别锁定完整路径。两边的 `netmgr_config.xml` 一致，`modules.dep` 不同。
- **VERIFIED** `build.sh` 两目标 info 可解析，`oplus/Makefile:12-26` 仅接入 kmsg_wb，`tools/sm8250/pack_boot.py:148-191,285-286` 从 donor 取模块和 kernel，扫描共享目录覆盖同名文件。现有 boards 清单未驱动这一流程。8T `boot-v61-cam-fp-20261211/build_and_test_v61.sh:370-383,662-699` 还从 r5 vendor 抽取模块。迁移只取构建逻辑，禁用夹带的刷写入口。
- **REGRESSION** 8T 本地 `kebab_device_analysis/boot-v62-cam-fp-20261211/ISSUES_20261212.md:66-84,113-123` 记录 v63 启动失败和 v64 阶段仍有休眠硬死。不能把相邻日志行当成故障设备定位。Find X3 的 [状态表](../../PROJECT_STATE.md) 仍列 AOD 重启、通话等问题。两机均保留实验状态。

复核时在记录库根目录执行以下命令。脚本需要原始归档、e5 工作快照、固定版本的 pack_boot.py 和本机 extract.erofs，缺失时停止。此清单用于迁移盘点，不能代替 G0。

```bash
set -o pipefail
python3 -B docs/sm8250-migration/inventory.py | cmp - docs/sm8250-migration/snapshot.json
```

## HYPOTHESIS · 分层和命名

| 范围 | 采用的规则 | 具体落点 |
| --- | --- | --- |
| 项目 | 显示名 SM8250 (Kona) Linux 5.15，现有库名和 main 保留 | 短期分支 `topic/sm8250-build` 等，禁止长期按手机分叉。其余机型单独建档 |
| SoC | 新的 SoC 专用代码用 `sm8250`，已有 Qualcomm 硬件名和 `kona` 绑定保留 | 共享 defconfig，平台修复回对应子系统。驱动依赖 Kconfig，产品开关只决定构建与装包集合 |
| OEM | 跨 SoC 的 Oplus 机制用 `oplus_`，已有 QCOM/上游驱动沿用原名 | `oplus/` 承载自有外置模块，外部驱动按原仓和子系统保留边界、固定基线 |
| 设备 | `OPLUS_TARGET=findx3` 对应 PEDM00/20061，`kebab` 对应 KB2000/19805 | `boards/<target>/` 保存设备选择规则。型号、项目号、A-only/A/B、面板、分区、DTB/DTBO 索引及 stock 版本分别校验 |
| 工具与产物 | `tools/sm8250/` 放纯主机构建、DT、清单工具。ROM 解包、EROFS、SELinux 元数据和 rc 安装由 ROM 侧消费清单 | `out/<revision>/<variant>/{common,findx3,kebab}/`，另以配置和工具链哈希隔离缓存，拒绝复用不匹配目录 |
| 记录 | `kernel_build` 保存取证、历史脚本、私有哈希与回滚决策 | 旧 `fx3_device_analysis`、`kebab_device_analysis` 和 r5/v61 等编号原样保留。公开文档只引用脱敏结论 |

先看 compatible、DT 属性和硬件能力，确有歧义再按项目 ID 做表驱动匹配。未知或互相矛盾时停在打包前。板级 ID 不能通过任意环境变量静默改写。旧 DT 索引只对已核验的 stock 哈希生效。内核库 `dt_migrate.py` 中未提交的 project-id 回填需单独审阅，先验证 `oplus,dtsi_no` 对应关系和冲突路径。不得把现有工作树改动自动并入基线。

| 现名 | 建议内部命名或处理 | 约束 |
| --- | --- | --- |
| `fx3_populate_dsi_display_primary` | `oplus_tp_resolve_panel` | 面板查表，保留原厂字符串和固件目录 |
| `cam_fx3_read_chipid` | `cam_sensor_read_chipid_legacy` | 先证明 4.19 结构和读取语义相同，C-PHY 寄存器按硬件区分 |
| `fx3_cdsp_boot`、`fx3_reboot_mode` | 代码目录可用 `sm8250_dsp_boot`、`oplus_reboot_mode` | 第一轮保持 Kbuild 输出名和参数，分别核对 remoteproc、重启原因 |
| `fx3_esoc_subsys_shim`、`fx3_mhi_net`、`fx3_rmnet_ctl` | 按职责使用 `sdx55m_esoc`、`sdx55m_mhi_net`、`sdx55m_rmnet_ctl` | 暂保留 ko、服务、导出符号、debugfs 和统计接口 |
| `fx3.*`、`fx3sel.*`、`init.fx3-5.15.rc` | 逐项登记生产者和消费者，公用 rc 可参考 8T 的 `init.sm8250-5.15.rc` | 先判定是否仍需参数，删除诊断项需联查打包端。避免同时启用两套服务 |

不要批量替换 `fx3`。改外露名称时先使消费者兼容、再切生产者、最后退旧名。每一步单独提交。同步检查 `modules.{dep,load,alias}`、rc、sysfs、SELinux、vendor 脚本、健康检查和回滚包。同一驱动仅装入一次。

## HYPOTHESIS · 原子提交队列

以下为拟议顺序，尚未提交到内核仓库。每行对应一个可独立撤回的目的。涉及一组驱动的行按模块或同一依赖闭环展开。保持能构建的中间状态，先导入可审查的上游基线，再叠加行为修复，最后在清单启用。首笔合并两个必需 Kconfig 依赖，单独补任意一个都会留下配置失败。

| 序 | 建议标题或拆分单元 | 退出条件 |
| --- | --- | --- |
| 01 | `build: sm8250: restore required Oplus scheduler and storage inputs` | [BUILD.md](BUILD.md) 前四行选集，替换两个外链，配置一致，相关对象通过 |
| 02 | `android: restore the pinned Oplus ABI symbol list` | 单独处理 ABI 外链，核对上游 blob 和本树 ABI 消费者，检查意外断链 |
| 03 | `build: sm8250: build the shared Image in a clean output tree` | 新增 core 入口，固定 Clang、配置、版本元数据；干净构建 Image、vmlinux.symvers、Module.symvers、kernel.release。失败按首个根因单独修复 |
| 04 | `build: sm8250: isolate module staging by build identity` | 外置模块中间文件和最终输出均隔离。两机正反序构建互不污染，拒绝过期产物 |
| 05 | `boards: sm8250: validate target and stock identity before packing` | 缺目标、错项目、错 DTBO、错分区或不明输入都失败。info 可只读列出目标 |
| 06 | `tools: sm8250: resolve ordered module manifests per target` | 先只读生成清单，对照两机存档列出缺失、重复、残留、依赖及加载顺序。区分存在、早加载、按需加载 |
| 07 | `boards: sm8250: share the Synaptics touch module list` | 两份 extra 中同哈希的 `oplus_bsp_tp_syna_comnon.ko` 和 `oplus_bsp_tp_tcm_oncell.ko` 转到触控特性组，保留原拼写。两目标展开顺序无变化，特性关闭时均缺席 |
| 08 | `tools: sm8250: accept an explicit kernel Image when packing boot` | 显式模式缺文件直接失败，回读 kernel 段 SHA 与输入一致。旧 donor 模式仅显式选用，两模式互斥 |
| 09 | `tools: sm8250: stage boot modules from the resolved manifest` | 用同一批输入复刻归档，核对 ramdisk、load/dep、DTB、bootconfig、大小。禁止目录扫描隐式覆盖 |
| 10 | `tools: sm8250: export a verified vendor module bundle` | ROM 侧按目标和哈希消费，逐项回读模块、配置、rc、标签。消除 kebab 对 r5 镜像的跨机读取 |
| 11+ | 按下两节迁移核心与 DLKM | 每组从锁定的外部输入切换到源码产物，保留上一版清单，逐目标验证 |
| 收尾 | `docs: sm8250: publish reproducible builds and target status` | 换干净路径从零构建，清点外部依赖，审查历史、署名、来源、许可证、脱敏及每机支持等级 |

## VERIFIED · 核心源码差异和取舍建议

[对照清单](snapshot.json#L545) 基于 `217291b39` 的 58,252 个常规源码和构建文件与 `.kernel-sources/e5-src` 同路径比较，13 个不同。仅覆盖脚本列出的后缀，未计入新增文件、软链接、外置驱动或后续 KSU 改动。下表右栏是迁移建议。

| 文件 | 处理顺序与验证 |
| --- | --- |
| `drivers/soc/qcom/qcom-geni-se.c` | 先处理缺失 ICC 路径，保留真正错误及 probe defer，检查所有 set/enable/disable 路径 |
| `drivers/i2c/busses/i2c-qcom-geni.c` | 再支持并列 QUP wrapper 与 AHB 时钟，核验引用、回滚、休眠和两机触控/充电总线 |
| `drivers/usb/phy/phy.c` | 单独评审 extcon 通知注册，检查无支持线缆、部分注册、失败回滚和拔插 |
| `kernel/module.c` | 逐项对照原有版本、结构及 CRC 检查。先核对新产物能否用原生加载器，禁止为通过测试改写 CRC 或放宽校验 |
| `drivers/scsi/ufs/ufshcd.c`、`drivers/usb/dwc3/core.c` | 分开评估历史禁用 PM 的开关。仅在复现对应故障后设计最小硬件修复，避免全局常开 |
| `fs/proc/root.c` | 先核验双卡 manifest 的用户态消费者，优先在 ROM 端处理，保留旧组合回退能力 |
| `security/selinux/{hooks.c,include/security.h,selinuxfs.c,ss/services.c}` | 将延迟标记的必要性与心跳、追踪、强制 permissive 分开。默认 Enforcing，排除调试及阻止恢复 Enforcing 的代码，验证开机和标签 |
| `drivers/of/kexec.c` | 排除嵌入本机绝对路径 stock FDT 的实验逻辑 |
| `mm/cont_pte_hugepage.c` | 原树 `include/uapi/linux/magic.h:22` 已定义常量，未加兜底也编译成功，暂不移植 |

## HYPOTHESIS · 驱动迁移顺序

1. **先验证已有的 kmsg_wb**。两份 boot 中该模块哈希不同，先比对源码版本、编译参数、strip、vermagic、CRC 和实际分区选择。两机分别证明写回及上次启动日志可读取。重启原因模块另做。不要按文件名假定已统一。
2. **启动链和公共外设**。按依赖拆时钟、SPMI、pinctrl、存储、USB PHY、GPU、DMA heap、QSEE、DSP。平台适配与驱动修复分提交。单列差异项 `qseecom`、`fx3_cdsp_boot`。触摸参考 `kebab_device_analysis/boot-v53-touch-match-20261211/src/touch.c:62-129`，传感器按协议长度匹配，三段键仅在 kebab 启用。
3. **显示与指纹**。先对齐 Find X3 r5 显示补丁和 8T v61 脚本第 51–203 行。背光字节序、VIG multirect、FOD 通知分别提交。保持面板能力表，分别验两机亮度、模糊、刷新率、灭亮屏、录入与解锁。验证音频播放、录音、通话和振动时分开记录。
4. **相机**。先按 PM8008、时钟、SYNX、CVP、闪光灯依赖分组复建八个同哈希模块。再审 v61 脚本第 204–283 行和 Find X3 camera 补丁，分开处理旧 UAPI、芯片 ID、供电及 C-PHY。按各机实际传感器验预览、切换、拍照、录像、回放。Find X3 还需无覆盖层的原生 vendor 回归。
5. **高风险电源与网络**。分开处理 `aw8697`、`qpnp-smb5-main`、`oplus_fastchg`、`usbpd`、`dwc3-msm`。休眠问题保留独立实验分支。SDX55M 按 ESOC → PCIe/MHI → rmnet 数据 → 控制协议逐项切换。两机分别检查角色切换、充电、挂起恢复、蜂窝负载、Wi-Fi 切换和蓝牙。工厂 WLAN 仅登记本地输入及哈希，未解决来源、兼容性和分发资格前不随包发布。

## 每笔提交的执行方式

**建议** 在内核库从已核验提交开独立 worktree。先核对 `git status -sb`、`git log @{upstream}..HEAD` 和待迁路径。现有 main 比本地 origin/main 多四笔，工作区还有 DT 修改。不要重置、自动 stash、批量 cherry-pick 或推送原分支。

```bash
git -C "$HOME/kernel_sm8250_5.15" worktree add -b topic/sm8250-build \
  "$HOME/kernel_sm8250_5.15-build" 7231617de46aa339cba3ab2eb1c84a5aa9a4da46
```

1. 每笔先注明问题、来源仓/commit/原路径、适用设备、依赖、变更前失败证据和回退点。导入保留作者及原许可证。按仓内 CONTRIBUTING.md 书写标题和正文，签署者本人确认后再 sign-off。
2. 仅暂存本笔路径，查看 `git diff --cached --name-status`、`git diff --cached --check` 和完整差异。审查新增文件是否带绝对路径、二进制、密钥、用户日志、生成文件或丢失的版权头。上游原样导入的历史格式问题单独记录。
3. 每笔重跑受影响构建，验证两目标解析和另一机无意外变化。涉及公共核心时重建 Image 和外置模块，比较配置、导出符号 CRC、未解析符号、CFI、ThinLTO、vermagic 及模块依赖。新 Git 版本可改变字节，记录可解释的差异。只有在独立目录可重建后才标 BUILD-PASSED。
4. 每次切换产物只变一个行为，记录 `source SHA + config + toolchain + symvers + boot/vendor SHA + 覆盖层 + 测试结果`。每个模块另记路径、来源、构建目标、安装分区、加载时机。用显式外部输入过渡，发布时列清仍需自行取得的文件。实验分支和打包工具不得自动发起设备操作。
5. Find X3 按 [模块布局](../../fx3_device_analysis/MODULE_LAYOUT.md)、[镜像清单](../../IMAGE_MANIFEST.md)、[回归矩阵](../../REGRESSION_MATRIX.md) 执行 G0 和变更对应门槛。实机每镜像限一次已审运行，失败留证即停，不清 STOP。8T 依 [自身记录](../../kebab_device_analysis/PROJECT_STATE.md) 和实际 A/B 回退路径另立门槛，禁止沿用 Find X3 授权、标签计数或回滚镜像。共享代码须两机分别验，采用独立复核或自动设备门槛。
6. 验证后提交内核改动，记录库另做一笔引用内核 SHA 的证据提交。失败时回退至上一个完整组合，已共享的提交通过 `git revert` 逆依赖顺序撤回。保留失败证据。公开前单独复核全部可达历史、外部依赖、已知问题和支持表，沿用[早期发布检查单](../../fx3_device_analysis/review-opensource-plan-20261202/RELEASE-CHECKLIST.md)中仍适用的项目。源码可构建、单机可启动、功能验收和可发布分别标记。
