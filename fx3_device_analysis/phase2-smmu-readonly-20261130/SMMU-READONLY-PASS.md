# SMMU 只读状态读出：bootloader SMR 被 mask test 覆盖（2026-11-30）

镜像：`candidate/phase2-smmu-readonly.img`
SHA256：`b9a60d25a3d8c45124410aee2c62dc33f9cc41f1ea6055a62892a13065b7ae75`
设备日志：`../exp-boot1/device-logs/usbfix-msm-dwc3-smmu-readonly-20261130/`

镜像只替换 `modules/arm_smmu.ko` 为 pinned 只读日志模块
`f601511c…`；kernel/DTB/cmdline/init/40 模块与 R3 字节一致。

## 1. 实机结果

- apps-SMMU probe 成功，DWC3 BOUND，UDC PRESENT，ADB `echo hello` 通过；
- runner `capture_ok=1`、`diagnostic_chain_ok=1`，回 stock；
- 无 SMMU/IOMMU fault、无 oops；
- SMMU 日志未截断：`dump_end ... budget_remaining=12596`。

## 2. bootloader 交接状态

```
FX3SMR: dump_begin groups=87 cbs=74 EXIDS=0 skip_init=1 sCR0=0x00e41c06
FX3SMR: idx=0 SMR=0x800004a0 S2CR=0x00000000 VALID=1 ID=0x04a0 MASK=0x0000 TYPE=0 CBNDX=0x00
FX3SMR: idx=1 SMR=0x800000c0 S2CR=0x00000001 VALID=1 ID=0x00c0 MASK=0x0000 TYPE=0 CBNDX=0x01
FX3SMR: idx=2 SMR=0x800004e0 S2CR=0x00000002 VALID=1 ID=0x04e0 MASK=0x0000 TYPE=0 CBNDX=0x02
FX3SMR: idx=3 SMR=0x800000e0 S2CR=0x00000003 VALID=1 ID=0x00e0 MASK=0x0000 TYPE=0 CBNDX=0x03
FX3SMR: idx=6 SMR=0x84020820 S2CR=0x00000005 VALID=1 ID=0x0820 MASK=0x0402 TYPE=0 CBNDX=0x05
FX3SMR: dump_end groups=87 cbs=74 valid=5 trans_valid=5 budget_remaining=12596
```

5 个有效 TRANS 映射，ID 分别为 `0x04a0/0x00c0/0x04e0/0x00e0/0x0820`，
CBNDX 为 0/1/2/3/5。`idx=0` 的 S2CR CBNDX=0，`TYPE=0`。

## 3. SMR mask test 覆盖

```
FX3SMRTEST: event=enter groups=87
FX3SMRTEST: event=select idx=0 SMR_BEFORE=0x800004a0
FX3SMRTEST: event=id_probe idx=0 WRITE=0x00007fff SMR_AFTER=0x00007fff
FX3SMRTEST: event=mask_probe idx=0 WRITE=0x7fff0000 SMR_AFTER=0x7fff0000
FX3SMRTEST: event=done idx=0 streamid_mask=0x7fff smr_mask_mask=0x7fff
```

**CONFIRMED：** baseline `arm_smmu_test_smr_masks()` 选择 idx0，先把
bootloader 的 `0x800004a0`（VALID=1，ID=0x4a0）写成 `0x7fff`，再写成
`0x7fff0000`（VALID=0）。bootloader 的 SID `0x4a0` 映射被破坏。

## 4. DWC3 分配与 attach

```
FX3SME: ev=alloc_match dev=a600000.ssusb SID=0x0000 MASK=0x0000 IDX=0 RET=0 CONFIG=1
FX3SME: ev=alloc_write dev=a600000.ssusb IDX=0 CBNDX=-1
        S2CR_PRE=0x00000000 S2CR_POST=0x00020300
FX3SME: ev=cb_alloc dev=a600000.ssusb CBNDX=0 STAGE=0 CBAR=1 START=0
FX3SME: ev=attach_write dev=a600000.ssusb IDX=0 CBNDX=0
        S2CR_PRE=0x00020300 S2CR_POST=0x00000300 TYPE=0
```

DWC3 SID0 使用 idx0/CBNDX0，正好复用 bootloader 原来给 SID0x4a0 的 idx0
和 CB0。`alloc_write` 先把 S2CR 从 0 写成 `0x20300`，attach 再写成
`0x300`。之后 DWC3/ADB 数据面正常，说明 USB 这条 SID0 翻译可用；但不能
证明原来 SID0x4a0 的 master 没被破坏。

## 5. 结论

- **CONFIRMED：skip-init 的结构风险是真实的，不是假设。** bootloader
  在 SMR0 有另一个有效 SID（0x4a0）；mask test 清掉它，DWC3 随后复用
  idx0/CB0。当前最小 USB 环境中该 master 未活动，所以没有 fault；多
  consumer/后续 UFS 等场景可能暴露。
- **CONFIRMED：DWC3 SID0 的 idx/cbndx = 0/0**，`S2CR_PRE/POST` 可见。
- **CONFIRMED：只读模块没有改变 baseline 写序列**；ADB/stock 正常。
- **HYPOTHESIS：** 被破坏的 SID0x4a0 对应哪个 master 未知；需要从 DT
  `iommus`/stream-id 映射或后续 consumer 反查。若该 master 在 UFS/
  display/GPU 路径上，后续 bring-up 可能受影响。
- 下一步：把 handoff-scan `6d00a28b` 作为单变量候选，目标是不让 mask
  test 覆盖 SMR0，并保留 bootloader 的 SID0x4a0；先做 A/B，不直接替换
  已验证的 S2 模块。

## 6. 产物

- `fx3smr.txt`：SMR/CB 行（从 capture 提取）
- `fx3sme.txt`：DWC3 SME/attach 行
- `fx3smrtest.txt`：mask test 行
- `host-adb.log`：主机 ADB 证据
- `ffs-validation.json`：capture/diagnostic chain 通过
