# E2c ADB-first 模块加载诊断：离线可行性结论

日期：2026-12-01  
结论：**NO-GO：当前证据不支持在风险模块之前可靠建立 ADB/ACM。未生成候选 boot image；没有访问设备。** 目录中提供了将来实现时的 host fake 协议模型和测试，不代表候选 init 已集成或设备可达。

## 结论摘要

任务要求在加载 `arm_smmu`、qnoc 和 UFS 等风险模块前建立一个能从主机访问的通道。E2c 实测通道是 FunctionFS ADB：init 先把 `dwc3-msm` 加载并观察到 UDC，再挂载 configfs/FunctionFS、绑定 gadget 并运行 ADB 协议。E2c 的 USB 控制器 DT 节点 `/soc/ssusb@a600000` 有 apps-SMMU `iommus` phandle；现有成功顺序先加载 `arm_smmu`，再加载 ICC/qnoc 供应者，最后才加载 PHY、`dwc3-msm`。

因此，拟议的 early ADB 不能满足“ADB 已可达、此后才触发风险模块”的判别条件：最短已观察成功路径本身跨过了 SMMU 与 qnoc 阶段才建立 UDC。配置 ACM 仍使用同一个 DWC3 UDC，不会绕过 SMMU、qnoc、时钟、PHY 或供电依赖。没有证据证明本镜像内有一条更早且独立的 USB ACM/串口路径。这里的结论是**基于现有镜像和成功运行证据的不可行性判断**；不声称硬件上绝对不存在其他未审查通道。

## 依赖链与精确顺序证据

### E2c 已观察的成功路径

以下是 E2c init 源码中的顺序。表内 `observed` 表示该链在 E2c 单次历史启动中最后进入可用 USB/ADB 阶段；不是每个模块都单独完成了硬件功能验收。

| 阶段 | E2c 顺序/模块 | 作用与依赖证据 |
|---|---|---|
| SPMI、电池与 PMIC GPIO | `qcom_ipc_logging` → `regmap-spmi` → `spmi-pmic-arb` → `qti-regmap-debugfs` → `qcom-spmi-pmic` → `rtc-pm8xxx` → `qcom-vadc-common` → `qcom-spmi-adc5` → `pinctrl-spmi-gpio` | E2c 源码 3195–3203；用于后续 RTC/ADC、SMB5/PDPHY 实时 gate。`modules.dep` 显示 `qcom-spmi-pmic` 依赖 regmap 与 qti provider，`qcom-spmi-adc5` 依赖 `qcom-vadc-common`。 |
| RPMh、时钟、稳压器、SCM | `qcom_hwspinlock` → `smem` → `cmd-db` → `qcom_rpmh` → `clk-rpmh` → `gdsc-regulator` → `rpmh-regulator` → `clk-qcom` → `qcom-scm`（参数见下） | E2c 源码 3205–3213；E4 `modules.dep` 给出 SMEM/RPMh/时钟的显式依赖，DWC3 与 HS-PHY 的电源/时钟路径需要这些 provider。 |
| 风险 IOMMU/GCC | `secure_buffer` → `iommu-logger` → `qcom_iommu_util` → `arm_smmu`（`disable_bypass=0`）→ `gcc-sm8250`；之后还会加载 `qcom-pdc` 与 Stage-A DMA-IOMMU provider | E2c 源码 3214–3219、3243–3261；`arm_smmu` 是要求 ADB 先于其加载时无法跨过的风险边界。`modules.dep` 也声明 `arm_smmu` 依赖这些 provider。 |
| ICC/qnoc 供应者 | E2c 在 UFS 诊断链后加载 `socinfo` → `icc-debug` → `icc-bcm-voter` → `icc-rpmh` → `qnoc-qos` → `qnoc-kona`，并等 5 个 provider 和 apps-SMMU 绑定 | E2c 源码 3290–3306；成功证据在 `REVIEW.md`：qnoc provider 先注册，apps-SMMU probe 随后进入。UFS 的 9 个诊断模块位于这里之前，但它们不是下列 USB 直接模块依赖；不能把它们当成可证明的 ADB 必要项。 |
| TLMM、供电与 USB PHY | `pinctrl-msm`（E2c 诊断参数）→ `pinctrl-kona` → `phy-msm-snps-hs` → `qpnp-smb5-main` → `usbpd` → `qpnp-pdphy` → 条件加载 `phy-msm-ssusb-qmp` | E2c 源码 3311–3378；等待 HS-PHY、SMB5、PDPHY 绑定/实时 IIO gate。E4 `modules.softdep` 还把 DWC3 的 PHY/EUD 列作预软依赖。 |
| UDC 与 ADB | `phy-generic` → `redriver` → `eud` → `dwc3-msm` → 观察 `/sys/class/udc/a600000.dwc3` → configfs + FunctionFS ADB | E2c 源码 3413–3492。E4 `modules.dep` 显示 `dwc3-msm` 依赖 `clk-qcom`、`gdsc-regulator`、`redriver`、`qcom_ipc_logging`；E2c FFS 捕获记录 UDC/ssusb 已绑定与 ADB 握手成功。 |

**在 ADB 可用之前必经的关键事实：** (1) `arm_smmu` 已插入；(2) E2c 的 apps-SMMU/qnoc probe 与 provider 顺序已运行；(3) `dwc3-msm` 成功创建 UDC；(4) 才挂载并启动 FFS ADB。`dwc3-msm` 的 ELF 依赖列表没有显式 `arm_smmu` 项，但 DT 的 `iommus` phandle 和 ICC/qnoc probe 路径构成设备级运行依赖；模块依赖文件不能证明 USB 可在这些 provider 之前工作。

### 为什么未选 ACM/串口

- 原 E2c 中有 configfs ACM helper，但这个功能仍要先有 `/sys/class/udc/a600000.dwc3` 才能向该 UDC 绑定 gadget；没有看到早期 standalone USB-ACM 控制器或预加载的串口 gadget。
- E2c 中实际通过 `adb` 访问的是 FunctionFS ADB 服务；被捕获的 host serial 为 `FX3ADB0001`。init 的自定义 ADB shell 不是通用 shell，也没有 `loadnext`/`loadall` 命令。
- 主控 DWC3 DT 节点引用 apps-SMMU。即使强行提前 `dwc3-msm` 插入，最早可观察到的结果也可能只是模块注册、probe defer 或失败；在 UDC 和主机枚举之前不能提供可用的前后加载记录。
- 这些 facts 使 ACM fallback 不能形成独立观测通道。要实现目标需先有独立、经设备验证的 UART/USB 路由或一个经审查的早期 gadget path；本准备任务不修改 DT/内核或声称已有此通道。

## 候选模块命令协议（仅 host fake 模型，尚未集成）

若将来经 lead 确认有一个在风险边界之前已可达的 ADB 通道，建议 builtin 只接受精确命令 `loadnext` 与 `loadall`，按 E4 `modules.load` 的 1-based 行序调用一次 `finit_module`，不做自动重试。对每个条目先发一行，再调用，随后发结果行：

```text
MODLOAD_BEGIN index=1 name=qcom-scm.ko
MODLOAD index=1 name=qcom-scm.ko rc=0 status=loaded
MODLOAD_BEGIN index=2 name=qcom_ipc_logging.ko
MODLOAD index=2 name=qcom_ipc_logging.ko rc=-17 status=already_loaded
...
MODLOAD_DONE count=50
```

`rc` 是 Linux syscall 原始负 errno；`-17` 映射到 `already_loaded`。其余负值为 `error`，仍记录并继续，由调用者显式决定下一步。`MODLOAD_BEGIN` 是 syscall 前的 host 可见界标；`MODLOAD` 只在 syscall 返回后产生。`loadnext` 每调用一次只处理一个条目；`loadall` 处理余下全部条目。结束后 PID 1 应留在安全 idle/reboot 等待路径，禁止走 E2c 的 `phase2-exit` 或 kexec。

参数模型来自 E4f-r8b 保留的 `modules.options` 两行，也与 E2c 显式参数一致：

| 模块 | 参数字符串 |
|---|---|
| `qcom-scm.ko` | `download_mode=0 diag_skip_dload_query=1 diag_skip_kexec_poweroff_actions=1` |
| `arm_smmu.ko` | `disable_bypass=0` |
| 其他 `modules.load` 项 | 空字符串 |

该 host fake 只验证顺序、参数传递和文本协议状态机，不验证 ADB 封包、USB transport、内核 `finit_module` 或候选 init。运行方式：

```sh
cd /home/bruce/kernel_build/fx3_device_analysis/e2c-adb-modload-20261201
python3 -m unittest discover -s tests -v
```

代码位于 `tools/modload_protocol.py`，测试位于 `tests/test_modload_protocol.py`。

## 构建与静态审计

- **候选 boot image：未构建，SHA-256：N/A（NO-GO blocker）。** 没有创建候选源码、initramfs 或镜像。按要求，缺少可证明的早期通道时交付 blocker 报告，避免提供看似可用但无法记录风险边界的镜像。
- E4f 可复用输入身份：kernel `5e97d120678e6f38fb65c334d1e3a7866d92d9263ad7c48401ad4b8c763aebf4`；DTB `76686b73d53d0820764db9fabea657c5cf82be22fa9be2ab33d65176d200a07b`；cmdline `638796b8b985e0ca3b4104c1fbf7384ce730899159dfa42f90f2019ad6cfc4a5`；E4 image `92b7126d507fcca16eda5a138f0165c729526a410f0fb16afcb1a2665a11237b`。
- 读取的 E4 `modules.load` SHA-256：`7690da189eb0b8027c015f96393a8becf286439108e5a3e99ce9dc4cf3482310`；`modules.dep`：`44f1715129017cd9cceaa29dc9c2a0d99e824127027a9ec3f2c468167943a116`；`modules.softdep`：`19bc209df39342f88c5dc458ddd16d1f615e481eca8c21e298ff16d61857d2e6`。
- 原 E2c image SHA-256：`48ea0ccb5564e572c5438b8dbcd11c3ef3d248a416c5e0a3c2e5f3c1d5be156f`；当前 E2c init 源码 SHA-256：`76127265c348bc4e4094a38de253aa33fbe8a3f8b5db1f2cee233130718ca84e`。仅作为读取来源，不修改。
- 对工作区的改动仅在本目录；未修改已有 E2c/E4 候选，未打包任何 `.ko`，未增加 mount/block write/format 路径。没有新 init 可做“仅 init 改变”的 image diff，因此不得声称该镜像层审计通过。
- Host fake tests 验证 E4 `modules.load` 50 项的首末与关键索引、SCM/SMMU 参数、单项调用的 BEGIN/RET 顺序、EEXIST/error、无重试、完成标记及拒绝 `phase2-exit`。

## Host transcript 与最后一行的解释

| 最后可完整读取的记录 | 能证明 | 不能证明 |
|---|---|---|
| 无 ADB transport / 无协议行 | 没有捕获到本协议记录 | 不区分通道未建立、USB 尚未枚举、SoC reset、kernel hang、host 丢失等原因。 |
| `MODLOAD_BEGIN index=n ...` | builtin 已发送到第 n 项的 syscall 前标记，且 host 收到了完整文本 | syscall 是否开始/返回、模块是否已插入、硬复位具体在哪条指令发生。 |
| `MODLOAD ... rc=0 status=loaded` | 对应 `finit_module` 返回 0，且结果行已送到 ADB host | probe 是否成功、设备是否 bind、异步初始化是否完成、后续是否会 reset。 |
| `MODLOAD ... rc=-17 status=already_loaded` | syscall 返回 EEXIST；当前内核拒绝重复插入 | 模块何时/以什么参数加载、是否完成 probe 或处于目标配置。 |
| `MODLOAD ... rc=<其他负数> status=error` | syscall 返回该负 errno 并已发出记录 | 错误原因的硬件/模块根因；不能只凭 errno 判定。 |
| `MODLOAD_DONE count=50` | 状态机处理完该列表，并发出最终标记 | 50 项都成功、probe/bind 全部完成、启动安全或完整系统验收通过。逐项看每个 `rc`。 |

硬 reset 发生在 ADB transport 可用之前时，本通道仍无法留下记录；发生于 syscall 内时，可能只有 `MODLOAD_BEGIN`；发生在 syscall 返回到结果行传输之间时，可能丢失 `MODLOAD`。因此它能给已建立 USB 窗口后的模块边界，不是硬复位的独立持久 recorder。

## hang 与恢复边界

- 此准备阶段没有设备测试，也不产生新的启动授权。若 lead 之后协调的一次候选启动挂起或 USB 消失，停止后续启动并保留 host transcript/raw artifact；按 lead 的恢复流程执行**物理电源长按重启**。
- `e2c-identity-515-20261201/RESULT.md` 已记录 E2c `phase2-exit` 后 USB 枚举变化且长期无 ADB/fastboot，最后由用户强制重启恢复。故 `phase2-exit` 不能作恢复路径；本提案规定完成后 idle，不 kexec。
- 不执行 fastboot/EDL、flash、erase、分区写或新一轮启动。本目录不能解除现存 STOP 标记，也不能替 lead 给出继续运行许可。

## 证据分层

- **已观察：** E2c 5.15 曾通过 host serial `FX3ADB0001` 提供命令窗口；其日志/源码中 ADB setup 位于 `dwc3-msm` 加载、UDC 检查之后；USB 节点存在 apps-SMMU phandle；E2c 记录过 `phase2-exit` hang；E4 `modules.load` 有 50 项。
- **已静态证实：** 本目录没有生成 boot image；E4 `modules.dep` 的 DWC3 硬依赖、softdep 中的 PHY/EUD 关系；协议模型中的模块顺序/参数是测试 fixture 所给值。
- **推断：** DWC3 的设备级可用性需要相关 apps-SMMU 与 qnoc/ICC supplier 已运行，所以 FunctionFS ADB 和 configfs ACM 都不能在这些风险边界前被保证可达。现有证据强烈支持该判断，但没有在未加载 provider 时做过合法设备试验。
- **未知：** 是否存在未在当前 initramfs/源码检查范围内的独立 UART/USB gadget 通路；DWC3 或 ACM 能否在早期缺少 provider 时被枚举；任何未来候选的设备行为、精确硬 reset edge。

## 主要证据定位

- E2c load/ADB 顺序：`phase2-ufs-e2c-20261130/candidate/init_kexecfull.c`，`_start()` 约 3188–3492 行，FunctionFS protocol/setup 约 727–2018 行。
- E4 stock order/deps/softdeps：`phase2-ufs-e4-20261130/candidate/modules.load`、`modules.dep`、`modules.softdep`。
- E2c ADB 实测：`exp-boot1/device-logs/usbfix-msm-dwc3-ufs-e2c-20261130/host-adb.log`、`ffs-validation.txt`、`ffs-usb-device.txt`。
- review 对 SMMU/qnoc probe 时序及 r9 局限：`review-e2c-stock-smmu-20261201/REVIEW.md`。
- `phase2-exit` hang：`e2c-identity-515-20261201/RESULT.md`。
- E2f/r9 参数参考：`e4f-r9-preload-20261201/R9.md`、`tools/audit_r9.py`。
