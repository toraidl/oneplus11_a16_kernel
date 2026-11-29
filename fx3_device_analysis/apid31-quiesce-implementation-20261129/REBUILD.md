# apid31 SMB5 DCDC kexec quiesce 实现与 controlled 构建报告

日期：2026-11-29  
交付目录：`/home/bruce/kernel_build/fx3_device_analysis/apid31-quiesce-implementation-20261129/`

## 1. 范围声明

本次工作只进行了静态源码修改、controlled 源码树副本内的离线模块构建、以及离线 ABI/CRC 审计。未执行也未尝试 `adb`、`fastboot`、`su`，未读写 `/dev`，未刷写、启动或操作任何设备。未修改 `/home/bruce/kernel_build/oneplus11_a16/` 或既有已接受包目录；所有新写入均位于上述交付目录。

## 2. 补丁内容

补丁文件：`patches/0001-smb5-dcdc-kexec-quiesce.patch`

原始文件：

- `/home/bruce/kernel_build/oneplus11_a16/kernel_platform/msm-kernel/drivers/power/supply/qcom/qpnp-smb5.c`
- SHA256：`6667710977c4e74596f150f63ce66284e671aa857448f33b22cdd7fa78cb7e6d`

修改后文件 SHA256：`086c72632e2f9e38cffc87668f8aaf7e51c6febcc235eee8c77be11b6ac61712`

补丁实现了已批准方案的 B 路径，只让 shutdown 尾部产生行为变化：

1. 新增模块参数 `dcdc_kexec_quiesce`，bool，默认 `1`。
2. 新增模块参数 `dcdc_kexec_quiesce_mask`，uint，默认 `0x30`；寄存器写入使用其低 8 位。
3. 在现有 `smb5_shutdown()` Type-C/APSD/HVDCP 收尾之后：
   - 先读 `0x1118` 作为 `latched_before`，读 `0x1110` 作为 `rt`；
   - 写 `0x1116` DCDC `INT_EN_CLR`；
   - 写 `0x1114` DCDC `INT_LATCHED_CLR`；
   - 读 `0x1118` 作为 `latched_after`；
   - 若 `latched_after & mask` 非零，固定重清一次（再次写 EN_CLR/LATCHED_CLR 并读回），无循环；
   - 输出一行结构化日志：
     `SMB5-DCDC-KEXEC-QUIESCE mask=0x%x latched_before=0x%x latched_after=0x%x rt=0x%x rc=%d`
4. 所有 regmap 读写错误只汇入 `rc` 记录，不改变 shutdown 流程；读失败时状态字节以 `0xff` 作为保守占位，`rc` 为非零。
5. 正常运行时 probe、interrupt runtime 状态机、charger 状态机均未改动。模块参数定义必须在文件作用域，因此补丁除函数尾部外只新增这两个参数定义块。

补丁 dry-run 验证：`patch --dry-run -p1` 返回 0，日志在 `logs/patch-dry-run.log`。

## 3. controlled 树与模块源码准备

controlled baseline：

- 来源：`/home/bruce/kernel_build/fx3_device_analysis/usb-phy-core-private-build-20261129/builds/src-baseline`
- 副本：`kernel/`
- `Module.symvers` SHA256：`b728e000817dc26692a2a6f2dd69fbd8104a47e83cbbcd764f29a23dd79ea90f`
- `.config` SHA256：`2fd02f997518680e6bb585bb2f04d22d438e38e14a8dda4abfac7b2225d01a1a`
- `vmlinux` SHA256：`8d05d7468729dbc47466405bed77e94f088495c974ecfc6a5ef17e21c749dfe0`
- `utsrelease`：`5.15.197-o-g5f6c469e916c-dirty`
- peer symvers SHA256：`925ddca2c4bde9d8c9b1e902e74e3119194cc33036a1dfe2164204394b1512ae`

SMB5 属于 `msm-kernel/drivers/power/supply/qcom`，controlled baseline 的 common 树本身没有该目录。因此按 controlled 模板思路，将 SMB5 模块所需源文件复制到 `modules/qpnp-smb5/`，用自定义 `Kbuild` 组装 `qpnp-smb5-main.o`，并复制以下 baseline 缺失的 vendor headers 到 `modules/vendor-include/`：

- `linux/pmic-voter.h`
- `linux/qti_power_supply.h`
- `linux/qpnp/qpnp-revid.h`
- `dt-bindings/iio/qti_power_supply_iio.h`

除此之外未发现缺失头文件或缺失源文件依赖；没有进行无限重试或依赖猜测。

## 4. 构建命令与结果

使用与目标一致的 Android clang：

```sh
export PATH=/home/bruce/kernel_build/oneplus11_a16/kernel_platform/prebuilts/clang/host/linux-x86/clang-r450784e/bin:$PATH
make -C /home/bruce/kernel_build/fx3_device_analysis/apid31-quiesce-implementation-20261129/kernel \
  M=/home/bruce/kernel_build/fx3_device_analysis/apid31-quiesce-implementation-20261129/modules/qpnp-smb5 \
  ARCH=arm64 LLVM=1 LLVM_IAS=1 CROSS_COMPILE=aarch64-linux-gnu- \
  -j6 V=1 modules
```

结果：**构建成功**。

- 模块：`qpnp-smb5-main.ko`
- 根目录副本：`/home/bruce/kernel_build/fx3_device_analysis/apid31-quiesce-implementation-20261129/qpnp-smb5-main.ko`
- 构建输出：`/home/bruce/kernel_build/fx3_device_analysis/apid31-quiesce-implementation-20261129/modules/qpnp-smb5/qpnp-smb5-main.ko`
- SHA256：`2927cf68747099259229f08ff3eb1ee6a9beba877f7630cd2d61543ab7b2f398`
- 大小：`3623632` bytes
- 编译/链接/modpost 日志无 `warning:`、`error:`、undefined reference 或 modpost 诊断命中。

失败点/异常说明：首次日志包装使用 `PIPESTATUS`，但外层 shell 非 bash，包装命令自身以 rc=2 退出；日志显示编译、链接、modpost 和 BTF 后处理均已执行且无编译诊断。随后用同一 make 命令直接重定向复验，返回 `rc=0`（`logs/kbuild-verify.log`）。这不是源码或依赖构建失败。

另有一个链式证据备注：controlled 模板中 vmlinux 预期行写成了 65 个十六进制字符（尾部多一个 `d`），因此 `sha256sum -c` 对该行提示格式异常；实际 frozen/copy vmlinux 的 64 字符 SHA256 已单独核验为上面的 `8d05d746…49dfe0`。

## 5. ABI/CRC/vermagic 审计

审计脚本：`scripts/audit_smb5_abi.py`  
详细 JSON：`evidence/abi-audit.json`  
汇总证据：`evidence.json`

### patched 模块对 controlled ABI

- vermagic：`5.15.197-o-g5f6c469e916c-dirty SMP preempt mod_unload modversions aarch64`
- 目标 vermagic 前缀匹配：是
- `module_layout` import CRC：`0x0222dd63`
- controlled symvers `module_layout`：`0x0222dd63`
- import 总数：132
- kernel symvers 命中：132
- peer symvers 命中：0
- untracked：0
- CRC mismatch：0
- 结论：所有 import CRC 与 controlled symvers 匹配。

新增的两个 import 是模块参数机制引入的：

- `param_ops_bool`
- `param_ops_uint`

### 与 dist 参考模块比较

dist 文件：`/home/bruce/kernel_build/oneplus11_a16/kernel_platform/out/kona-thinlto/dist/qpnp-smb5-main.ko`

- dist SHA256：`3fa11abb11d65f17b7305a33d928c09d363e34eba0bcce1397947797b7cbf126`
- dist vermagic：`5.15.197-g8b939bbf6d30-dirty SMP preempt mod_unload modversions aarch64`
- dist `module_layout` import CRC：`0x0222dd63`
- dist import 总数：130
- dist 对 controlled/peer symvers：untracked=0，CRC mismatch=0
- patched/dist 共同 import：130
- 共同 import 中 CRC 相同：130
- 共同 import 中 CRC 不同：0
- patched 独有 import：2（`param_ops_bool`、`param_ops_uint`）
- dist 独有 import：0

结论：ABI import CRC 完全兼容 controlled 目标；patch 只增加两个模块参数相关 import。vermagic 与 dist 不同是预期结果，因为 controlled 目标 release 为 `5.15.197-o-g5f6c469e916c-dirty`，dist 模块仍带原构建的 `5.15.197-g8b939bbf6d30-dirty`。此外 dist 带 `intree`/`scmversion` metadata，本次外部 controlled 构建没有该 metadata；这不影响上述 CRC/vermagic 审计结论。

## 6. 产物索引

- 补丁：`patches/0001-smb5-dcdc-kexec-quiesce.patch`
- 模块：`qpnp-smb5-main.ko`
- 根证据：`evidence.json`
- ABI 详细证据：`evidence/abi-audit.json`
- 构建日志：`logs/kbuild.log`、`logs/kbuild-verify.log`
- 源码哈希：`evidence/original-file.sha256`、`evidence/module-source.sha256`
- 最终 artifact 哈希：`evidence/final-artifacts.sha256`

## 7. 剩余风险

本报告只证明补丁可构建、目标 ABI import CRC 匹配、vermagic 指向 controlled 目标；不证明硬件行为。真实有效性仍需后续获批准运行 gate 验证：`latched_after & 0x30 == 0`、新内核无 apid31 spurious WARN、无重复 `cleanup_irq apid=31 irq=4/5`。bit4/5 的语义按 ERRATUM 为 high-duty-cycle/input-current-limiting；concurrent-mode-disable 是 bit6，不在默认 `0x30` 内。mask 参数为 uint 但 QPNP 寄存器为 8-bit，高 8 位以外不会被写入；实验应继续使用 `0x30` 或明确受限的 8-bit mask。
