# 合并包构建与审计 — Arm B + SCM r1 + Stage-A R1（2026-11-29）

**状态：r2 已实机通过（runner rc=0，三条链同时成立），手机返回 stock #155。**
两次运行均为 `fastboot boot` 临时启动，未写任何分区。第一次发现并修复了 `qcom-scm.ko` 版本错配；第二次完整验证。

---

## 1. 目的

此前三个组件分别独立验证通过，但从未装进同一个镜像：

| 组件 | 已验证内容 | 包 |
|---|---|---|
| Arm B | `phy.c` 能力感知充电线缆补丁，SSPHY probe `-22` 修复 | `usb-phy-core-controlled-pair-20261129/packages/arm-b-patched` |
| SCM r1 | `/firmware/qcom_scm` 运行时 gate，`qcom_scm` provider 绑定 | `scm-readiness-candidate-r1-20261129/candidate` |
| Stage-A R1 | `qcom_iommu_util.ko` + `iommu-logger.ko`，`qcom_dma_iommu` 绑定 `soc:dma_dev` + `linux,cma` | `iommu-cma-provider-stage-a-r1-20261129/candidate` |

---

## 2. 合并设计

| 组成 | 选择 | 依据 |
|---|---|---|
| kernel | Arm B `5e97d120…` | 唯一含 `phy.c` 补丁的内核 |
| DTB | **新建** `b03de387…` | Stage-A dtb 缺 `qcom_scm`；SCM r1 dtb 缺 IOMMU 属性 |
| 模块 | SCM r1 的 32 个 + Stage-A 的 2 个 IOMMU（共 34） | 见 §3.2 overlay |
| init | Stage-A init + SCM gate + SSPHY load | 见 §4 |
| cmdline | `91fce6a3…` | 未改动 |

### 2.1 DTB

Stage-A dtb 的 dtc roundtrip **字节一致**；插入 `/firmware/qcom_scm` 后：

- 语义 diff 恰好 1 条 `node_added`
- phandle 映射表**完全未变**
- 结果 dtb roundtrip 字节一致
- `dma_dev` 的 `memory-region` 解析到 `shared-dma-pool` + `linux,cma-default`
- 10/10 TBU 具备 `qcom,iova-width`
- SSPHY 有 vdd/core/clocks/resets，无 `power-domains`、无 GDSC supply

---

## 3. 模块 ABI 与第一次运行发现

### 3.1 ABI（r2 修复后）

| 指标 | 值 |
|---|---|
| 模块数 | 34 |
| import 总数 | 1631 |
| 内核符号检查 | 1567 |
| peer 符号检查 | 64 |
| CRC 不匹配 | **0** |
| 未跟踪符号 | **0** |
| `module_layout` CRC | `0x0222dd63`（34/34） |

等价链：Arm B patched `Module.symvers` = baseline = Stage-A 内核 symvers = `b728e000…`（字节相同）。

### 3.2 第一次运行发现的真实缺陷：`qcom-scm.ko` 不是同一份构建

第一次实机运行（18:31–18:38）在 SCM postload 阶段停下：

```
FX3SCM: SCM-DT-GATE result=PASS ... exact_generic=1 ...
FX3SCM: SCM-MODULE-LOAD ... rc=0
FX3SCM: SCM-MODULE-PARAMS result=FAIL download_mode=<absent:perm0>
        diag_skip_dload_query=<unavailable> diag_skip_kexec_poweroff_actions=<unavailable>
FX3SCM: SCM-POSTLOAD-GATE result=FAIL ... bound=1 params_ok=0
FX3SCM: SCM-EXPERIMENT result=SKIP_DEPENDENT_CHAIN reason=postload_binding_or_params_failed
```

根因不是崩溃，而是模块版本错配：

| 来源 | `qcom-scm.ko` | 两个 diag 参数 |
|---|---|---|
| SCM r1 | `8eefb6e0…` (1,163,568 B) | **有** |
| Stage-A / Arm B | `7a658862…` (1,140,472 B) | **无** |

SCM r1 曾重建 `qcom-scm.ko` 以加入 `diag_skip_dload_query` 与 `diag_skip_kexec_poweroff_actions`；Stage-A 继承的是 upstream 构建。合并包最初取了 Stage-A 的 34 个模块，因此 gate 短路。这正属于“三包从未同装”才会暴露的问题。

**修复（r2）**：构建时用 SCM r1 的 `qcom-scm.ko` 覆盖，并断言其 SHA256 与参数存在。其余 31 个模块两包完全一致（逐字节）。

修复后新增校验：`modinfo` 必须列出两个 diag 参数，否则审计 FAIL。

---

## 4. init 合并

合并源码 1621 行。对 Stage-A 的 diff 共 5 个 hunk，全部落在三个声明位置：

| 来源 | 内容 | 校验 |
|---|---|---|
| SCM r1 `326-547` | 20 个 SCM gate 函数 | 逐字存在 |
| SCM r1 `1195-1245` | gate 调用、`loadrep_scm_once` 带参数、失败跳转 | 逐字存在 |
| Arm B `1052-1112` | PDPHY 观测 + SSPHY 决策 + 模块加载 | 逐字存在 |
| Stage-A | `stagea_iommu_load_sequence()` | 逐字保留 |

SCM gate 失败时跳转到 capture/handoff，跳过 IOMMU 与 SSPHY —— 这是 SCM r1 的安全语义，第一次运行已实机确认该路径按设计工作并举证后返回 stock。

---

## 5. 第一次实机运行记录（r1）

| 项目 | 结果 |
|---|---|
| `fastboot boot` | rc=0，74,348 KB，2.2 s |
| 5.15 内核启动 | 是（`kernel_5_15_197_banner=true`） |
| FFS 读取 | `capture_ok=1`，4,194,304 B，`capture_valid=true` |
| SCM-DT-GATE | **PASS**（证明新 DTB 的 `qcom_scm` 节点与属性契约正确） |
| SCM 模块加载 | rc=0 |
| SCM-POSTLOAD-GATE | FAIL（参数缺失，见 §3.2） |
| 依赖链 | 按设计 SKIP |
| IOMMU/SSPHY | 未执行（短路） |
| 返回 stock | 是，`4.19.325-perf+ #155`，`boot_completed=1` |
| STOP | 已由脚本写入（exit 98：capture 有效但链不完整） |

捕获 SHA256：`00b41047caf4459f67d9e855bc0b3ec44c74c8641bff20abfe525aa9a0ef269c`。
证据目录：`exp-boot1/device-logs/usbfix-combined-armb-scm-stagea-20261129/`。

---

## 6. r2 产物

| 文件 | SHA256 | 大小 |
|---|---|---|
| `candidate/combined-armb-scm-r1-stagea-r1.img` | `0cac687ab55e39ed797bb9e0ae14c9c034d8a0206f5d770569d85e90ad2c604d` | 76,132,352 |
| `candidate/kernel.Image` | `5e97d120678e6f38fb65c334d1e3a7866d92d9263ad7c48401ad4b8c763aebf4` | 41,875,968 |
| `candidate/dtb-v3e.dtb` | `b03de3872c189e12dae27f74a657168f662780ec0d7c422826a93d87fc646937` | 572,341 |
| `candidate/initramfs-kcap.cpio.gz` | `4299b49bf981972f5574bd6b9851309dd23cc4a46256c13ebd97383d8e8c35b0` | 33,676,890 |
| `candidate/initramfs-kcap.cpio` | `2642c7cd9b2ef71764818947b91e9968a1b326f677435c476ecd07b6b883f123` | 96,172,800 |
| `candidate/init_kexecfull` | `f8990f183e3fb2c6cb8940568eb7657d4e44e319fc5a989f0f427cc4d5ee10af` | 134,896 |

boot header v2 回读通过；重建逐字节可复现（8 个产物哈希一致）。

---

## 7. 未证明 / 风险

1. r2 **未实机运行**。第一次运行只验证了 DTB 的 SCM 节点、模块加载与短路路径。
2. `Arm B 内核 + 2 个 IOMMU 模块` 的组合仍未实测。
3. translated DMA、SMMU readiness、UDC/DWC3 readiness 均未涉及。
4. GDSC 仍无消费者投票；SSPHY probe 仍 inert；PHY init 仍需 msm-dwc3。
5. apid31 latch race 未处理。
6. `STOP_ALL_TESTS` 仍在，第二次运行前需按 root 结论清除并记录。

---

## 8. 下一步

### r2 实机结果（2026-11-29，已通过）

| 验收项 | 结果 |
|---|---|
| SCM-DT-GATE | PASS |
| SCM-MODULE-PARAMS | PASS（两个 diag 参数均为 Y） |
| SCM-POSTLOAD-GATE | PASS（bound=1 params_ok=1） |
| IOMMU-CMA-STAGEA-PREGATE | PASS（cma/tbu/gcc_gdsc/ssphy_keyprops/ssphy_13reg_144pairs） |
| IOMMU-CMA-PROBE | BOUND（`soc:dma_dev`） |
| SSPHY-WAIT | BOUND（`msm-usb-ssphy-qmp`） |
| 边界 | arm_smmu absent、msm_dwc3=0、udc absent |
| 基线 | PDC、SPMI 10/10、PMIC GPIO、TLMM、ADC5、SMB5、USBPD、PDPHY 全通过 |
| 返回 stock | #155，`boot_completed=1`，runner rc=0 |
| 捕获 | 4,194,304 B，`40026bee…` |

**仍未证明**：translated DMA、SMMU readiness、UDC/DWC3 readiness、PHY init。GDSC 仍无消费者投票。

### 下一步候选

以下预期验收行保留，供后续 msm-dwc3 阶段使用：

- `FX3SCM: SCM-MODULE-PARAMS result=PASS`（`diag_skip_*` 均为 `Y`）
- `FX3SCM: SCM-POSTLOAD-GATE result=PASS`
- `IOMMU-CMA-STAGEA-PREGATE ... result=PASS`
- `IOMMU-CMA-PROBE ... dma_dev_driver_symlink=BOUND`
- `SSPHY-WAIT result=BOUND`
- `IOMMU-STAGEA-BOUNDARY` 保持 `arm_smmu absent` / `msm_dwc3=0` / `udc absent`
- 基线 gate 不变；无 oops/WARN/SError/SMMU fault；返回 stock #155

若再次失败，优先按日志定位具体 gate，而不是放宽门禁。

---

## 9. 重建命令

```bash
cd /home/bruce/kernel_build/fx3_device_analysis/combined-armb-scm-r1-stagea-r1-20261129
python3 builder/build_dtb.py
python3 builder/build_combined.py
python3 builder/audit_module_abi.py candidate/initramfs-kcap.cpio.gz \
  --kernel-image candidate/kernel.Image \
  --kernel-symvers ../iommu-cma-provider-stage-a-r1-20261129/source/kernel/kernel-Module.symvers \
  --peer-symvers ../iommu-cma-provider-stage-a-r1-20261129/source/kernel/peer-Module.symvers \
  --report evidence/module-abi-audit.json
python3 builder/audit_combined.py
python3 builder/audit_init_merge.py
```
