# SMMU handoff A/B 实机结果（2026-11-30）

镜像：`candidate/phase2-smmu-handoff-ab.img`
SHA256：`7662684e426c7c8eaafd222a4849c64d11324d7bd96280ffd41e29b68de42063`
设备日志：`../exp-boot1/device-logs/usbfix-msm-dwc3-smmu-handoff-ab-20261130/`

镜像只替换 R3 的 `modules/arm_smmu.ko` 为 handoff 模块 `6d00a28b…`；
kernel/DTB/cmdline/init/其余 40 模块字节一致。

## 1. 实机结果

```
handoff-scan idx=0 smr=0x800004a0 s2cr=0x00000000 id=0x4a0 mask=0x0 type=0 cb=0 pinned=1
handoff-scan idx=1 smr=0x800000c0 s2cr=0x00000001 id=0xc0 mask=0x0 type=0 cb=1 pinned=1
handoff-scan idx=2 smr=0x800004e0 s2cr=0x00000002 id=0x4e0 mask=0x0 type=0 cb=2 pinned=1
handoff-scan idx=3 smr=0x800000e0 s2cr=0x00000003 id=0xe0 mask=0x0 type=0 cb=3 pinned=1
handoff-scan idx=6 smr=0x84020820 s2cr=0x00000005 id=0x820 mask=0x402 type=0 cb=5 pinned=1
handoff-scan summary valid=5 cb_handoff=5 unpinned=0 bad_trans_cb=0
```

- apps-SMMU probe 成功；DWC3 BOUND、UDC PRESENT；
- ADB `write_descs rc=66`、CNXN、OPEN、`echo hello` 通过；
- runner `capture_ok=1`、`diagnostic_chain_ok=1`，回 stock；
- 无 apps-SMMU context/global fault、无 oops。

## 2. 结论

- **CONFIRMED**：handoff-scan 在 reset/mask test 前导入了全部 5 个 live
  SMR，`valid=5`、`cb_handoff=5`、`bad_trans_cb=0`；SID0x4a0/CB0 的
  entry 已被 pin。
- **CONFIRMED**：handoff 模块与目标内核 ABI 匹配，DWC3/ADB 功能未回归。
- **HYPOTHESIS（强）**：mask test 不再选中 idx0，DWC3 SID0 改用 idx4/CB4。
  本 handoff 模块不含 `FX3SMRTEST/FX3SMR/FX3SME` 钩子，无法从本次日志
  直接读出 post-test SMR0 或 DWC3 idx/cbndx。
- **UNKNOWN**：多 consumer、detach/attach、runtime PM 下 pinned CB 的
  长期行为；UFS/GPU/display 等后续 consumer 是否与 pinned 集合冲突。
- 因此本次是**功能 PASS**，不是“精确 idx/CB 已证实”。若要把 handoff 作为
  新基线，下一步必须做 handoff+readonly 组合镜像，直接读出 post-test
  SMR0 和 DWC3 idx/cbndx，再做多 consumer/压力测试。

## 3. 回退

- R3 `2c75576b…`；S2 `3aacacb2…`；S2 模块 `92618390…`；最后 stock。
  本次已正常回 stock。

## 4. 产物

- `handoff-scan.txt`：scan 行
- `host-adb.log`：主机 ADB 证据
- `ffs-validation.json`：capture/diagnostic chain 通过
