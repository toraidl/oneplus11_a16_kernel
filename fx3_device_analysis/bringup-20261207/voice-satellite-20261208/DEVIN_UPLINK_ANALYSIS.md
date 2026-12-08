# Find X3 VoNR/VoLTE 上行静音独立分析（DEVIN）

日期：2026-12-08  
对象：PEDM00 / SM8250 + SDX55M / 5.15.197 移植，`boot50c+` 音频修复后加载 ported `mhi_dev_satellite.ko` 的 `call51`。  
约束：本报告只做离线/只读分析；未对设备执行写操作，未触碰 KB2000。

## 0. 结论摘要

`call51` 已证明：**AP↔ADSP 的语音控制面已经完整起来**。AFE TX 端口 `0xb037`、RX 端口 `0x1004` 均启动成功；MVM/CVS/CVP 会话建立、`START_VOICE` 与后续命令均有 `rc=0`；IMS 通话进入 ACTIVE 且由用户挂断，不再是旧的 `401 CODE_MEDIA_INIT_FAILED` / ALSA `Broken pipe` 失败。下行可听也证明 modem→ADSP→AFE RX 方向至少部分可用。

因此，上行静音的最优先怀疑不再是“卫星链路完全没通”或“ACDB 根本没加载”，而是：

1. **本地 TX 采集链没有产生非零 PCM**（DMIC/LPI pinctrl/MIC BIAS/tx_macro/SoundWire/DAPM/TX_CDC_DMA_TX_3）。这是最高优先级：Find X3 内建麦路径全部是 LPI DMIC，且 5.15 上至今没有任何一次已归档的本地 mic 非零采集证明。AFE 端口启动成功只说明 DSP 端口打开，不说明输入样本非零。
2. **通话中的 VoiceMMode1 TX 路由/mute 状态与预期不一致**。`VoiceMMode1_Tx Mixer TX_CDC_DMA_TX_3_MMode1`、`Voice Tx Mute`、`Voice Tx Device Mute`、三路 DEC/DMIC 控件必须在 ACTIVE 通话中实读；现有 `tinymix` 是挂断后的 `-1 -1 -1`，不能证明通话时状态。
3. **`voice_mhi_audio`/`AUDIO_VOICE_0` 邮箱内存配置或 UL 方向媒体面问题**。这是比 `ADSP_2/3(70/71)` 更重要的 MHI 候选。boot50c 已修复早期 `voice_mhi_map_pcie_and_send: dma_mapping_error`，且 `mhi1_AUDIO_VOICE_0` 已绑定 `voice_mhi_audio`；但 `VSS_IPKTEXG_CMD_SET_MAILBOX_MEMORY_CONFIG` (`0x1333b`) 的早段 ACK 尚未被同窗证据证明。下行正常使该层优先级低于本地采集，但不能完全排除“单向/上行邮箱或 Modem 消费异常”。
4. **`three-mic` / ACDB 41 topology 或通道数细节不匹配**。优先级较低：ACDB 校准和 topology `0x112fb` 已下发，`q6voice` 命令均被 ADSP ACK。`Invalid snd_device = three-mic` 是 HAL backend-tag 越界告警，不是立即失败。`platform_set_codec_backend_cfg channels 1` 发生在 `Apply path: three-mic` 之前，后者按 XML 应把 `TX_CDC_DMA_TX_3 Channels` 设为 `Three`；但仍需通话中读回确认。
5. **satellite `ADSP_2/3` (70/71) 未启动**。优先级低，且不应直接当作根因。voice media 的专门通道是 `AUDIO_VOICE_0`（channel 80，绑定 `voice_mhi_audio`），不是 ported satellite driver 的 match table。`ADSP_0/1` (50/51) 已经 START 成功并足以消除 401、建立下行；`ADSP_2/3` 是 ADSP 侧按需开启的额外卫星通道。HELLO 不携带 channel mask，ADSP 才是 CTXT/START 的发起者。
6. **modem/IMS UL RTP 完全不发**。当前最弱：IMS 信令、`audioDirection=3`、qcril audio-state 分发均正常。可用 `rmnet_data1` 5 秒 TX packet delta 快速排除或确认。

---

## 1. 已核验的关键证据

### 1.1 通话控制面成功

离线日志事实：

- Audio HAL：`voice_start_usecase: enter usecase:voicemmode1-call`，input `(264: three-mic, acdb 41)`，output `(25: voice-handset, acdb 7)`，`Apply path: voicemmode1-call`，最后 `voice_start_usecase: exit: status(0)`。见 [call51-success-ul-silent.txt](/home/bruce/kernel_build/fx3_device_analysis/bringup-20261207/voice-satellite-20261208/evidence/call51-success-ul-silent.txt) 与 `/tmp/opencode/call51-sat-logcat.txt` 29956–30180 行。
- AFE：`__afe_port_start: port id: 0xb037`；`top_id:112fb acdb_id:41`；`afe_send_hw_delay ... status 0`；`op=0x100e5` 对 TX/RX 端口均 `rc=0`。RX 为 `0x1004`、topology `0x112fc`。
- Q6 voice：在 `732.04–732.09s` 可见 `0x110ff`、`0x11140`、`0x13169`、`0x1133d`、`0x13245`、`0x11371`、`0x13079`、`0x11190` 等命令发送并收到 APR ACK；唯一明显错误是 `0x112c2` 返回 `0x9` / `ADSP_EALREADY`，这是 RX volume step 的重复设置类错误，不能解释完全上行静音。
- IMS：`audioDirection=3`（双向）、`call_type=NR5G`、VSID `297816064/0x11c05000`；最终是 `CODE_USER_TERMINATED`，不是媒体初始化失败。

**推论：** ADSP voice service 并非“没起来”。剩下的核心问题是：输入到 CVP 的 TX PCM 是否非零、TX 是否被 mute、以及 CVP/CVS 输出的上行包是否被 modem 消费并 RTP 发送。

### 1.2 `three-mic` 路径事实

当前 portrom ODM [mixer_paths.xml](/home/bruce/coloros_port/build/portrom/images/odm/etc/mixer_paths.xml) 中：

```text
three-mic:
  TX_AIF1_CAP Mixer DEC0/1/2 = 1
  TX DEC0/1/2 MUX = MSM_DMIC
  TX_DEC0/1/2 Volume = 84
  TX DMIC MUX0/1/2 = DMIC1/DMIC3/DMIC4
  TX_CDC_DMA_TX_3 Channels = Three

voicemmode1-call:
  TERT_MI2S_RX_Voice Mixer VoiceMMode1 = 1
  VoiceMMode1_Tx Mixer TX_CDC_DMA_TX_3_MMode1 = 1
```

另外，`handset-mic` 是 DMIC1+DMIC3 两路、`Channels=Two`。这提供一个很有价值的二分实验：如果 3-mic 上行静音而 2-mic/1-mic 本地采集有声，问题更偏向多麦拓扑/通道数/ACDB 41；如果连 1-mic 本地采集也无声，问题更偏向底层 DMIC/LPI/MIC BIAS/tx_macro。

### 1.3 `Invalid snd_device = three-mic` 不是直接根因

`call51` 仍有：

```text
platform_check_backend_tag_match: Invalid snd_device = three-mic
```

但同一日志随后继续 `Apply path: three-mic`、发送 ACDB 41 校准并 `voice_start_usecase exit status(0)`。已有逆向/源码审计也表明这是 HAL 对 backend-tag 数值范围的比较告警：`snd_device` 264 超出 1..153 的比较范围，打印后返回“不匹配”，并不是路由失败。它可以造成某些 backend 重配置判断不精确，但不能单独解释完全无声。

### 1.4 boot50c 后的 `voice_mhi` 状态

早期 R5 曾见：

```text
voice_mhi_map_pcie_and_send: dma_mapping_error
```

但 [boot50c REPORT](/home/bruce/kernel_build/fx3_device_analysis/bringup-20261207/voice-audio-20261208/boot50c-q6-voicefix/REPORT.md) 记录已经替换 `q6_dlkm.ko`：`voice_mhi_get_dma_dev()` 优先使用 `mhi_dev->mhi_cntrl->cntrl_dev`，并修正 unmap/清理。boot50c 设备运行记录称已无该 `dma_mapping_error`；`call51` 基线也显示：

```text
mhi1_AUDIO_VOICE_0 -> .../bus/mhi/drivers/voice_mhi_audio
```

所以 `AUDIO_VOICE_0` 驱动绑定不是当前缺口。仍需证明的只是早段 APR `0x1333b` mailbox memory config 是否成功 ACK；由于 verbose APR/glink 日志把 ring buffer 快速覆盖，`call51` 捕获窗口无法回答这一点。

### 1.5 satellite 50/51 与 70/71

最终成功序列为：

```text
HELLO base=0x64300000 dev=0x3062010 er_base=4 num_er=1
IOMMU MAP ...
CTXT UPDATE CMD ECA:4 successful
CTXT UPDATE CMD CCA:50 successful
START CHANNEL 50 successful
CTXT UPDATE CMD CCA:51 successful
START CHANNEL 51 successful
```

`ADSP_0..3` 在 host channel table 中都是 `.offload_channel=true`、`.event_ring=4`；因此 `er_base=4 num_er=1` 对这组通道是自洽的。驱动里 `er_max = max(er_base, ...)` 的写法虽然顺序敏感，但在本例所有 ADSP channel 都使用 ER4，不能解释 70/71 未 START。

更重要的是架构边界：

- ported `mhi_satellite_upstream.c` match table 只覆盖 `ADSP_0..3`；
- `AUDIO_VOICE_0` (channel 80) 由 `q6_dlkm` 内 `voice_mhi_audio` driver 绑定，不走 `mhi_dev_satellite`；
- satellite HELLO 只告诉 ADSP modem BAR/event-ring/M0/AMSS 状态，不 advertising channel mask；
- CTXT/START 由 ADSP 固件按需发起，host 不应强迫 70/71 开启。

因此“70/71 没启动”目前更像 **ADSP 没需要使用额外 ADSP satellite pair**，不是上行静音的直接证据。

---

## 2. 分层根因排序（按证据强弱）

### Rank 1 — 本地 DMIC/TX 采集链产生全零 PCM（最高）

**支持证据：**

- 内建麦路径全部依赖 LPI DMIC：`DMIC1/3/4 -> TX DMIC MUX -> TX DEC -> TX_AIF1_CAP -> TX_CDC_DMA_TX_3`。
- 5.15 移植至今没有归档的本地 mic 非零采集成功证据。
- `boot51` 的第一次粗略 `tinycap -c 3` 返回 `start error, Captured 0 frames`；这不证明硬件无声（raw 3ch/混音器配置可能错误），但再次说明“采集链可用”仍是未证明假设。
- 早前审计发现 `swr_ctrl`/`tx_macro` 构建只有 `-DOPLUS_ARCH_EXTENDS`，缺少 OPPO 4.19 全局的 `OPLUS_BUG_STABILITY`；该宏会改变 SoundWire FIFO 与 TX macro DMIC/AMIC unmute/HPF 延时。虽然当前捕获没有新的 `swrm_wait_for_fifo_avail err write overflow`，该差异仍是条件性修复候选。
- AFE `0xb037 ret 0` 只表示 DSP 端口启动；如果 LPI pin 没切到 DMIC、MIC BIAS 不上电、DMIC clock 没开或 tx_macro 没输出，DSP 仍会“成功”采集到全零。

**证伪/确认方法：** 用 Android AudioRecord 或正确配置的 1 通道 `tinycap` 做本地采集。若本地采集有清晰语音，Rank 1 立即排除；若全零/无法启动，必须先修本地采集，不要继续调 MHI/modem。

### Rank 2 — 通话中 VoiceMMode1 TX 路由/mute 状态错误

**支持证据：**

- 挂断后的 `Voice Tx Mute=-1 -1 -1` 不代表通话中未 mute。
- kernel 确实发送了多次 `0x1138b` (`VSS_IVOLUME_CMD_MUTE_V2`)。现有 `FX3E5BV glink_tx_data` 只打印 APR 头 20 字节，未包含 direction/mute_flag/ramp payload，无法从离线日志判定是 mute 还是 unmute。
- `VoiceMMode1_Tx Mixer TX_CDC_DMA_TX_3_MMode1` 是 `BOOL 2` 控件，必须在 ACTIVE 通话中实读为 `On On` 或至少非 Off；挂断后的 `Off Off` 无诊断价值。

**缓解证据：** Telecom 多次显示 `isMuted: false`；`voc_start_voice_call()` 正常路径本应发送 stream TX unmute。故此层不是最高，但必须用一次通话中快照确认。

### Rank 3 — `voice_mhi_audio` mailbox / `AUDIO_VOICE_0` 上行媒体面

**支持证据：**

- 这是 SDX55M 外置 modem 语音媒体的专用 MHI 通道。`voice_mhi_probe()` 分配 mailbox，分别建立 ADSP IOVA 和 PCIe IOVA，然后通过 APR MVM `0x1333b` 告知 DSP。若该配置失败或地址错误，语音媒体面可能异常。
- 早期确实出现过 `dma_mapping_error`，虽 boot50c 已修。

**缓解证据：**

- boot50c 修后无 `dma_mapping_error`，`AUDIO_VOICE_0` 绑定正常。
- 下行有声。若 mailbox 完全未配置，通常更容易出现双向媒体失败或 401，而非只有上行无声。

**仍需验证：** 早段 `0x1333b` 是否实际发出且 ACK `rc=0`；ACTIVE 通话中 `AUDIO_VOICE_0` 是否有门铃/ring 活动（若能只读观测）。不要用 `ADSP_2/3` 代替这个检查。

### Rank 4 — `three-mic` / ACDB 41 topology、多麦通道数或波束形成细节

**支持证据：**

- HAL 先按 `channels 1` 设置 backend cfg，再应用 `three-mic` 的 `Channels=Three`；如果最终状态不是 `Three`，CVP/ACDB 41 的 3-mic 拓扑可能输入维度不匹配。
- ACDB 41 可能期待多麦输入，若只有一路/零路有效，beamforming 输出可能接近零。

**缓解证据：**

- `Apply path: three-mic` 在 backend cfg 后执行，按 XML 最终应恢复 `Three`。
- `ACDB -> send_voice_cal, acdb_rx=7, acdb_tx=41`、VocProc static/dynamic/stream cal、AFE topology `0x112fb` 均已下发，APR ACK 无致命错误。
- RX 侧也出现同类 `send_afe_cal_type ret -22`/ACDB AFE warning，说明该类 warning 不是 TX 独有根因。

### Rank 5 — satellite `ADSP_2/3` (70/71) 未启动

**为何低：**

- 50/51 已 START，足以让 ADSP 与 SDX55M 建立基本 satellite 控制/数据面；401 消失和下行恢复与该修复强相关。
- 没有证据表明 voice uplink 必须走 70/71；专用媒体通道更可能是 `AUDIO_VOICE_0`。
- ADSP 未发 CTXT/START 时，host 侧不存在“失败日志”是正常的；这不是 host 拒绝启动。

**保留条件：** 只有在本地采集非零、通话 mixer/mute 正常、`voice_mhi` mailbox ACK 正常但 modem 仍无 UL 时，才回到 stock 4.19 对比 ADSP_2/3 是否在通话中启动。

### Rank 6 — modem/IMS UL RTP 未发（最低）

IMS 信令和 qcril audio state 正常，`audioDirection=3`。但 RTP 计数未采集，不能 100% 排除。`rmnet_data1` 是最便宜的一票否决/确认手段：

- 说话时 TX 5 秒增加约 150–250 包：modem 正在发 AMR-WB 语音包；问题在更上游内容为零或对端解码/网络。
- 5 秒只增加约 25–35 包：可能是 DTX SID，表示 modem 收到的是“静音/近零输入”，反而支持本地采集或 CVP 输出为零。
- TX 完全 0 而 RX 增长：才怀疑 modem/IMS UL RTP 或 voice media 到 modem 的方向性失败。

---

## 3. 下一次拨测命令矩阵

以下默认设备为 `192.168.144.247:5555`。所有 `tinymix "name"` 不带 value 都是读取；`cat/grep/ip/logcat/dmesg` 为只读。不要执行 `tinymix "name" value`、insmod/rmmod/reboot/写 sysfs。

### 3.0 通话前身份与绑定快照（只读）

```sh
adb -s 192.168.144.247:5555 shell 'su -c "
echo ===VERSION===; cat /proc/version; getprop ro.build.display.id; getprop ro.bootimage.build.fingerprint
echo ===MHI_BIND===
for d in /sys/bus/mhi/devices/mhi1_ADSP_* /sys/bus/mhi/devices/mhi1_AUDIO_VOICE_0; do
  printf \"%s -> \" \"\${d##*/}\"; if [ -e \"\$d/driver\" ]; then basename \$(readlink \$d/driver); else echo NONE; fi
done
echo ===RPMSG===
for d in /sys/bus/rpmsg/devices/*mhi_sat*; do echo \"\$d driver=\$(basename \$(readlink \$d/driver 2>/dev/null) 2>/dev/null)\"; done
echo ===PCM===; cat /proc/asound/pcm
"'
```

判据：

- `mhi1_AUDIO_VOICE_0 -> voice_mhi_audio` 必须存在。
- `ADSP_0..3` 在 `mhi_dev_satellite` load 后应显示 `mhi_satellite` 或对应 driver 名；即使显示绑定，也不要求 70/71 必然 START。

### 3.1 ACTIVE 通话中 mixer 快照（严格只读）

在通话 ACTIVE、持续说话时执行：

```sh
adb -s 192.168.144.247:5555 shell 'su -c "
for c in \
\"Voice Tx Mute\" \
\"Voice Tx Device Mute\" \
\"Voice Rx Device Mute\" \
\"VoiceMMode1_Tx Mixer TX_CDC_DMA_TX_3_MMode1\" \
\"TERT_MI2S_RX_Voice Mixer VoiceMMode1\" \
\"WSA_CDC_DMA_RX_0_Voice Mixer VoiceMMode1\" \
\"TX_CDC_DMA_TX_3 Channels\" \
\"TX_CDC_DMA_TX_3 SampleRate\" \
\"TX_CDC_DMA_TX_3 Format\" \
\"TX_AIF1_CAP Mixer DEC0\" \
\"TX_AIF1_CAP Mixer DEC1\" \
\"TX_AIF1_CAP Mixer DEC2\" \
\"TX DEC0 MUX\" \
\"TX DEC1 MUX\" \
\"TX DEC2 MUX\" \
\"TX DMIC MUX0\" \
\"TX DMIC MUX1\" \
\"TX DMIC MUX2\" \
\"TX_DEC0 Volume\" \
\"TX_DEC1 Volume\" \
\"TX_DEC2 Volume\"; do
  printf \"%-58s :\n\" \"\$c\"; tinymix \"\$c\" 2>&1
done
"'
```

判据：

| 控件 | PASS | FAIL 含义 |
|---|---|---|
| `VoiceMMode1_Tx Mixer TX_CDC_DMA_TX_3_MMode1` | `On On`（或至少非 Off） | VoiceMMode1 TX BE 没接上；先查 msm-pcm-routing/HAL route |
| `TX_CDC_DMA_TX_3 Channels` | `Three` | 若是 `One`，确认 3-mic/ACDB41 通道不匹配；可做 handset-mic 二分 |
| `TX_AIF1_CAP Mixer DEC0/1/2` | `On` | three-mic 采集输入没接入 TX_AIF1_CAP |
| `TX DMIC MUX0/1/2` | `DMIC1/DMIC3/DMIC4` | DMIC 选择错误或未应用 path |
| `TX_DEC0/1/2 Volume` | `84` | 为 0 时输入被数字衰减/关闭 |
| `Voice Tx Mute` / `Voice Tx Device Mute` | `0`/unmute；`-1 -1 -1` 仅表示未由该控件缓存设置，需结合 APR payload | 若为 `1`，直接命中 TX mute |

### 3.2 ACTIVE 通话中 DAPM/LPI/DMIC 状态（严格只读）

```sh
adb -s 192.168.144.247:5555 shell 'su -c "
echo ===DAPM===
for f in $(find /sys/kernel/debug/asoc -path \"*/dapm/*\" \( -name \"*Digital*Mic*\" -o -name \"*TX*DMIC*\" -o -name \"*MIC*BIAS*\" -o -name \"TX_AIF1_CAP\" -o -name \"TX_DEC*\" \) 2>/dev/null); do echo ---\$f; cat \$f; done
echo ===LPI_PINMUX===
for f in /sys/kernel/debug/pinctrl/*lpi*/pinmux-pins; do echo ---\$f; cat \$f; done 2>/dev/null
"'
```

判据：

- PASS：`Digital Mic1/3/4`、`TX DMIC1/3/4`、`MIC BIAS1/3/4`、`TX_AIF1_CAP` 在通话中为 `On`；LPI GPIO6/7、8/9、12/13 是 DMIC clk/data active function。
- FAIL1：`Digital Mic*` Off 或没有通往 `TX DMIC*` 的 DAPM path → `kona.c`/DT `qcom,audio-routing`/DAPM supply 方向问题。
- FAIL2：`Digital Mic*` On 但 LPI pin 未切 DMIC function → `msm_dmic_event()`/`cdc_dmic01/23/45_pinctrl`/`pinctrl_lpi` 问题。
- FAIL3：DAPM/LPI 都 On 但采集仍全零 → 查 DMIC clock、`tx_macro`、SoundWire、MIC BIAS 电压/控制。

注意：`bolero-cdc: soc_component_read_no_lock -5` 在 `tinymix` 全量 dump 时是已知良性 `-EIO` 噪音，不要把它当作 codec 硬件失败。

### 3.3 ACTIVE 通话中 modem/RTP 计数（严格只读）

```sh
adb -s 192.168.144.247:5555 shell 'su -c "
echo T0; ip -s link show rmnet_data1
sleep 5
echo T1; ip -s link show rmnet_data1
"'
```

持续对麦克风说话。判据见 Rank 6：约 150–250 TX packets/5s 是正常 AMR-WB 语音；约 25–35 是 DTX/SID 静音；0 才是 UL RTP 不发。若 IMS 实际 netdev 不是 `rmnet_data1`，先只读执行 `ip -br link`、`ip -s link` 找 IMS/通话使用的 rmnet 接口。

### 3.4 同窗 logcat/dmesg 过滤（只读）

```sh
# logcat：通话前开始，挂断后停止/导出
adb -s 192.168.144.247:5555 logcat -v threadtime \
  | grep -E "voice_start_usecase|voicemmode1-call|three-mic|handset-mic|acdb_id_in|acdb_id_out|Sent VocProc|platform_set_codec_backend_cfg|Invalid snd_device|Voice Tx|mute|MUTE|ImsReasonInfo|audioDirection|call_type|call_state"

# dmesg：通话后立刻读取，避免 APR 噪声回卷
adb -s 192.168.144.247:5555 shell 'su -c "dmesg"' \
  | grep -E "mhi_sat|voice_mhi|0x1333b|0x1333B|__afe_port_start|afe_send_|0xb037|0x1004|qdsp_cvp|qdsp_cvs|qdsp_mvm|voice_send_|0x13169|0x11371|0x13079|0x11190|0x1138b|0x1136a|0x1136b|tx_macro|bolero|cdc_dmic|lpi|swrm_wait|write overflow"
```

判据：

- 必须看到 `0xb037` topology `0x112fb`、TX/RX `0x100e5` ACK `rc=0`、`0x11190` `START_VOICE` 无 timeout。
- `0x1138b` 仅有 opcode 不足；若 mixer 显示 mute 或怀疑 mute，需要后续在 `q6voice.c` 加一行 payload printk（见修复方向 C）。
- `0x1333b` 是 mailbox config，通常发生在 modem/audio 早段而不是每通呼叫；若要捕获，需在下次开机/ modem bringup 后尽早读取 dmesg，或用 reserve5 早段快照。
- `0x1136a/0x1136b` 只在 `is_voip_session()` 分支使用；普通 IMS voice session 不出现不必然异常。

### 3.5 本地 mic 二分实验（非严格只读，需协调者批准）

严格只读无法判断 PCM 波形是否全零；必须做一次非破坏性临时文件采集或用 Android 录音机。推荐优先用 Android 录音机/AudioRecord，因为 raw `tinycap` 不做 HAL ACDB/app_type/channel-map 配置，前次 `-c 3 start error` 不能作为硬件结论。

若协调者批准临时写 `/data/local/tmp`：

```sh
# 1 通道最小路径，避免 3ch raw ASM 变量；该段含 tinymix 写控件，不属于只读矩阵
adb -s 192.168.144.247:5555 shell 'su -c "
tinymix \"TX_CDC_DMA_TX_3 Channels\" \"One\"
tinymix \"TX_CDC_DMA_TX_3 SampleRate\" \"KHZ_48\"
tinymix \"TX_CDC_DMA_TX_3 Format\" \"S16_LE\"
tinymix \"TX_AIF1_CAP Mixer DEC0\" 1
tinymix \"TX DEC0 MUX\" \"MSM_DMIC\"
tinymix \"TX DMIC MUX0\" \"DMIC1\"
tinymix \"TX_DEC0 Volume\" 84
tinymix \"MultiMedia1 Mixer TX_CDC_DMA_TX_3\" 1
tinycap /data/local/tmp/mic1.wav -D 0 -d 0 -c 1 -r 48000 -b 16 -t 3
ls -l /data/local/tmp/mic1.wav
"'
adb -s 192.168.144.247:5555 pull /data/local/tmp/mic1.wav /tmp/fx3-mic1.wav
python3 - <<'PY'
import wave, struct, math
p='/tmp/fx3-mic1.wav'
w=wave.open(p,'rb'); n=w.getnframes(); d=w.readframes(n)
x=struct.unpack('<%dh'%(len(d)//2),d)
rms=math.sqrt(sum(v*v for v in x)/len(x)) if x else 0
print('frames',n,'rms',rms,'max',max(map(abs,x)) if x else 0)
PY
```

判据：

- WAV 有明显非零 RMS/波形 → 本地采集链正常，下一优先级转向通话 mixer/mute 或 voice_mhi/modem。
- WAV 全零 → 本地采集链就是根因；按 DAPM/LPI 结果进一步二分。
- 仍 `start error` → 不要解释为无声；必须抓同窗 dmesg 的 `q6asm/afe/dpcm/routing` 错误，或改用 Android AudioRecord。

---

## 4. 最小修复方向（条件触发，不建议现在盲改）

### A. 若本地 1-mic/3-mic 采集全零，且 DAPM/LPI 显示 DMIC 未上电或未切 pin

1. 不要禁用 `FX3V220 phase_kona_dapm_route_fix`：5.15 ASoC 不允许 `SND_SOC_DAPM_SUPPLY` 作为 sink，反转 `MIC BIAS* -> Digital Mic*` 是必要的。错误方向会使声卡注册失败或 bias 不上电。
2. 检查 effective DT `qcom,audio-routing` 与 `kona.c` 中 `TX DMIC1/3/4`、`Digital Mic1/3/4`、`MIC BIAS1/3/4`、`TX_AIF1_CAP` 的实际 DAPM path；修复缺失/方向错误的 route，重建 `machine_dlkm.ko`。
3. 若 route 正确但 DMIC clock/SoundWire 时序异常，再条件性重建 `swr_ctrl_dlkm.ko`、`tx_macro_dlkm.ko`，加入 OPPO 4.19 使用的 `-DOPLUS_BUG_STABILITY`（保持现有 audio16 基线不变），验证 FIFO overflow/采集是否改善。

### B. 若通话中 mixer 显示 TX route/channel 错误

- `VoiceMMode1_Tx Mixer TX_CDC_DMA_TX_3_MMode1=Off`：查 `mixer_paths.xml` 的 `voicemmode1-call` 与 `msm-pcm-routing` 控件名是否一致；不要先改内核 satellite。
- `TX_CDC_DMA_TX_3 Channels != Three`：确认 HAL backend cfg 是否后于 path 覆盖；若是，修正 `audio_platform_info.xml`/backend channel metadata 或 ColorOS HAL 配置，使 ACDB41 的三麦输入与 AFE 端口一致。
- 作为二分而非最终修复，可临时用 `handset-mic`（2 mic）或单麦路径验证上行是否恢复；恢复则说明问题集中在 3-mic topology/通道映射。

### C. 若怀疑 TX mute

不要盲改 mute 逻辑。先在 `voice_send_stream_mute_cmd()` 与 `voice_send_device_mute_cmd()` 加一行临时 printk，打印 `session_id/direction/mute_flag/ramp_duration` 和返回码；因为当前 glink 头日志看不到 payload。若证明 HAL/Modem 确实下发 TX mute=1，再追踪 `voc_set_tx_mute()`/`voc_set_device_mute()` 调用者；否则删除该假设。

### D. 若本地采集正常、mixer/mute 正常，但 modem 只发 SID 或 0 UL

1. 先在下次早段日志确认 `0x1333b` (`VSS_IPKTEXG_CMD_SET_MAILBOX_MEMORY_CONFIG`)：存在、APR ACK `rc=0`、无 timeout。最好给 `voice_mhi_set_mailbox_memory_config()` 加临时 printk 打印 `iova_pcie/iova_adsp/mem_size/ret`。
2. 检查 `AUDIO_VOICE_0` 的 MHI channel context/ring 活动，而不是 `ADSP_2/3`。
3. 若 `0x1333b` 缺失或失败，修 `voice_mhi` 的 PCIe/ADSP DMA map、memory-region、MVM APR 时序；不要动 satellite HELLO。

### E. satellite 本身目前不建议改

- 不要为了“启动 70/71”修改 HELLO。HELLO 不含 channel mask，ADSP 决定是否发 CTXT/START。
- 不要仅依据 host table `.dir=DMA_FROM_DEVICE` 改方向：这些是 `.offload_channel=true` 的 satellite channel，实际 channel context blob 由 ADSP 提供；START 50/51 已成功证明该路径至少可执行。
- 若未来确证 70/71 必须开启，先用 stock 4.19 同场景日志对比 stock 是否 START 70/71，再检查 ADSP 为何未请求，而不是 host 强写 channel state。

---

## 5. 与 NEON 报告的差异/修正

- 同意 NEON 的核心排序：本地 DMIC/TX 采集链优先；70/71 不是首要嫌疑；`bolero-cdc -5` 在 `tinymix` 全量 dump 场景是良性噪音。
- 修正/强化一点：`AUDIO_VOICE_0`/`voice_mhi_audio` 是比普通 `ADSP_2/3` 更直接的语音媒体 MHI 证据链。分析上行静音时应优先验证 `0x1333b` mailbox config 与 `AUDIO_VOICE_0` 状态，而不是讨论 channel 50 是否“even=OUT”。
- NEON 对第二次 `select_devices(voicemmode1-call)` 的担忧较弱：日志没有显示第二次发生设备变更；更关键的是 ACTIVE 通话中实读 mixer，而不是推断它被覆盖。
- 前次 `tinycap -c 3 start error` 不等于“麦克风全零”。raw tinycap 绕过 HAL ACDB/app_type/channel-map，先按 1 通道或 Android AudioRecord 做有效二分。

---

## 6. 最小下一步建议

1. 先做一次有效的本地 mic 二分（Android AudioRecord 优先；或批准后的 1ch `tinycap` 临时文件）。这一步能直接把问题切成“本地采集”与“语音/MHI/modem”两半。
2. 同一轮 ACTIVE 通话执行 §3.1–§3.4 的严格只读矩阵，特别是 `VoiceMMode1_Tx`、`Voice Tx Mute`、三路 DMIC、DAPM/LPI、`rmnet_data1` 5 秒 TX delta。
3. 若两项都正常，再补早段 `voice_mhi 0x1333b` 证据；只有此时才把 MHI 媒体面提升为第一嫌疑。
