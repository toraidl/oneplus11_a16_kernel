# SMB5 probe/binding 差异分析（离线）

日期：2026-11-29  
范围：只进行静态二进制、源码、DT 捕获和 controlled 构建证据分析；未执行 `adb`/`fastboot`/`su`，未读写 `/dev`，未刷写或启动设备。

## 1. 对比对象

| 名称 | 文件 | SHA256 |
|---|---|---|
| dist 原始模块 | `/home/bruce/kernel_build/oneplus11_a16/kernel_platform/out/kona-thinlto/dist/qpnp-smb5-main.ko` | `3fa11abb11d65f17b7305a33d928c09d363e34eba0bcce1397947797b7cbf126` |
| D2 实机成功模块 | `iio-gate-fix-20261129/candidates/arm-a-smb5-consumer/qpnp-smb5-main.patched.ko` | `82113123b0b606f98ad512602ddc11322c2175262a89ac4a06b707e0fc8c081f` |
| D2-A 失败 quiesce 模块 | `apid31-quiesce-implementation-20261129/qpnp-smb5-main.ko` | `2927cf68747099259229f08ff3eb1ee6a9beba877f7630cd2d61543ab7b2f398` |
| 本次 v2 模块 | `apid31-quiesce-v2-20261129/qpnp-smb5-main.ko` | `d33e38055568c981ade9cb27f23602e9a77ed3e1ada7bcedd5602a596473bf13` |

## 2. 实机 DT 匹配事实

离线捕获的 live DT 节点：

`/soc/qcom,spmi@c440000/qcom,pm8150b@2/qcom,qpnp-smb5`

关键属性：

- `compatible = "qcom,qpnp-smb5"`
- `name = "qcom,qpnp-smb5"`
- `status = "ok"`

sysfs 平台设备名为层级名 `c440000.qcom,spmi:qcom,pm8150b@2:qcom,qpnp-smb5`，不是裸 `qcom,qpnp-smb5`；因此不能依赖 platform driver name 的字符串匹配，必须靠 `of_match_table` 命中 DT compatible。

## 3. OF match table 差异

dist 原始模块与 D2-A 重建模块的 match table 都是：

1. `qcom,pm8150-smb5` → data 0 / PM8150B
2. `qcom,pm7250b-smb5` → data 1
3. `qcom,pm6150-smb5` → data 2
4. `qcom,pmi632-smb5` → data 3
5. 空 terminator

其中**没有** live DT 使用的 `qcom,qpnp-smb5`。

D2 实机成功模块并不是原始 dist 字节：它在原第一項 fixed-width compatible 字段中把 `qcom,pm8150-smb5` 覆盖成 `qcom,qpnp-smb5`。二进制 diff 只有 11 个字节，文件偏移 `0xc235..0xc23f`；data 仍保持 0 / PM8150B。这正是 D2 能绑定的关键差异。

本次 v2 在源码级把 match table 修成：

1. `qcom,qpnp-smb5` → data 0 / PM8150B（新增，匹配 OnePlus live DT）
2. `qcom,pm8150-smb5` → data 0 / PM8150B（保留原兼容）
3. `qcom,pm7250b-smb5` → data 1
4. `qcom,pm6150-smb5` → data 2
5. `qcom,pmi632-smb5` → data 3
6. 空 terminator

v2 ELF 中 `match_table` 大小为 1200 字节（6 个 `struct of_device_id`），dist/D2-A 为 1000 字节（5 个）；增加的一项就是目标 compatible。

## 4. probe 路径和函数字节

以下函数原始机器码哈希在四个模块中的关系：

| 函数 | dist | D2 成功模块 | D2-A quiesce | v2 |
|---|---|---|---|---|
| `smb5_probe` | `65af9cf8e18a6157ed06…` | 同左 | 同左 | 同左 |
| `smb5_remove` | `072a79a8039bd4e05a5d…` | 同左 | 同左 | 同左 |
| `smb5_shutdown` | `5aa0cea303dcf517cca3…` / 168 B | 同左 | `87303578eb9599795c06…` / 516 B | `87303578eb9599795c06…` / 516 B |
| `init_module` | 相同 | 相同 | 相同 | 相同 |

结论：`smb5_probe` 在 dist、D2 成功模块、D2-A 失败模块和 v2 中逐字节相同。D2-A 的问题不是 probe 函数源码版本差异，也不是 quiesce 补丁副作用；quiesce 只改变 `smb5_shutdown`（168 B → 516 B）并新增两个模块参数。

## 5. driver struct / 注册路径

`smb5_driver` 在 dist 与 D2-A 中均有 5 个关键 relocation：

- `.probe` → `smb5_probe…cfi_jt`
- `.remove` → `smb5_remove…cfi_jt`
- `.shutdown` → `smb5_shutdown…cfi_jt`
- `.driver.name` → 字符串 `qcom,qpnp-smb5`
- `.driver.of_match_table` → `match_table`

`init_module` 字节相同，模块确实会执行同一 `module_platform_driver(smb5_driver)` 注册路径。实机观察 `driver_registered=1` 与静态证据一致。注册成功但设备未绑定的合理解释是 driver-core 在 bus probe 阶段未找到 compatible match；这不是 probe 返回错误，而是 probe 根本没有被调用。

## 6. section 大小差异

关键 section 对比：

| section | dist | D2-A | v2 | 解释 |
|---|---:|---:|---:|---|
| `.text` | `0x1bd6c` | `0x1bec8` | `0x1bec8` | quiesce 使 shutdown 增加 348 B；v2 与 D2-A 相同 |
| `.data` | `0x22d0` | `0x22e0` | `0x22e0` | 参数/布局微小移动 |
| `.rodata` | `0xc350` | `0xc3f0` | `0xc490` | D2-A 增加参数字符串；v2 再增加一个 200 B OF entry 导致的 rodata 布局变化 |
| `__param` | 无 | `0x50` | `0x50` | `dcdc_kexec_quiesce` 与 mask 参数 |
| `__versions` | `0x2080` | `0x2100` | `0x2100` | 增加 `param_ops_bool`/`param_ops_uint` 两个 import |
| `.BTF` | `0x8c76` | `0x77fb` | `0x77fb` | controlled BTF dedup 后尺寸变化，不影响 binding |

## 7. 依赖符号 / ABI

v2 与 dist 的共同 import 为 130 个，CRC 全部相同；v2 仅额外引入：

- `param_ops_bool`
- `param_ops_uint`

这两个符号来自新增模块参数机制。v2 总 import 132，controlled `Module.symvers` 命中 132，`untracked=0`，CRC mismatch=0，`module_layout=0x0222dd63`。

## 8. 最终判断

D2-A 未绑定的最可能根因是：**controlled 重建源码保留了上游原 match table，没有补入 OnePlus live DT 实际使用的 `qcom,qpnp-smb5`；D2 成功模块此前已通过二进制补丁加入该 compatible，但 quiesce 重建时遗漏了这个 runtime compatibility patch。**

v2 已在源码级修复该匹配缺口，同时保留 `dcdc_kexec_quiesce` / `dcdc_kexec_quiesce_mask`。由于本任务禁止设备操作，该结论是静态可验证修复，尚未构成新的实机绑定证据。
