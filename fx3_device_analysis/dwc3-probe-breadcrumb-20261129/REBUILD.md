# dwc3-msm probe breadcrumb 诊断补丁与 controlled 重建报告

日期：2026-11-29  
范围：仅主机侧补丁生成、源码复制、controlled 外部模块重建、静态覆盖验证和 ELF/modversions 审计。**未执行 adb/fastboot/su，未读写 `/dev`，未刷写或启动任何设备。**所有任务写入均限制在 `/home/bruce/kernel_build/fx3_device_analysis/dwc3-probe-breadcrumb-20261129/`。

## 1. 交付物

| 项 | 路径 | sha256 |
|---|---|---|
| gdsc-only 基础补丁（未修改原目录，副本） | `/home/bruce/kernel_build/fx3_device_analysis/dwc3-probe-breadcrumb-20261129/patch/dwc3-msm-gdsc-only.patch` | `bf3fd2209c44bf8fdb36d86e7daf541856645ee619ca4863221f24abf22b096d` |
| probe breadcrumb 叠加补丁 | `/home/bruce/kernel_build/fx3_device_analysis/dwc3-probe-breadcrumb-20261129/patch/dwc3-msm-probe-breadcrumb.patch` | `753558499e9c27db0253633a4ccb64ab77ce91d31cae8d74611e23388d0ed5d0` |
| 重建模块 | `/home/bruce/kernel_build/fx3_device_analysis/dwc3-probe-breadcrumb-20261129/out/dwc3-msm.ko` | `1bdbab1528f5939f21ff0c337c3c029fa3b80da3a59f34684a9a2f6c342d4e5e` |
| 汇总证据 | `/home/bruce/kernel_build/fx3_device_analysis/dwc3-probe-breadcrumb-20261129/evidence.json` | `7e549889a7eba15c38b53364d26c8830d7224760dcb242dcaf224ea2e176445c` |
| ABI 明细 | `/home/bruce/kernel_build/fx3_device_analysis/dwc3-probe-breadcrumb-20261129/evidence/audit-module-abi.json` | `61457e4edb4d8bfd124bd1418ae61ba3e6089de57e6e6ee4b63c0a45a1379082` |
| breadcrumb 覆盖验证 | `/home/bruce/kernel_build/fx3_device_analysis/dwc3-probe-breadcrumb-20261129/evidence/breadcrumb-coverage.json` | `174ddd436af3949375dc59f875de53a5f93fec45fcaa6d67168b50b666d53afa` |
| 重建脚本 | `/home/bruce/kernel_build/fx3_device_analysis/dwc3-probe-breadcrumb-20261129/build-modules.sh` | `d3c6b6f9d34ecf42e8e26cfe6284624528e7aef45a7f96fc65c224eb8ba4c1ae` |

## 2. 固定输入

- 原始源码：`/home/bruce/kernel_build/oneplus11_a16/kernel_platform/msm-kernel/drivers/usb/dwc3/dwc3-msm-core.c`
  - sha256 `841685c245331d53f7917bb4c137c1154c8e36e7c6c9ae4f9ddfd603821d48cb`
  - 大小 210245 bytes
- controlled source：`/home/bruce/kernel_build/fx3_device_analysis/usb-phy-core-private-build-20261129/builds/src-baseline`
  - `Module.symvers` sha256 `b728e000817dc26692a2a6f2dd69fbd8104a47e83cbbcd764f29a23dd79ea90f`
  - `.config` sha256 `2fd02f997518680e6bb585bb2f04d22d438e38e14a8dda4abfac7b2225d01a1a`
  - `include/generated/utsrelease.h` = `5.15.197-o-g5f6c469e916c-dirty`
- frozen `vmlinux` sha256 `8d05d7468729dbc47466405bed77e94f088495c974ecfc6a5ef17e21c749dfe0`
- peer `Module.symvers` sha256 `925ddca2c4bde9d8c9b1e902e74e3119194cc33036a1dfe2164204394b1512ae`
- dist 对照模块：`/home/bruce/kernel_build/fx3_device_analysis/msm-dwc3-consumer-stage-d0-20261129/dist-modules/dwc3-msm.ko`
  - sha256 `2ebc53cc55123d5d5915080453bf7d6e5218e1b2435716b7c0c74e20032fe6af`

构建脚本实际校验了 controlled `Module.symvers`、`.config`、frozen `vmlinux`、peer `Module.symvers` 以及两个补丁文件的哈希，全部 `OK` 后才继续。

## 3. breadcrumb 补丁语义

应用顺序固定为：

```text
vendor dwc3-msm-core.c
  -> dwc3-msm-gdsc-only.patch
  -> dwc3-msm-probe-breadcrumb.patch
```

中间态（只应用 gdsc-only）：

- `modules/dwc3-msm-core.gdsc.c`
- sha256 `1aa8c0cff678bcc12a03ec02fd6ff2d254add46e248f4f7514f330989c7b8d17`

最终态（再叠加 breadcrumb）：

- `modules/dwc3-msm-core.c`
- sha256 `a0afecf705464e0e9aea9a6192694ebbe9bafba232bf34132914b7e96338be48`
- 大小 213007 bytes

breadcrumb 补丁是纯追加补丁：

- unified diff 新增 49 行；
- 删除 0 行；
- 22 个插入点；
- 不改写既有语句，不新增/删除/重排任何 `goto`、`return`、条件或循环控制流。

日志格式：

```text
DWC3-PROBE-BREADCRUMB step=<name> ret=<n> [optional context]
```

为保证受限日志采集下仍可见，本诊断补丁统一使用 `dev_err()`，包括少量正常 checkpoint。它只是诊断日志，不表示对应 checkpoint 本身失败。

### 3.1 覆盖的 probe 错误路径

静态验证报告：`evidence/breadcrumb-coverage.json`。

- `goto err`：12/12 覆盖；
- `goto put_dwc3`：2/2 覆盖（该路径随后汇入 `err`）；
- 每个 `goto` 前 1-2 行内均有对应 breadcrumb；
- 模块二进制中实际存在 22 个 breadcrumb format string；
- 所有指定步骤均在源码和模块二进制中存在。

已覆盖步骤：

| 步骤 | 覆盖点 |
|---|---|
| `redriver` | `usb_get_redriver_by_phandle()` 出错后、`goto err` 前 |
| `get_clk_gdsc` | `dwc3_msm_get_clk_gdsc()` 出错后、`goto err` 前 |
| `irq_loop_required` | 必需 IRQ 缺失时、`goto err` 前，含 IRQ 名和索引 |
| `irq_loop_request` | `devm_request_threaded_irq()` 失败时、`goto err` 前，含 IRQ 名和索引 |
| `core_base_resource` | `core_base` MEM resource 缺失时、`goto err` 前 |
| `core_base_ioremap` | `core_base` ioremap 失败时、`goto err` 前 |
| `tcsr_ioremap` | `tcsr_dyn_en_dis` ioremap 失败时、`goto err` 前 |
| `pwr_event` | DBM 非 1p4 且缺少 `pwr_event_irq` 时、`goto err` 前 |
| `parse_params` | `dwc3_msm_parse_params()` 返回后、`goto err` 前，打印真实 `ret` |
| `dma_mask` | 64/32 位 DMA mask 均失败时、`goto err` 前 |
| `dwc3_child` | 找不到 DWC3 子节点时、`goto err` 前 |
| `parse_core_params` | `dwc3_msm_parse_core_params()` 返回后、`goto err` 前，打印真实 `ret` |
| `role_switch` | `usb_role_switch_register()` 出错后、`goto put_dwc3` 前 |
| `extcon` | `dwc3_msm_extcon_register()` 返回后、`goto put_dwc3` 前，打印真实 `ret` |

另外保留状态 checkpoint：

- `probe_entry`
- `alloc_dwc3_wq`
- `alloc_sm_usb_wq`
- `ahb2phy`：打印 `ret`、`present`、`gdsc_only`
- `dbm`：打印 `ret`、`dbm_is_1p4`
- `probe_success_no_switch`
- `probe_success`
- `probe_error_exit`：在 `err:` 汇聚点打印最终 `ret`

`mdwc` 最初分配的 `return -ENOMEM` 不可能产生 `-EINVAL/-22`，且为保持补丁纯追加未改写该单语句 `if`；这不影响本次 `-22` 定位目标。

### 3.2 运行日志解读方式

本任务不做任何设备操作。将来在另行授权的实验中，若仍出现：

```text
msm-dwc3: probe of a600000.ssusb failed with error -22
```

则读取同一设备前缀下最后几条 `DWC3-PROBE-BREADCRUMB`：

1. `probe_error_exit ret=-22` 前的最后一个具体 `step=` 就是失败阶段；
2. 若最后一个具体 `step=parse_params ret=-22`，`-22` 来自 `dwc3_msm_parse_params()`；
3. 若最后一个具体 `step=parse_core_params ret=-22`，`-22` 来自 `dwc3_msm_parse_core_params()`；
4. 若最后一个具体 `step=extcon ret=-22`，`-22` 来自 `dwc3_msm_extcon_register()`，并通过 `put_dwc3 -> err` 返回；
5. 若出现 `probe_success` 或 `probe_success_no_switch`，则 probe 本身没有失败，需重新核对日志归属。

## 4. controlled 重建方法

脚本：`/home/bruce/kernel_build/fx3_device_analysis/dwc3-probe-breadcrumb-20261129/build-modules.sh`

执行语义：

1. 校验 controlled/frozen/peer 输入哈希和两个补丁哈希。
2. 在本任务目录内复制 `src-baseline` 到 `kernel/`，排除 `.git`、签名私钥和旧 `vmlinux`，再复制 frozen `vmlinux`。
3. 依次应用 gdsc-only patch 与 breadcrumb patch，生成任务内 `modules/dwc3-msm-core.c`；同时校验中间态和最终态源码哈希。
4. 复制 `debug_ipc.c`、`dwc3-msm-ops.c`、`debug-ipc.h` 及 vendor-only headers 到任务内 `modules/`。
5. 以 controlled kernel tree 为 `-C` 树、任务内 `modules/` 为 `M=` 外部模块目录构建：

```text
make -C kernel M=modules ARCH=arm64 LLVM=1 LLVM_IAS=1 \
  CROSS_COMPILE=aarch64-linux-gnu- \
  KBUILD_EXTRA_SYMBOLS=modules/dwc3-peer.symvers -j6 V=1 modules
```

6. peer symvers 只包含 dist `dwc3-msm.ko` 实际使用的 13 个非内核符号。

兼容性宏与前一任务相同：

```text
-DCONFIG_USB_DWC3_MSM_MODULE=1
-DCONFIG_USB_REDRIVER_MODULE=1
-DCONFIG_IPC_LOGGING_MODULE=1
-DOPLUS_FEATURE_CHG_BASIC
```

编译器：

```text
Android (8508608, based on r450784e) clang version 14.0.7
```

最终 `kbuild.log`：`warning:` 0 条，`error:` 0 条。

## 5. ABI / vermagic 审计结果

审计报告：`/home/bruce/kernel_build/fx3_device_analysis/dwc3-probe-breadcrumb-20261129/evidence/audit-module-abi.json`

| 检查 | 结果 |
|---|---|
| 模块 sha256 | `1bdbab1528f5939f21ff0c337c3c029fa3b80da3a59f34684a9a2f6c342d4e5e` |
| 模块大小 | 1682464 bytes |
| imports 总数 | **182**，精确匹配目标 |
| kernel imports | 169 |
| peer imports | 13 |
| CRC mismatch | **0** |
| untracked import | **0** |
| `module_layout` | **0x0222dd63**，精确匹配 |
| vermagic | **5.15.197-o-g5f6c469e916c-dirty SMP preempt mod_unload modversions aarch64**，精确匹配 |
| `gdsc_only` 参数 | 存在，bool |
| depends | `qcom_ipc_logging,clk-qcom,redriver` |
| softdep | `pre: phy-generic phy-msm-snps-hs phy-msm-ssusb-qmp eud` |
| overall pass | **true** |

与 dist 模块对比：

- dist imports 181；本模块 imports 182；
- 181 个共同符号 CRC 全部一致；
- 唯一新增 import 仍为 `param_ops_bool`，来自 gdsc-only 补丁新增的 bool module parameter；
- dist 独有 import：无；
- depends/softdep 保持一致；
- vermagic 与 dist 不同是既有 controlled 目标差异，本模块精确匹配目标 controlled vermagic。

与原 gdsc-only 重建模块对比：

| 项 | 结果 |
|---|---|
| 原 gdsc-only 模块 sha256 | `f6829d20395d2e033f72347d324f528ac8c192f9e192ddf129399fba91175a6f` |
| 本 breadcrumb 模块 sha256 | `1bdbab1528f5939f21ff0c337c3c029fa3b80da3a59f34684a9a2f6c342d4e5e` |
| imports 数量 | 均为 182 |
| import symbol 集合差异 | 无 |
| 共同 import CRC 差异 | 无 |
| vermagic | 相同 |
| depends/softdep | 相同 |

二进制哈希不同是预期结果：breadcrumb 字符串和调用点已加入；ABI import surface 未变化。

## 6. 可复现性

在同一新目录内复跑完整 `build-modules.sh`：

```text
first  = 1bdbab1528f5939f21ff0c337c3c029fa3b80da3a59f34684a9a2f6c342d4e5e
second = 1bdbab1528f5939f21ff0c337c3c029fa3b80da3a59f34684a9a2f6c342d4e5e
result = unchanged
```

证据文件：`/home/bruce/kernel_build/fx3_device_analysis/dwc3-probe-breadcrumb-20261129/evidence/reproducibility.txt`

## 7. 复现与验证命令

仅主机侧执行：

```sh
bash /home/bruce/kernel_build/fx3_device_analysis/dwc3-probe-breadcrumb-20261129/build-modules.sh
python3 /home/bruce/kernel_build/fx3_device_analysis/dwc3-probe-breadcrumb-20261129/builder/audit_module.py
python3 /home/bruce/kernel_build/fx3_device_analysis/dwc3-probe-breadcrumb-20261129/builder/validate_breadcrumbs.py
python3 /home/bruce/kernel_build/fx3_device_analysis/dwc3-probe-breadcrumb-20261129/builder/generate_evidence.py
```

脚本只会写 `/home/bruce/kernel_build/fx3_device_analysis/dwc3-probe-breadcrumb-20261129/`。若 `kernel/` 已存在但没有完成标记，它会拒绝合并进未知状态。

## 8. 剩余风险

1. 本报告不是运行时验证；尚未、也不应在本任务中加载模块或访问设备。
2. breadcrumb 补丁只定位 probe 失败点，不修复 `-22`。
3. 因为 `CONFIG_DYNAMIC_DEBUG` 不可用，breadcrumb 使用编译期固定的 `dev_err()`；这会有意增加 probe 日志噪声。
4. `probe_error_exit` 是汇聚点，定位时应以其之前的最后一个具体 `step=` 为准，而不是只看汇聚点本身。
