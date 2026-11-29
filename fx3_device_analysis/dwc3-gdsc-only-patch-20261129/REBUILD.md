# dwc3-msm `gdsc_only` gate 补丁与 controlled 重建报告

日期：2026-11-29  
范围：仅主机侧源码复制、补丁生成、controlled 外部模块重建、ELF/modversions 静态审计。**未执行 adb/fastboot/su，未读写 `/dev`，未刷写或启动任何设备。**

## 1. 交付物

| 项 | 路径 | sha256 |
|---|---|---|
| 补丁 | `/home/bruce/kernel_build/fx3_device_analysis/dwc3-gdsc-only-patch-20261129/patch/dwc3-msm-gdsc-only.patch` | `bf3fd2209c44bf8fdb36d86e7daf541856645ee619ca4863221f24abf22b096d` |
| 重建模块 | `/home/bruce/kernel_build/fx3_device_analysis/dwc3-gdsc-only-patch-20261129/out/dwc3-msm.ko` | `f6829d20395d2e033f72347d324f528ac8c192f9e192ddf129399fba91175a6f` |
| 汇总证据 | `/home/bruce/kernel_build/fx3_device_analysis/dwc3-gdsc-only-patch-20261129/evidence.json` | `90e9ff47fe27c660c8d064628dae5ebc4c96900f515a990080c3d5f0f0526d41` |
| ABI 明细 | `/home/bruce/kernel_build/fx3_device_analysis/dwc3-gdsc-only-patch-20261129/evidence/audit-module-abi.json` | 见 evidence.json 引用 |
| 重建脚本 | `/home/bruce/kernel_build/fx3_device_analysis/dwc3-gdsc-only-patch-20261129/build-modules.sh` | `c9ced01aac088f38c35c17e511822354c3457c83cc83c8f4e870577515cfb471` |

## 2. 固定输入与原始哈希

- 原始源码：`/home/bruce/kernel_build/oneplus11_a16/kernel_platform/msm-kernel/drivers/usb/dwc3/dwc3-msm-core.c`
  - sha256 `841685c245331d53f7917bb4c137c1154c8e36e7c6c9ae4f9ddfd603821d48cb`
  - 大小 210245 bytes
- 补丁后源码：sha256 `1aa8c0cff678bcc12a03ec02fd6ff2d254add46e248f4f7514f330989c7b8d17`，大小 210932 bytes。
- controlled source：`/home/bruce/kernel_build/fx3_device_analysis/usb-phy-core-private-build-20261129/builds/src-baseline`
  - `Module.symvers` sha256 `b728e000817dc26692a2a6f2dd69fbd8104a47e83cbbcd764f29a23dd79ea90f`
  - `.config` sha256 `2fd02f997518680e6bb585bb2f04d22d438e38e14a8dda4abfac7b2225d01a1a`
  - `include/generated/utsrelease.h` = `5.15.197-o-g5f6c469e916c-dirty`
- frozen `vmlinux` sha256 `8d05d7468729dbc47466405bed77e94f088495c974ecfc6a5ef17e21c749dfe0`。
- peer `Module.symvers` sha256 `925ddca2c4bde9d8c9b1e902e74e3119194cc33036a1dfe2164204394b1512ae`。
- 对比用 dist 模块：`/home/bruce/kernel_build/fx3_device_analysis/msm-dwc3-consumer-stage-d0-20261129/dist-modules/dwc3-msm.ko`
  - sha256 `2ebc53cc55123d5d5915080453bf7d6e5218e1b2435716b7c0c74e20032fe6af`

重建脚本先行校验上述哈希；之前模板里的 frozen-vmlinux 哈希多了末尾 `d`，本任务的脚本已修正并复跑，四项输入全部 `OK`。

## 3. 补丁语义

补丁只修改 `drivers/usb/dwc3/dwc3-msm-core.c`，共 11 个精确锚点替换。新增参数：

```text
gdsc_only: bool，默认 0，sysfs 权限 0444
```

`gdsc_only=1` 时：

1. `dwc3_msm_core_init()` 在 `usb_phy_init()` 之前直接返回成功，因此：
   - 不执行 `usb_phy_init(hs_phy)`；
   - 不执行 `usb_phy_init(ss_phy)`；
   - 不执行 `of_platform_populate()`；
   - 不创建 `snps,dwc3` 子设备，因而不会启动 gadget 或注册 UDC。
2. 打印结构化日志：

```text
DWC3-GDSC-ONLY active=1 gdsc=%d phy_init=0 core_populate=0 phy_runtime_ops=0 gadget=0 udc=0
```

3. runtime resume 仍走原 `dwc3_msm_resume()` 的电源恢复主干：`dwc3_msm_config_gdsc(...,1)`、core reset assert/deassert、`dwc3_clk_enable_disable(true, ...)`、controller power-collapse POR/时钟相关路径。补丁只屏蔽其中的 HS/SS PHY runtime 操作：
   - 跳过 `usb_phy_set_suspend(mdwc->ss_phy, 0)`；
   - 跳过 `usb_phy_set_suspend(mdwc->hs_phy, 0)`。
4. `dwc3_ext_event_notify()` 的 EUD spoof-disconnect 清理分支也在 `gdsc_only=1` 时跳过 `usb_phy_set_suspend()`；runtime suspend 中同样跳过 `usb_phy_set_suspend(...,1)`，避免 remove/system-suspend 时 reverse path 触达 PHY。
5. probe 阶段若 DT 提供 `ahb2phy_base`，`gdsc_only=1` 时跳过该 AHB2PHY 配置窗口，避免任何 PHY 相关 MMIO。
6. OTG 状态机在 `DRD_STATE_UNDEFINED` 完成 runtime resume + gated core init 后进入 `DRD_STATE_IDLE` 并直接停止状态推进。初次 `pm_runtime_resume_and_get()` 获得的 runtime-PM 引用不释放，因此 GDSC/clocks 不因“无 VBUS/ID float”立刻被 suspend 回收；同时 IDLE 分支在 `gdsc_only=1` 时直接退出，不会进入 host/peripheral。
7. remove 路径对 `mdwc->dwc3 == NULL` 做了空安全保护；这是必要的错误路径硬化，因为 GDSC-only 模式不会 populate DWC3 子设备。它不改变正常 probe/populate 成功后的 `gdsc_only=0` 路径。

`gdsc_only=0` 时，所有 PHY init、core populate、host/peripheral 状态机分支保持原控制流；唯一有意偏差是上述 remove 空指针硬化，它只影响原本已经异常、可能 NULL 解引用的失败/remove 边界。

## 4. controlled 重建方法

脚本：`/home/bruce/kernel_build/fx3_device_analysis/dwc3-gdsc-only-patch-20261129/build-modules.sh`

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

6. peer symvers 只包含 dist `dwc3-msm.ko` 实际使用的 13 个非内核符号（`qcom_clk_set_flags`、3 个 ipc-logging 符号、9 个 redriver 符号）。

### 构建宏补全

controlled common `.config` 不包含 vendor module 的 Kconfig 条目。为保持 dist 模块真实依赖而非 stub-inline 变体，外部模块 Kbuild 显式加入：

```text
-DCONFIG_USB_DWC3_MSM_MODULE=1
-DCONFIG_USB_REDRIVER_MODULE=1
-DCONFIG_IPC_LOGGING_MODULE=1
-DOPLUS_FEATURE_CHG_BASIC
```

这些 define 只在任务内模块编译单元生效，不修改 controlled kernel `.config`。

### 失败记录

- 第一次编译失败：controlled common `.config` 缺少 `CONFIG_USB_DWC3_MSM_MODULE`，`dwc3-msm.h` 选择 stub-inline 分支，导致 `dwc3_core_stop_hw_active_transfers`、`msm_data_fifo_config` 等重定义。加入对应 module define 后解决。
- 第一次 ABI 审计发现 `depends` 只剩 `clk-qcom`，redriver/ipc-logging 调用被编译成 stub-inline；这说明构建虽然成功但不是 dist 的真实依赖形态。加入 `CONFIG_USB_REDRIVER_MODULE` 与 `CONFIG_IPC_LOGGING_MODULE` 后重建。
- 最终编译日志无 `warning:`/`error:`。最终模块 hash 在修正 frozen-vmlinux 输入校验后的复跑中保持不变。

## 5. ABI / vermagic 审计结果

审计报告：`/home/bruce/kernel_build/fx3_device_analysis/dwc3-gdsc-only-patch-20261129/evidence/audit-module-abi.json`

| 检查 | 结果 |
|---|---|
| imports 总数 | **182**（满足 132+） |
| kernel imports | 169 |
| peer imports | 13 |
| CRC mismatch | **0** |
| untracked import | **0** |
| `module_layout` | **0x0222dd63**，精确匹配 |
| vermagic | **5.15.197-o-g5f6c469e916c-dirty SMP preempt mod_unload modversions aarch64**，精确匹配 |
| `gdsc_only` 参数 | 存在，bool |
| depends | `qcom_ipc_logging,clk-qcom,redriver`，与 dist 相同 |
| softdep | `pre: phy-generic phy-msm-snps-hs phy-msm-ssusb-qmp eud`，与 dist 相同 |

dist 对比：

- dist imports 181；新模块 imports 182。
- 181 个符号完全重合，且共同符号 CRC 全部一致。
- 新模块唯一新增 import 是 `param_ops_bool`，来自新增 bool module parameter。
- dist 独有 import：无。
- 二进制 sha256 不相同是预期结果：源码已打补丁、vermagic/scmversion 元数据和受控构建环境不同。
- dist vermagic 为 `5.15.197-g8b939bbf6d30-dirty ...`；新模块为目标 controlled vermagic `5.15.197-o-g5f6c469e916c-dirty ...`。
- dist `scmversion=g8b939bbf6d30-dirty`，新模块 `scmversion=g8b939bbf6d30`；这是非加载 ABI 元数据差异。

## 6. 复现

在主机上运行：

```sh
bash /home/bruce/kernel_build/fx3_device_analysis/dwc3-gdsc-only-patch-20261129/build-modules.sh
python3 /home/bruce/kernel_build/fx3_device_analysis/dwc3-gdsc-only-patch-20261129/builder/audit_module.py
```

脚本只会写 `/home/bruce/kernel_build/fx3_device_analysis/dwc3-gdsc-only-patch-20261129/`。若 `kernel/` 已存在但没有完成标记，它会拒绝合并进未知状态。

## 7. 剩余风险

1. 本报告不是运行时验证；`usb30_prim_gdsc` 的 regulator state/use_count、clock enable count 和结构化日志仍需在另行授权的实验中采样。
2. GDSC-only 仍保留 controller-core power-collapse POR/QSCRATCH MMIO；补丁隔离的是 PHY init/PHY runtime ops/core populate/gadget/UDC，不是“完全无 MMIO”。
3. SSPHY 是否位于 `usb30_prim_gdsc` 电源岛仍不能由 DT 证明；本模块只提供安全实验边界，不证明 PHY 可触碰。
4. 若加载实验需要卸载，remove 空安全已补齐，但实际 remove 行为仍未实机验证。
