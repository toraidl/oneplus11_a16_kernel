# Find X3 (PEDM00 / SM8250) 5.15 移植独立技术分析与下一步方案

日期：2026-12-06（分析截止 10:06 CST）  
范围：纯只读证据核查（仓库历史、未提交最新工作区产物、源码与已打包 CPIO/ELF/DTB 二进制审计；未执行任何构建、打包、源码修改、git 提交或设备写入/重启）。  
约定：全文严格区分**证据**（仓库文件行号、ELF/DTB 读回输出、实机日志）与**推断**（基于证据的机理推演或待实机证伪预测）。

---

## §1 已核实状态

### 1.1 现状已超出 `PROGRESS.md` 末条（`3827fe1db`，08:39 CST）

**证据**：`git -C /home/bruce/kernel_build log --oneline -5` 显示仓库 HEAD 停留在 `3827fe1db`（`2026-12-06 08:39:24 +0800`，即 `impl-dtfix` / `boot-integrated-5-dtfix.img` 修复 SoundTrigger）。但在 `08:49–09:30` 之间，工作区已有四组重要未提交进展：

1. **08:49–08:58 实机诊断（`93c50214…` / boot `e98a3a3e`）** — `fx3_device_analysis/review-features-neon4-20261206/`：
   - **已验证通过项**：
     - `sys.boot_completed=1`，uptime `807.15 s`（后持续至 `1742 s`，见 `review-wake-neon4-20261206/03_reserve5_and_logs.txt:44,105`），`/dev/fx3-e5bq-watchdog.cancel` 存在，ADSP running，`kona-mtp-snd-card` 注册，无 SoundTrigger `-19` / Watchdog 死循环（`review-soundtrigger-neon4-20261206/CONFIRMED-FIX.md:41-52`、`review-features-neon4-20261206/00_basic_and_getevent.txt:1-5`）。
     - **触控**：`5-004b -> synaptics-s3908` 绑定（`review-features-neon4-20261206/02_battery_i2c_state.txt:73`）。
     - **振动（P0.3 已在内核与 HAL 层打通）**：`4-005a -> aw8697_haptic` 已自动绑定（`02_battery_i2c_state.txt:71`），且实时 kmsg 证实 HAL 触发并完成了 RTP 波形下发（`08_kmsg_persistent.txt:147498-147571`：`aw8697_stepable_regulate_RTP_105_234Hz.bin`、`aw8697_strength_level_bar_edge_RTP_107_234Hz.bin`，`rtp update complete`，`f0 = 2281`；仅少量预留闹钟索引 `aw8697_reserved_98/237/239.bin` 返回 `-2`）。
     - **HANS（P0.5 内核握手已实测生效）**：`08_kmsg_persistent.txt:8387,14725,52645` 记录 `hans_kern_support_cgrpv2: hans support cgroupv2` 与 `hans_handler: --> FROZEN_TRANS`。
     - **ADC5 与 SMB5 基础供电**：三路 PMIC ADC5（`iio:device0/1/2`）实测可读真实温度/电阻，IRQ 357/381/398 分别计数 `3/61/3`（`21_pm8150_irq_test.txt:3-18`、`22_irq_counts_and_pon.txt:4-6`）；SMB5 正常读出 `usb/voltage_now=4375818`、`usb/current_now=38275`（`02_battery_i2c_state.txt:50,60`）。
   - **已证实根因的两大 P0 缺陷**：
     - **电池电量计（P0.1）**：`3-0055`（`888000.i2c` / `i2c-3`）物理在线（`device_type=0xffa5`），但 `fx3-bq28z610-bms.c:160-166` 缺少 `.indexed = 1`，导致 `devm_iio_device_register()` 报 `iio iio:device4: tried to double register : in_energy_input` 并以 `-16`（`-EBUSY`）退出（`14_battery_gauge_check.txt:35-45`），SMB5 无 `bms` 供体导致 `battery/{capacity,voltage_now,current_now,temp}` 全 `-ENODATA`（`02_battery_i2c_state.txt:10-32`）。此前 neon3 的“probe never called”实为早期 probe 失败后 driver core 移除 symlink 且 dmesg 滚出。
     - **扬声器无声（P0.2）**：`audio_extend_drv.c:341` 使用非 GPL `EXPORT_SYMBOL(extend_codec_i2s_be_dailinks)`，Linux 5.15 `__symbol_get()` 拒绝非 GPL 导出（`audio_extend_dlkm` refcount=`0`，`13_audio_extend_check.txt:34`），`kona_extend_dai_links()`（`kona.c:7838-7840`）静默跳过替换，导致 `TERT_MI2S_RX` 仍绑在 `msm-stub-rx`，无 TFA kcontrols；`q6afe.c:418` (`set_tfa_i2s`) 与 `q6afe.c:11566` (`set_smartpa_info`) 存在同类非 GPL 导出（`review-features-neon4-20261206/README.md:24`）。
   - **未定性项**：
     - **音量键/电源键（P0.4）**：软件路径（`input keyevent 24` -> `STREAM_NOTIFICATION` 0→2）、`gpio-keys.kl`/`Generic.kl`、`soc:gpio_keys`、`qpnp_pon`、PM8150 SPMI 寄存器 `0x0800`/`0xc500`/`0xc600`（与 stock 4.19 `review-wake-neon4-20261206/11_stock_spmi_and_logs.txt` 逐字节一致，仅 `0x0807` 为 `0x00` vs stock `0x80`）均就绪，但 `93c50214` 采集期无真实物理按压，IRQs `354/355/402/403` 均保持 `0`（`24_final_getevent_check.txt:1-19`）。

2. **09:03 构建 `impl-gpl`（`boot-integrated-6-gpl.img`，SHA `06afd9ce…`）** — `fx3_device_analysis/review-integrated-20261206/impl-gpl/`：
   - 合入上述两项源码修复：`fx3-bq28z610-bms.ko`（`ca0df7a2…`，`fx3-bq28z610-bms.c:164` 增 `.indexed = 1`）、`audio_extend_dlkm.ko`（`4ea7294f…`，`EXPORT_SYMBOL_GPL`）、`q6_dlkm.ko`（`fe1e991a…`，`set_tfa_i2s`/`set_smartpa_info` 改为 `EXPORT_SYMBOL_GPL`）。

3. **09:05–09:18 实机事故复盘** — `fx3_device_analysis/review-wake-neon4-20261206/README.md`：
   - `boot-integrated-6-gpl.img` 正常启动进入 Launcher（`09:05:27`–`09:10:48`），但因 `/data/local/tmp/fx3log/pid` 残留上一轮 PID `867` 且与新进程撞号，持久化脚本直接跳过，导致 `20-qpnp-power-on.ko`、触控 `16..19`、日志抓取、看门狗撤防全部未运行，息屏后电源键无法唤醒并被迫长按硬复位回 stock 4.19。**`impl-gpl` 的电池与扬声器修复因此完全没有拿到任何运行时日志。**

4. **09:29 构建 `impl-gpl2`（`boot-integrated-7-gpl2.img`，SHA `dd959a398ae4f0e3d221177b6f95e3100a2f0613c22694779417b7008d820645`，99,819,520 B，未上机）** — `fx3_device_analysis/review-integrated-20261206/impl-gpl2/`：
   - 仅将 ramdisk 中 `/fx3-persist.sh` 的 PID 锁改为 `P=/dev/.fx3-persist.pid`（`pack-integrated-gpl2.py:137-153`），离线 ABI（129/129 active 模块，8515 `__versions`，0 错）/DT/CPIO 全 PASS，距上限 `100,663,296 B` 余量 `843,776 B`（`impl-gpl2/validation.json:1-90`）。

### 1.2 本次独立审计新发现的 3 个关键事实

1. **【严重】`impl-gpl2` 的 PID 锁修复在运行时是 100% 死代码（证据）**：
   - `boot-integrated-7-gpl2.img` 打包的 `fx3-stage4-probe` 仍是旧二进制 `c5c3fdbc690ad0e35f76bf930fdad7b9070672ee940f127b870cbc4f00810e28`（`impl-gpl2/manifest.json:240`），其源码 `review-integrated-20261206/impl/tools/stage4-probe-integrated.c:458-496`：
     - 第 460 行：`persist_pid_alive()` **自己仍打开 `/data/local/tmp/fx3log/pid` 检查 `/proc/<pid>`**；只要 `/data` 残留撞号 PID，`fx3-stage4-probe` 直接打印 `persist=running` 并 return，**根本不 fork**；
     - 第 492 行：`execl("/system/bin/sh", "sh", "/data/local/tmp/fx3log/capture.sh", (char *)NULL);` — **它执行的是 `/data` 上旧的 `capture.sh`（`fx3-capture-nocam.sh:12-16`，自己又读写 `/data/local/tmp/fx3log/pid`），压根不执行 ramdisk `/fx3-persist.sh`**（且经 `strings fx3-stage4-probe-integrated` 二进制复核确认）。
   - **推断**：直接上机跑 `boot-integrated-7-gpl2.img` 时，只要 `/data/local/tmp/fx3log/pid` 未手动清空就会立刻重演 09:05 失明/无法唤醒事故；即便手动删一次，旧 `capture.sh` 也会在本次启动写回 `/data/local/tmp/fx3log/pid` 继续污染下一次启动，且不会执行 ramdisk `/fx3-persist.sh` 的 WiFi skip 逻辑。

2. **【重要】WiFi-8b 与当前集成镜像的真实 ABI 冲突只有 1 个模块 `mhi.ko`（4 个符号）（证据）**：
   - 离线脚本对 `review-wifi-20261205/wifi-8b/wifi-modules/*.ko`（10 个模块）与 `boot-integrated-7-gpl2.img` 的 `vmlinux.symvers` + 129 个内嵌 `.ko` 做全量 `__versions` 交叉校验：
     - 8 个 WiFi-8b 模块（含 `00-pci-msm-drv.ko`、`05-cfg80211.ko`、`90-qca_cld3_wlan.ko`）：**0 missing、0 CRC mismatch**；
     - 仅 `10-qrtr-mhi.ko`（缺 3、失配 2）与 `60-cnss2.ko`（缺 15、失配 2）失败，且 **22 项全部指向当前 ramdisk 旧版 `mhi.ko`（`0500e2fe…`，271,608 B）**；
     - 若仅将 ramdisk `mhi.ko` 换为 Route-B `mhi.ko`（`review-wifi-20261205/wifi-8/work/wifi4-replacements/mhi.ko`，SHA `0312ece3098a47b880e0da7a0d3f0f270a09a6d5e069067eed14fd73684abca5`，仅 135,256 B，反省 136 KB）：**10/10 WiFi-8b 模块 0 错误**，129 个内嵌模块中 **128 个 0 错误**（TFA `284c4b44`、`machine_dlkm`、`audio_extend_dlkm`、`aw8697`、`fx3-bq28z610-bms`、`oplus_hans`、`msm_kgsl` 全零冲突），**唯一失配的是 `q6_dlkm.ko`（`voice_mhi.o`）的 4 个 `mhi_*` 符号 CRC**（`mhi_driver_unregister`、`__mhi_driver_register`、`mhi_device_put`、`mhi_device_get_sync`）。这彻底推翻了此前“必须替换 34 个模块/破坏音频队列”或“必须把 21 MB WiFi 塞进 boot.img”的旧前提。

3. **【次级】扬声器 APR 双分发缺陷与后台日志风暴仍存在（证据）**：
   - `/tmp/opencode/gated-src/dsp/q6-apr-compat.c:116-127` 仍会在 ASM 精确端口命中时同时把包投递给 common service handle（即 `review-audio-20261205/AUDIO-ANALYSIS.md:5` 记录的 `invalid session: 0` 根因）；
   - `review-wake-neon4-20261206/03_reserve5_and_logs.txt:46-186` 显示 `sscrpcd` 每 25 ms 刷屏 `fastrpc_get_info: max concurrent sessions limit (3) already reached on lpass err -87`，叠加 `vendor.camera-provider-2-4` 每 5 s 产出 tombstone，迅速冲刷 kmsg/logcat 缓冲。

---

## §2 阻碍排序与证据强度

按 **阻塞价值 × 可验证性 / 成本** 排序，当前真正阻碍项目推进的 Top 3 瓶颈：

| 排名 | 真实瓶颈 | 阻塞价值 | 可验证性 | 成本 | 证据强度 | 核心依据 |
|---:|---|---|---|---|---|---|
| **1** | **`fx3-stage4-probe` 持久启动链缺陷 + 未闭合验证的 `impl-gpl` 三项 P0 基础能力（电池遥测、扬声器外放、物理按键/唤醒）** | **极高**：不修 `fx3-stage4-probe`，每次启动都可能因 `/data/local/tmp/fx3log/pid` 撞号而丢失电源键、触控、日志和看门狗撤防；同时已编好的电池 `.indexed=1` 与扬声器 `EXPORT_SYMBOL_GPL` 修复至今 0 条有效实机日志 | **极高**：1 次 `fastboot boot` 即可同时给出全部确定性 PASS/FAIL | **极低**：仅改 1 个 C 工具文件（~45 行）+ 在 `dd959a39` 上单文件替换 `fx3-stage4-probe` 重打包，0 内核/DT/KO 改动 | 探针死代码 bug：**已证实**；电池 `-16` / 扬声器非 GPL 拒绝根因：**已证实**；`ca0df7a2`/`4ea7294f`/`fe1e991a` 修复后能否出数出声：**强假设**；物理按键硬件边沿：**未验证** | `stage4-probe-integrated.c:458-496`、`review-wake-neon4-20261206/README.md:5-35`、`review-features-neon4-20261206/13_audio_extend_check.txt`、`14_battery_gauge_check.txt`、`24_final_getevent_check.txt` |
| **2** | **WiFi-8b 集成与 QCA6390 PCIe RC0 枚举（含 `mhi.ko` + `q6_dlkm.ko` 4 符号最小 ABI 闭合）** | **高**：当前 5.15 无独立无线网络，且 `/data` 晚加载依赖 Rank 1 的可靠启动链 | **高**：1 次启动可判定 `1c00000.qcom,pcie` probe、`msm_pcie_enumerate(0)`、`17cb:1101` 枚举与 `wlan0` 出现（`aux_ucode.elf` 单列固件门禁） | **中**：仅合入 549 B `wifi8-integrated.dtbo` + 换 `mhi.ko`（`0312ece3`）+ 重编 `q6_dlkm.ko`（可顺带修 `q6-apr-compat.c` 双分发）+ `/data/local/tmp/fx3mods/` 部署 WiFi-8b 10 个 `.ko`，总镜像体积不变且远低于 96 MiB cap | `mhi.ko` 唯一 4 符号冲突边界：**已证实**；PCIe RC0 枚举与 QCA6390 固件拉起：**未验证** | `review-wifi-20261205/wifi-8b/REPORT.md`、`wifi-8b/validation.json`、本次 ELF `__versions` 交叉审计 |
| **3** | **Camera Stage-1 CPAS（`camera-neon4` `gcc_ahb_clk`）+ 后台风暴/114–130 s 启动慢（`sscrpcd -87`、`camera-provider` 5 s 崩溃循环、PMS→AMS 42.9 s + AMS→screen 29.4 s）** | **中高**：无 `/dev/video*`，且 `camera-provider` 与 `sscrpcd` 持续消耗 CPU/IO 并冲毁早期 kmsg | **中**：`camera-neon4` 1 次启动可验证 CPAS/CRM 绑定（传感器与预览仍属后续阶段）；开机慢需 Perfetto 采集才能定位临界路径 | **中**：Camera DTB 仅 3 行 diff，但完整出图周期长；`sscrpcd` 需查 `fastrpc` LPASS 会话上限/泄漏；开机优化需先采集再改 | CPAS 缺 `gcc_ahb_clk` 与 `sscrpcd -87`/camera tombstone：**已证实**；`camera-neon4` 绑定结果：**强假设**；开机临界路径根因：**未验证** | `PROGRESS.md:13425-13435,13597-13603`、`impl-neon4/dtb-cpas-clock-patch.diff`、`03_reserve5_and_logs.txt:46-186`、`review-boottime-20261206/SOL-PLAN/REPORT.md` |

> 说明：原 Sol 清单中的 **P0.3（AW8697 振动）** 与 **P0.5（HANS）** 已在 `93c50214` 实机上分别完成驱动绑定+RTP 执行与 `FROZEN_TRANS` 握手，降级为回归保持项，不再占 Top 3。

---

## §3 历史结论复核（a / b）

### 3(a) TLMM 注册期读 GPIO 方向导致静默复位，以及 `gpio-reserved-ranges = <28 4>, <40 4>` 假设

- **复核结论**：**历史根因已实机证实并已永久修复（非绕过），不再阻塞任何当前路径；但 `<28 4>, <40 4>` 仍是所有 5.15 DTB 必须长期保留的基线约束。**
- **证据链**：
  1. **修复与实机证实（2026-11-29）**：`fx3_device_analysis/tlmm-reserved-ranges-20261129/` 与 `fx3_device_analysis/tlmm-reserved-ranges-runtime-20261129.md:15-29`（镜像 `1252592f…`，FFS 抓包 `a7319232…`），以及随后合入 ADC5 的 `fx3_device_analysis/tlmm-mask-adc5-v3-runtime-20261129.md:20-26`、`PROGRESS.md:4877` 证实：向 `/soc/pinctrl@f000000` 写入标准属性 `gpio-reserved-ranges = <28 4>, <40 4>`（十六进制 `0000001c 00000004 00000028 00000004`）后，实测 `get_direction_before/after` 精确各 173 次（`0–27, 32–39, 44–180`），完全跳过 `28–31` 与 `40–43`，`force_input=0`、0 跳过、8 路输出方向如实保留，`gpiochip_add_return rc=0 has_valid_mask=1`、`kona_probe_return rc=0`。
  2. **2026-12-01 复盘澄清**：`fx3_device_analysis/review-tlmm-gpio-20261201/TLMM-ANALYSIS.md:3,11-16,43-47` 核实 r10–r12 日志看似停在 GPIO6/7 仅是 reserve5 logger 积压 >700 条导致截断，同内核/DTB/TLMM 模块的 E2c 完整跑通全部 173 次读取。
  3. **当前镜像核实（2026-12-06）**：`fx3_device_analysis/review-integrated-20261206/impl-gpl2/work/final-raw.dts` 与 `final-effective.dts:9879` 均保留 `gpio-reserved-ranges = <0x1c 0x04 0x28 0x04>;`；CPIO 携带 `pinctrl-msm.ko`（`a0b157d5…`）与 `pinctrl-kona.ko`（`a81e5720…`）；`93c50214` 实机下 `gpio32`（WCD938x reset）、`gpio39`（touch）、`gpio47`（AW8697）均正常工作。
- **是否仍会挡住路径**：**否**。唯一约束是后续修改 DTB 时绝不可删除该属性；原始报告“未证明 TZ 固件归属”的严谨限定依然成立，但不影响运行。

### 3(b) ADC5 provider 绑定失败（`board_id invalid channel number 18 / probe -22`），`adc5_chans_pmic` 缺 `ADC5_GPIO1(0x12)` / `ADC5_VCOIN(0x85)` / `ADC5_SBUx(0x99)`

- **复核结论**：**已彻底解决，不再阻塞任何当前路径；且旧表述中“缺 `ADC5_SBUx(0x99)`”一说不成立（`0x99` 本来就存在）。**
- **证据链**：
  1. **历史纠偏（2026-11-29）**：`fx3_device_analysis/adc5-channel-audit-20261129/report.md:10-11,41,63-67` 逐项核对 35 个使能 DT 通道后证实：原 5.15 `adc5_chans_pmic` 仅缺 **`0x12`（`ADC5_GPIO1`，PM8150B/PM8150L `board_id`）** 与 **`0x85`（`ADC5_VCOIN`，PM8150 `vcoin`）** 两项；**`0x99`（`ADC5_SBUx` / `ADC5_SBUx_DIV3`）原表已有定义**，无需也不应重复添加。
  2. **修复与实机验证（2026-11-29）**：`fx3_device_analysis/adc5-channel-repair-20261129/` 重编 `qcom-spmi-adc5.ko`（SHA `40b2ca9b51dd13c1783bef32e772292061af4965979bab2bf1d3cbf74c6d8710`），经 `iio-gate-fix-20261129/`（`PROGRESS.md:4865-4877`）证实三路 PMIC ADC5 均 `driver_bound=1`、`iio:device1` 及 SMB5 所需 5 路 IIO 属性实时可见；同日 `hsphy-dpdm-smb5-20261129/`（`PROGRESS.md:4902`）证实 `QPNP SMB5 probed successfully`。
  3. **当前镜像与 2026-12-06 实机复核**：`boot-integrated-7-gpl2.img` 仍内置同一颗 `qcom-spmi-adc5.ko`（`40b2ca9b…`）；在 `93c50214` 实机采集（`review-features-neon4-20261206/21_pm8150_irq_test.txt:3-18`、`22_irq_counts_and_pon.txt:4-6`）中，三路 ADC5 已完成真实采样（`iio:device0` `die_temp=38430`、`iio:device1` `bat_id=934839` / `chg_temp=38541` / `conn_therm=25183`、`iio:device2` `die_temp=39014`），`pm-adc5` IRQ 357/381/398 计数分别为 `3/61/3`，kmsg 零 `invalid channel` 或 `-22` 报错，SMB5 正常读出 USB 电压/电流。
- **是否仍会挡住路径**：**否**。唯一留存的非阻塞边角是 `adc5-channel-audit-20261129/report.md:13,57,77` 记载的 `0x50`/`0x55`（USB 温度通道：5.15 返回温度 vs 旧 Oplus 消费者按微伏读）与 `0x0e`（`smb1390_therm` 标度曲线），仅在未来引入 Oplus 快充/USB 过温策略消费者时才需按契约对齐，当前不挡路。

---

## §4 下一步（Single Best Next Step，含可证伪预测）

### 选定的唯一最佳下一步

**修复 `fx3-stage4-probe`（`stage4-probe-integrated.c`）使其不再依赖 `/data/local/tmp/fx3log/{pid,capture.sh}`，改为 tmpfs 锁 `/dev/.fx3-persist.pid` 并从 ramdisk 内嵌 `/fx3-persist.sh` 原子落盘到 `/dev/.fx3-persist.sh` 执行；基于 `boot-integrated-7-gpl2.img`（`dd959a39…`）只替换 CPIO 内 `fx3-stage4-probe` 打包为 `boot-integrated-8-probefix.img`，用单次 `fastboot boot` 一次性闭合验证持久化晚加载、电池遥测（P0.1）、扬声器外放（P0.2）与物理按键（P0.4）。**

### 为什么选这一步（而不是直接去折腾 WiFi 或 Camera）

1. **止损当下最直接的陷阱**：`boot-integrated-7-gpl2.img` 已备妥待测，但本次审计证实其唯一改动的 `/fx3-persist.sh` 根本不会被 `fx3-stage4-probe` 执行；直接上机测它大概率再次触发 `09:05` 同款失明与无法唤醒，白白浪费一次启动。
2. **最高信息增益 / 最低变更半径**：只改一个静态 userspace 二进制（0 内核、0 DTB、0 内核模块改动），就能把已经离线编好但 0 实机数据的两项 P0 修复（电池 `.indexed=1` + 扬声器 `EXPORT_SYMBOL_GPL`）与物理按键一次测透，同时为下一轮 WiFi-8b `/data` 晚加载铺平唯一可靠通道。

### 可证伪预测与失败分支（Falsifiable Predictions）

| 观察面 | 成功预测（PASS） | 失败表现及精确含义（证伪分支） |
|---|---|---|
| **A. 持久脚本与晚加载** | 即使不删除手机上残留 `/data/local/tmp/fx3log/pid`，`fx3-stage4-probe` 仍输出 `persist=fork_*`；`/dev/.fx3-persist.sh` 与 `/dev/.fx3-persist.pid` 存在；`modload.log` 记录 `20-qpnp-power-on.ko`、`16..19-oplus_bsp_tp_*.ko` 加载 `rc=0` 且跳过 10 个 WiFi 模块；`boot.txt` 记录 `watchdog_cancel ... exists=1` | 若 `/dev/.fx3-persist.sh` 未生成或 `persist=no_script` → `main()` 读取 ramdisk `/fx3-persist.sh` 时机或权限有误；若生成但执行失败 → 查 SELinux 或 `/dev` `noexec`（注意用 `sh /dev/.fx3-persist.sh` 传参而非直接 `exec` 脚本可天然免疫 `noexec`） |
| **B. 电池遥测（P0.1）** | `3-0055 -> fx3-bq28z610-bms` 自动绑定，无 `-16` / `tried to double register`；`/sys/class/power_supply/bms` 出现；kmsg 出现 `using read-only external bms power_supply telemetry fallback`；`/sys/class/power_supply/battery/{capacity,voltage_now,current_now,temp}` 返回真实数值且非 ENODATA；状态栏显示真实电量且无 122 s 关机 | ① 若 `3-0055` 仍报 `-16` → 检查其他重复 IIO channel type/name；② 若 `bms` 注册成功但 `battery/capacity` 仍 ENODATA → 说明 `smb5-lib.c` 的 `bms_update_work()` 未触发或 `smblib_get_prop_from_ext_bms()` 返回错码，需定点查 SMB5 notifier/属性映射 |
| **C. 扬声器外放（P0.2）** | `lsmod` 中 `audio_extend_dlkm` refcount ≥ 1；kmsg 出现 `extend_codec_be_dailink: use nxp stereo dailink replace` 且无 `failing symbol_get of non-GPLONLY symbol`；`tinymix` 出现 `TFA_CHIP_SELECTOR` / `TFA Profile`；`tinyplay` 1 kHz WAV 实际发声 | ① 若 `audio_extend_dlkm` refcount ≥ 1 但 `extend_codec_be_dailink` 未替换 → 说明 `machine_dlkm` probe 时 `tfa98xx.2-0035/0034` 尚未注册（时序竞态），按 Sol 计划在 `audio_extend_drv.c` / `kona.c` 加 `-EPROBE_DEFER`；② 若 TFA 控件已出、`tfa98xx_container_loaded` 成功但仍无声 → 直接指向 `q6-apr-compat.c:116-127` ASM 双分发或 AFE/DAPM 路由，进入下一轮与 WiFi `mhi.ko` 一起重编 `q6_dlkm.ko` |
| **D. 物理按键与唤醒（P0.4）** | 在 `20-qpnp-power-on.ko` 确认加载的前提下，物理短按电源键与音量 +/- 各一次时，`getevent -lt` 录到 `KEY_POWER`/`KEY_VOLUMEUP`/`KEY_VOLUMEDOWN` down+up 成对事件且 IRQ 354/402/403 计数递增，息屏后电源键可亮屏 | ① 若 `getevent` 有事件但音量条不变 → 框架/音频策略问题；② 若物理按压后 IRQ 354/402/403 仍全 0 且 PM8150 `INT_LATCHED_STS`（`0x0818`/`0xc518`/`0xc618`）仍 0 → 查 `spmi_pmic_arb` 中断使能/GPIO 配置或 5.15 `pinctrl-spmi-gpio` IRQ 芯片映射差异（对照 stock 4.19 `pmic_arb 206569497/207618074`） |

---

## §5 实现规格（给 Hydrogen）

> **原则**：零内核改动、零 DTB 改动、零内核模块改动。唯一源码修改为 `stage4-probe-integrated.c`；唯一打包输入基线为已通过全部离线门槛的 `boot-integrated-7-gpl2.img`（或其等价 `pack-integrated-gpl2.py` 全量输入，仅替换 `fx3-stage4-probe`）。

### 5.1 锁定输入清单与 SHA-256

| 角色 | 绝对路径 | 锁定 SHA-256 | 大小（字节） |
|---|---|---|---|
| 基线完整镜像（用于对照或直接单文件 CPIO 替换） | `/home/bruce/kernel_build/fx3_device_analysis/review-integrated-20261206/impl-gpl2/boot-integrated-7-gpl2.img` | `dd959a398ae4f0e3d221177b6f95e3100a2f0613c22694779417b7008d820645` | `99819520` |
| 基线 raw DTB（原样保留，0 修改） | `/home/bruce/kernel_build/fx3_device_analysis/review-integrated-20261206/impl-gpl2/work/final-raw.dtb` | `82ef44b36743824c407250820c68f49cb8ee2fac105ddb11a58dd37694c22ece` | `575995` |
| 基线 kernel Image（KSU v3.2.2，原样保留） | 内嵌于 `dd959a39…` | `6f1c834c48037d43175b3632437ddc2bf80ec042d2c0438ba2fa2c5cad2247f5` | — |
| 基线 `msm_kgsl.ko`（原样保留） | 内嵌于 `dd959a39…` | `a688a05500fd431da5f3591917ac2cdc2e6fcbb6166a3d37f716e1afc476bf1b` | — |
| 基线 `fx3-persist.sh`（已含 `/dev/.fx3-persist.pid`，原样保留） | 内嵌于 `dd959a39…` | `4ba4ea63b1ba1bd820895d2df183e1c5562fdc80ce0cc22a3efc7c8c3834f8bb` | `5071` |
| 待修改探针源码（复制至新目录后编辑，不覆盖原文件） | `/home/bruce/kernel_build/fx3_device_analysis/review-integrated-20261206/impl/tools/stage4-probe-integrated.c` | `340d59070dcb786b61b25516d1147aee8569e7aa6f9ca0bced133875065e8902` | `18002` |
| 旧探针二进制（仅用于对照） | `/home/bruce/kernel_build/fx3_device_analysis/review-integrated-20261206/impl/tools/fx3-stage4-probe-integrated` | `c5c3fdbc690ad0e35f76bf930fdad7b9070672ee940f127b870cbc4f00810e28` | `2172912` |
| 参考打包/校验脚本 | `/home/bruce/kernel_build/fx3_device_analysis/review-integrated-20261206/impl-gpl2/pack-integrated-gpl2.py` 与 `validate-integrated-gpl2.py` | 见 `impl-gpl2/SHA256SUMS` | — |

输出目录（新建，不污染 `impl-gpl2/`）：  
`/home/bruce/kernel_build/fx3_device_analysis/review-integrated-20261206/impl-probefix/`  
输出镜像名：`boot-integrated-8-probefix.img`

### 5.2 精确源码 Delta（只改新副本 `impl-probefix/tools/stage4-probe-probefix.c`）

1. **在 `main()` 进入 `poll()` 循环之前**（此时进程仍处于 ramdisk 根目录，`/fx3-persist.sh` 可直接读取，见 `init-stage4.c:1692-1693`）：
   - 增加静态缓存 `static char persist_script_buf[32768]; static size_t persist_script_len;` 与 `load_ramdisk_persist_script()`：
     - 打开 `/fx3-persist.sh`（`O_RDONLY | O_CLOEXEC | O_NOFOLLOW`），循环读满至 EOF（拒绝 0 字节或超出 `sizeof(persist_script_buf)` 的截断），记录 `persist_script_len`。
     - 不因读取失败中断 `main()` 握手（保持早期诊断链路不退化）。
2. **修改 `persist_pid_alive()`**（原 `stage4-probe-integrated.c:458-474`）：
   - 将读取路径从 `"/data/local/tmp/fx3log/pid"` 改为 **`"/dev/.fx3-persist.pid"`**（tmpfs，每次重启自动清空，彻底杜绝 `/data` 跨启动 PID 撞号）。
   - 保持 `fscanf(f, "%ld", &pid) == 1 && pid > 0` 与 `stat("/proc/<pid>", &st) == 0` 语义不变（也可附加 `kill((pid_t)pid, 0) == 0`）。
3. **修改 `start_persist()`**（原 `stage4-probe-integrated.c:476-496`）：
   - 保留 `stat("/data/local/tmp", &st) != 0` → `output(" persist=no_data"); return;`；
   - 保留 `if (persist_pid_alive()) { output(" persist=running"); return; }`；
   - 若 `persist_script_len == 0`：输出 `output(" persist=no_ramdisk_script"); return;`（**禁止静默回退到旧 `/data/local/tmp/fx3log/capture.sh`**）；
   - 原子落盘 ramdisk 脚本到 tmpfs（若 `/dev/.fx3-persist.sh` 尚不存在或每次启动首次）：
     - 写 `/dev/.fx3-persist.sh.tmp`（`O_WRONLY | O_CREAT | O_TRUNC | O_NOFOLLOW | O_CLOEXEC`, `0700`），校验完整写入 `persist_script_len` 字节并 `close() == 0`，失败则 `unlink` 并输出 `persist=stage_err_%d` 返回；
     - `rename("/dev/.fx3-persist.sh.tmp", "/dev/.fx3-persist.sh")`；
   - `fork()` 子进程中 `setsid()` 后执行：
     ```c
     execl("/system/bin/sh", "sh", "/dev/.fx3-persist.sh", (char *)NULL);
     _exit(127);
     ```
   - 保持 `plant_audio_triggers()`（第 544–591 行）和 `guard_capacity()` 空实现（第 441 行）完全不变。

### 5.3 编译命令与打包方式

- **静态编译 `fx3-stage4-probe-probefix`**（复用 `review-touch-geni-20261205/soundtrigger-fix/validation.json:8` 验证过的 NDK r28c 命令）：
  ```sh
  /home/bruce/android-sdk/ndk/28.2.13676358/toolchains/llvm/prebuilt/linux-x86_64/bin/aarch64-linux-android35-clang \
    -static -O2 -Wall -Wextra -Werror \
    -o /home/bruce/kernel_build/fx3_device_analysis/review-integrated-20261206/impl-probefix/tools/fx3-stage4-probe-probefix \
    /home/bruce/kernel_build/fx3_device_analysis/review-integrated-20261206/impl-probefix/tools/stage4-probe-probefix.c
  ```
- **打包脚本**：基于 `impl-gpl2/pack-integrated-gpl2.py` 复制为 `impl-probefix/pack-integrated-probefix.py`，将 `OUT` 指向 `impl-probefix`、`OUT_IMG` 指向 `boot-integrated-8-probefix.img`、`PROBE_FIX` 指向新编译的 `fx3-stage4-probe-probefix`，并新增对 `probe_data` 的显式断言：
  - 必须包含：`b'/dev/.fx3-persist.pid'`、`b'/dev/.fx3-persist.sh'`、`b'/fx3-persist.sh'`、`b'/data/local/tmp/fx3_adsp_start'`；
  - 必须不包含：`b'/data/local/tmp/fx3log/pid'`、`b'/data/local/tmp/fx3log/capture.sh'`、`b'fake_capacity'`。
- **不重建任何内核模块**（129 个 active `.ko` 与 `modules.load`/`modules.dep` 和 `boot-integrated-7-gpl2.img` 逐字节一致）。

### 5.4 离线验证门槛（全通过才可交付上机）

1. **宿主单元测试（针对 `stage4-probe-probefix.c` 的持久化逻辑）**：验证静态 ELF 为 `ARM aarch64, statically linked`、`strings` 断言全过，且 `objdump`/编译零警告（`-Wall -Wextra -Werror`）。
2. **镜像结构与大小上限**：
   - boot v2 header 仅 ramdisk_size（offset 16）可变动，4096 对齐，无多余 DTBO，bootconfig footer 保持 156 B SHA `93d7907f56135fe2f1dd3420a52b3bb32b9a336d6b4ae3213bf34004597d712d`；
   - 总镜像大小 **严格 ≤ `100,663,296` B**（预期与 `99,819,520` B 基本持平，余量 ~840 KB）；
   - Kernel Image SHA 保持 `6f1c834c48037d43175b3632437ddc2bf80ec042d2c0438ba2fa2c5cad2247f5`（原始上游 KSU v3.2.2），`msm_kgsl.ko` SHA 保持 `a688a05500fd431da5f3591917ac2cdc2e6fcbb6166a3d37f716e1afc476bf1b`。
3. **DTB 门槛**：回读 `final-raw.dtb` SHA 与 `82ef44b36743824c407250820c68f49cb8ee2fac105ddb11a58dd37694c22ece` **逐字节一致**；经 `fdtoverlay` 合入 `dtbo/dtbo.0` 后 `DT-RAW.diff` 与 `DT-EFFECTIVE.diff` 与 `impl-gpl2` 完全一致（6 处 I2C DMA 删除 + 2 处 `wcd938x_reset` `func2->gpio`，保留 `gpio-reserved-ranges = <0x1c 0x04 0x28 0x04>`）。
4. **CPIO 门槛**：总记录数 **164（含 `TRAILER!!!`）**；与 `boot-integrated-7-gpl2.img` 相比，**有且仅有 1 个成员字节变化：`fx3-stage4-probe`**，其余 163 个成员（含 129 个 active 模块、`fx3-persist.sh` `4ba4ea63…`、`tfa98xx.cnt` `3fef1668…`）逐字节一致。
5. **模块 ABI 门槛**：复用 `validate-integrated-probefix.py`（基于 `validate-integrated-gpl2.py`）与 `offline-gate.py`，要求 129/129 active 模块 `GATE1–GATE6` 全部 `0` 错误、`RESULT PASS`，全记录基线诊断保持恰好 `20` 行（仅预存非活跃 `fx3_override`）。

---

## §6 设备单次运行验证清单（供协调者执行）

> 唯一一次 `fastboot -s 7f95dee9 boot boot-integrated-8-probefix.img`（绝不 `flash`；开机前**故意不删除** `/data/local/tmp/fx3log/pid`，直接验证对陈旧 PID 文件的免疫力）。

1. **基线与持久化启动链（t = 130–180 s）**：
   - `uname -a`、`cat /proc/uptime /proc/sys/kernel/random/boot_id`、`getprop sys.boot_completed`（=1）、`/system/bin/su -c id`（`uid=0 context=u:r:ksu:s0`）。
   - `ls -la /dev/.fx3-persist.sh /dev/.fx3-persist.pid /dev/fx3-e5bq-watchdog.cancel /dev/.fx3_audio_triggers_planted`；核对 `ps -ef | grep fx3-persist` 与 `/dev/.fx3-persist.pid` 一致。
   - `tail -n 40 /data/local/tmp/fx3log/modload.log`：确认加载 `16..19-oplus_bsp_tp_*.ko`、`20-qpnp-power-on.ko` 且跳过 10 个 WiFi 模块；`tail -n 10 /data/local/tmp/fx3log/boot.txt` 确认新 `boot_id` 与 `watchdog_cancel rc=0 exists=1`。
2. **电池电量计（P0.1）**：
   - `ls -la /sys/bus/i2c/devices/*-0055 /sys/bus/i2c/devices/*-0055/driver /sys/class/power_supply/`；
   - 读取 `/sys/class/power_supply/bms/{capacity,voltage_now,current_now,temp}` 与 `/sys/class/power_supply/battery/{capacity,voltage_now,current_now,temp,status}` 及 `usb/{online,voltage_now,current_now}`；
   - `dmesg` 检索 `fx3_bq28z610_bms|fx3-bq28z610-bms|tried to double register|external bms power_supply|-517`；确认持续 >150 s 无低电关机。
3. **扬声器外放（P0.2）**：
   - `cat /proc/asound/cards`；`lsmod | grep -E 'audio_extend|tfa98|machine|q6_dlkm'`（要求 `audio_extend_dlkm` refcount ≥ 1）；
   - `dmesg` / `kmsg.txt` 检索 `audio_extend|extend_codec|failing symbol_get|tfa98xx|tfa_load_cnt|set_tfa_i2s|invalid session`；
   - `tinymix | grep -i -E 'tfa|tert_mi2s'`；按已验证 3 条 mixer 设置播放 `tinyplay /data/local/tmp/aw8697/test-1k.wav`，物理确认是否可听见 1 kHz 音调（静音即 FAIL 并立刻记录首个缺失环节）。
4. **物理按键与唤醒（P0.4）**：
   - 亮屏解锁状态下启动 `timeout 15s getevent -lt`，**物理按压**一次音量+、一次音量-、一次电源键（息屏后再物理按一次电源键尝试唤醒）；
   - 前后对比 `cat /proc/interrupts | grep -E 'pon_kpdpwr|pon_resin|volume_up|volume_down'` 与 `dumpsys audio` 目标流音量。
5. **回归保底检查**：
   - 触控 `5-004b`、振动 `4-005a`（`cmd vibrator_manager get_info`）、HANS（`kmsg` 无 `hans` 崩溃循环且 `system_server` PID 稳定）、GPU/Launcher 正常。

---

## §7 明确排除项（这一步不要做的事）

1. **不要合入 WiFi-8b（含 `wifi8-integrated.dtbo`、`mhi.ko` 替换、`q6_dlkm.ko` 重编或向 `/data/local/tmp/fx3mods/` 推送 WiFi-8b 模块）**：留作下一步独立单变量增量，避免将 `mhi.ko`/`q6_dlkm.ko` 变动与本轮扬声器/电池归因混在一起。
2. **不要修改 `q6-apr-compat.c` 或重编 `q6_dlkm.ko`/`audio_extend_dlkm.ko`/`machine_dlkm.ko`/`fx3-bq28z610-bms.ko`**：本轮先检验 `impl-gpl2` 已编好的 `ca0df7a2`/`4ea7294f`/`fe1e991a`；只有在 TFA 控件出现仍无声时，下一轮再随 `mhi.ko` 一并重编 `q6_dlkm.ko` 修 `q6_apr_dispatch`。
3. **不要合入 `camera-neon4` CPAS DTB 改动，也不要停用 `vendor.camera-provider-2-4`**：遵循“保留相机服务、单独验证”的既有规则。
4. **不要修改任何 DTB 节点**（包括音量键/PON、`gpio-reserved-ranges`、ADC5、PCIe、Camera、I2C）：物理按键尚未取得真实按压 `getevent` 证伪前，严禁盲改按键 DT/keylayout。
5. **不要修改 `sscrpcd` / FastRPC 或启动速度优化（Perfetto/系统服务裁剪）**：避免干扰本轮 P0 闭环归因。
6. **不要修改内核源码或重编内核 `Image`**，不要更改 KSU v3.2.2 与 `msm_kgsl.ko`（`a688a055…`），不要刷写分区（`fastboot flash`）、不要改 slot/vbmeta/bootloader、不要引入合成电量假值。
