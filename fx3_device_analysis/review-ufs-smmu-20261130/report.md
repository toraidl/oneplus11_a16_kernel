# UFS clockfix 与 UFS/ADB/SMMU 压力评审

日期：2026-11-30。范围：离线复核现有报告、日志、DTB/DTBO 静态材料和驱动源码；未操作设备、未构建、未修改既有文件、未提交。新输出仅本目录。

## 结论摘要

- **CONFIRMED（时钟映射错误及修正集合与枚举恢复的因果）**：首轮 `core_clk_unipro` probe 失败 `-16`，日志同时报告 `gcc_usb30_sec_master_clk` stuck-off；旧 `0xb3` 在 5.15 GCC clock table 对应 `GCC_USB30_SEC_MASTER_CLK`，正与错误 clock name 对应。后续唯一镜像内容差异是两处 UFS `clocks` 属性，修正后 host/SCSI/block/LUN 枚举成功（`UFS-ENUM-PASS.md:9-16,35-63`；`dtb-diff.json:4-17`）。
- **HYPOTHESIS（`0xb3` 单项独立充分）**：本次把 host 上多个 clock ID 和 PHY `ref_aux_clk` 一并修正，尚无只改单个 `0xb3` 的 A/B；因此可确认 clock-ID 集合修复有效，不能断言只有 `0xb3` 是唯一阻塞项。
- **CONFIRMED（剩余 legacy bus/QoS 配置及运行错误）**：UFS host 节点仍携带 `qcom,msm-bus,*` 向量、legacy bus-vector names 和 PM-QoS group 字段，却无 5.15 驱动读取的 `qcom,ufs-bus-bw,*`、`interconnects`、`interconnect-names`。实机对应 `Bus name missing`、`failed to get ib/ab`、bus vote `-22`、`QoS groups undefined`。这不妨碍当前小规模枚举，但不构成总线带宽投票或持续 I/O 验收。
- **推荐顺序**：①用现有 clockfix 只读解析 metadata/super/AVB 与目标分区身份；②单独修复并验证 UFS bus/ICC 与 QoS，再进入有界并发 I/O；③最后集成 handoff+readonly SMMU 并做 UFS/ADB/ACM 压力。若仅问下一个候选“改动”，第①步不改镜像；下一项单变量代码/DT 变更应是 bus-vote/ICC，而不是 SMMU 组合。
- **关键边界**：SMMU combined PASS 已实测 handoff+readonly 的五个 pinned 项、DWC3 idx4/CB4 与 ADB（`COMBINED-PASS.md:9-45`），但该产物不是 UFS clockfix 镜像。现有 UFS 节点没有 `iommus`，不应把并发 UFS I/O 描述成已经确认的 SMMU consumer。

## 1. Clockfix 因果复核

### 1.1 证据链

| 观察 | 证据与等级 |
|---|---|
| 旧 `core_clk_unipro` specifier 是 `0xb3`；该值被 5.15 GCC clock table 解释为 `GCC_USB30_SEC_MASTER_CLK` | **CONFIRMED**：错误 ID/正确 ID 对照见 `phase2-ufs-clockfix-20261130/UFS-ENUM-PASS.md:18-33`；5.15 clock table 映射见 `ssphy-reg-contract-repair-20261129/source/reference/kernel/gcc-sm8250.c:4271-4278`。源码 SHA-256 `1dd16eff3a940d94c2540e0f2af3d6bec2f502b56b6c6824e3e0be00bfb5d28b`。 |
| 失败名与错映射一致 | **CONFIRMED（报告所载失败记录）**：失败为 `gcc_usb30_sec_master_clk: status stuck at 'off'`，随后的 `core_clk_unipro prepare enable failed, -16` 和 host probe `-16`，见 `UFS-ENUM-PASS.md:9-16`。首轮原始失败日志未列在本次指定目录，故这里引用已留存的阶段报告，而非声称重新解析了首轮原始 kmsg。 |
| 唯一镜像层差异是两处 DTB clocks 属性 | **CONFIRMED**：`dtb-diff.json:4-17` 只列 `/soc/ufshc@1d84000/clocks` 与 `/soc/ufsphy_mem@1d87000/clocks`。JSON SHA-256 `0d79f4ff38c0179dddfcde4698a52c5d426a412f43605f88b227d0e4635d7004`。 |
| 修正后存储路径可枚举 | **CONFIRMED（枚举范围）**：`ufs-probe.txt:23-71` 显示 `scsi host0`、126 GB `[sda]`、`sda1..sda11` 和 `sdb..sdf`；完整文件 SHA-256 `5a077ef30bf50ccaeb44905da7dba966ac42470ab747af024affffd9b9158ebb`。镜像 SHA-256 `c501ac046fc191f35dcc15865d1530641ce478cf20bbbf62e3c14e34a9c9cd25`。 |

`0xb3` 与错误 clock 名称有直接对应，且同一修正组之后 probe 跨过原失败点并枚举。足以认定“旧 GCC clock ID 集合不匹配”是当前阻塞因果；但多个时钟 specifier 与 PHY ref clock 在同一候选内同时变化，单独 `0xb3` 的充分性仍为 **HYPOTHESIS**。

### 1.2 Clock/supply/ICC 静态扫描

扫描依据：打包基座解包 DTS `fx3_device_analysis/boot-unpack/boot-dtb.dts`，UFS/PHY 节点见 `:3632-3669`；clockfix 属性差分见上表；stock DTBO 合成 DTS `fx3_device_analysis/ssphy-reg-contract-repair-20261129/source/dt/candidate-base-plus-stock-dtbo-effective.dts:6118-6159`。后者 SHA-256 `32eeb2ce81ea687bb6503126e257d2b7357cd854851c068af5d7e27a6a4ffef9`。它是已有 base+stock-DTBO 静态材料，不是本次 combined image 的 live-DT 回读。

| 节点/属性 | 静态发现 | 判定 |
|---|---|---|
| `/soc/ufshc@1d84000/clocks` | Clockfix 将 9 项依次设为 GCC AXI `0xa2`、AGGRE `0x06`、AHB `0xa1`、UNIPRO `0xab`、ICE `0xa4`、RPMH CXO `(0x15,0)`、TX `0xaa`、RX0 `0xa8`、RX1 `0xa9`。 | **CONFIRMED** 已改正本次发现的 4.19 GCC clock IDs。对应新 DTS 字节见 `dtb-diff.json:6-10`。 |
| `/soc/ufsphy_mem@1d87000/clocks` | `ref_clk_src=(RPMH CXO 0x15,0)`；`ref_aux_clk` 从旧 `0xad` 改为 5.15 PHY_AUX `0xa6`。 | **CONFIRMED** clockfix 覆盖；见 `dtb-diff.json:12-15`。 |
| Host `qcom,msm-bus,*` | 仍有 `qcom,msm-bus,name="ufshc_mem"`、`num-cases=26`、`num-paths=2`、`vectors-KBps`，含 legacy endpoint 编号 `0x7b/0x200`、`0x01/0x2f5`；另有旧 `qcom,bus-vector-names`。见 base DTS `:3655-3659` 及有效合成 DTS `:6130-6134`。 | **CONFIRMED** 旧 bus-scale 数据仍在。相对 5.15 UFS driver 的 ICC/qcom UFS bus schema，不应将这些旧 endpoint 数字当成有效 5.15 ICC path。 |
| Host ICC / `qcom,ufs-bus-bw,*` | UFS 节点没有 `interconnects`、`interconnect-names`、`qcom,ufs-bus-bw:name/num-cases/num-paths/vectors-KBps`。5.15 donor DTS 示例具备两条 named ICC path 和新 bus table，见 `ssphy-reg-contract-repair-20261129/source/reference/devicetree/kona.dtsi:1911-1918`。5.15 driver 按 `qcom,ufs-bus-bw,*` 解析数据，再 `of_icc_get("ufs-ddr"/"cpu-ufs")`，见 `ufs-firststage-20261130/kernel/drivers/scsi/ufs/ufs-qcom.c:2053-2084,2141-2165`。 | **CONFIRMED** custom effective UFS 节点缺 5.15 bus table/path。源码 SHA-256 `a7fce0eb3e529ee99eac4a46c15d2da205d1ff351cc2a1ccb72100c2199c0596`。**HYPOTHESIS** 实机性能影响幅度；错误日志本身已确认投票路径失败。 |
| Host PM-QoS | `qcom,pm-qos-cpu-groups=<0x0f 0xf0>`、latency `<0x2c 0x2c>`、default cpu `<0>`；base DTS `:3660-3662`，effective `:6135-6137`。 | **CONFIRMED** legacy QoS 字段仍在；实机 `QoS groups undefined` 见 `ufs-probe.txt:21-22`。先查 5.15 parser 期待值，避免把 4.19 CPU group mask 原样沿用。 |
| Supplies | base DTB 两节点均无 supply properties 且 status=disabled（`dtb-ufs-static-facts.json`）；stock DTBO overlay 为 UFS PHY `vdda-phy/pll`，host `vdd-hba/vcc/vccq/vccq2` 等（effective DTS `:6115-6159`）。实机提示缺 `vdd-hba-max-microamp` 和 `qcom,vccq-shutdown-supply`，`ufs-probe.txt:13,90`。 | **CONFIRMED** base + stock DTBO 提供核心 rail phandle，现有日志也证明 host/PHY 已推进到枚举；**UNKNOWN** 仅凭 DT 是否存在仍缺项的 max-current / shutdown-supply 会造成什么运行限制。供应属性不是 GCC clock ID；现有证据未显示供应 phandle 数字为 4.19 编号。 |
| Reset（邻接发现） | Host base DTS `resets=<0x16 0x21>` / `reset-names="core_reset"`，`:3666-3667`；实机 `Failed to get reset control -2`、`reset control not set`，`ufs-probe.txt:14,24`。 | **CONFIRMED** reset-control 未取得；**UNKNOWN** 是旧 reset ID、provider/consumer 名称不符还是 stock overlay 未提供。与 bus/QoS 分开追踪，不归为 clockfix 已解决项。 |
| UFS IOMMU 归属 | base UFS host `:3643-3669` 及 base+stock-DTBO effective host `:6118-6159` 均没有 `iommus` 属性。 | **CONFIRMED（静态 DTS）** 当前可见配置未把 UFS host 注册为 Linux IOMMU consumer。**UNKNOWN** 是否另有启动时运行态变体；须在测试 boot 核对 live DT / fwspec / iommu group。不能假定 UFS 映射到 pinned CB。 |

在 first-stage base DTB 中 UFS/PHY `status="disabled"`，见 `fx3_device_analysis/phase2-ufs-firststage-20261130/candidate/evidence/dtb-ufs-static-facts.json` 及 `boot-dtb.dts:3632-3669`；实际枚举说明设备启动环境叠加/使用了可用运行态配置，但本报告不把 base-only 状态当成 live DT。clockfix 镜像仅改两属性，未修 bus/QoS、reset 或供应属性。

## 2. 枚举后下一步排序

1. **metadata/super/AVB 只读识别与挂载路径审查（建议下一轮功能目标，复用现有镜像）**。先将 `sda*` 分区号映射到 metadata/super/vbmeta/AVB 身份；以只读方式解析 metadata 与 super 元数据，验证 vbmeta/分区链，确认目标 first-stage mount 路径。不要写 super/metadata/vbmeta，也不要直接 `switch_root`。当前 PASS 只覆盖 SCSI/block 枚举，不含挂载，`UFS-ENUM-PASS.md:47-84`。这一步不改变镜像，最利于判断储存后续路径是否可走。
2. **UFS bus-vote/ICC + QoS 单独修正，再做有界 I/O**。这是下一项镜像/DT 单变量变更。已知 5.15 driver 读取新 `qcom,ufs-bus-bw,*`，需要 `ufs-ddr`、`cpu-ufs` ICC path；有效 donor 只用于 schema/拓扑参照，不可直接照搬未确认的 phandle。保持 clockfix、模块、SMMU handoff 不变；先以日志确认 bus table/path 初始化和 `icc_set_bw` 成功、QoS groups 已识别。然后才扩大有界并发 I/O。当前日志多次 `-22`，所以不是可忽略的纯噪声（`ufs-probe.txt:15-22,72-92`）。
3. **UFS + SMMU handoff/readonly 组合压力**。等前两步有结果后再集成，至少组合后先过 pinned-map、mask-test、DWC3 attach 门槛。handoff review 已指出 pinned domain 初始化失败时 `out_clear_smmu` 可能释放 `context_map` reservation（`review-smmu-handoff-20261130/review.md:8-12,53-59`），且 UFS 目前没有可确认的 IOMMU attach。SMMU combined 单 boot PASS 不能代替 UFS consumer 验收。

排序理由：当前立刻可完成且不扩大变量的是只读 storage format/mapping 识别；进入真正高并发读写前应先清掉已确认的 bus vote 错误。SMMU 组合最可能同时引入 pinned-CB ownership、domain init/detach 与 UFS 路径归属等未知，不适合作为枚举后的第一个变量。

## 3. UFS + ADB/ACM + SMMU handoff 压力门槛

附表 `stress-matrix.tsv` 是建议执行顺序，尚未执行。压力镜像应以同一 clockfix、同一 UFS modules/init 和已审计 handoff+readonly 模块构成，并记录整镜像/DTB/modules 哈希；当前输入里没有这样的已验证组合候选。COMBINED-PASS 的实际哈希为 `8f1f47a89ab639ac361a85042ef6fff2d16f814be965687f4958d470a47b6cb5`，只证明 SMMU handoff+readonly/ADB/DWC3（`COMBINED-PASS.md:3-5,24-45`），不包含 UFS。

进入压力前同一启动必须通过：

- handoff 五个项为 idx `0/1/2/3/6`、CB `0/1/2/3/5`，`valid=5 cb_handoff=5 unpinned=0 bad_trans_cb=0`；mask-test 选 idx4，post-test SMR0 `0x800004a0` 仍 valid+pinned。可参照 `COMBINED-PASS.md:9-22`。
- DWC3 SID0 使用 idx4/CB4，S2CR 前后变化可解释，ADB echo 和 ACM 双向校验通过；不得覆盖/复用 pinned entries。已知 DWC3/ADB 参考见 `COMBINED-PASS.md:24-36`。
- 读取并记录 UFS live DT、fwspec、iommu group/device link、SMMU SME allocation 日志。若 UFS 没有 fwspec/group，记录“UFS 无 Linux IOMMU consumer”，只做“UFS I/O 与 DWC3 SMMU 并发压力”结论，不得宣称 UFS 使用 pinned CB。
- 用户数据不做破坏性写入。读测试上限建议每 boot 64 MiB；写测试仅对已识别、明确允许写入的 disposable scratch filesystem 做总量不超过 64 MiB 的临时文件写入、sync、读回 hash、删除。不得向 raw metadata/super/vbmeta/userdata 或 reserve 分区写入。若无已批准 scratch 目标，跳过写 lane 并将结果标为读压；不可猜分区。

出现数据校验不一致、UFS I/O error/timeout、SMMU context/global fault、pinned-map/SMR 改变、ADB/ACM 失联、USB resume/重连失败、PS_HOLD/reset/oops、或 raw capture 截断，均 **STOP** 当前轮；保留该启动原始证据、镜像身份及 STOP 标记，不自动重试、不在异常后继续写入。三次冷启动是总数 3 boot，任何一次 gate 失败即停止剩余 boot。

## 4. 证据索引与哈希

- Clockfix 报告：`fx3_device_analysis/phase2-ufs-clockfix-20261130/UFS-ENUM-PASS.md:9-16,18-45,47-85`。
- Clock diff：`fx3_device_analysis/phase2-ufs-clockfix-20261130/candidate/dtb-diff.json:1-18`；SHA-256 `0d79f4ff38c0179dddfcde4698a52c5d426a412f43605f88b227d0e4635d7004`。
- Clockfix 镜像：`.../candidate/phase2-ufs-clockfix.img`；SHA-256 `c501ac046fc191f35dcc15865d1530641ce478cf20bbbf62e3c14e34a9c9cd25`。clockfix DTB SHA-256 `76686b73d53d0820764db9fabea657c5cf82be22fa9be2ab33d65176d200a07b`。
- UFS `ufs-probe.txt:13-28,34-71,72-92`；SHA-256 `5a077ef30bf50ccaeb44905da7dba966ac42470ab747af024affffd9b9158ebb`。完整 `test.log` SHA-256 `573575735e8f5018820a5b2b44f46f633d50e618bfd7673ba0df020dc0bb1e59`。
- Base DT node：`fx3_device_analysis/boot-unpack/boot-dtb.dts:3632-3669`；SHA-256 `9a1c2c448c1f969f2c13f4b5cdcd54f2df77cada243e259e5b2d9ba029b6674c`。
- Base + stock DTBO UFS node：`fx3_device_analysis/ssphy-reg-contract-repair-20261129/source/dt/candidate-base-plus-stock-dtbo-effective.dts:6118-6159`；SHA-256 `32eeb2ce81ea687bb6503126e257d2b7357cd854851c068af5d7e27a6a4ffef9`。
- 5.15 UFS ICC parser: `fx3_device_analysis/ufs-firststage-20261130/kernel/drivers/scsi/ufs/ufs-qcom.c:2053-2084,2141-2165`；SHA-256 `a7fce0eb3e529ee99eac4a46c15d2da205d1ff351cc2a1ccb72100c2199c0596`。
- SMMU combined PASS：`fx3_device_analysis/phase2-smmu-handoff-readonly-20261130/COMBINED-PASS.md:9-45`；SHA-256 `3b7f1cacb9dbb291fbec2d149741f614d6f86318d606ee1af9e5d09d92a53668`。
- SMMU review 风险：`fx3_device_analysis/review-smmu-handoff-20261130/review.md:8-12,53-83`；SHA-256 `51f2b9caec2bd3aa59e2c56683a9cdb9c937dc6d14effe25e5547461c22d9814`。

## 5. 约 200 字总结

**CONFIRMED**：时钟 ID 集合从旧编号修正后，UFS host、SCSI 与多 LUN 成功枚举；旧 `0xb3` 被 5.15 GCC 映射为 USB30_SEC master，和失败日志中的 stuck-off 一致。**HYPOTHESIS**：单独 `0xb3` 是否充分，因为本轮同时改了多个 clock specifier。节点仍有 legacy msm-bus/PM-QoS 字段，缺 5.15 UFS bus/ICC 描述，实机 bus vote 多次 `-22`；供电核心 phandle 存在，但 reset-control、max-current 等仍有警告。建议先只读识别 metadata/super/AVB，再单独修 bus/QoS，最后才组合 SMMU handoff。压力阶段先盘点 UFS fwspec；当前 DTS 无 `iommus`，不得推断 UFS 使用 pinned CB。矩阵含并发有界 I/O、ADB/ACM、detach/runtime PM 和三次冷启动，异常立即停并封存原始证据。
