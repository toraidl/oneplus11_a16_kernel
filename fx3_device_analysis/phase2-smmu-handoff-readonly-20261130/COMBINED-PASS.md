# Handoff+readonly 组合镜像：SMR0 保留、DWC3 idx4/CB4（2026-11-30）

镜像：`candidate/phase2-smmu-handoff-readonly.img`
SHA256：`8f1f47a89ab639ac361a85042ef6fff2d16f814be965687f4958d470a47b6cb5`
设备日志：`../exp-boot1/device-logs/usbfix-msm-dwc3-smmu-handoff-readonly-20261130/`

## 1. 实机关键证据

```
handoff-scan idx=0 ... id=0x4a0 ... cb=0 pinned=1
handoff-scan idx=1 ... id=0xc0 ... cb=1 pinned=1
handoff-scan idx=2 ... id=0x4e0 ... cb=2 pinned=1
handoff-scan idx=3 ... id=0xe0 ... cb=3 pinned=1
handoff-scan idx=6 ... id=0x820 mask=0x402 cb=5 pinned=1
handoff-scan summary valid=5 cb_handoff=5 unpinned=0 bad_trans_cb=0

FX3SMRTEST: event=select idx=4 SMR_BEFORE=0x00000000
FX3SMRTEST: event=id_probe idx=4 WRITE=0x00007fff SMR_AFTER=0x00007fff
FX3SMRTEST: event=mask_probe idx=4 WRITE=0x7fff0000 SMR_AFTER=0x7fff0000
FX3SMRTEST: event=post_test idx=0 SMR=0x800004a0 S2CR=0x00000000
             VALID=1 ID=0x04a0 MASK=0x0000 TYPE=0 CBNDX=0x00 PINNED=1
FX3SMRTEST: event=post_test_done entries=5

FX3SME: ev=alloc_match dev=a600000.ssusb SID=0x0000 MASK=0x0000 IDX=4 RET=4
FX3SME: ev=alloc_write dev=a600000.ssusb IDX=4 CBNDX=-1
        S2CR_PRE=0x00000000 S2CR_POST=0x00020300
FX3SME: ev=cb_alloc dev=a600000.ssusb CBNDX=4 STAGE=0 CBAR=1 START=0
FX3SME: ev=attach_write dev=a600000.ssusb IDX=4 CBNDX=4
        S2CR_PRE=0x00020300 S2CR_POST=0x00000304 TYPE=0
```

- mask test 选择 **idx4**，不再覆盖 idx0/SID0x4a0；
- post-test 五个 pinned 项仍全部 `VALID=1 PINNED=1`，SMR0=`0x800004a0`；
- DWC3 SID0 分配 **idx4/CBNDX4**，attach S2CR `0x20300 -> 0x304`；
- ADB `echo hello` 正常；runner `capture_ok=1`、`diagnostic_chain_ok=1`，回 stock；
- 无 apps-SMMU context/global fault、无 oops（日志中的 `oops@...` 是 pstore 配置行，不是崩溃）。

## 2. 结论

- **CONFIRMED**：handoff pin 保留 bootloader 的 SID0x4a0 mapping；
- **CONFIRMED**：mask test 改选 idx4，SMR0 post-test 仍有效；
- **CONFIRMED**：DWC3 SID0 实际使用 idx4/CB4，ADB 功能正常；
- **HYPOTHESIS/UNKNOWN**：pinned CB 的多 consumer 共享、detach/runtime PM、pinned domain 初始化失败路径（评审指出 `out_clear_smmu` 可能清 `context_map`）仍需压力验证。

这是 SMMU 结构风险的最终 A/B 证据，但仍不能直接替换 S2 基线，需完成评审矩阵中的并发/detach/runtime-PM/三次冷启动测试。

## 3. 产物

- `fx3smr-post.txt`：post-test SMR 行
- `fx3smrtest.txt`：mask test 行
- `fx3sme.txt`：DWC3 分配/attach 行
- `host-adb.log`、`ffs-validation.json`
