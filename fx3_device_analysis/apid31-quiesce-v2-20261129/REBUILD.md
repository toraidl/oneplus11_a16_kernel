# apid31 SMB5 quiesce v2 controlled 重建报告

日期：2026-11-29  
输出目录：`/home/bruce/kernel_build/fx3_device_analysis/apid31-quiesce-v2-20261129/`

## 1. 边界声明

本次工作只进行离线源码补丁、controlled 内核树副本内的模块编译、ELF/DT/ABI 静态审计。未执行也未尝试 `adb`、`fastboot`、`su`，未读写 `/dev`，未刷写、启动或操作任何设备。未修改既有交付目录或共享源码；所有写入均在本 v2 输出目录内。

## 2. 根因结论

D2-A 中 `driver_registered=1` 但 SMB5 device 保持 unbound，并不是 probe 函数内部失败，也不是 quiesce 代码副作用。静态证据显示失败发生在 probe 前的 OF compatible 匹配阶段：

- live DT compatible 是 `qcom,qpnp-smb5`；
- dist 原始模块与 D2-A 重建模块的 `match_table` 都没有该 compatible；
- D2 实机成功模块是 dist 的 fixed-width 二进制修补版，第一項 compatible 已改成 `qcom,qpnp-smb5`；
- `smb5_probe` 机器码在 dist、D2 成功模块、D2-A 与 v2 中完全相同。

详细分析见 `analysis/probe-diff-analysis.md`。

## 3. v2 补丁

补丁：`patches/0001-smb5-qpnp-compatible-dcdc-kexec-quiesce.patch`

包含两个独立但必要的部分：

1. **probe/binding 兼容修复**：在 `match_table` 中新增
   `qcom,qpnp-smb5 -> PM8150B`，同时保留原 `qcom,pm8150-smb5` 等条目。
2. **apid31 shutdown quiesce**：保留
   `dcdc_kexec_quiesce`（bool，默认 1）和
   `dcdc_kexec_quiesce_mask`（uint，默认 0x30），在 `smb5_shutdown()` 尾部清 DCDC `INT_EN_CLR`/`INT_LATCHED_CLR` 并输出结构化日志。

补丁 dry-run：`patch --dry-run -p1` 成功，日志 `logs/patch-dry-run.log`。

## 4. 源码与配置基线

SMB5 源文件基线：

- 原始：`/home/bruce/kernel_build/oneplus11_a16/kernel_platform/msm-kernel/drivers/power/supply/qcom/qpnp-smb5.c`
- 原始 SHA256：`6667710977c4e74596f150f63ce66284e671aa857448f33b22cdd7fa78cb7e6d`
- v2 patched SHA256：`101e0a7caf8ab8fb2264e8e304d2b8577d9cc3223f06513cfe35ecee7a5919eb`

controlled kernel 基线：

- 输出目录副本：`kernel/`
- `.config` SHA256：`2fd02f997518680e6bb585bb2f04d22d438e38e14a8dda4abfac7b2225d01a1a`
- `Module.symvers` SHA256：`b728e000817dc26692a2a6f2dd69fbd8104a47e83cbbcd764f29a23dd79ea90f`
- `UTS_RELEASE`：`5.15.197-o-g5f6c469e916c-dirty`
- 运行时 Arm-B controlled `Image` SHA256：`5e97d120678e6f38fb65c334d1e3a7866d92d9263ad7c48401ad4b8c763aebf4`
- 与该 Image 同组 patched artifact 的 `vmlinux` SHA256：`13444be58ea4bd8bb440e5c5d70dbff84cfa48d7fd7d9a65eb059f4ff5a429be`

说明：`.config`、`Module.symvers`、`include/generated/autoconf.h`、`include/config/auto.conf`、`include/config/kernel.release` 与 controlled-pair runtime tree 逐项相同。最终 relink/BTF 使用该 runtime patched `vmlinux` 作为 `--btf_base`。

## 5. 构建命令

```sh
export PATH=/home/bruce/kernel_build/oneplus11_a16/kernel_platform/prebuilts/clang/host/linux-x86/clang-r450784e/bin:$PATH
make -C /home/bruce/kernel_build/fx3_device_analysis/apid31-quiesce-v2-20261129/kernel \
  M=/home/bruce/kernel_build/fx3_device_analysis/apid31-quiesce-v2-20261129/modules/qpnp-smb5 \
  ARCH=arm64 LLVM=1 LLVM_IAS=1 CROSS_COMPILE=aarch64-linux-gnu- \
  -j6 V=1 modules
```

结果：rc=0。日志：

- 完整初始构建：`logs/kbuild.log`
- 最终 controlled scmversion 构建：`logs/kbuild-final.log`

扫描结果：`warning:` 0，`error:` 0，undefined reference 0，modpost 诊断 0；`.BTF` section 存在。

## 6. 产物

- 模块：`qpnp-smb5-main.ko`
- SHA256：`d33e38055568c981ade9cb27f23602e9a77ed3e1ada7bcedd5602a596473bf13`
- 大小：`3623512` bytes
- vermagic：`5.15.197-o-g5f6c469e916c-dirty SMP preempt mod_unload modversions aarch64`
- name：`qpnp_smb5_main`
- depends：空
- 参数：`dcdc_kexec_quiesce`、`dcdc_kexec_quiesce_mask`

## 7. ABI/CRC 审计

详细 JSON：`evidence/abi-audit.json`；汇总：`evidence.json`。

- v2 import 总数：132
- controlled kernel symvers 命中：132
- peer symvers 命中：0
- untracked：0
- CRC mismatch：0
- `module_layout` import CRC：`0x0222dd63`
- controlled symvers `module_layout`：`0x0222dd63`
- 与 dist 共同 import：130/130 CRC 相同
- v2 独有 import：`param_ops_bool`、`param_ops_uint`（模块参数机制）
- dist 独有 import：无

## 8. 验证边界

v2 的 `match_table` 在 ELF 中已确认包含 `qcom,qpnp-smb5`，且 probe 字节与已绑定模块相同；因此它消除了 D2-A 的静态匹配缺口。但本任务禁止设备操作，所以没有新的实机绑定、probe 成功、shutdown quiesce 执行或 apid31 消失证据。下一轮实机 gate 应至少确认：`SMB5-WAIT result=BOUND`、device driver symlink 存在、`QPNP SMB5 probed successfully`，并在 kexec/shutdown 后检查 `SMB5-DCDC-KEXEC-QUIESCE` 与 reader 侧 apid31 状态。
