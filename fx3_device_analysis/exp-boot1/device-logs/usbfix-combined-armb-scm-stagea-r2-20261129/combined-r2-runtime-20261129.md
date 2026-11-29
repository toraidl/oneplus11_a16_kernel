# 合并包 r2 实机运行证据（2026-11-29）

命令：`python3 builder/reviewed_run.py combined-armb-scm-r1-stagea-r1 --boot`
镜像：`0cac687ab55e39ed797bb9e0ae14c9c034d8a0206f5d770569d85e90ad2c604d`
runner rc = **0**，`final=normal`，`capture_ok=1`，`diagnostic_chain_ok=1`。

## 1. 启动与恢复

| 项目 | 值 |
|---|---|
| `fastboot boot` | rc=0（临时启动，未写分区） |
| 5.15 banner | `kernel_5_15_197_banner=true` |
| FFS 捕获 | 4,194,304 B，sha256 `40026beef5afa1399a58f2447aa712c49899d6a1d3a064647a10e8c9e7f6d132` |
| `capture_valid` | true |
| `diagnostic_chain_verified` | **true** |
| 返回 stock | `4.19.325-perf+ #155`，`boot_completed=1` |
| STOP | 未写入（脚本 exit 0） |

## 2. 三条链同时通过

### SCM

```
FX3SCM: SCM-DT-GATE result=PASS code=0 of_path=/firmware/qcom_scm exact_generic=1
        status=absent-or-okay irq_props=0 clock_props=0 reg_props=0 dload_props=0
        firmware_any_scm=1 exact_generic_scm=1 v1_1_nodes=0 tee_bridge_nodes=0
FX3SCM: SCM-MODULE-PARAMS result=PASS diag_skip_dload_query=Y diag_skip_kexec_poweroff_actions=Y
FX3SCM: SCM-POSTLOAD-GATE result=PASS wait_limit_s=12 platform_match=1
        device=firmware:qcom_scm driver=../../../bus/platform/drivers/qcom_scm
        bound=1 params_ok=1 unique_of_binding_required=1
FX3SCM: SCM-EXPERIMENT result=PROVIDER_ONLY_OK combined_package=1 dependent_chain=preserved
```

### IOMMU / CMA

```
IOMMU-CMA-DT-GATE ... required properties present
IOMMU-CMA-STAGEA-PREGATE cma=PASS tbu=PASS gcc_gdsc=PASS ssphy_keyprops=PASS
        ssphy_13reg_144pairs=PASS result=PASS
IOMMU-CMA-PROBE driver_registered=1 dma_dev_driver_symlink=BOUND
        no_unreviewed_helper=1 wait_limit_s=8 result=BOUND
```

### SSPHY

```
SSPHY-PLATFORM fullpath=/soc/ssphy@88e8000 match_result=1 device=88e8000.ssphy
        driver=../../../../bus/platform/drivers/msm-usb-ssphy-qmp
SSPHY-WAIT result=BOUND wait_limit_s=12
```

## 3. 边界保持

```
IOMMU-STAGEA-BOUNDARY arm_smmu_module=absent-expected arm_smmu_driver=absent-expected
        apps_smmu_match=1 apps_smmu_driver=<unbound> msm_dwc3_registered=0-expected
        udc=absent-expected classification=expected_stage_boundary_not_hardware_failure
```

阶段行：

```
FX3ISO: phase=combined-armb-scm-r1-stagea-r1; scm_provider=1 iommu_cma_provider=1
        ssphy_load=1 arm_smmu_load=0 dwc3_load=0 udc=0 usb_phy_init=0 peripheral_dma=0
FX3ISO: kexec_file_load_rc=0
```

## 4. 基线 gate

`ffs-validation.json`：

| 检查 | 值 |
|---|---|
| `pmic_gpio_provider_verified` | true |
| `pdc_bound` | true |
| `smb5_bound` | true |
| `pdphy_bound` | true |
| `tlmm_bound` | true |
| `usb_supplier_chain_verified` | true |
| SPMI peripherals | 10 / 10 bound |
| `PDPHY-IIO-GATE` | `PASS code=0 expected_channels=14` |
| `USBPD-CLASS-CORE` | `REGISTERED` |
| `HSPHY-WAIT` | `BOUND` |
| `SMB5-WAIT` | `BOUND` |
| 模块加载 rc | 33 个记录，全部 `0` |

TLMM 方向 trace 存在（378 条 `TLMM:` 行，含 direction_before/after 成对读数）。

## 5. 故障扫描

- 无 `Oops`
- 无 `BUG:` / `kernel BUG`
- 无 `SError`
- 无 SMMU fault
- 无 `Unhandled`
- 唯一 `panic` 匹配来自 cmdline 的 `reboot=panic_warm`

本次运行**没有**出现 `spurious spmi irq for apid=31`（该竞态本就是间歇性的，不能据此认为已修复）。

## 6. 结论

合并包在实机上同时满足：

1. SCM provider gate 与绑定；
2. `qcom_dma_iommu` 对 `soc:dma_dev` + `linux,cma` 的绑定；
3. SSPHY (`msm-usb-ssphy-qmp`) 绑定；
4. 全部既有基线 gate；
5. 边界（无 arm_smmu、无 msm-dwc3、无 UDC、无 PHY init）。

**未证明**：translated DMA、SMMU readiness、UDC/DWC3 readiness、PHY init。GDSC 仍无消费者投票（SSPHY probe 是 inert 的）。

## 7. 与 r1 的差异

| 项目 | r1 | r2 |
|---|---|---|
| `qcom-scm.ko` | Stage-A upstream 版（无 diag 参数） | SCM r1 重建版（有 diag 参数） |
| SCM-POSTLOAD-GATE | FAIL | **PASS** |
| 依赖链 | 短路 | 完整执行 |
| `diagnostic_chain_ok` | 0 | **1** |
| runner rc | 98 | **0** |

r1 的短路是设计内的安全行为，r2 的修复仅替换模块，未放宽任何门禁。

## 8. GDSC 时序（本次运行新证据）

从 capture 的 printk 时间戳提取：

| 时刻 | 事件 |
|---|---|
| 9.47 s | `SCM-POSTLOAD-GATE result=PASS` |
| 15.54 s | `IOMMU-CMA-STAGEA-PREGATE ... result=PASS` |
| 15.55 s | `IOMMU-CMA-PROBE ... result=BOUND` |
| 15.72 s | `msm-usb-ssphy-qmp 88e8000.ssphy: supply usb3_dp_phy_gdsc not found, using dummy regulator` |
| 15.76 s | `SSPHY-WAIT result=BOUND` |
| **31.73 s** | **`usb30_prim_gdsc: disabling`**（T63，late-unused pass） |
| 31.92 s | `FX3ISO: kexec_file_load_rc=0` |

结论：

1. SSPHY 绑定发生在 GDSC **仍然开启**的窗口内（15.76 s < 31.73 s）。
2. 即便如此，SSPHY 不持有 GDSC 投票，late-unused pass 仍在 31.73 s 关闭它。
3. `usb3_dp_phy_gdsc` 仍是 dummy regulator（与静态审计一致）。
4. 因此 msm-dwc3 阶段有两种时序可能：
   - 在 31.7 s 前 probe：GDSC 仍开，但必须显式 `regulator_enable()`，否则仍会被关；
   - 在 31.7 s 后 probe：GDSC 已关，必须自己 enable 并等待上电。
5. 无论哪种，**“GDSC 当前是开的”不能作为 PHY 寄存器访问的依据**，必须以 `regulator use_count / always_on` 或 dwc3 自己的 enable 成功为准。

这条时序是 r2 对 msm-dwc3 设计的直接输入，已单独记录。
