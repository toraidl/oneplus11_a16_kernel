# UFS bus vote/QoS A-full：-22 清零（2026-11-30）

镜像：`candidate/phase2-ufs-qos.img`
SHA256：`3a5a8c8ef49b40533a8af1ba99dcf182535972d3d721301f6b4ee76520ba76a6`
DTB：`candidate/dtb-v3e-qos.dtb`
SHA256：`f7686af17a972b6d91ce7e6ef84457fe879d3985b72184067c2c1f7e4ef05786`
设备日志：`../exp-boot1/device-logs/usbfix-msm-dwc3-ufs-qos-20261130/`

## 1. 修正

在 UFS clockfix DTB 的 `/soc/ufshc@1d84000` 只新增 6 个属性：

```
interconnects = <0x668 0x2d 0x66b 0x200
                 0x66a 0x02 0x667 0x222>;
interconnect-names = "ufs-ddr", "cpu-ufs";
qcom,ufs-bus-bw,name = "ufshc_mem";
qcom,ufs-bus-bw,num-cases = <26>;
qcom,ufs-bus-bw,num-paths = <2>;
qcom,ufs-bus-bw,vectors-KBps = <104 cells>;
```

- 0x668 aggre1_noc, MASTER_UFS_MEM=45 -> 0x66b mc_virt, SLAVE_EBI1=512；
- 0x66a gem_noc, MASTER_APPSS_PROC=2 -> 0x667 config_noc, SLAVE_UFS_MEM_CFG=546；
- 104 cells 由现有 4.19 `qcom,msm-bus,vectors-KBps` 832B 程序化转换：
  每个 4-cell `<src,dst,ab,ib>` 取 `<ab,ib>`，共 26 case × 2 path × 2 cell；
- DTB 只增加这 6 个属性，node count 3548、max phandle 0x704 不变；
- kernel/initramfs/cmdline/50 模块与 clockfix 镜像一致。

## 2. 实机结果

- UFS host/PHY/SCSI 仍正常，`sda` 126 GB + sda1..sda11，sdb/sdc/sdd/sde/sdf ；
- ADB `echo hello` 正常，回 stock；
- 日志计数：

```
Bus name missing                 0
getting bus_scale                0
failed (-22) to get ib/ab        0
set bus vote failed -22          0
update_bus_bw_vote: failed -22   0
failed getting ufs-ddr           0
QoS groups undefined             1   ← A-qos 尚未做
```

- FX3ICC dump 出现 `1d84000.ufshc` 的 request 行，说明 ICC path 已注册；
  当前值均为 0/0，因为 first-stage 只做枚举、初始 MIN vote 为 0，没有
  gear/power-mode 或实际 I/O 触发更高票值。
- 未观察到 `-517`；qnoc provider 顺序/deferred retry 未产生可见错误。

## 3. 结论

- **CONFIRMED**：A-full 消除了 `qbsd=NULL` 导致的全部 bus vote `-22`
  日志，UFS 仍枚举，ADB 共存。
- **CONFIRMED**：`interconnects` 两条 path 已注册；`1d84000.ufshc`
  request 行可见。
- **REMAINING**：`QoS groups undefined` 是独立的 A-qos 缺失（qos0/qos1
  子节点），本次未加，保持单变量。
- **UNKNOWN**：实际 gear/power-mode 下的非零带宽票值；需要后续有界
  I/O（E2 读出或批准的 scratch）才能看到 `8388608/409600` 量级。
- **UNKNOWN/P3**：reset control `-2`、`vdd-hba-max-microamp` 缺失仍存在，
  与本修无关。

## 4. 下一步

1. A-qos：单独加 `qos0/qos1`（`vote=<44>`，不加 `perf`），验证
   `QoS groups undefined` 归零；不要与 A-full 混为一次变量。
2. E2/E3 只读 magic；随后有界 UFS 读，观察 FX3ICC ufs request 非零。
3. 再进入 UFS+SMMU handoff 并发压力。
4. 回退：clockfix `c501ac04…` → R3 `2c75576b…` → stock。
