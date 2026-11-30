# M5c：ACM 双向数据通过（2026-11-30）

镜像：`m5_acm120/m5-acm120.img`，SHA256
`4863389271b18f4e8813741b79cde790088a458c50e28ad2ad398885e0cb66d3`。
仅相对 M5 120 修改一处：`M5_SYS_poll 7`（x86_64 poll）改为
`M5_SYS_ppoll 73`，并使用 `struct timespec {1,0}`；其余 SMMU/DT/pullup 不变。

## Opus 5.5 根因

`M5_SYS_poll 7` 在 arm64 上不是 poll，而是 fsetxattr。echo 子进程在 USB
配置完成前约 0.5 s 就退出，`ttyGS0` 最后一次关闭，`gserial_connect` 看到
打开计数为 0，`ep1out` 没有请求，主机的 bulk OUT 一直 NAK。与 host tty、
DWC3 DMA、SMMU 都无关。Opus 报告：
`fx3_device_analysis/opus-m5-acm-20261130/analysis.md`。

## 实机结果

设备端 capture：

```
FX3DIAG: ACM-ECHO child=exit rx=13 tx=20 errors=0
FX3DIAG: ACM-ECHO bytes=13 tx=20 wait_s=120
FX3DIAG: ACM-IOMMU phase=end dmesg_bytes=131008 faults=0 smmu_lines=116 \
         anchor_group0=1 anchor_dwc3_domain_missing=1 smmu_bound=1
FX3DIAG: ACM-ECHO verdict=ECHO-DATA-SEEN rx=13 tx=20 errors=0 fault_delta=0
GADGET result=BOUND
```

主机 tty 探针（`/dev/ttyACM0`，0666）：

```
status=pass reason=echo_match
sent=FX3-ACM-PING
received=FX3ACM:FX3-ACM-PING
gadget_after_s=45.257 read_s=0.002
```

## 结论

- **M5 ACM 双向数据 CONFIRMED**：host TX 到达 `ttyGS0`，设备 echo 回到主机。
- **ACM bulk DMA 走当前 apps-SMMU 路径成功**，`faults=0`；skip-init 的
  SMR0 没有阻塞这条 ACM bulk 路径。
- handoff-SMR 变体不再是 ACM 的必要条件，推迟到多 consumer/M6。
- runner 的 `final=timeout` 是 120 s 窗口 + FFS reader 使 post snapshot
  超时；`capture_ok=1`、`diagnostic_chain_verified=1`，设备已回 stock。

## 下一步

- Phase2 ADB 候选：`phase2-adb-20261130/adb_r1/phase2-adb.img`
  （`77bba92b…`，f_fs 内建 + 极简 userspace ADB server，83/83 审计）。
- Phase2 ICC/SS 候选：`phase2-ss-icc-20261130/phase2-icc.img`
  （`dafa7e69…`，qnoc-kona provider 闭包，SS/ICC）。
- 设备串行：先跑 Phase2 ADB（host `adb` + 60 s 窗口 + ACM 回退），再 M6 ICC/SS。
