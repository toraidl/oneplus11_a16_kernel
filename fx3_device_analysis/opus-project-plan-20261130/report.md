# Find X3 (PEDM00/OP4E5D, SM8250/kona) Linux 5.15 kexec bring-up：独立审计与移植计划

- 日期：2026-11-30；repo HEAD `2e94e841d`
- 性质：**只读审计**。没有执行 adb/fastboot/su/刷写/启动/设备寄存器访问，没有修改已有文件，也没有 git 提交。
  唯一的主机侧观测是 `lsusb -t` 和 `/sys/bus/usb/devices/usbN`（只读，不碰设备）。
- 路径缩写：`$FX3=/home/bruce/kernel_build/fx3_device_analysis`，`$LOG=$FX3/exp-boot1/device-logs`，
  `$MSM=/home/bruce/kernel_build/oneplus11_a16/kernel_platform/msm-kernel`
- 判定口径：**CONFIRMED** = 我直接复核过原始日志、源码或二进制；**HYPOTHESIS** = 有强证据，但缺直接观测或 A/B；**UNKNOWN** = 没有证据。
- 审计进行中发现 **R4（`3f7e1d6f…`）已于 13:51:58 开始上机**（`$LOG/usbfix-msm-dwc3-phase2-icc-r4-20261130/`）。
  §B.2 的预测是在看到结果之前写的；**R4 结果见 §B.2 末尾的补记：预测成立。**

---

## 0. 我独立重算过的内容（不依赖任何总结）

| 项 | 方法 | 结果 |
|---|---|---|
| 5 个镜像 SHA256 | `sha256sum` | M5c `48633892…`、ADB R2 `b182e2fb…`、ICC R1 `dafa7e69…`、ICC R2 `356faeb7…`、ICC R3 `2c75576b…`、R4 `3f7e1d6f…`、handoff `arm_smmu.ko` `6d00a28b…`，均与声明一致 |
| boot.img 组件 | 解包 v2 header，比对 kernel/ramdisk/dtb/cmdline | 所有镜像 kernel 都是 `5e97d120678e…`，cmdline 都是 `91fce6a370f0…`；DTB：S2/M5c/ADB R2 用 `33e261e6…`，ICC R1 用 `aedfb06b…`，R2/R3/R4 用 `49a1b51a…` |
| initramfs 逐文件 diff | 解析 newc cpio，按文件算 SHA256 | S2→M5c：只改 `init`；M5c→ADB R2：只改 `init`；ADB R2→ICC R1：`init` + `qnoc-kona.ko` + `qnoc-qos.ko`（外加 DTB）；**ICC R1→R2：`init` 也改了**（ACM 换成 ADB，另加 udc_speed 日志）；R2→R3、R3→R4：只改 `init`。所有镜像的 `arm_smmu.ko` 都是 `926183900bf8…`（S2 skip-init 模块） |
| ramoops 原始捕获 | 对 M5c/ADB R2/ICC R2/R3 的 4 MiB `ffs-capture.bin` 跑 `strings` | 整个启动过程（0 s 到 `Bye!`）都没有 `Unhandled`/`context fault`/`global fault`/`Error sending AMC`/Oops/panic。四次都出现 `rpmh: probe of af20000.rsc failed with error -22`，这是 display RSC，与 USB 无关 |
| 主机 USB 拓扑 | `lsusb -t` 加 `readlink /sys/bus/usb/devices/usb{5,6,7,8}` | **usb5（480M）和 usb6（10000M）同属一个 xHCI `0000:c8:00.3`，各只有 1 个口**；usb7/usb8 同属 `c8:00.4`。见 §B.1-1 |

---

## A. 成功结论核实表

| # | 结论 | 原始证据 | 判定 | 是否过度表述 | 还缺什么 |
|---|---|---|---|---|---|
| A1 | M5c ACM 双向 echo | `$LOG/usbfix-msm-dwc3-m5c-20261130/m5c-acm-echo.txt:8,32,35`（`write_rc=20`、`rx=13 tx=20`、`ECHO-DATA-SEEN`）；`host-acm-probe.json:31-35`（sent_hex 13 B `…50494e470a`，received_hex 20 B）；SHA256：echo.txt `a28ea1e7…`，probe.json `818a0a5f…` | **CONFIRMED** | 数字本身不过度 | 只有 1 次往返（13 B OUT、20 B IN），没有压力测试 |
| A1a | rx/tx 自洽 | `"FX3-ACM-PING\n"` 是 13 B，`"FX3ACM:"`(7 B)+13 B = 20 B；主机收到的 hex 正好 20 B | **CONFIRMED** | 否 | — |
| A1b | faults=0 | 设备端扫描（`m5_acm120/init_kexecfull.c:902-931`）只看 `SYSLOG_ACTION_READ_ALL` 的最后 128 KiB（`dmesg_bytes=131000`，缓冲已满）。我另外扫了完整 ramoops（`ffs-capture.bin` `dfd2a3ec…`），也没有 fault 行 | **CONFIRMED**（以完整 ramoops 为准） | 设备端那个 128 KiB 窗口本身不足以证明，但结论成立 | 以后以 ramoops 全量扫描作为判据 |
| A1c | smmu_bound=1 | `init_kexecfull.c:933-936` 只检查 sysfs 里 driver 的符号链接 | CONFIRMED（但只表示 driver 已绑定） | **被当成了"SMMU 路径已验证"** | 见 A5 |
| A1d | `anchor_dwc3_domain_missing=1` | `init_kexecfull.c:928` 统计的是 `"dwc3 msm iommu domain not available"`，来源 `$MSM/drivers/usb/dwc3/dwc3-msm-core.c:6887-6900`：它查询的是子设备 `a600000.dwc3`，而 `iommus` 挂在父设备上；DT 有 `linux,sysdev_is_parent`（`$FX3/phase2-icc-r2-20261130/dtb/phase2-icc-r2.dts:17263`） | CONFIRMED（是无害的私有查询未命中） | 否 | 副作用：dwc3-msm 的 fault handler **从未注册**，DWC3 的 context fault 只会走 arm-smmu 的通用打印 |
| A1e | "设备已回 stock" | M5c 自己的目录：`runner-return.json` = 99，`final-mode.txt` = timeout，`post-collection-error.txt:1` 写着 "stock identity or boot completion check failed"，`test.log:682-690`（t=294 s ADB 回来，但 `boot_completed` 仍为空，写入熔断文件）。下一次运行（ADB R1）`pre-identity` 的 boot_id `134b1ffe` 已是新 stock | **HYPOTHESIS（很可能）** | **是**：M5C-PASS.md:44-45 写成了事实，本次运行自身没有 post-identity | 运行器预算 300 s，装不下 120 s 窗口加 reader，需要调整 |
| A2 | ADB R2：`adb devices`、`shell echo`、`phase2-exit` | `$LOG/usbfix-msm-dwc3-phase2-adb-r2-20261130/host-adb.log`（`a12592ba…`）：`FX3ADB0001 device`、`hello`；ramoops `af867d95…`：`write_descs rc=66`、`cnxn_version=0x01000001`、`shell_cmd val=10`（"echo hello" 正好 10 字节）、`val=11`（"phase2-exit" 正好 11 字节）、`kexec_core: Starting new kernel`；`post-identity.json` boot_id `1b9007f3`、#155、`boot_completed=1` | **CONFIRMED** | 否 | 没有压力、长窗口或 sync 服务测试 |
| A2a | FFS V2 的 hs_count 应在 offset 16 | R1 −22 → R2 `write_descs rc=66`；源码分析见 `$FX3/opus-phase2-adb-20261130/analysis.md` | **CONFIRMED**（修复前后对比） | 否 | — |
| A2b | 24 B 报头与数据分开发 | `analysis.md:33,190-194,206`：AOSP `usb_libusb_device.cpp`/`transport_usb.cpp` 先读 24 B；离线 `verify.log`：R1 FAIL，R2 PASS | 分开发**可用**：CONFIRMED。分开发**是必要的**：**HYPOTHESIS**（只有源码依据） | **是**：R2-PASS.md:11-12 和 PROGRESS 写成了已证实的根因。R1 卡在 −22，根本没走到 ADB 协议层，两个修复是同一次一起做的，也没有主机 `ADB_TRACE=usb` 日志 | 无需补做 A/B（价值低），措辞降级即可 |
| A2c | "FFS bulk 走 apps-SMMU，已验证当前 SMMU 配置" | 同 A5 | 功能上 CONFIRMED | **是**：设备发出的数据只有百字节量级（报头 24 B 加几个短 payload）。4 MiB 捕获是 kexec 后由 **4.19 reader**（`ffs-usb-device.txt` 里 `bcdDevice=0419`）传的，不是 5.15 的 DMA | 压力测试 |
| A3 | M6 R2：phandle 0x666..0x66b 修复了 PDPHY IIO | R1 ramoops（`974dfbc4…`）：`PDPHY-IIO-LIVE refs 0x7ad`、`SMB5-IIO-PROVIDER-LIVE 0x7b3`，结果 `GATE FAIL code=3`；R2/R3：provider `0x7ad`，结果 `GATE PASS code=0`；另一个 overlay 引用 `extcon_hex` 在 R1 是 `0x712`，R2/R3 回到 `0x70c`（`$LOG/usbfix-msm-dwc3-phase2-icc-r3-20261130/test.log:152`），同样是 +6 后复原；R2 DTB 最大 phandle 仍是 0x704，还剩 95 个空号（我重新解析 `phase2-icc-r2.dts` 得出） | **CONFIRMED**（在 gate 这一层由运行时数值直接闭环） | **部分**：R1→R2 不是单变量。同时改了 ① phandle；② **apps-SMMU 新增 `interconnects` + `qcom,active-only`**（`phase2-icc-r2.dts:11488-11489`，R1 DTS 没有）；③ init 从 ACM 换成 ADB。PROGRESS 只写了 ①。gate 发生在 15.8 s，在 gadget 之前，所以 ③ 不影响 gate 的因果；但 R2 后面的 DWC3/ADB 通过不能只归功于 ① | gate 失败是 init 自己设的门，不是内核报错；内核不加门时会怎样没测过（也没必要测） |
| A3a | ② 带来的未记录副作用 | apps-SMMU `probe_success_exit` 从 9.67 s（S2/M5c/ADB R2）**推迟到 15.80 s**（R2/R3，排在 qnoc 之后） | **CONFIRMED** | 报告里有风险提示，PROGRESS 没有记录 | 记为基线变化；目前看是良性 |
| A3b | R1 "5 个 provider" | R1 init 计数打印的是 `icc_providers_bound=4 of=4`（漏数了 mc_virt）；内核实际有 5 条 `Registered ICC provider` | CONFIRMED（5 个） | 否（stage2 审计已指出） | — |
| A4 | R3：`icc_set_bw` 生效 | `$LOG/usbfix-msm-dwc3-phase2-icc-r3-20261130/icc-summary.txt`（`0dc06813…`）第 68-70、137-138 行（usb-ddr 1,000,000/1,250,000）、25-26（usb-ipa 0/2400）、43-44（ddr-usb 0/40000）、23-24（apps-smmu tag 3，0/1000）；`$MSM/drivers/interconnect/core.c:66-69`（只显示 `enabled` 的 request）、`:170`（建 path 时 enabled=true、bw=0）；`dwc3-msm-core.c:404-409,4114` | **CONFIRMED（ICC core 层）**：request 非零只能来自 `icc_set_bw` | **是，硬件意义被高估**，见 A4a | RPMh/TCS 层的证据 |
| A4a | 这些票对硬件有效吗 | `$MSM/drivers/interconnect/qcom/bcm-voter.c:103-125`：`voter->init` 为真时，keepalive BCM **无条件**投 vote_x=vote_y=16000（上限 0x3fff=16383，`include/soc/qcom/tcs.h:62`）；`icc-rpmh.c:570-608` 只有 sync_state 才清 init；kona 的 keepalive BCM 有 **MC0(ebi)、SH0(qns_llcc)、SN0(qns_gemnoc_sf)、CN0(qhs_usb3_0/qhs_ipa/qhs_imem_cfg…)**（`kona.c:2120,2174,2191,2227`）。USB 路径上**不是** keepalive 的只有 SN7(qnm_aggre1_noc，`:2278`)、SN11(qnm_gemnoc，`:2299`)、SH4(acm_apps，`:2213`) | 机制：**CONFIRMED（源码）**；实际 TCS：UNKNOWN（等 R4） | — | 结论：sync_state 之前，DWC3 和 apps-SMMU 在 MC0/SH0/SN0/CN0 上的票被近乎满档的 init 票完全掩盖。R3 证明的是"请求已登记"，不是"USB 带宽受 5.15 控制" |
| A4b | "11 个 compatible 都注册才清 init vote" | `icc-rpmh.c:570-608` 在 `.sync_state` 回调里计数，而 driver core 只在**该 provider 的所有 consumer 都绑定后**才调用 sync_state（`drivers/base/core.c:1056-1164`）；5.15 没有 `fw_devlink.sync_state=timeout` | **CONFIRMED（源码）** | **是**：11 个 provider 都注册只是必要条件。GPU/Display/Camera 等 consumer 不 probe，sync_state 就永远不会触发 | 在本项目范围内，init vote 会一直存在 |
| A4c | UDC `current=high-speed maximum=super-speed state=default` | ramoops：`write_UDC` 在 19.469 s，`udc_speed_after` 在 19.720 s（`state=default` 表示总线复位后、SET_ADDRESS 之前；速度在复位时就已锁定）；`maximum_speed` 的 sysfs 属性显示的是 UDC 能力 `gadget->max_speed`（`$MSM/drivers/usb/gadget/udc/core.c:1709`） | HS：**CONFIRMED**；`state=default` 不影响 HS 结论 | **是，归因错了**：R2/R3/R4 的 ADB init 写死了 `max_speed=high-speed`（`$FX3/phase2-icc-r3-20261130/candidate/init_kexecfull.c:1862-1866`，注释写明 FFS 没有 SS 描述符），bind 时 `usb_gadget_udc_set_speed(udc, driver->max_speed)`（`udc/core.c:1509`）。**所以即使接在 SS 口上，这些镜像也只会跑 HS。**"Bus 005 不是 SS 口"这个归因也错，见 §B.1-1 | 主机侧 `lsusb -t` 速度从未写入运行记录 |
| A5 | SMMU skip-init 模块 `92618390` 支撑 DMA | 每个镜像的 cpio 里 `arm_smmu.ko` 都是同一个哈希；`qcom,iommu-dma="atomic"`，`addr-pool 0x90000000+0x60000000`（`phase2-icc-r2.dts:17232-17233`），所以 DMA 走 S1 IOVA；ACM 字节内容完全正确，说明 SID0 的翻译生效（如果走 bypass，IOVA 会被当成 PA 用，数据会出错） | "SID0 小流量 DMA 能正常工作"：**CONFIRMED**；"经由 S1 翻译而不是 bypass"：**HYPOTHESIS（强，靠推理）**；"skip-init 结构风险已被覆盖"：**UNKNOWN** | **是**，见 §A.4 | 需要实时 SMR/S2CR/CB 读出，以及压力测试和多 consumer 测试 |
| A6 | handoff-scan 模块 `6d00a28b` | `$FX3/smmu-handoff-20261130/report.md:13-25`；离线 ABI 162/0 mismatch | 离线构建与 ABI：CONFIRMED；硬件行为：UNKNOWN（从未上机） | 报告自己写了未上机，没有过度表述 | 它不是纯只读的（会改 CB 分配），见 §C M7.4 |
| A7 | M4（S2 `3aacacb2`） | `$FX3/s2-iommus-20261130/s2-runtime-20261130.md:9-15`；ramoops 有 `Adding to iommu group 0`、BOUND、主机看到 `1d6b:0104` | **CONFIRMED** | 否 | — |

### A.1 R3 的 interconnect_summary 能否证明 icc_set_bw

能，但**只到 core 层**。request 行建 path 时 `enabled=true`、avg/peak=0（`core.c:170`），summary 只显示 enabled request 的值（`core.c:66-69`）。非零值 `1000000/1250000`、`0/2400`、`0/40000` 和 `dwc3-msm-core.c:407`（`BUS_VOTE_NOMINAL`）一致，也和 DT 的 `qcom,interconnect-values-nom` 一致（两者相同，所以无法区分来自 DT 还是驱动默认值，但这无关紧要）。core 层没有 init 票干扰：`provider->get_bw = qcom_icc_get_bw_stub` 返回 0（`icc-rpmh.c:152-157,459`），所以 `core.c:979-986` 的 init_avg/peak 都是 0，summary 里的节点值就是请求聚合值。**但硬件层 init 票在 bcm-voter 里**（A4a），summary 看不到它。另外 DWC3 在 device 模式下总是投 NOMINAL（`dwc3-msm-core.c:4111-4114`；只有 host 且 HS 根口才投 SVS），所以这份票值不包含任何速度信息。

### A.2 R2 的 phandle 因果是否真正闭环

在 gate 这一层闭环了：R1 和 R2 的运行时数值直接对照（0x7b3≠0x7ad → FAIL；0x7ad=0x7ad → PASS），而且第二个 overlay phandle（extcon）也是 +6 后复原。机制成立。没有闭环的是"R2 整体通过完全归因于 phandle"：R2 同时加了 apps-SMMU ICC consumer、把 ACM 换成了 ADB，**这违反了单变量原则**，PROGRESS 的摘要也没写。另外一个系统性风险：基树 phandle 和 bootloader DTBO 合并的耦合是脆弱的。以后任何 DT 新增节点都必须放进空号（目前还剩 95 个），并在构建器里强制检查 max phandle = 0x704。

### A.3 ADB 24 B 拆分和 ACM 数字

ACM 数字自洽（A1a）。ADB 的拆分有源码依据，R2 实机也确实可用，但"不拆就会失败"只是推断（A2b）。设备端的 `shell_cmd val=10/11` 与命令长度一致，可以佐证协议解析正确。

### A.4 skip-init 结构风险是否被 M5c/ADB 覆盖

**没有覆盖，只覆盖了单 consumer、小流量、HS 这一种场景。**

- `arm_smmu_find_sme()`（`$MSM/drivers/iommu/arm/arm-smmu/arm-smmu.c:1888-1925`）在软件 `smrs[]` 全空时，会把 SID0 放进第一个软件空位（几乎一定是 idx 0），并在 attach 时写硬件 SMR0/S2CR0；mask test 也会写 SMR0。**bootloader 原来在 SMR0 放的是什么，没人知道。**
- 如果 ABL 的 fastboot USB 在**别的 idx** 留下了一个能匹配 SID0 的 SMR，硬件上就会出现多重匹配（SMMUv2 定义为 UNPREDICTABLE；MMU-500 在 `SMCFCFG=1` 时报 SMCF global fault）。DMA 成功不能排除"碰巧挑中了 HLOS 那一条"。
- `context_map` 为空，HLOS 给 DWC3 分配的 CB 可能正是 bootloader 某个仍在使用的 TRANS CB；被覆盖的是**别的 master**，USB 测试看不出来。
- 弱反证：整个 ramoops 里没有 `Blocked unknown Stream ID` 或 `Unexpected global fault`（`arm-smmu.c:1094-1098`），而且 global IRQ 已注册（`irq_requests_done`）。说明在 2 分钟窗口内，没有孤立 master 发起被阻断的访问。这只是 HYPOTHESIS 级别，不能代替实时读出。
- 没覆盖的场景：多页、SG、长时间、吞吐、第二个 consumer、detach/re-attach（runtime PM）；kexec shutdown 的 `disabling translation` 把 `CLIENTPD` 置 1，所有 stream 都会 bypass。

---

## B. 当前计划审计

### B.1 错误假设

1. **"Bus 005 不是 SS 口，要换到 Bus 006/008"：错误。** usb5 和 usb6 是同一个 xHCI（`c8:00.3`）的 USB2 半边和 USB3 半边，各 1 口，也就是**同一个物理口**。设备掉到 Bus 005，说明 SS 链路没训练起来。stock 在同一个口也是 480M，最可能的原因是**线是 USB2-only**（或者 stock 当时的 USB 模式不是 SS，应在"文件传输/MTP"模式下复核）。正确做法是换一根已验证的 USB3 C-C 线，用 stock 先确认能到 Bus 006 5000M。
2. **"换了 SS 口，R3/R4 就能测 SS"：错误。** ADB 镜像写死 HS，FFS 也没有 SS 描述符（A4c）。SS 测试必须用 configfs ACM（M5c 不写 `max_speed`，configfs 默认 SuperSpeedPlus，`f_acm` 带 SS 描述符），或者先给 FFS 补上 SS 描述符并去掉 HS 限制。
3. **"注册全部 11 个 qnoc provider 就能清 init vote"：不充分**（A4b）。
4. **"R3 ICC 票值已确认，下一步只差 TCS"：低估了 init 掩盖。** 对 MC0/SH0/SN0/CN0 来说，R4 能看到的 TCS 值应该是 init 的 16000，不是 DWC3 的票。
5. **"M5c/ADB 已验证当前 SMMU 配置"：过度表述**（§A.4）。
6. **"PS_HOLD 根因待查"这个提法本身有问题。** 成功的运行在 stock 侧同样记录 `PM: HARD RESET by PS_HOLD` 和 `PMIC@SID0 Power-off reason: PS_HOLD`（`$LOG/usbfix-msm-dwc3-phase2-icc-r3-20261130/proc-boot_dmesg-post.raw`），因为 FFS reader 结束后会 reboot 进 stock（`$FX3/exp-boot1/run-safe-ffs-test.sh:3-4`）。PS_HOLD 是正常重启路径的标签，没有区分力。另外 `PMA_2/PMA_3 FAULT1:UVLO` 也出现在成功基线里，不能拿来当失败信号。

### B.2 R4（已构建，正在上机）的正确性问题

- **trace 窗口太晚。** `fx3_trace_start()` 在 R4 init 第 2273 行（ADB 配置里、`write_UDC` 之前）才调用；而 qnoc-kona 在第 3327 行、dwc3-msm 在第 3443 行加载。R3 ramoops 显示 apps-SMMU 在 15.82 s 上电投票，DWC3 在 16.40 s `exited from low power mode` 之前投票（`dwc3-msm-core.c:4084-4217`），`write_UDC` 在 19.47 s。**两次主要的 `icc_set_bw` 都发生在 trace 开始之前。**
  - **预测（可证伪）：** R4 的 FX3TRACE 里不会有 `a600000.ssusb` 的三条 NOMINAL `icc_set_bw`，也不会有 apps-smmu 的 0/1000 那条。`rpmh_send_msg` 要么为零，要么只有零星的后续提交。如果 R4 结果显示这些事件全部都在，说明存在我没看到的重投路径，应修正本条。
- `bcm_voter_commit` 这个 tracepoint 有实现缺陷：`qcom_icc_bcm_log()` 循环 count 次，但每次都传同一个 `cmd`（第 0 条）（`bcm-voter.c:294-314`），而且 count 是 VCD 分组数，不是命令数。**不能用它判断每个 BCM 的值。**
- `rpmh_tx_done` 只记录 request 的 `cmds[0]`（`drivers/soc/qcom/trace-rpmh.h:15-34`）。
- WAKE/SLEEP 只进缓存（`drivers/soc/qcom/rpmh.c:454-455`），而 cmdline 里有 `lpm_levels.sleep_disabled=1`，永远不会 flush。**trace 里只会出现 AMC。** 如果把"看到 WAKE/SLEEP send_msg"当通过标准，结果必然是假阴性。
- BCM 地址需要 cmd-db 才能映射（`$FX3/cmddb-device.hex` 已有）。

**补记：R4 实机结果（13:56 读取，CONFIRMED）**

- ramoops `ffs-capture.bin` SHA256 `e390e315…`：
  - `[19.517] FX3TRACE: start rc=0 root=/sys/kernel/tracing … ev_*=0`，五个事件都成功启用；
  - `[24.258] FX3TRACE: lines=0 bytes=0 total_bytes=503`，trace 文件只有表头，**一条事件都没有**。
- 同一次启动的时间点：
  - qnoc 在 15.802-15.804 s 注册；
  - apps-SMMU `probe_success_exit` 在 15.810 s；
  - DWC3 `exited from low power mode` 在 16.497 s；
  - `write_UDC` 在 19.581 s。
- 结论：两次投票都在 trace 开始之前，与预测一致；而且 trace 开始后再也没有任何 icc_set_bw 或 RPMh 提交（只读 dump 和 ADB 都不触发重投）。
- **R4 不能用来判断 TCS 是否下发**，"R4 没有看到 RPMh 提交"也不能解读成"票没下发"。
- ADB、ICC summary 和回 stock 均与 R3 一致：`host-adb.log` SHA256 `dc443b39…`；`post-identity` boot_id `1efa4405`、#155、`boot_completed=1`。
- 下一步就是 §C 的 M7.1（R4′）：只把 `fx3_trace_start()` 前移到 qnoc-kona 加载之前，不要重跑 R4。

### B.3 遗漏的验证

- 主机侧速度（`lsusb -t`、`/sys/bus/usb/devices/5-1/speed`）从未写进运行记录。
- 从没有用 stock 加 USB3 线做过 SS 对照。
- 线缆翻面对照（lane A 和 lane B）没做过：每次运行都是 `TYPEC CTRL(3)`，也就是 lane B。
- 从未记录 DWC3 实际分到的 SME idx 和 cbndx。
- 从未读出 bootloader 交接时的 SMR/S2CR/CB 状态。
- 5.15 上真实 DMA 的数据量只有百字节量级。
- 运行器预算装不下长窗口，M5c 因此触发了熔断。

### B.4 顺序问题

- R4（主要价值是确认 init 掩盖）排在 SS 前面，问题不大，因为它成本低。**但必须先修好 trace 窗口**，否则这一轮上机基本白跑。
- SS 应当先做零风险的主机/stock 对照，再跑 5.15。在 SS 对照之前就构建 SS 版 ADB 是浪费。
- handoff-scan（pin 版）不应作为第一个上机的 SMMU 变量。应先跑只打日志的读出版本，再决定。

### B.5 基线与回退风险

- R2 和 R3 的 DTB 让 apps-SMMU 的 probe 时序变了（A3a）。之后所有基于 R3 的实验，都继承了"SMMU 在 qnoc 之后 probe"这一变化。
- M5c 的回 stock 记录不完整。
- PON spare 写 0xa5 曾导致无法回 stock（PROGRESS:5280-5284）。**永久禁止写 PON spare 和 IMEM。**

### B.6 成本与模型路由

- R4 的 trace 窗口错误，本应被一个廉价的构建前审查发现。每个仪表镜像都应在 build-provenance 里写明"预期事件时间点"和"trace 开始时间点"。
- 应把单变量 diff（cpio 逐文件、kernel/dtb/cmdline 哈希）做成构建器的硬门，不再依赖人工审查。
- 修 R4、跑 SS 对照、构建 SS ADB 都是常规工作，应交给 SWE-2.1 或 Luna。Opus 留给 SS 失败或 SMMU 读出的根因解读。

---

## C. 优化后的移植计划

### P0-M7.0 证据卫生 + 主机/stock SS 对照（不跑 5.15）

| 字段 | 内容 |
|---|---|
| 目标 | 先证明主机口和线缆能跑 SS，并修好运行器 |
| 单变量 | 线缆（stock 下测试） |
| 镜像/基线 | stock #155，不刷不改 |
| 观察点 | `lsusb -t`：设备出现在 Bus 006 还是 007/008，速度 5000M；`/sys/bus/usb/devices/6-1/speed`；stock 切到"文件传输"模式再测一次 |
| 通过 | stock 在 USB3 线上到 5000M |
| 证伪/回退 | 换 2 根线、两个控制器都还是 480M：说明 stock 的 USB 模式或设备侧不支持，SS 降为 P2，先查 stock 下的 SS 配置 |
| 其它 | 运行器预算按窗口长度参数化（M5c 窗口用 ≥420 s）；每次运行写入主机侧 `lsusb -t` 和速度；构建器加单变量哈希门和 phandle max=0x704 门；以完整 ramoops 扫 fault |
| 风险 | 极低 |

### P0-M7.1 R4′：修正后的 ICC/RPMh trace（基于 R3，只改 init）

| 字段 | 内容 |
|---|---|
| 目标 | 闭环"5.15 的 apps DRV 实际提交了哪些 BCM 值"，并验证 init 掩盖假说 |
| 单变量 | 只改 init：把 `fx3_trace_start()` 移到 `icc-rpmh.ko` 之后、`qnoc-qos.ko`/`qnoc-kona.ko` 之前（R4 init 第 3323 行与第 3326 行之间）；`events/rpmh` 在 qcom_rpmh 加载（第 3263 行）后存在，`events/interconnect_qcom` 在 icc-bcm-voter（第 3322 行）后存在。dump 时一并读出 `/sys/kernel/debug/cmd-db` 用于映射地址；不依赖 `bcm_voter_commit` |
| 镜像/基线 | R3 `2c75576b`，kernel/DTB/模块逐字节相同 |
| 观察点与预测 | ① `icc_set_bw` 包含 a600000.ssusb 三条 NOMINAL 和 15000000.apps-smmu 一条 0/1000；② keepalive BCM（MC0/SH0/SN0/CN0）的 AMC `rpmh_send_msg` data = `0x2FA03E80`（valid，x=y=16000），每个 VCD 最后一条为 `0x6FA03E80`（带 commit 位）；③ SN7/SN11/SH4 的值由 DWC3 票换算而来，并随 DWC3 票变化；④ 没有 WAKE/SLEEP 的 send_msg；⑤ 每个 AMC 请求都有 `tx_done`；⑥ 没有 `Error sending AMC RPMH requests` |
| 通过 | ①⑤⑥ 成立，② 成立或给出明确的替代值 |
| 证伪/回退 | 没有任何事件：trace 根或窗口有问题，修 init，**不要改内核**；出现 send 错误：停止所有 ICC 变更，回退到 R3 或 ADB R2 |
| 运行顺序 | 先跑 R4′，因为它和线缆无关、成本低。R4 已证实 trace 是空的（§B.2 补记），不要重复跑同一个镜像 |
| 风险 | 低（trace 缓冲每 CPU 8 MiB，内存足够） |

### P0-M7.2 SS 链路控制实验

| 字段 | 内容 |
|---|---|
| 目标 | 确认 5.15 的 SSPHY 和 DWC3 能训练出 5000M |
| 单变量 | 只换线缆（M7.0 已验证），**镜像不变**，用 M5c `48633892`（configfs ACM，不写 max_speed，无 ICC，可以把 SS 和 ICC 拆开看） |
| 观察点 | 主机：Bus 006 出现 `1d6b:0104`，速度 5000M，ACM echo 通过；设备 ramoops：`TYPEC CTRL(n)`，没有 `QMP PHY initialization timeout`、`NO SW PORTSELECT`、`Unable to …` 稳压器错误、DWC3 链路错误 |
| 通过 | 5000M，ACM echo 正确，ramoops 无 fault |
| 失败矩阵 | 回落到 480M 且 QMP 没超时：先**翻面插线**（lane B 到 lane A，看 `TYPEC CTRL` 变成 2）。翻面后通过：orientation/CC 有问题。两面都失败：查 `pipe_clk`（gcc pipe 时钟）、QMP init 序列（144 对已校验）、`qcom,vbus-valid-override`。出现 QMP 超时：PLL、参考时钟或 core_ldo/vdd 稳压器问题。`usb3_dp_phy_gdsc` 用 dummy 在 stock 的 live DT 里同样没有该 supply（`$FX3/live-dt/soc/ssphy@88e8000/` 无此属性），优先级低。redriver：stock 的 live DT 没找到节点，优先级低。GDSC：`usb30_prim_gdsc` 已由 HS 路径证明是开的 |
| 然后 | 通过后，再用 R3 的 DTB/模块加 ACM 做一次，确认 ICC DT 不影响 SS |
| 回退 | HS 下的 M5c 和 ADB R2 不受影响 |
| 风险 | 中低（只换了线缆） |

### P1-M7.3 SS 版 ADB + DMA 压力 + 稳定性

| 字段 | 内容 |
|---|---|
| 目标 | 让主通道（ADB）在 SS 下可用，并给 SMMU DMA 提供真实负载 |
| 单变量 | 分两步。① init 加入 ACM 回环压力（主机发 64 MiB 随机数据，设备回显，主机比较 SHA）；② FFS 增加 `ss_count` 和 SS 端点 companion 描述符，并去掉 `max_speed` 写死 |
| 观察点 | 不匹配字节数 = 0；整个 ramoops 没有 SMMU fault；吞吐（HS 预期约 30-40 MB/s 量级）；10 分钟 ADB 长窗口；`adb devices` 不出现 offline |
| 通过 | 0 不匹配，0 fault，窗口内没有断连 |
| 证伪/回退 | 有数据不匹配或 context fault：停止，回退到 S2 模块基线，转入 M7.4 |
| 风险 | 中 |

### P1-M7.4 SMMU 实时状态读出（只打日志），再决定是否集成 handoff

| 字段 | 内容 |
|---|---|
| 目标 | 搞清楚 bootloader 交接时的 SMR/S2CR/CB 状态，以及 DWC3 实际分到的 idx/cbndx |
| 单变量 | `arm_smmu.ko` = S2 模块 + 只读日志：在 mask test 之前打印原始 SMR/S2CR 和有效 CB 的 SCTLR/CBAR；attach 时打印 idx/cbndx。**不改 `smrs[]`/`context_map`。**（handoff 报告 §6 第 1 级就是这个；而 `6d00a28b` 的 pin 版会改 CB 分配，不是只读的） |
| 镜像/基线 | 当前 HS 基线（R3 或 ADB R2） |
| 集成 pin 版的触发条件（任一） | ① 有 SMR 在 idx≠DWC3 的位置与 SID0 重叠（多重匹配）；② DWC3 的 cbndx 等于 bootloader 仍在使用的 TRANS CB；③ SMR0 原来是有效项且属于其它 SID；④ 计划接入第二个 apps-SMMU consumer；⑤ M7.3 出现 fault 或数据不匹配；⑥ 出现 SMCF/USF global fault |
| 通过 | 读出完整，USB 行为不变 |
| 证伪/回退 | probe 后重置或 USB 回归：回退 `92618390` |
| 风险 | 低（只有读和打印） |

### P2-M7.5 USB 电源管理与其它功能

- **USB bus suspend/resume**：先测主机对 ACM 的 autosuspend，即 dwc3 LPM 进出、PHY suspend。风险高，因为会触碰 GDSC 和功耗相关路径，必须排在 M7.3 稳定之后。
- **ADB 增强**：sync 服务（push/pull）或静态 adbd，可以减少对 ramoops 捕获的依赖。另外当前 ADB 没有 auth，只能用于受控 bring-up。
- **host 模式**：需要 SMB5 OTG VBUS 和 role switch。推迟。
- **PS_HOLD**：**现在不追。** 只做被动采集：每次运行保存 stock 的 `qpnp-power-on` 行、reserve5 的 XBL `B -` 行和 IMEM restart reason（只读）。只有当某个计划内步骤出现可复现的重置时，才做**校准**：在 5.15 里故意触发已知的重置类型（panic 走 warm、PSCI reset），建立 PON 签名表。没有校准表，任何"PS_HOLD"结论都没有区分力。
- **清除 init vote（11 个 provider 加 consumer 的 sync_state）**：只有在功耗或温度成为问题时再考虑。它会把 keepalive BCM 从 16000 降下来，届时 DWC3 的票才真正起作用，也可能暴露票值不足的问题。

---

## D. 风险登记、停止条件与回退阶梯

| 类别 | 风险 | 级别 | 缓解 |
|---|---|---|---|
| 技术 | SMR 多重匹配或 CB 与 bootloader 冲突，暂时被小流量掩盖 | 高 | M7.4 读出，M7.3 压力测试 |
| 技术 | sync_state 一旦发生，DWC3 票不足就会暴露（目前被 init 掩盖） | 中 | 不在范围内主动触发；如要做，先跑 R4′ 拿到换算值 |
| 技术 | DT phandle 脆弱（还剩 95 个空号） | 中 | 构建器硬门 |
| 技术 | FFS 没有 SS 描述符，ADB 写死 HS | 中（已确认） | M7.3 |
| 技术 | Type-C orientation 或 lane 选择错误 | 中 | 翻面对照 |
| 技术 | kexec 回 4.19 reader 再 reboot 的链路是唯一取证通道 | 中 | 保持不变，不在同一轮里改 |
| 证据 | 单变量声明不实（ICC R1、R2） | 中 | 哈希门 |
| 证据 | 设备端 fault 扫描只看 128 KiB | 低 | 以 ramoops 全量为准 |
| 证据 | PS_HOLD 标签没有区分力 | 中 | 校准表 |
| 证据 | 主机速度没记录；M5c 回 stock 没有记录 | 中 | 改运行器 |
| 证据 | R4 的 trace 窗口错 | 高 | R4′ |
| 设备 | init 票近乎满档，长窗口下功耗和温度偏高 | 低到中 | 窗口 ≤10 分钟，记录电池和温度 |
| 设备 | 写 PON spare 或 IMEM 导致无法回 stock（已发生过） | 高 | 永久禁止 |
| 设备 | 进入 Recovery 的路径依赖 | 中 | 停止条件 |
| 成本 | 常规任务用了 Opus；审查轮次过多 | 中 | 按 MODEL_ROUTING 执行，构建前清单交给 Luna |

**停止条件（任一满足即停止上机）：**

- 没有 FFS 捕获，且在 t≈90 s 进入 Recovery；
- 出现任何 SMMU global/context fault；
- 出现 `Error sending AMC RPMH requests`；
- 连续 2 次没能在预算内回到 stock；
- 出现任何 EDL 或无法开机的迹象；
- 有任何操作需要写 PON spare、IMEM 或分区。

停止之后先降一级回退，并做离线根因分析，再引入下一个变量。

**回退阶梯：**

- L0：R3 `2c75576b`（ICC + ADB HS）
- L1：ADB R2 `b182e2fb`（无 ICC）
- L2：M5c `48633892`（ACM）
- L3：S2 `3aacacb2`（M4）
- L4：只用 stock，停止所有设备工作

SMMU 模块在任何一级都回退到 `926183900bf8…`。

---

## E. 300 字中文总结

项目真实完成度：5.15 能经由 apps-SMMU（skip-init）在 HS 下跑通 ACM 和最小 ADB，ICC 的 5 个 provider 和 DWC3 请求已在 core 层登记，取证与回 stock 的链路可靠。整体是"USB2 下单 consumer 能用"，不是"USB 子系统完成"。

最被高估的结论有两个。一是 R3 的"ICC 票值已确认"：在 sync_state 之前，bcm-voter 给 MC0、SH0、SN0、CN0 这几个 keepalive BCM 无条件投 16000，DWC3 的票在硬件层几乎被完全掩盖；而 sync_state 需要所有 consumer 都绑定，在本项目范围内永远不会触发。二是"SMMU 配置已验证"：5.15 上真实 DMA 只有百字节量级，SMR0 原来的内容、多重匹配和 CB 冲突都从未读出过。另外，"Bus 005 不是 SS 口"是错的：Bus 005 和 Bus 006 是同一个物理口，问题在线缆；而且 ADB 镜像写死了 HS。

最关键的下一步：先用 stock 加 USB3 线确认能到 5000M，再用未改动的 M5c 测 SS；R4 已实测 trace 为空（开始太晚），把 trace 移到 qnoc 加载之前做成 R4′ 再跑；SMMU 先做只打日志的读出，再决定要不要集成 handoff。
