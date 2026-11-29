# dwc3-msm `skip_phy_runtime` 补丁与 controlled 重建报告

日期：2026-11-29  
范围：仅主机侧补丁生成、controlled 外部模块重建、静态语义检查和 ELF/modversions 审计。**未执行 adb/fastboot/su，未读写 `/dev` 设备节点，未刷写或启动任何设备。**

## 1. 交付物

| 项 | 路径 | sha256 |
|---|---|---|
| 补丁 | `/home/bruce/kernel_build/fx3_device_analysis/dwc3-skip-phy-runtime-20261129/patch/dwc3-msm-skip-phy-runtime.patch` | `182d65a79dcaf5535533e9385528673c5fb77b0fc89e3d7af487d26a5f967c62` |
| 重建模块 | `/home/bruce/kernel_build/fx3_device_analysis/dwc3-skip-phy-runtime-20261129/out/dwc3-msm.ko` | `0b2b219047ee863b88f0bb4321e1c3074b0ce442a2d4b6b2faed97fa1158e1e7` |
| 汇总证据 | `/home/bruce/kernel_build/fx3_device_analysis/dwc3-skip-phy-runtime-20261129/evidence.json` | `3dfe6f337f99b9b222c4b7e48c8f88b620b60851a27a38d7ef0efdc4d573c425` |
| ABI 明细 | `/home/bruce/kernel_build/fx3_device_analysis/dwc3-skip-phy-runtime-20261129/evidence/audit-module-abi.json` | `5028cdfa4e27a44b0115de00f725aeb1266d4dc3f2db80012d82b1cb916169e0` |
| 静态门控明细 | `/home/bruce/kernel_build/fx3_device_analysis/dwc3-skip-phy-runtime-20261129/evidence/static-gates.json` | 见 evidence.json 引用 |
| 重建脚本 | `/home/bruce/kernel_build/fx3_device_analysis/dwc3-skip-phy-runtime-20261129/build-modules.sh` | `4cbb1dc4fefec1895da4876fb26e578da052207d5d5f9846789483b8cd2c06f2` |

## 2. 固定输入与原始哈希

- 原始源码：`/home/bruce/kernel_build/oneplus11_a16/kernel_platform/msm-kernel/drivers/usb/dwc3/dwc3-msm-core.c`
  - sha256 `841685c245331d53f7917bb4c137c1154c8e36e7c6c9ae4f9ddfd603821d48cb`
  - 大小 210245 bytes
- 基线补丁：`/home/bruce/kernel_build/fx3_device_analysis/dwc3-gdsc-only-patch-20261129/patch/dwc3-msm-gdsc-only.patch`
  - sha256 `bf3fd2209c44bf8fdb36d86e7daf541856645ee619ca4863221f24abf22b096d`
- 本补丁后源码：sha256 `c7af26637fef14deb495bf39f91b2f017f5ab25c91ba78249fde7206727a2892`，大小 211363 bytes。
- controlled source：`/home/bruce/kernel_build/fx3_device_analysis/usb-phy-core-private-build-20261129/builds/src-baseline`
  - `Module.symvers` sha256 `b728e000817dc26692a2a6f2dd69fbd8104a47e83cbbcd764f29a23dd79ea90f`
  - `.config` sha256 `2fd02f997518680e6bb585bb2f04d22d438e38e14a8dda4abfac7b2225d01a1a`
  - `include/generated/utsrelease.h` = `5.15.197-o-g5f6c469e916c-dirty`
- frozen `vmlinux` sha256 `8d05d7468729dbc47466405bed77e94f088495c974ecfc6a5ef17e21c749dfe0`。
- peer `Module.symvers` sha256 `925ddca2c4bde9d8c9b1e902e74e3119194cc33036a1dfe2164204394b1512ae`。
- 对比用 dist 模块 sha256 `2ebc53cc55123d5d5915080453bf7d6e5218e1b2435716b7c0c74e20032fe6af`。

重建脚本先行校验 controlled/frozen/peer 四项输入，本次全部 `OK`。

## 3. 补丁语义

最终补丁是从原始 `dwc3-msm-core.c` 到“gdsc-only 基线 + `skip_phy_runtime` 增量”的单个自包含 diff。新增参数：

```text
skip_phy_runtime: bool，默认 0，sysfs 权限 0444
```

`skip_phy_runtime=0` 时不改变已评审 gdsc-only 补丁的控制流；`gdsc_only` 原语义也保留。

`skip_phy_runtime=1` 时：

1. **保留** `dwc3_msm_core_init()`、`usb_phy_init(hs_phy)`、`usb_phy_init(ss_phy)`、`of_platform_populate()`、DWC3 子设备、gadget 和 UDC 注册路径。
2. `dwc3_msm_suspend()` 中只跳过直接 PHY runtime 调用：
   - `usb_phy_set_suspend(mdwc->hs_phy, 1)`；
   - `usb_phy_set_suspend(mdwc->ss_phy, 1)`。
   其余速度标志、wake IRQ、GUSB3PIPECTL、LPM flag、clock/GDSC 和 power-collapse 序列保持执行。
3. `dwc3_msm_resume()` 中只跳过直接 PHY runtime 调用：
   - `usb_phy_set_suspend(mdwc->ss_phy, 0)`；
   - `usb_phy_set_suspend(mdwc->hs_phy, 0)`。
   其余 GDSC/clock 恢复、orientation flag、GUSB3PIPECTL 恢复、LPM flag 清理和 controller power-collapse POR 保持执行。
4. EUD spoof-disconnect 的 gadget/UDC 反向清理路径同样跳过其直接 `usb_phy_set_suspend(mdwc->hs_phy, 1)`；该路径是 gdsc-only 评审中识别出的剩余 runtime-PHY 触达点。
5. 模块加载并设置参数时打印：

```text
DWC3-SKIP-PHY-RUNTIME active=1
```

6. `dwc3_gadget_pullup` 的 kretprobe 通知路径本身只调用 redriver enter/exit，不直接调用 `usb_phy_set_suspend()`；本实验针对的是 pullup 经 `pm_runtime_get_sync` 间接触发的 glue/core runtime resume 及其后续 suspend 中的 HS/SS PHY runtime 操作。
7. host-mode 专用 `dwc3_msm_host_ss_powerup/powerdown()` 中两个 SS PHY 调用不属于 gadget pullup 实验路径，**未被本参数门控**；该边界已记录在 `evidence/static-gates.json`。

静态检查结果：源码共有 7 个 `usb_phy_set_suspend()`；其中 5 个 gadget runtime/EUD 相关调用被 `skip_phy_runtime` 门控，2 个 host-mode helper 调用保持原状；core-init 函数体内没有 `skip_phy_runtime` 门控。

## 4. controlled 重建方法

脚本：`/home/bruce/kernel_build/fx3_device_analysis/dwc3-skip-phy-runtime-20261129/build-modules.sh`

执行语义：

1. 校验 controlled/frozen/peer 输入哈希。
2. 在本任务目录内用 `rsync` 复制 `src-baseline` 到 `kernel/`；排除 `.git`、签名私钥和旧 `vmlinux`，再复制 frozen `vmlinux`。已有目录不合并、不重用，防止污染。
3. 使用交付的 patch 文件本身运行 GNU `patch`，生成 `modules/dwc3-msm-core.c`，并校验 patched sha256。
4. 复制 `debug_ipc.c`、`dwc3-msm-ops.c`、`debug-ipc.h` 及 5 个 vendor-only headers 到任务内 `modules/`。
5. 以 controlled kernel tree 为 `-C` 树、任务内 `modules/` 为 `M=` 外部模块目录构建：

```text
make -C kernel M=modules ARCH=arm64 LLVM=1 LLVM_IAS=1 \
  CROSS_COMPILE=aarch64-linux-gnu- \
  KBUILD_EXTRA_SYMBOLS=modules/dwc3-peer.symvers -j6 V=1 modules
```

6. peer symvers 只包含 dist `dwc3-msm.ko` 实际使用的 13 个非内核符号。
7. 外部模块 Kbuild 显式加入 `-DCONFIG_USB_DWC3_MSM_MODULE=1`、`-DCONFIG_USB_REDRIVER_MODULE=1`、`-DCONFIG_IPC_LOGGING_MODULE=1`、`-DOPLUS_FEATURE_CHG_BASIC`，以保持 dist 的真实依赖形态；这些 define 只作用于本任务模块编译单元。

最终 `kbuild.log` 中 `warning:` 计数 0，`error:` 计数 0。连续两次运行重建脚本所得模块 sha256 均为 `0b2b219047ee863b88f0bb4321e1c3074b0ce442a2d4b6b2faed97fa1158e1e7`，复现一致。

## 5. ABI / vermagic 审计结果

审计报告：`/home/bruce/kernel_build/fx3_device_analysis/dwc3-skip-phy-runtime-20261129/evidence/audit-module-abi.json`

| 检查 | 结果 |
|---|---|
| imports 总数 | **182**，精确满足预期 |
| kernel imports | 169 |
| peer imports | 13 |
| CRC mismatch | **0** |
| untracked import | **0** |
| `module_layout` | **0x0222dd63**，精确匹配 |
| vermagic | **5.15.197-o-g5f6c469e916c-dirty SMP preempt mod_unload modversions aarch64**，精确匹配 |
| `gdsc_only` 参数 | 存在，bool |
| `skip_phy_runtime` 参数 | 存在，bool |
| depends | `qcom_ipc_logging,clk-qcom,redriver`，与 dist 相同 |
| softdep | `pre: phy-generic phy-msm-snps-hs phy-msm-ssusb-qmp eud`，与 dist 相同 |
| overall pass | **true** |

dist 对比：

- dist imports 181；新模块 imports 182。
- 181 个符号完全重合，且共同符号 CRC 全部一致。
- 新模块唯一新增 import 是 `param_ops_bool`，来自 bool module parameter 类；第二个 bool 参数复用同一 import，因此总数保持 182。
- dist 独有 import：无。
- 二进制 sha256 不相同是预期结果：源码已打补丁、controlled vermagic/scmversion 元数据和构建环境不同。
- dist vermagic 为 `5.15.197-g8b939bbf6d30-dirty ...`；新模块为目标 controlled vermagic `5.15.197-o-g5f6c469e916c-dirty ...`。
- dist `scmversion=g8b939bbf6d30-dirty`，新模块 `scmversion=g8b939bbf6d30`；这是非加载 ABI 元数据差异。

## 6. 复现

在主机上运行：

```sh
python3 /home/bruce/kernel_build/fx3_device_analysis/dwc3-skip-phy-runtime-20261129/builder/make_patch.py
bash /home/bruce/kernel_build/fx3_device_analysis/dwc3-skip-phy-runtime-20261129/build-modules.sh
python3 /home/bruce/kernel_build/fx3_device_analysis/dwc3-skip-phy-runtime-20261129/builder/audit_module.py
python3 /home/bruce/kernel_build/fx3_device_analysis/dwc3-skip-phy-runtime-20261129/builder/generate_evidence.py
```

脚本只会写 `/home/bruce/kernel_build/fx3_device_analysis/dwc3-skip-phy-runtime-20261129/`。若 `kernel/` 已存在但没有完成标记，它会拒绝合并进未知状态。

## 7. 剩余风险

1. 本报告不是运行时验证；gadget pullup、enumeration、PHY 状态和 hang 是否消失仍需另行授权的设备实验确认。
2. `skip_phy_runtime=1` 仍保留 controller-core MMIO、GDSC/clock runtime 操作、power-collapse POR、redriver pullup enter/exit 和 gadget soft-connect/EP0 路径；它只隔离直接 HS/SS PHY suspend/resume 调用。
3. 若 hang 由 PHY runtime 之外的 core MMIO、GDSC/clock、redriver、DMA/IOMMU 或 EP0 路径触发，本参数不能消除。
4. host-mode SS PHY powerup/powerdown helper 未门控；若未来实验允许 host role，需要单独评审该边界。
