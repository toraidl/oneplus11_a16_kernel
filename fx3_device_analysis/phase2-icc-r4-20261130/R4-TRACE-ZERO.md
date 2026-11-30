# R4 trace 为空：根因与时序（2026-11-30）

镜像：`3f7e1d6f03b044953a1607793030dd6e1c20ddabaec586cdf38911841e879b76`
设备日志：`../exp-boot1/device-logs/usbfix-msm-dwc3-phase2-icc-r4-20261130/`

## 1. 实机结果

```
[19.517] FX3TRACE: start rc=0 root=/sys/kernel/tracing
         buffer_rc=0 clear_rc=0 on_rc=0
         ev_icc_set_bw=0 ev_icc_set_bw_end=0 ev_bcm_voter_commit=0
         ev_rpmh_send_msg=0 ev_rpmh_tx_done=0
[24.258] FX3TRACE: lines=0 bytes=0 total_bytes=503
```

五个 event enable 都成功，但 trace 文件只有 503 B 表头，没有任何事件。
同一次启动的其他锚点：

- qnoc provider 注册：15.802–15.804 s
- apps-SMMU `probe_success_exit`：15.810 s
- DWC3 `exited from low power mode`：16.497 s
- `write_UDC`：19.581 s
- R4 的 trace start：19.517 s

## 2. 根因

`fx3_trace_start()` 在 R4 init 中被放在 `adb_setup_gadget()` 内、`write_UDC`
紧邻前一行；此时 apps-SMMU 和 DWC3 的 ICC 投票已经完成。`write_UDC` 只
建立 gadget 连接，不重新调用 `icc_set_bw()`；因此 trace 窗口内没有任何
相关事件。R4 的空 trace **不能**解释为“RPMh/TCS 没有提交”。

## 3. 不能从 R4 得出的结论

- 不能说 DWC3/apps-SMMU 的票没有下发到 BCM/RPMh。
- 不能用 `bcm_voter_commit` 判断每个 BCM 的值：`qcom_icc_bcm_log()` 虽然
  循环 count 次，但每次都把同一个 `cmd`（第 0 条）传给 tracepoint。
- 不能期待 WAKE/SLEEP 的 `rpmh_send_msg`：`lpm_levels.sleep_disabled=1`
  下 WAKE/SLEEP 只进缓存；trace 只应看到 AMC。

## 4. R4′（下一步）

只改 init：把 `fx3_trace_start()` 移到 `icc-rpmh.ko` 之后、
`qnoc-qos.ko`/`qnoc-kona.ko` 之前；dump 时同时读
`/sys/kernel/debug/cmd-db` 用于 BCM 地址映射。kernel/DTB/模块保持 R3
字节一致。

预期锚点：

- `icc_set_bw`：`a600000.ssusb` 三条 NOMINAL 请求 + `15000000.apps-smmu`
  的 0/1000（tag 3）。
- keepalive BCM AMC data：`0x2FA03E80`（x=y=16000）；每个 VCD 最后一条带
  commit 位为 `0x6FA03E80`。
- `rpmh_send_msg` 只出现 AMC；每个 AMC 请求应有 `rpmh_tx_done`。
- 无 `Error sending AMC RPMH requests`。

若 R4′ 仍为空：先查 trace root/窗口和 `events/*/enable`，不要改内核。
