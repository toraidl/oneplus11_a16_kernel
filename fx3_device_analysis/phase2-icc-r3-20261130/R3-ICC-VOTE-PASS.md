# M6 R3：ICC 票值与 UDC 速度实机结果（2026-11-30）

镜像：`candidate/phase2-icc-r3.img`
SHA256：`2c75576bd04ee6a01111e95005c320bb05aae6dc3a827b608ba2fc0c0a58967e`

设备日志：`../exp-boot1/device-logs/usbfix-msm-dwc3-phase2-icc-r3-20261130/`
主机日志：同目录 `host-adb.log`；ICC 摘要：同目录 `icc-summary.txt`。

R3 只替换 initramfs 的 `/init`；kernel、DTB、cmdline、41 个模块与 R2 字节一致。

## 1. 实机结果

```
FX3ICC: dump mode=full bytes=9591 total_lines=139
FX3P2: icc_providers_bound=5 of=5 qnoc_driver=1 apps_smmu_bound=1
PDPHY-IIO-GATE result=PASS code=0 expected_channels=14
SSPHY-WAIT result=BOUND wait_limit_s=12
FX3P2: udc_speed_after current=high-speed maximum=super-speed state=default

ADB: step=write_descs rc=66
ADB: step=write_strings rc=26
ADB: step=write_UDC rc=13
ADB: step=verify_UDC rc=0
ADB: gadget result=BOUND
ADB: cnxn_version val=16777217
ADB: open_host_id val=460301
ADB: shell_cmd val=10
ADB: window exit=requested
ADB: window result=closed
```

主机：`FX3ADB0001 device`、`adb shell echo hello` -> `hello`、`phase2-exit` 后 kexec；
runner `capture_ok=1`、`diagnostic_chain_ok=1`，回 stock `#155`。

## 2. ICC 路径票值（interconnect core，CONFIRMED）

`interconnect_summary` 是 `drivers/interconnect/core.c` 的聚合视图：节点行是
节点聚合值，缩进行是每个 consumer 的 request（`avg_bw/peak_bw`，仅在
`r->enabled` 时显示）。R3 中所有 request 均来自 `a600000.ssusb` 或
`15000000.apps-smmu`，不是默认占位值。

### 2.1 usb-ddr（aggre1 MASTER_USB3_0 -> mc_virt EBI）

```
xm_usb3_0                                       1000000      1250000
  a600000.ssusb                          0            0         2400
  a600000.ssusb                          0      1000000      1250000
qns_a1noc_snoc                                  1000000      1250000
qnm_aggre1_noc                                  1000000      1250000
qns_gemnoc_sf                                   1000000      1250000
qnm_snoc_sf                                     1000000      1250000
qns_llcc                                        1000000      1250000
llcc_mc                                         1000000      1250000
ebi                                             1000000      1250000
  a600000.ssusb                          0      1000000      1250000
```

### 2.2 usb-ipa（aggre1 MASTER_USB3_0 -> config IPA_CFG）

```
qhs_ipa                                               0         2400
  a600000.ssusb                          0            0         2400
```

同一 `xm_usb3_0` 上的 `0/2400` request 与 `qnm_snoc_cnoc`、`qnm_gemnoc`、
`qns_cnoc` 的 IPA 段一致；`1000000/1250000` request 属于 usb-ddr。

### 2.3 ddr-usb（gem_noc APPSS_PROC -> config USB3_0）

```
qhs_usb3_0                                            0        40000
  a600000.ssusb                          0            0        40000
qnm_gemnoc                                            0        40000
qns_gem_noc_snoc                                      0        40000
qns_cnoc                                              0        40000
acm_apps                                              0        40000
  a600000.ssusb                          0            0        40000
```

### 2.4 apps-SMMU（system_noc GEM_NOC_SNOC -> config IMEM_CFG）

```
qhs_imem_cfg                                          0         1000
  15000000.apps-smmu                     3            0         1000
qnm_gemnoc                                            0        40000
  15000000.apps-smmu                     3            0         1000
qns_cnoc                                              0        40000
  15000000.apps-smmu                     3            0         1000
```

`apps-smmu` 的 tag=3 为 active-only 路径，avg=0/peak=1000，符合
`qcom,active-only` 语义；不是零票。

## 3. 结论与边界

- **CONFIRMED：DWC3 的四条 ICC 路径均已在 interconnect core 收到非零票值**：
  usb-ddr 1,000,000/1,250,000、usb-ipa 0/2400、ddr-usb 0/40000、
  apps-SMMU 0/1000（tag 3）。
- **CONFIRMED：`icc_set_bw()` 实际改写了 consumer request**；不是仅
  `of_icc_get()` 成功或 `No interconnects` 消失。
- **CONFIRMED：UDC 在当前主机口协商为 high-speed，`maximum=super-speed`**。
  `state=default` 是采样停止条件（speed 已可读）导致的瞬时状态，随后 ADB
  configured 并完成数据面。
- **UNKNOWN：RPMh/BCM TCS 的最后一级硬件提交值**。本次只读
  `interconnect_summary`，没有 RPMh TCS 或 BCM voter trace；`qnoc` provider
  `set()` 已无错误执行，但不能把 core 聚合值直接等同于硬件 TCS。
- **2026-11-30 更正（Opus 审计）**：sync_state 之前，keepalive BCM
  MC0/SH0/SN0/CN0 会被无条件投 16000，DWC3/apps-SMMU 在这些 BCM 上的票在
  硬件层被掩盖；只有 SN7/SN11/SH4 不是 keepalive。因此本报告的 core 层
  结论仍成立，但不能表述为“USB 带宽已由 5.15 控制”。
- **SS 仍未验证**：主机 Bus 005 根 hub 为 480M，`current=high-speed` 是该链路
  的正确结果。**Bus 005 和 Bus 006 是同一个物理 USB-C 口**（同一 xHCI
  `0000:c8:00.3`），并不是换到另一个 SS 口；更可能是线缆为 USB2-only。且
  R2/R3/R4 ADB init 写死 `max_speed=high-speed` 且 FFS 无 SS 描述符，不能用于
  SS 测试；SS 应先用 stock + USB3 线确认 Bus 006 5000M，再用未写
  `max_speed` 的 M5c ACM 测试。

## 4. 备注

`qnm_snoc_cnoc` 的 40000 峰值和 `qhs_usb3_0` 的 40000 峰值来自 ddr-usb
路径；`qnm_gemnoc`/`qns_cnoc` 的聚合峰值取 40000 是 max 聚合，不是
DWC3 的 usb-ddr 平均票值。读取时需按节点/consumer 行区分，不能只看节点
聚合值。
