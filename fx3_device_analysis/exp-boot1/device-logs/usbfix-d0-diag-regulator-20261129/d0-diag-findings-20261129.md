# D0-diag：SMMU 前置电源状态（2026-11-29）

镜像 `7c7f2e2a`，38 模块，DT `b03de387`（原始，含 ssusb iommus），
init **不加载 arm_smmu、不加载 dwc3**，只读扫描 regulator。
runner rc=0，capture_ok=1，返回 stock #155。

## 1. 结果

```
FX3DIAG: GDSC-STATE name=hlos1_vote_mmnoc_mmu_tbu_hf0_gdsc state=disabled num_users=0
FX3DIAG: GDSC-STATE name=hlos1_vote_mmnoc_mmu_tbu_hf1_gdsc state=disabled num_users=0
FX3DIAG: GDSC-STATE name=hlos1_vote_mmnoc_mmu_tbu_sf0_gdsc state=disabled num_users=0
FX3DIAG: GDSC-STATE name=hlos1_vote_mmnoc_mmu_tbu_sf1_gdsc state=disabled num_users=0
FX3ISO: phase=d0-diag-regulator; arm_smmu_load=0 dwc3_load=0 usb_phy_init=0 mmio=0
```

无 oops/BUG/SError。

## 2. 含义

- 在 arm_smmu 加载之前，4 个 MMNOC TBU GDSC 全部 `disabled / num_users=0`。
- `gcc-sm8250.c:4061-4095` 里这四个 GDSC 的 flags 只有 `VOTABLE`，没有 `ALWAYS_ON`，
  所以 late-unused pass 会关闭它们；`gdsc-regulator.c` 也没有 `qcom,always-on` 解析。
- 这与“加载 arm_smmu 后访问 ID0 无响应”的假设一致：MMNOC 电源可能在 SMMU probe 前已关闭。
- 但 TBU GDSC 只覆盖 TBU，父 SMMU/TCU 的电源来源仍未证明；
  这条数据是必要条件检查，不是充分根因。

## 3. 下一步

用一个小模块在加载 arm_smmu 前持有这 4 个 GDSC 的 vote（`regulator_get` + `enable`），
作为单变量实验：
- 若 arm_smmu 能 probe 并绑定，说明 MMNOC 电源是阻塞点；
- 若仍挂起，说明父 SMMU/TCU 的时钟或电源另有来源，需要继续审计。

不通过 DT 改 `always-on`（驱动不支持该属性），也不直接写 MMIO。
