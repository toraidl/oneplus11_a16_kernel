# ColorOS 13 Audio HAL 参数转发链在 NR5G 下的离线取证与根因报告

日期：2026-12-08  
分析范围：纯离线源码、APK/JAR 字节码、ELF 二进制与历史抓包日志（未连接设备、未改代码、未提交）

---

## 一、核心结论（直答三个问题）

### 问题 1：现场 B 里为什么 `AudioSystem::setParameters` 返回 0，却看不到 `AudioController` / `AudioFlinger` / `audio_hw_primary` / `voice_start_usecase`？

**根因是抓包工具的 `logcat` `main` 环形缓冲回卷（以及 `dmesg` 环形缓冲回卷），而不是 NR5G 参数映射缺失、不是 `AudioController` 未初始化、也不是 `AudioPolicyManager` / `AudioFlinger` 吞掉参数。**

1. **转发链在现场 B 实际上已完整执行**（字节码级铁证）：
   - `QtiTelephonyService.apk`（`com.qti.phone`）里的 `AudioController.setParameters(String)` 在同一条同步调用路径里严格按顺序执行：
     1. `android.util.Log.d("AudioController", "setParameters with: " + params)`（写入 **`main`** 缓冲）；
     2. 检查 `mAudioManager.isAudioServerRunning()`（若为 `false` 直接返回 `1`，不会调用后面两步）；
     3. 同步调用 **`mAudioManager.setParameters(params)`**（经 `AudioFlinger` → `audio_hw_primary::adev_set_parameters`，全部写入 **`main`** 缓冲）；
     4. 调用 **`mNetworkless.setAudioParameters(params)`**（`oplus-framework.jar` 内使用 `android.telephony.Rlog.d`，写入 **`radio`** 缓冲）；
     5. 返回 `0`（`AUDIO_STATUS_OK`，qcril 以旧日志串 `AudioSystem::setParameters return status: 0` 打印到 **`radio`** 缓冲）。
   - 代码中**不存在**任何可绕过 `AudioController` 日志或绕过 `mAudioManager.setParameters()` 而直达 `NetworklessManager` 并返回 `0` 的分支。
2. **为什么现场 B 只看到 `NetworklessManager` 和 `return status: 0`**：
   - `boot47` 的脚本 `run-controlled-call.sh` 在挂断后才执行一次性 `adb logcat -b all -d`，距离通话结束已过去 **15–26 秒**。
   - `main` 缓冲容量短，早已回卷覆盖掉整个 0.5 秒通话窗口：`mo-test1` 的 `main` 缓冲从 `15:31:59.723` 才开始（通话 `15:31:55.782` 已结束，滞后 **4.0 s**）；`mo-test2-awake` 的 `main` 缓冲从 `15:35:07.311` 才开始（通话 `15:35:05.795` 已结束，滞后 **1.5 s**）。
   - 而 `RILQ`、`qcril_qmi_audio_service` 和 `NetworklessManager` 写入保留时长更长的 **`radio`** 缓冲，所以它们留存下来，制造了「只到 `NetworklessManager`、未到 `AudioController`/HAL」的假象。
   - 现场 A 之所以全都看到了，是因为现场 A 后台持续流式运行 `logcat`（存在 `logcat.hostpid`），`main` 从拨号前 18 秒一直持续写盘到挂断后。
3. **`call_type=NR5G` 在 HAL 中完全不是缺口**：
   - **现场 A 自身日志已直接证明**：在 `14:46:42.106`（EPSFB 切 LTE 之前 7 秒），现场 A 收到的第一条参数就是 `vsid=297816064;call_state=2;call_type=NR5G`，并完整经过 `AudioController` → `AudioFlingerExtImpl` → `adev_set_parameters` → `voice_start_usecase: enter usecase:voicemmode1-call` → `voice_extn_set_parameters: call type is NR5G`。
   - **HAL ELF 反汇编证明**：`audio.primary.kona.so` 仅凭 `vsid=0x11c05000`（`297816064`）查会话表直接映射到 `usecase 41`（`voicemmode1-call`）；解析 `call_type` 后只对比 4 字节常量 `"GSM\0"` 以调用 `platform_set_gsm_mode()`，二进制中根本不存在 `"NR5G"` 或 `"LTE"` 映射分支。

---

### 问题 2：现场 A 的 hostless 补丁（`boot47`）到底有没有效？

**高度置信有效（`boot47` 的 `voice_start_usecase` 极可能已成功通过 `pcm_start`、未再触发 `-EPIPE`），但因 `main` logcat 与 `dmesg` 同窗均被回卷覆盖，缺少直接的 `voice_start_usecase: exit: status(0)` 和内核 `snd_pcm_pre_start` 日志，严格结论仍须标注为「高置信间接证据，直接验证未完成（未验证）」。**

支持「已生效」的两项独立硬件/状态机证据（均来自 `boot47` 现有采集）：
1. **`boot47/mo-test1` 的 `tinymix-incall-t1.txt` 活体抓到 `three-mic` 开启**：
   - `mo-test1` 拨号后 `sleep 1` 触发的 `tinymix -D 0` 启动于设备时间约 `15:31:55.68`（此时 `call_state=2` 已在 `15:31:55.456` 返回 224 ms，距 `CALL_END` `15:31:55.782` 还早 ~100 ms）。
   - `tinymix` 开头顺序读取的控件 `#20..22`（`TX_AIF1_CAP Mixer DEC0/1/2 = On`）与 `#44..46`（`TX DMIC MUX0/1/2 = DMIC1/DMIC3/DMIC4`）全部处于**开启状态**（基线与 `t4` 均为 `Off`/`ZERO`）。对照 ODM `mixer_paths.xml`，这正是 `voice_start_usecase("voicemmode1-call")` 下发的 `three-mic` 上行通路。
   - 在未打补丁的现场 A，`pcm_start` 报 `Broken pipe` 会在同一次 `setParameters` 内立即调 `voice_stop_usecase` 拆掉 `three-mic`（返回前已关闭）；而在 `boot47/mo-test1`，`setParameters(call_state=2)` 返回后 224+ ms `three-mic` 仍保持开启，说明没有进入失败回滚分支。
   - 之所以同份 `tinymix-incall-t1.txt` 靠后的 `#1530`（`VoiceMMode1_Tx Mixer ...`）和 `#3326`（`TERT_MI2S_RX_Voice Mixer VoiceMMode1`）显示 `Off`，是因为 `tinymix` 扫描 4300 个控件需 ~2.2 s，扫到 `#1530` 之前 `15:31:55.783` 的 `call_state=1` 拆链已把它们关闭。
2. **`update_calls` 状态机往返耗时指纹完全反转**：
   - 反汇编 `audio.primary.kona.so` 的 `update_calls`（`0x7354e..0x73678`）确认：仅当 `voice_start_usecase()` 返回 `>= 0` 时，才把 `session->state.current` 更新为 `2`（`CALL_ACTIVE`）；失败返回 `-1` 时 `cur_state` 留在 `1`（`CALL_INACTIVE`）。
   - 对比现场 A 与 `boot47` 两次拨测的 `QcRilAudioImpl::setParameters` → `NetworklessManager` 耗时：
     - **现场 A（未打补丁，`Broken pipe`）**：第 1 次 `call_state=2` 耗时 **303 ms**（启+败+立即停，`cur` 留 `1`）；第 2 次 `call_state=2`（ALERTING）耗时 **139 ms**（因 `cur==1` 重试再败）；挂断第 1 次 `call_state=1` 仅 **2 ms**（因 `cur==1` 空转）。
     - **`boot47/mo-test1` & `mo-test2-awake`（已打补丁）**：第 1 次 `call_state=2` 耗时 **184 ms / 199 ms**；第 2 次 `call_state=2`（ALERTING）仅 **5 ms / 10 ms**（`cur` 已是 `2`，空转）；挂断第 1 次 `call_state=1` 耗时 **946 ms（与 `tinymix` 抢卡锁）/ 60 ms（与现场 A `voice_stop_usecase` 35–89 ms 吻合）**，说明 `cur==2 → 1` 真正执行了 `voice_stop_usecase`；随后第 2、3 次 `call_state=1` 跌回 **3–26 ms** 空转。

**验证方法（无需锁 LTE）**：直接用**流式 `logcat` + 流式 `dmesg`** 在 NR5G 下重测即可验证 hostless 补丁（详见第五节）；如仍需锁 LTE 对照，第四/五节也给出了 `mo-test3-lte` 中 `cmd phone set-allowed-network-types-for-users` 报错的根因（它按**二进制 radix=2** 解析参数）及正确命令。

---

### 问题 3：若 NR5G 不是 HAL 缺口，为何 `boot47` 仍报 `cause 333` / `CODE_MEDIA_INIT_FAILED`？最小修复是什么？

1. **Audio HAL / `AudioController` / `use_case_table` / `rc` 服务：无需任何改动。**
2. **首要抓包脚本修复**：修复 `run-controlled-call.sh`，改为拨号前后台流式抓 `logcat -b all` 与 `dmesg -w`（详见第四节 B）。
3. **高置信下一内核断点（未上机同窗实证，标注「未验证」）：`q6_dlkm.ko` 的 `dsp/voice_mhi.c` PCIe 语音共享邮箱 DMA 映射失败**。
   - `asoc/msm-pcm-voice-v2.c:274` 在 `msm_pcm_prepare()` 里调用 `voc_start_voice_call(session_id)` 但**丢弃其返回值**，因此即使 ADSP/SDX55M 语音共享邮箱未建链，`pcm_start` 与 HAL `voice_start_usecase()` 仍可返回 `0`，随后在 `CALL_ALERTING`（SDP 协商 `Codec=AMR_NB`）时由 SDX55M modem 侧因语音媒体面初始化失败主动断链，报 `call failure cause 333` / `CALL_FAIL_MEDIA_INIT_FAILED` / `"Internal Codec Failure"`。
   - **已证实的 5.15 移植缺陷**：
     - 4.19 MHI（`drivers/bus/mhi/core/mhi_init.c:2092`）将每个客户端 `mhi_device` 的 `dev->parent` 直接设为 PCIe 设备 `mhi_cntrl->dev`。
     - 5.15 主线 MHI（`drivers/bus/mhi/host/init.c:1206-1212`）将客户端设备（`mhi1_AUDIO_VOICE_0`）的 `dev->parent` 改为虚拟 MHI 控制器设备 `&mhi_cntrl->mhi_dev->dev`（`mhi1`，**无 `dma_mask`、无 IOMMU DMA ops**），真正挂着 PCIe SMMU（`iommu-map`）与 `dma_mask` 的设备是 **`mhi_dev->mhi_cntrl->cntrl_dev`**（即 `md->parent->parent` = `0002:01:00.0`）。
     - 5.15 移植版 `dsp/voice_mhi.c:367` 沿用 4.19 写法调用 `dma_map_resource(md->parent, ...)`，命中 `kernel/dma/mapping.c:295` 的 `WARN_ON_ONCE(!dev->dma_mask)` 并返回 `DMA_MAPPING_ERROR`——这一精确栈帧已在同平台 R5 实机日志中被抓到：`lr : voice_mhi_map_pcie_and_send+0x54/0xcc [q6_dlkm]`（对应 `q6_dlkm.ko` ELF 偏移 `0x585bc`，紧接 `0x585b8: bl dma_map_resource`）紧随 `voice_mhi_map_pcie_and_send: dma_mapping_error`。
     - 失败分支直接 `goto err;`，**从未向 ADSP MVM 发送 `VSS_IPKTEXG_CMD_SET_MAILBOX_MEMORY_CONFIG`（`0x0001333B`）**，导致 SM8250 ADSP 与外挂 SDX55M 之间缺少 128 KiB `mailbox_region` 的 PCIe IOVA 配置。
   - 对应最小内核修复 unified diff 见第四节 C（同时修正 `voice_mhi_pcie_down_callback` 中错误传 `md->parent` 和写死 `PAGE_SIZE` 的 unmap 问题，以及 `voice_mhi_register_apr_and_send` 在 `iova_pcie.base == 0` 时的竞态）。

---

## 二、逐层离线证据

### 2.1 分析目标身份（SHA-256）

| 文件 | SHA-256 |
| --- | --- |
| `/home/bruce/coloros_port/build/portrom/images/system_ext/app/QtiTelephonyService/QtiTelephonyService.apk` | `213341ea2a154ac59e0e90d96acc74a0aaeaf90e8b39c93ebb23b24a3dc998a2` |
| `/home/bruce/coloros_port/build/portrom/images/system/system/framework/oplus-framework.jar` | `ffa7dd2362dbfd2ff285c1e783053161be34b2519c1c3c46306a629deb161368` |
| `/home/bruce/vendor-build-20261208/vroot2/vendor/lib/hw/audio.primary.kona.so` (ARM32) | `0bd46893d59ca3317ac34c5e96dc1ed3028f06513d215274c6364d7722df31a3` |
| `/home/bruce/vendor-build-20261208/vroot2/vendor/lib64/libril-qc-hal-qmi.so` (ARM64) | `0b30a3b9bb2c00337dd55fe726f4521cf5bc931d89c0fccc822e1aff7e6c2a30` |
| `/tmp/opencode/audio16-src/dsp/q6_dlkm.ko` (ARM64) | `c7af99b3f0d9ffc1861d650ea106a315d98a3414be97d6c15a8c2a6dd25dabe1` |

### 2.2 抓包缓冲回卷证据（`logcat` 与 `dmesg`）

| 采集 | 通话时间窗（设备时钟） | `radio` 缓冲覆盖 | `main` 缓冲覆盖 | 结论 |
| --- | --- | --- | --- | --- |
| 现场 A `mo-test1/logcat-all.txt` | `14:46:41.947` – `14:46:49.373` | `L10931` 起 `14:44:22.016` | `L22983` 起 `14:46:23.731` – `14:46:58.309`（57,062 行，后台持续流式抓取，见 `logcat.hostpid`） | `main` 完整覆盖通话 |
| 现场 B `boot47/mo-test1/logcat-all.raw.txt` | `15:31:55.246` – `15:31:56.767`（`CALL_END` `15:31:55.782`） | `L6748` 起 `15:27:01.816` – `15:31:59.551` | `L16305` 起 **`15:31:59.723`** – `15:32:11.297`（6,925 行） | `main` 晚于通话结束 **4.0 s**，全窗被挤出 |
| 现场 B `boot47/mo-test2-awake/logcat-all.raw.txt` | `15:35:05.287` – `15:35:05.870`（`CALL_END` `15:35:05.795`） | `L9347` 起 `15:34:44.466` – `15:35:07.234` | `L18101` 起 **`15:35:07.311`** – `15:35:32.511`（7,919 行） | `main` 晚于通话结束 **1.5 s**，全窗被挤出 |

- `boot47` 抓包脚本：[`boot47-validation/mo-test1/run-controlled-call.sh`](../voice-audio-20261208/boot47-validation/mo-test1/run-controlled-call.sh) 在 `am start` 后依次 `sleep 1`、`tinymix`、`sleep 3`、`tinymix`、`sleep 4`、`keyevent 6`、`sleep 2`、post-call 查询，最后才在 `15:32:11.135` / `15:35:32.191` 执行 `adb logcat -b all -d -v threadtime`。
- `dmesg` 同样丢失了通话窗口：
  - `boot47/mo-test1/dmesg-line-before.txt` 为 `1375`，`dmesg-line-after.txt` 为 `1323`，`dmesg | tail -n +1376` 输出 **0 字节**。
  - 由 `boot47/mo-test1/meta.txt`（`device_time=15:30:34.615`，`uptime=358.07`）推算开机时间约为 `15:24:36.55`，则 `mo-test2-awake`（`15:35:05`）对应内核 uptime 约 **`628.8 s`**。但 `mo-test2-awake/dmesg-before.full.txt` 止于 `627.375 s`，`dmesg-after.full.txt` 因 `652.548 s` 的 `sde_evtlog_dump_all` 刷屏 700+ 行而回卷到 **`651.599 s`** 起，`627.4 s .. 651.5 s` 整段内核日志缺失。

### 2.3 `qcril` → `QtiTelephonyService` → `AudioFlinger` → `audio.primary.kona.so` 调用链代码与 ELF 证据

1. **qcril HIDL 回调层**（`libril-qc-hal-qmi.so`）：
   - `vendor::qti::hardware::radio::am::V1_0::implementation::qcril_audio_impl::setParameters(android::String8)` 位于 ELF VA `0x51fc64`：
     - `0x51fcf0`：打印 `qcril_qmi_audio_service.cc:79` `QcRilAudioImpl::setParameters`（`radio` 缓冲）；
     - `0x51fdb8..0x51fdc8`：同步虚调用 `IQcRilAudioCallback::setParameters(hidl_string)`，将返回状态交回 `qcril_am_call_audio_api`（`qcril_am.cc:731`），后者沿用旧日志名 `AudioSystem::setParameters return status: %d` 打印到 `radio` 缓冲。
2. **`com.qti.phone` 接收与同步转发层**（`QtiTelephonyService.apk`）：
   - `com.qualcomm.qti.telephonyservice.QcRilAudioHidl$QcRilAudioCallbackHidl.setParameters(String)`（`QcRilAudioHidl.java:58-63`）：
     - 若 `mAudioController == null`，记 `Log.e("QcRilAudioHidl", "setParameters - mAudioController is null, returning.")` 并返回 **`1`**（不会返回 `0`）；
     - 否则同步调用 `mAudioController.setParameters(params)` 并经 `convertAudioErrorToHidl` 返回。
   - `com.qualcomm.qti.telephonyservice.AudioController.setParameters(String)`（`AudioController.java:81-94`）：
     ```java
     // AudioController.java:81 (android.util.Log -> main buffer)
     Log.d("AudioController", "setParameters with: " + params);
     try {
         if (mAudioManager.isAudioServerRunning()) {          // line 83
             mAudioManager.setParameters(params);             // line 84 -> AudioFlinger -> audio_hw_primary (main buffer)
             mNetworkless.setAudioParameters(params);         // line 87 -> Rlog (radio buffer)
             return 0; // AUDIO_STATUS_OK
         }
     } catch (Throwable t) {
         Log.e("AudioController", " setParameters - Exception: " + t); // line 92
     }
     return 1; // AUDIO_GENERIC_FAILURE
     ```
3. **`NetworklessManager` 日志缓冲层**（`oplus-framework.jar`）：
   - `com.oplus.evolution.NetworklessManager.setAudioParameters(String)`（`NetworklessManager.java:883`）：
     - 调用 **`android.telephony.Rlog.d("NetworklessManager", "setAudioParameters from " + mContext.getPackageName() + ", params = " + params)`**，该 API 固定写入 **`radio`** 缓冲。
4. **`AudioFlinger` / `AudioPolicyManager` 透传层**：
   - `libaudioflinger.so`、`libaudiopolicyservice.so`、`libaudiopolicymanagerdefault.so` 均无 `call_state` / `call_type` / `NR5G` / `vsid` 过滤字符串；`libaudioflingerextimpl.so` 仅在 `logSetParametersForDebug` 中向 `main` 缓冲打印 `keyvalue ...`。
   - 现场 A [`mo-test1/logcat-all.txt`](../pdn-volte-20261208/voice-persist-20261208/mo-test1/logcat-all.txt) `L35067–36299` 已实测：`vsid=297816064;call_state=2;call_type=NR5G` 原样穿透 `AudioController`（`L35353`）→ `AudioFlingerExtImpl`（`L35359`）→ `audio_hw_primary`（`L35360`）→ `voice_start_usecase: enter usecase:voicemmode1-call`（`L35370`）→ `voice_extn_set_parameters: call type is NR5G`（`L36292`）。
5. **Audio HAL 参数解析与状态机**（ARM32 `audio.primary.kona.so`）：
   - **`voice_extn_set_parameters`**（ELF VA `0x73804..0x73a82`）：
     - `0x73832..0x73868`：依次 `str_parms_get_int` 读取 `"vsid"`（`0x25ca2`）和 `"call_state"`（`0x1ff5b`）并删除键。
     - `0x7386c..0x738dc`：校验 `vsid` 属于 7 个合法 VSID，其中 `0x738c6..0x738ce` 匹配 `0x11c05000`（`297816064`，`VOICEMMODE1_VSID`）。
     - `0x738e4..0x7391e`：写入对应 session 槽位的 `state.new = call_state`，随后 `0x73968` 调用 `update_calls`（`0x7346c`）。
     - `0x739f6..0x73a40`：读取 `"call_type"`（`0x313ec`），打印 `"%s: call type is %s"`（`0x33461`），接着仅把字符串前 4 字节与 `0x004d5347`（`"GSM\0"`，`0x73a2e..0x73a38`）比较，决定 `platform_set_gsm_mode(platform, is_gsm)`（PLT `0x84080`）的布尔参数。全二进制零处 `"NR5G"` 或 `"LTE"` 匹配逻辑。
   - **会话索引到 usecase 映射表**（ELF VA `0x36444` 索引表 + `0x874f4` `use_case_table`）：
     - `session[5]`（`vsid=0x11c05000`）→ `usecase = 41` → `use_case_table[41]`（`0x87598`）→ `0x27b2e` `"voicemmode1-call"`，**与 `call_type` 完全无关**。
   - **`update_calls` 状态转移**（ELF VA `0x7346c..0x73690`）：
     - `new_state == 2`（`CALL_ACTIVE`）：`0x7354e` 检查 `cur_state == 1`；若成立则 `0x7356e` 调用 `voice_start_usecase`（PLT `0x852e0`）；仅当返回值 `> -1` 时在 `0x73578` 跳到 `0x73674..0x73678` 执行 `session->state.current = session->state.new`（置为 `2`）；若返回 `-1`，打印失败日志并跳过 `0x73674`（`cur_state` 保持 `1`）。若下次进入时 `cur_state` 已是 `2`，`0x73550` 直接跳过 `voice_start_usecase`。
     - `new_state == 1`（`CALL_INACTIVE`）：`0x73504..0x7350c` 检查 `cur_state` 是否在 `{2, 3, 4}`；仅在此范围才在 `0x73528` 调用 `voice_stop_usecase`（PLT `0x851f0`），否则直接跳过。

### 2.4 现场 A vs `boot47` 往返耗时与 `tinymix` 对比

#### 同步 `setParameters` 耗时对比（`QcRilAudioImpl::setParameters` → `NetworklessManager`）

| 阶段 | 现场 A（未打补丁，`Broken pipe`） | `boot47/mo-test1`（已打补丁） | `boot47/mo-test2-awake`（已打补丁） | 状态机推论 |
| --- | --- | --- | --- | --- |
| 拨前 `call_state=1` ×3 | `3 / 31 / 120 ms` | `5 / 9 / 7 ms` | `? / 7 / 3 ms` | `cur=1 → 1` 空转 |
| 1st `call_state=2`（DIALING，`NR5G`） | **`303.0 ms`**（`L35068→36298`，启+败+立即停） | **`184.0 ms`**（`L13199→13365`） | **`199.0 ms`**（`L15682→15940`） | `cur=1 → 2` 执行 `voice_start_usecase` |
| 2nd `call_state=2`（ALERTING） | **`139.0 ms`**（`L52051→52899`，`LTE`，失败后重试再败） | **`5.0 ms`**（`L14210→14211`，`NR5G`） | **`10.0 ms`**（`L16574→16617`，`NR5G`） | 现场 A 因 `cur` 仍为 `1` 重试；`boot47` 因 **`cur` 已为 `2` 空转** |
| 1st `call_state=1`（CALL_END） | **`2.0 ms`**（`L53188→53222`，`cur` 已是 `1`） | **`946.0 ms`**（`L14547→15330`，与 `tinymix` 竞争） | **`60.0 ms`**（`L16881→16925`，与现场 A stop 耗时 35–89 ms 吻合） | 现场 A 空转；`boot47` **`cur=2 → 1` 执行 `voice_stop_usecase`** |
| 2nd/3rd `call_state=1` | `7.0 / 4.0 ms` | `26.0 / 10.0 ms` | `3.0 / 9.0 ms` | `cur=1 → 1` 空转 |

#### `boot47/mo-test1` 的 `tinymix-incall-t1.txt` 活体证据

- 主机与设备时钟偏移：`mo-test1/pre-call-state.txt` 记录 `host=15:31:53.644`、`device=15:31:53.909`（设备快 `+265 ms`）。
- `mo-test1` 拨号于主机 `15:31:54.414`（设备约 `15:31:54.679`），`sleep 1` 后 `tinymix-incall-t1` 启动于设备约 `15:31:55.68`——恰好落在 `1st call_state=2` 返回（`15:31:55.456`）之后 **~224 ms**、`CALL_END`（`15:31:55.782`）之前 **~100 ms**。
- [`boot47-validation/mo-test1/tinymix-incall-t1.txt`](../voice-audio-20261208/boot47-validation/mo-test1/tinymix-incall-t1.txt) 与基线 `tinymix-all.txt`、`tinymix-incall-t4.txt` 的标量控件差异：
  - `L25–27`（ctl `20..22`）：`TX_AIF1_CAP Mixer DEC0/1/2` = **`On`**（基线与 `t4` 为 `Off`）；
  - `L49–51`（ctl `44..46`）：`TX DMIC MUX0/1/2` = **`DMIC1 / DMIC3 / DMIC4`**（基线与 `t4` 为 `ZERO`）；
  - `L3142`（ctl `3137`）：`TERT_MI2S_RX Audio Mixer MultiMedia5` = **`On Off`**；`L3717/L3720`（ctl `3712/3715`）：`TFA Profile = receiver`、`TFA_CHIP_SELECTOR = 1`。
- 对照 [`/tmp/opencode/odm-stock/etc/mixer_paths.xml`](/tmp/opencode/odm-stock/etc/mixer_paths.xml)，`DEC0/1/2 + DMIC1/3/4` 即设备实际加载的 ODM `three-mic` 路径；对照现场 A [`audio-window.txt`](../pdn-volte-20261208/voice-persist-20261208/mo-test1/audio-window.txt) `L760/L905–906/L934–935`，若 `pcm_start` 失败，HAL 会在返回前立刻调用 `voice_stop_usecase` 关闭 `three-mic`。因此在返回后 224+ ms 仍观测到 `three-mic` 开启，强力佐证 `boot47` 的 hostless 补丁已使 `pcm_start` 通过。
- `mo-test2-awake` 中 `tinymix-incall-t1` 启动于设备约 `15:35:05.92`（已晚于 `15:35:05.856` `call_state=1` 拆链完成 62 ms），因此 `DEC0/1/2` 已归零，但 `15:35:07.722` 留存在 `main` 缓冲中的 `adev_set_mode: mode 0 , prev_mode 2`（`L18286`）仍证实通话期间确实进入了 `MODE_IN_CALL (2)`。

---

## 三、下一内核断点定位（为何 `boot47` 仍报 `cause 333`）

> **置信度声明**：以下 `voice_mhi` DMA 映射失败本身已在 R5 实机日志 + 5.15 源码 + `q6_dlkm.ko` 反汇编中 **100% 证实**；但其是否为 `boot47` 上 `cause 333` / `Internal Codec Failure` 的唯一/直接原因，因 `boot47` 缺失同窗 `dmesg`，目前标注为 **高置信首要候选根因（因果待上机验证 / 未验证）**。

1. **为什么 `voice_start_usecase` 成功仍会报 `cause 333`**：
   - 现场 A 与 `boot47` 三次拨测的 `call failure cause 333` 全部在 `CALL_ALERTING`（SDP 确定 `Codec=AMR_NB`）后 1–7 ms 内由 QMI `ALL_CALL_STATUS_IND (END)` 上报（与 HAL `setParameters` 返回 `0` 无关），属于 SDX55M modem 侧语音媒体面/编解码会话初始化失败。
   - [`/tmp/opencode/audio16-src/asoc/msm-pcm-voice-v2.c:271-278`](/tmp/opencode/audio16-src/asoc/msm-pcm-voice-v2.c:271) 的 `msm_pcm_prepare()` 在调 `voc_start_voice_call(session_id)` 时**未检查也未返回其错误码**，导致即使内核 ADSP/MHI 语音链路异常，userspace `pcm_prepare`/`pcm_start` 仍返回 `0`。
2. **已证实的 `voice_mhi` 5.15 移植缺陷**：
   - 4.19 MHI（`drivers/bus/mhi/core/mhi_init.c:2092`）：`dev->parent = mhi_cntrl->dev;`（客户端 `mhi_device` 的父设备直接是 PCIe 设备 `0002:01:00.0`）。
   - 5.15 主线 MHI（[`e5-src/drivers/bus/mhi/host/init.c:1206-1212`](/home/bruce/kernel_build/.kernel-sources/e5-src/drivers/bus/mhi/host/init.c:1206)）：
     - 客户端设备（`mhi1_AUDIO_VOICE_0`）：`dev->parent = &mhi_cntrl->mhi_dev->dev;`（虚拟控制器设备 `mhi1`，**`dma_mask == NULL`**）；
     - 控制器设备（`mhi1`）：`dev->parent = mhi_cntrl->cntrl_dev;`（PCIe 设备 `0002:01:00.0`，具备 `boot31.dts:19518` `iommu-map`、`iommu_dma_ops.map_resource = iommu_dma_map_resource` 与 `mhi_pci_claim` 设置的 `dma_mask`）。
   - [`/tmp/opencode/audio16-src/dsp/voice_mhi.c:358,367`](/tmp/opencode/audio16-src/dsp/voice_mhi.c:358) 仍将 `md->parent`（即 `mhi1`）传给 `dma_map_resource()`：
     - `q6_dlkm.ko` 反汇编：`voice_mhi_map_pcie_and_send`（`0x58568`）在 `0x585a0` 执行 `ldr x0, [x8, #136]`（`offsetof(mhi_device, dev)=40` + `offsetof(device, parent)=96`），于 `0x585b8` 调 `bl dma_map_resource`，返回地址 **`0x585bc = voice_mhi_map_pcie_and_send+0x54/0xcc`**。
     - [`e5-src/kernel/dma/mapping.c:295-296`](/home/bruce/kernel_build/.kernel-sources/e5-src/kernel/dma/mapping.c:295)：`if (WARN_ON_ONCE(!dev->dma_mask)) return DMA_MAPPING_ERROR;`。
     - 实机 R5 证据 [`modem-r5/s4-amss-verify.txt:104-107`](../modem-r5/s4-amss-verify.txt#L104-L107)：精确命中 `lr : voice_mhi_map_pcie_and_send+0x54/0xcc [q6_dlkm]` 并打印 `voice_mhi_map_pcie_and_send: dma_mapping_error`。
   - 后果：`voice_mhi_map_pcie_and_send()` 直接 `goto err;`，**跳过 `voice_mhi_set_mailbox_memory_config()`**，ADSP MVM 从未收到 128 KiB `mailbox_region`（`boot31.dts:2128-2135`）的 PCIe IOVA（`VSS_IPKTEXG_CMD_SET_MAILBOX_MEMORY_CONFIG = 0x0001333B`），SM8250 ADSP 与 SDX55M 无法通过 PCIe 语音邮箱交换声码器包。
   - 顺带发现两处同文件缺陷：
     - `voice_mhi.c:443` `voice_mhi_pcie_down_callback()` 也错误传入 `md->parent` 且把 unmap 大小写死为 `PAGE_SIZE`（实际分配为 `0x20000` = 128 KiB），且未清零 `iova_pcie.base`；
     - `voice_mhi.c:401-408` `voice_mhi_register_apr_and_send()` 未检查 `iova_pcie.base != 0`，存在 ADSP UP 早于 PCIe DMA 映射完成时下发全零 PCIe 地址的竞态。
   - 附注（ABI 一致性）：`MODEM_FIX_REPORT.md` 指出旧 `q6_dlkm.ko` 是对 msm `mhi.h` 编的，而线上 `mhi.ko` 为 5.15 上游 ABI；虽 `offsetof(mhi_device, mhi_cntrl)=16`、`offsetof(mhi_device, dev)=40`、`offsetof(mhi_controller, cntrl_dev)=0` 在两套头文件中一致，重编 `q6_dlkm.ko` 时应尽量对齐 `e5-src/include/linux/mhi.h` 以消除 `mhi_*` 4 个导入符号的 CRC 偏差（须确保与已加载内核 `Module.symvers` 及 `q6_dlkm` 消费者模块 CRC 兼容）。

---

## 四、修复方案（Unified Diff）

### A. Audio HAL / `AudioController` / `use_case_table` / `rc` 服务
**无需修改。** NR5G 转发与 `voicemmode1-call` 映射原本就是通的。

### B. 抓包脚本修正（用于直接拿到 `main` + `dmesg` 同窗证据）
在受控拨测脚本（如 `run-controlled-call.sh`）中，**拨号前**启动后台流式抓取，挂断后再 `kill`：
```bash
# 拨号前：调大 logcat 缓冲并启动流式 logcat + dmesg（不要等挂断后才 logcat -d）
adb logcat -G 16M || true
adb logcat -b all -c || true
adb logcat -b all -v threadtime > "$OUT/logcat-stream.txt" 2>&1 &
LOGCAT_PID=$!
adb shell 'su -c "dmesg -w"' > "$OUT/dmesg-stream.txt" 2>&1 &
DMESG_PID=$!
sleep 0.5
# ... 执行 am start 拨号与快照 ...
# 挂断并等待 2 秒后停止流式采集：
kill "$LOGCAT_PID" "$DMESG_PID" 2>/dev/null || true
wait "$LOGCAT_PID" "$DMESG_PID" 2>/dev/null || true
```

### C. 内核候选修复：`dsp/voice_mhi.c`（目标仓库 `/tmp/opencode/audio16-src`，重建 `q6_dlkm.ko`）

可直接 `git apply` / `patch -p1` 应用到 `/tmp/opencode/audio16-src`（仅修复 PCIe DMA 设备选取、unmap 长度与零地址竞态）：

```diff
diff --git a/dsp/voice_mhi.c b/dsp/voice_mhi.c
--- a/dsp/voice_mhi.c
+++ b/dsp/voice_mhi.c
@@ -347,15 +347,28 @@
 	return ret;
 }
 
+static struct device *voice_mhi_get_dma_dev(struct mhi_device *mhi_dev)
+{
+	if (!mhi_dev)
+		return NULL;
+	/* 5.15 upstream MHI sets client dev.parent to virtual mhiN controller
+	 * device (no dma_mask); actual PCIe DMA/SMMU device is cntrl_dev. */
+	if (mhi_dev->mhi_cntrl && mhi_dev->mhi_cntrl->cntrl_dev)
+		return mhi_dev->mhi_cntrl->cntrl_dev;
+	if (mhi_dev->dev.parent && mhi_dev->dev.parent->parent)
+		return mhi_dev->dev.parent->parent;
+	return mhi_dev->dev.parent;
+}
+
 static void voice_mhi_map_pcie_and_send(struct work_struct *work)
 {
 	dma_addr_t iova, phys_addr;
 	uint32_t mem_size;
-	struct device *md;
+	struct device *dma_dev;
 
 	mutex_lock(&voice_mhi_lcl.mutex);
 	if (voice_mhi_lcl.mhi_dev) {
-		md = &voice_mhi_lcl.mhi_dev->dev;
+		dma_dev = voice_mhi_get_dma_dev(voice_mhi_lcl.mhi_dev);
 	} else {
 		pr_err("%s: MHI device handle is NULL\n", __func__);
 		goto err;
@@ -363,10 +376,10 @@
 
 	phys_addr = voice_mhi_lcl.dev_info.phys_addr.base;
 	mem_size = voice_mhi_lcl.dev_info.iova_pcie.size;
-	if (md) {
-		iova = dma_map_resource(md->parent, phys_addr, mem_size,
+	if (dma_dev) {
+		iova = dma_map_resource(dma_dev, phys_addr, mem_size,
 					DMA_BIDIRECTIONAL, 0);
-		if (dma_mapping_error(md->parent, iova)) {
+		if (dma_mapping_error(dma_dev, iova)) {
 			pr_err("%s: dma_mapping_error\n", __func__);
 			goto err;
 		}
@@ -400,7 +413,8 @@
 	mutex_lock(&voice_mhi_lcl.mutex);
 	if (q6core_is_adsp_ready()) {
 		if (VOICE_MHI_STATE_CHECK(voice_mhi_lcl.voice_mhi_state,
-				VOICE_MHI_SDX_UP)) {
+				VOICE_MHI_SDX_UP) &&
+				voice_mhi_lcl.dev_info.iova_pcie.base) {
 			mutex_unlock(&voice_mhi_lcl.mutex);
 			voice_mhi_set_mailbox_memory_config();
 			return;
@@ -429,19 +443,23 @@
 static void voice_mhi_pcie_down_callback(struct mhi_device *voice_mhi_dev)
 {
 	dma_addr_t iova;
-	struct device *md = NULL;
+	uint32_t mem_size;
+	struct device *dma_dev = NULL;
 
 	mutex_lock(&voice_mhi_lcl.mutex);
 
 	if (voice_mhi_lcl.mhi_dev)
-		md = &voice_mhi_lcl.mhi_dev->dev;
+		dma_dev = voice_mhi_get_dma_dev(voice_mhi_lcl.mhi_dev);
 
 	VOICE_MHI_STATE_RESET(voice_mhi_lcl.voice_mhi_state, VOICE_MHI_SDX_UP);
 	iova = voice_mhi_lcl.dev_info.iova_pcie.base;
-
-	if (md)
-		dma_unmap_resource(md->parent, iova, PAGE_SIZE,
+	mem_size = voice_mhi_lcl.dev_info.iova_pcie.size;
+
+	if (dma_dev && iova && !dma_mapping_error(dma_dev, iova) && mem_size) {
+		dma_unmap_resource(dma_dev, iova, mem_size,
 				   DMA_BIDIRECTIONAL, 0);
+		voice_mhi_lcl.dev_info.iova_pcie.base = 0;
+	}
 
 	voice_mhi_lcl.mhi_dev = NULL;
 	voice_mhi_lcl.vote_count = 0;
```

（可选诊断增强，便于单次抓包把 `voc_start_voice_call()` 失败点直接打到 `dmesg`：在 `asoc/msm-pcm-voice-v2.c:274` 捕获 `int voc_ret = voc_start_voice_call(session_id);` 并在 `voc_ret != 0` 时 `pr_err("msm_pcm_prepare: voc_start_voice_call(0x%x) failed: %d\n", session_id, voc_ret);`——不改变返回值语义以免引入额外副作用。）

---

## 五、上机验证步骤（交由协调线程执行）

### 步骤 1：不改镜像、不锁 LTE，直接验证 `boot47` hostless 补丁（优先级最高）
1. 在现有 `boot47` 上先启用上述**流式 `logcat -b all` + 流式 `dmesg -w`**（无需锁 LTE，因为 `call_type=NR5G` 已走 `voicemmode1-call`）。
2. 同时打开 `voice_mhi` / `q6voice` / `msm-pcm-voice-v2` 动态调试（如内核开启 `dynamic_debug`）：
   ```bash
   adb shell 'su -c "echo \"file voice_mhi.c +p\" > /sys/kernel/debug/dynamic_debug/control; echo \"file msm-pcm-voice-v2.c +p\" > /sys/kernel/debug/dynamic_debug/control"'
   ```
3. 拨测 `10000`，立刻在 `logcat-stream.txt` 与 `dmesg-stream.txt` 中核对：
   - **hostless 补丁通过判据**：看到 `AudioController: setParameters with: vsid=297816064;call_state=2;call_type=NR5G` → `adev_set_parameters` → `voice_start_usecase: enter usecase:voicemmode1-call` → **`voice_start_usecase: exit: status(0)`** 且无 `cannot start channel: Broken pipe`。
   - **同步定位 `cause 333` 根因**：查看开机完整 `dmesg`（非回卷截断）是否有 `voice_mhi_map_pcie_and_send: dma_mapping_error`，以及拨号瞬间 `dmesg-stream.txt` 中 `q6voice` / `apr_tx` / `apr_rx` 是否报 `MVM/CVS/CVP` 错误或 `voice_mhi_start` 错误。

### 步骤 2：如需单独锁 LTE 做 VoLTE vs VoNR 对照（修正 `mo-test3-lte` 报错）
- 离线反编译 `TeleService.apk`（`com/android/phone/x1.smali:4798-4856`）证实：`cmd phone set-allowed-network-types-for-users` 用 `Long.parseLong(arg, 2)` 按**二进制（base 2）**解析 `NETWORK_TYPES_BITMASK`，这正是 `mo-test3-lte` 传十进制 `524287` / `1048574` / `392191` 均报 `No valid NETWORK_TYPES_BITMASK` 的原因。
- 当前卡 0 掩码 `916479 = 0b11011111101111111111`（bit 19 为 NR）；去掉 NR 后的二进制值为 `1011111101111111111`（仅 LTE+LTE_CA 为 `1000001000000000000`）：
  ```bash
  # 去 NR（保留 LTE/WCDMA/GSM/CDMA 等）：
  adb shell cmd phone set-allowed-network-types-for-users -s 0 1011111101111111111
  # 验证后恢复原值（含 NR）：
  adb shell cmd phone set-allowed-network-types-for-users -s 0 11011111101111111111
  ```
  > 注：ColorOS 运营商策略或 `OplusNrModeUpdater` 是否会覆盖该 user reason 掩码尚未上机验证（未验证）。

### 步骤 3：合入 `voice_mhi.c` 补丁并验证 `q6_dlkm.ko`（若步骤 1 确认存在 `voice_mhi_map_pcie_and_send: dma_mapping_error`）
1. 将第四节 C 的补丁应用到 `/tmp/opencode/audio16-src/dsp/voice_mhi.c`，按 `boot47` 同款 `.cmd` / `Module.symvers` / `vermagic` 重建 `q6_dlkm.ko`，打包替换 boot ramdisk 中 `/lib/modules/5.15/q6_dlkm.ko`（按 `MODULE_LAYOUT.md`，`q6_dlkm.ko` 属 boot ramdisk 原生音频 DLKM，不放 vendor）。
2. 开机后验证：
   - `dmesg` 不再出现 `voice_mhi_map_pcie_and_send: dma_mapping_error` 或 `WARN_ON_ONCE(!dev->dma_mask)`；
   - 开启 `voice_mhi.c` `pr_debug` 可见 `dma_mapping_success iova:0x...` 且 `VSS_IPKTEXG_CMD_SET_MAILBOX_MEMORY_CONFIG`（`0x0001333B`）收到 ADSP `CMD_STATUS_SUCCESS`（`async_err == 0`）。
3. 再次执行步骤 1 的流式抓包拨测 `10000`：
   - 通过判据：`CALL_ALERTING → CALL_ACTIVE`，无 `call failure cause 333` / `IMS 401`，听筒可闻语音播报，挂断后 `voice_stop_usecase` 正常清理且普通媒体播放正常。
