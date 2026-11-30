# M6 Phase2 ICC/SS R2 实机结果（2026-11-30）

镜像：`candidate/phase2-icc-r2.img`
SHA256：`356faeb7297b68c9a83a8bd354ec0822ff537038808aad5dd34d90e26996be62`

设备日志：`../exp-boot1/device-logs/usbfix-msm-dwc3-phase2-icc-r2-20261130/`
主机日志：同目录 `host-adb.log`。

## 1. 结果摘要

| 检查 | 结果 | 级别 |
|---|---|---|
| 五个 qnoc provider 注册 | `1500000/16e0000/1620000/9100000/soc:interconnect@2` 全部 `Registered ICC provider` | CONFIRMED |
| init 计数探针 | `FX3P2: icc_providers_bound=5 of=5 qnoc_driver=1 apps_smmu_bound=1` | CONFIRMED |
| `No interconnects found` | 本镜像 **不出现**；M5c 基线在同阶段出现 | CONFIRMED |
| SMB5 live phandle | PDPHY `io-channels` 与 SMB5 provider 相等，`PDPHY-IIO-GATE result=PASS code=0` | CONFIRMED |
| SSPHY | `SSPHY-WAIT result=BOUND` | CONFIRMED |
| DWC3 | `Adding to iommu group 0`、`ssusb_driver_symlink=BOUND`、`udc=PRESENT`、`DWC3 BOUND` | CONFIRMED |
| Gadget / FFS | `gadget result=BOUND`、`write_descs rc=66`、`write_strings rc=26` | CONFIRMED |
| ADB 数据面 | 主机 `FX3ADB0001 device`；`adb shell echo hello` -> `hello` | CONFIRMED |
| 退出 / 取证 | `phase2-exit` -> kexec；`capture_ok=1`、`diagnostic_chain_ok=1`、回 stock `#155` | CONFIRMED |
| SMMU/IOMMU fault | 无 context fault、无 IOMMU fault、无 RPMh 地址错误、无 oops | CONFIRMED（日志范围） |
| ICC `of_icc_get` 路径 | 无 `invalid path`、无 `error finding src/dst node`、无 `Using default bus votes`；`No interconnects` 消失 | CONFIRMED（路径解析） |
| ICC `icc_set_bw` / RPMh TCS 实际提交 | 无 trace、无 debugfs 汇总，不能证明带宽值已下发 | UNKNOWN |
| SS 链路 | 主机 Bus 005 根 hub 为 480M，当前线缆/端口是 HS；未做 SS 训练 | UNKNOWN / 端口受限 |

## 2. 关键日志锚点

```
qnoc-kona 1500000.interconnect: Registered ICC provider
qnoc-kona 16e0000.interconnect: Registered ICC provider
qnoc-kona 1620000.interconnect: Registered ICC provider
qnoc-kona 9100000.interconnect: Registered ICC provider
qnoc-kona soc:interconnect@2: Registered ICC provider

FX3P2: icc_providers_bound=5 of=5 qnoc_driver=1 apps_smmu_bound=1
PDPHY-IIO-GATE result=PASS code=0 expected_channels=14
SSPHY-WAIT result=BOUND wait_limit_s=12

dwc3 a600000.ssusb: Adding to iommu group 0
DWC3-PROBE driver_registered=1 ssusb_driver_symlink=BOUND ... udc=PRESENT
dwc3 BOUND

FX3ADB: step=write_descs rc=66
FX3ADB: step=write_strings rc=26
FX3ADB: step=write_UDC rc=13
FX3ADB: step=verify_UDC rc=0
FX3ADB: gadget result=BOUND
FX3ADB: cnxn_version val=16777217
FX3ADB: open_host_id val=455188
FX3ADB: shell_cmd val=10
FX3ADB: window exit=requested
FX3ADB: window result=closed
```

对照 M5c 基线：

```
[   16.494394][    T1] msm-dwc3 a600000.ssusb: No interconnects found.
```

R2 中该行消失，说明 `usb-ddr` / `usb-ipa` / `ddr-usb` 三条 DT interconnect
已被 DWC3 consumer 解析，而不是继续走默认票值。

## 3. phandle 修复闭环

首候选 `dafa7e69` 的失败链：

1. 新增 6 个 base phandle（voter + 5 provider），base 最大 phandle 0x704 -> 0x70a。
2. bootloader 合并 stock DTBO 后 overlay 编号整体 +6：SMB5 provider 0x7ad -> 0x7b3。
3. PDPHY `io-channels` 仍引用 0x7ad，`PDPHY-IIO-GATE` 返回 code 3。
4. `USBPD-PDPHY SKIPPED` -> `SSPHY-LOAD skipped=pdphy_not_bound` -> DWC3 deferred。

R2 将新增 phandle 放入 base 空洞 `0x666..0x66b`，base max 保持 0x704。
本次实机 `PDPHY-IIO-GATE PASS code=0`、SMB5/PDPHY 均 bound，证明该因果链
成立。`PDPHY-IIO-GATE` 是完整 live-IIO 校验，不是被绕过。

## 4. ICC 覆盖与未闭环项

五 provider 的图闭包覆盖：

- `usb-ddr`: aggre1 `MASTER_USB3_0=46` -> mc_virt `EBI=512`
- `usb-ipa`: aggre1 `46` -> config_noc `IPA_CFG=529`
- `ddr-usb`: gem_noc `APPSS_PROC=2` -> config_noc `USB3_0=547`
- apps-SMMU: system_noc `MASTER_GEM_NOC_SNOC=53` -> config_noc `SLAVE_IMEM_CFG=528`

`No interconnects` 消失 + 无 lookup 错误，证明 DWC3 的三条 path 已被驱动拿到。
但 `dwc3_msm_interconnect_vote()` 在运行时才调用 `icc_set_bw()`；当前镜像没有
读取 `/sys/kernel/debug/interconnect/interconnect_summary`，也没有 RPMh/BCM
trace，因此“票值实际下发”仍是 UNKNOWN，不能仅凭绑定成功宣布 ICC 完成。

另外，qnoc-kona 的 `.sync_state` 只有 11 个 compatible 全部注册才清 init vote；
本镜像只注册 5 个，bootloader init vote 不会被清除。这是预期的局部图，不是故障。

## 5. SS 结论

`maximum-speed=super-speed`、SSPHY/供电/时钟/复位契约均保留，SSPHY 驱动已 bound；
但主机当前连接在 Bus 005（480M 根 hub，`5-1` 协商 480M/2.00）。stock 设备在同一
端口也只跑 HS。

**2026-11-30 更正（Opus 审计）**：Bus 005 和 Bus 006 是同一个 xHCI
`0000:c8:00.3` 的 USB2/USB3 两半，也就是同一个物理 USB-C 口；不是“换到另一个
SS 口”的问题，最可能是线缆为 USB2-only（或 stock USB 模式未走 SS）。更重要的
是，Phase2 ADB R2/R3/R4 的 init 写死了 configfs `max_speed=high-speed`，且 FFS
没有 SS 描述符，所以这些镜像即使接 USB3 线也只能跑 HS。

`FX3P2: udc_speed current=UNKNOWN maximum=super-speed state=not attached` 是在主机
连接前打印的，不能作为枚举速度证据。SS 控制实验应先用 stock + USB3 线确认主机
Bus 006 上出现 5000M，再用不写 `max_speed` 的 M5c configfs ACM 测试；详见
`../opus-project-plan-20261130/report.md`。

## 6. 结论

- **M6 ICC path CONFIRMED**：5/5 provider、三条 DWC3 path 解析、DWC3/ADB 全链通过。
- **M6 ICC vote UNKNOWN**：缺 debugfs/trace 证据。
- **M6 SS BLOCKED BY HOST PORT**：HS-only 端口，需换 SS 口后复测。
- 回退基线不变：S2/M4 `3aacacb2…`、ADB R2 `b182e2fb…`、M5c `48633892…`。

## 7. R3 更新（2026-11-30）

R3 只读仪表镜像 `2c75576b…` 已闭环 ICC 票值：`interconnect_summary` 中
usb-ddr 为 1,000,000/1,250,000、usb-ipa 0/2400、ddr-usb 0/40000、
apps-SMMU 0/1000（tag 3），均带 `a600000.ssusb` / `15000000.apps-smmu`
consumer 行。ICC core 投票 CONFIRMED；RPMh/BCM TCS 最后一级仍 UNKNOWN。
UDC 在当前 Bus 005 口为 `current=high-speed maximum=super-speed`；SS 仍
需要 10000M 主机口。详见 `../phase2-icc-r3-20261130/R3-ICC-VOTE-PASS.md`。
