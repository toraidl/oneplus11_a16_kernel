# Find X3 D3 `PS_HOLD` 与 PMIC watchdog 离线审计报告

日期：2026-11-30  
目录：`/home/bruce/kernel_build/fx3_device_analysis/pmicwd-audit-20261130/`  
边界：仅源码/DT/日志审计与离线构建；未执行 adb/fastboot/su/刷写/启动/设备寄存器操作；未做 git 提交。

上游 4.19 证据快照来自 `oppo-source/android_kernel_oppo_sm8250` 与 `oppo-source/android_kernel_modules_and_devicetree_oppo_sm8250` 的 `oppo/sm8250_u_14.0.0_oppo_find_x3` 分支；本地快照在 `evidence/upstream-4.19-*`。

## 0. 总结论

**不能把当前 `HARD RESET by PS_HOLD` CONFIRMED 为 pmicwd 咬死。** 现有日志只能确认下一次 stock 启动时 PMIC 记录的直接掉电触发源是 **PS_HOLD**，不是字面的 `PMIC_WD`；但 PMIC watchdog 是否可能通过内部/间接 PS_HOLD 路径复位，公开源码不能证明，因此仍是 **HYPOTHESIS**。

时间线上，Oplus 软件配置的典型超时是 **254 s**、pet 周期 **127 s**，与 D3 的 **40–50 s** 不匹配；不过若 XBL/ boot firmware 在进内核前遗留了一个较短（约 32–50 s）的 watchdog，而 5.15 D3 initramfs 没有任何 pet/disable，则 40–50 s 与“失去 pet”吻合。该较短初始定时器值目前 **UNKNOWN**。

已离线构建 `pmicwd-pet.ko`：ABI 审计通过，`module_layout=0x0222dd63`，`sys_reset_dev=0xcb2a7a58`，17/17 import CRC 匹配，vermagic 为受控内核 `5.15.197-o-g5f6c469e916c-dirty SMP preempt mod_unload modversions aarch64`。模块可作为下一步单变量实验工具，但尚未在设备验证。

---

## 1. PM8150 PON GEN、subtype、寄存器与 file:line

### 1.1 GEN/subtype 判定

**结论：PM8150 SID0 不是 GEN3；按平台与 probe 行为判定为 GEN2，system-reset 主 PMIC 应为 `PON_GEN2_PRIMARY=0x04`。**

证据分级：

- **CONFIRMED：不是 GEN3。** stock 4.19 `qpnp-power-on.c` 只定义 `PON_PRIMARY=0x01`、`PON_SECONDARY=0x02`、`PON_1REG=0x03`、`PON_GEN2_PRIMARY=0x04`、`PON_GEN2_SECONDARY=0x05`，没有 GEN3：`drivers/input/misc/qpnp-power-on.c:47-51`；enum 也只到 `QPNP_PON_GEN2`：同文件 `:166-170`。probe 读取 subtype 于 `base+0x05`：`:60`、`:2225-2229`，未知 subtype 会报错返回：`:2239-2249`。实际 stock 日志中 PM8150 probe 成功并打印 power-on/power-off reason，未出现 `Invalid PON_PERPH_SUBTYPE`。
- **HYPOTHESIS（很强）：确切 subtype=0x04。** 0x04/0x05 均属 GEN2；SID0 是 `qcom,system-reset` 主 PMIC，因此应为 `PON_GEN2_PRIMARY=0x04`。但离线材料没有 raw `0x805` 读取值，故不把“0x04”列为 CONFIRMED。
- 5.15 对 GEN3 的定义是 `PON_GEN3_PBS=0x08`、`PON_GEN3_HLOS=0x09`：`oneplus11_a16/kernel_platform/msm-kernel/drivers/input/misc/qpnp-power-on.c:41-44`；5.15 同样从 `base+0x05` 读 subtype：`:60`、`:2109-2138`。

### 1.2 适用寄存器（PON base=0x800）

PM8150 GEN2 路径：

| 名称 | 公式 | PM8150 软件地址 | 位/含义 |
|---|---:|---:|---|
| WD S1 timer | `base+0x54` | `0x854` | 第一阶段秒数（按 Oplus 用法） |
| WD S2 timer | `base+0x55` | `0x855` | 第二阶段秒数（按 Oplus 用法） |
| WD S2 CTL | `base+0x56` | `0x856` | reset type，低 4 bit |
| `WD_RST_S2_CTL2` | `base+0x57` | `0x857` | `WD_EN=BIT(7)=0x80` |
| `WD_RESET_PET` | `base+0x58` | `0x858` | `PET=BIT(0)=0x01` |

4.19 file:line：

- `qcom_pmicwd.c:34-38`：`S1=base+0x54`、`S2=base+0x55`、`CTL=base+0x56`、`CTL2=base+0x57`、`PET=base+0x58`（快照：`evidence/upstream-4.19-qcom_pmicwd.c`）。
- `qcom_pmicwd.c:41-44`：type mask、S1/S2 mask、`PET BIT(0)`。
- 4.19 `qpnp-power-on.c:92-93`：`WD_RST_S2_CTL=base+0x56`、`WD_RST_S2_CTL2=base+0x57`；`:131`：`QPNP_PON_WD_EN=BIT(7)`。

5.15 file:line：

- `msm-kernel/drivers/input/misc/qpnp-power-on.c:95-96`：`WD_RST_S2_CTL=base+0x56`、`WD_RST_S2_CTL2=base+0x57`。
- 同文件 `:136`：`QPNP_PON_WD_EN=BIT(7)`。
- 同文件 `:184-185`：`sys_reset_dev` 定义并 `EXPORT_SYMBOL`。
- `include/linux/input/qpnp-power-on.h:45-84`：`struct qpnp_pon` 的 `regmap/base/pbs_base/subtype/pon_ver` ABI 布局。

GEN3 对照（**不适用于 PM8150 GEN2 结论，但模块支持**）：本地 Oplus 5.x 头文件 `qcom_pmicwd.h:120-124` 定义 GEN3 `S1=base+0x4c`、`S2=base+0x4d`、`CTL=base+0x4e`、`CTL2=base+0x4f`、`PET=base+0x50`。若 base=0x800，则对应 `0x84f/0x850`，这与用户给出的 GEN3 偏移一致。

### 1.3 “默认值”审计

- **CONFIRMED（位掩码）**：`WD_EN` 是 `0x80`，`PET` 是 `0x01`。
- **UNKNOWN（硬件 POR 值）**：上述 Linux 源码没有给出 PM8150 `WD_RST_S2_CTL2`、S1/S2 timer 的上电/硬复位默认值；没有 PMIC register manual，不能诚实断言 CTL2 默认是 0x00 或 0x80。`WD_RESET_PET` 是写触发位，不是可持续配置值。
- 软件默认需区分版本：exact Find X3 4.19 upstream 为 `PMIC_WD_DEFAULT_ENABLE=0`、`TIMEOUT=254`，且 `#if PMIC_WD_DEFAULT_ENABLE` 使默认 pet kthread 不编译；本地较新 Oplus 副本为 `ENABLE=1`、`TIMEOUT=254`。两者都不能替代硬件 POR 默认值。
- 因此“5.15 不 pet 时多久 bite”不能从内核源码唯一推出：若使用 Oplus 配置则为 254 s；若继承 XBL/boot firmware 配置，则取决于该未知配置。

---

## 2. stock 日志字段、pet 周期与 40–50 s 一致性

stock D3 recovery 证据（`evidence/stock-d3-boot-pmic-lines.txt`）：

- `Power-on reason: Triggered from Hard Reset and 'cold' boot`
- `Power-off reason: Triggered from PS_HOLD (PS_HOLD/MSM Controlled Shutdown)`
- `pmicwd_init: sys_reset = 0x1, pon pmicwd_state = 0x1`

### 2.1 `sys_reset=0x1`

`qcom,system-reset` 在 live DT 的 PM8150 SID0 PON 节点中为空值属性，表示该 PON 是系统主 reset PMIC。live DT 属性快照：`evidence/live-dt-pm8150-power-on-props.txt`。4.19 probe 读取该属性并只允许多个 PON 中一个 system-reset；5.15 对应逻辑在 `qpnp-power-on.c:2315-2319`，probe 末尾赋值 `sys_reset_dev` 于 `:2417-2418`。

### 2.2 `pmicwd_state=0x1`

关键细节：stock 日志里的 `pmicwd_state=0x1` **只是刚读取 DT bool `qcom,pmicwd` 后的即时值**，不是最终 watchdog enable 状态的充分证明。

上游 Find X3 4.19 `qcom_pmicwd.c`：

- `:520`：`pmicwd_state = of_property_read_bool(..., "qcom,pmicwd")`；
- `:524`：打印日志；
- `:527-531`：随后重编码为 `enable | timeout<<8 | reset_type<<16`；
- `:46-47`：`TIMEOUT=254`，但 `PMIC_WD_DEFAULT_ENABLE=0`；
- `:535` 使用 `#if PMIC_WD_DEFAULT_ENABLE`，因此在 exact upstream 4.19 源中默认 pet kthread 代码被编译期排除。

这与本地较新 Oplus 副本存在差异：本地 `qcom_pmicwd.h:132-133` 是 `TIMEOUT=254`、`ENABLE=1`，且 `qcom_pmicwd.c:225-254` 有周期 pet、`:768-839` 初始化。本地副本证明 Oplus 架构支持 pet，但 stock 日志格式 `qcom,qpnp-power-on ... pmicwd_init: sys_reset...` 与 Find X3 4.19 integrated 实现完全匹配，所以本报告以 exact upstream 4.19 为主。

### 2.3 pet 周期与 bite 时间

Exact 4.19 `qcom_pmicwd.c:188-205`：kthread 睡眠

```c
((pmicwd_state >> 8) & 0xff) * 1000 / 2 ms
```

然后 `qpnp_pon_wd_pet()`；`:170-186` pet 写 `base+0x58` 的 BIT(0)。若 timeout=254 s，则：

- pet 周期 = `254/2 = 127 s`；
- 软件配置总 bite 时间约 = `254 s`（实现将 254 拆成 S2=127、S1=127，见 `:126-167`）；
- suspend 时额外设置 `timeout-30` 秒 RTC alarm，见 `:642-645`。

**所以 stock/Oplus 的 254 s 配置与 D3 的 40–50 s 不一致。** 40–50 s 只能由以下之一解释：

1. XBL/boot firmware 遗留的较短 WD timer 在 5.15 initramfs 中无人 pet（HYPOTHESIS）；
2. 复位根本不是 pmicwd，而是 kernel panic/PSCI/msm-poweroff/其他硬件路径主动拉低 PS_HOLD；
3. watchdog 间接导致 PS_HOLD，但具体 PMIC 内部机制 UNKNOWN。

### 2.4 `PS_HOLD` 字面证据的约束

4.19/5.15 reason 字符串都把 index 1 定义为 `Triggered from PS_HOLD`，index 2 定义为 `Triggered from PMIC_WD`。因此当前日志的直接含义是 **PS_HOLD 触发**，不是直接 `PMIC_WD` 触发。它可以作为 watchdog 间接路径的线索，但不能单独证明 pmicwd。

---

## 3. 5.15 只加载 `qpnp-power-on.ko` 会改变什么

`qpnp-power-on.ko` 加载并 probe 后会：

- 从 parent SPMI 取 regmap、从 DT `reg` 得到 `pon->base`：`qpnp-power-on.c:2298-2313`；
- 读取 subtype/pon version：`:2109-2138`；
- probe 成功后在 `qcom,system-reset` 节点上设置 `sys_reset_dev`：`:2417-2418`；
- 打印 power-on/power-off reason，注册 input/key/reset 配置，并可请求 `pmic-wd-bark` IRQ：`:1680-1692`。

但审计全文件后：

- 没有周期 pet；
- probe 路径不写 `WD_RST_S2_CTL2`；
- `qpnp_pon_wd_config()` 只是导出 API：`:784-796`；它在 GEN3 上直接 `-EPERM`（`:789-790`），对 GEN2 才写 `base+0x57` 的 bit7；
- 没有调用者会在单纯 `insmod qpnp-power-on.ko` 时自动调用该 API。

**结论：加载 `qpnp-power-on.ko` 是 pet 模块的必要前置条件（提供 `sys_reset_dev/regmap/base/subtype`），但本身不足以避免 watchdog bite，也不会主动 disable WD_EN。** 若实验显示“只加载 PON 就不再复位”，那更可能是 PON probe/reset 配置副作用或原假设错误，需要单独标记为混杂因素。

---

## 4. 已构建的最小验证/预防模块

输出：

- 源码：`module/pmicwd-pet.c`
- Makefile：`module/Makefile`
- 构建脚本：`build.sh`
- 构建日志：`build.log`
- 模块：`module/pmicwd-pet.ko`
- ABI 审计：`evidence/module-abi-audit.json`

模块设计：

- `extern struct qpnp_pon *sys_reset_dev`，要求先加载并成功 probe `qpnp-power-on.ko`；
- 本地镜像复制 5.15 `struct qpnp_pon` 前缀布局，使用 `regmap/base/subtype`；
- subtype 0x08/0x09 走 GEN3 `0x4c-0x50`，其余按 GEN2 `0x54-0x58`；
- 初始读取并打印 S1/S2/CTL/CTL2；
- 参数：
  - `mode=0`：只读 probe，不改寄存器；
  - `mode=1`：周期 pet，默认 `pet_interval_ms=10000`；
  - `mode=2`：清 `WD_EN`；
  - `force_enable=false`：默认不主动打开原本关闭的 watchdog；
  - `restore_on_exit=true`：卸载时恢复初始 WD_EN bit。

ABI/元数据结果：

- 构建 rc=0，`module/pmicwd-pet.ko` SHA256 `8e4c8e919ab4b35dad5283e4ee48c34497dc9c744161542ce047b4348ea45f97`；
- `depends: qpnp-power-on`；
- `vermagic: 5.15.197-o-g5f6c469e916c-dirty SMP preempt mod_unload modversions aarch64`；
- `module_layout` import/target CRC 均为 `0x0222dd63`；
- `sys_reset_dev` import/target CRC 均为 `0xcb2a7a58`；
- `regmap_update_bits_base=0x7725a34d`、`regmap_read=0xd58b01d7` 等全部匹配；
- `modprobe --show-modversions` 17 个 import 全部可追踪且 CRC 匹配，无 missing/untracked/mismatch。

注意：受控内核的 `Module.symvers` 只含 vmlinux exports；`sys_reset_dev` CRC 是从同一 5.15 源构建的 dist peer `Module.symvers` 固定补充（`extra-Module.symvers`）。这与当前 packaged peer 模块审计方法一致，但最终部署必须确保实际加载的 `qpnp-power-on.ko` 也是同一 ABI 来源。

---

## 5. CONFIRMED / HYPOTHESIS / UNKNOWN

### CONFIRMED

1. PM8150 SID0 PON live DT：`base=0x800`，含 `qcom,system-reset`、`qcom,store-hard-reset-reason`、`qcom,pmicwd`。
2. stock recovery 的直接 power-off reason 是 `Triggered from PS_HOLD`。
3. 4.19 stock 日志中的 `pmicwd_state=0x1` 是 DT bool 初始打印，不等于最终 enable=1。
4. 5.15 `qpnp-power-on.c` 导出 `sys_reset_dev`，但无周期 pet/disable 逻辑。
5. `pmicwd-pet.ko` 已成功离线构建并通过 import CRC/module_layout/vermagic 审计。

### HYPOTHESIS

1. PM8150 SID0 是 `PON_GEN2_PRIMARY=0x04`；“不是 GEN3”证据很强，raw subtype 未捕获。
2. 若 boot firmware 遗留短周期 PMIC WD 且 5.15 D3 无人 pet，则 40–50 s 复位窗口与 watchdog 咬死相符。
3. watchdog 可能通过内部/间接路径表现为 PS_HOLD；这需要硬件资料或实验确认。

### UNKNOWN

1. 5.15 D3 崩溃前 raw `0x805` subtype、`0x854/0x855/0x856/0x857` 值。
2. PM8150 watchdog 寄存器硬件 POR 默认值。
3. XBL/boot firmware 是否默认 arm PMIC watchdog、timeout 是多少。
4. stock userspace 是否在这台确切固件每次启动都写 `/proc/pmicWd` 并启用 254 s 配置。
5. PM8150 watchdog bite 是否会被 PON reason 记录为 PS_HOLD 而非 PMIC_WD。

---

## 6. 单变量实验与回退（仅设计；本次未执行设备操作）

### 6.1 前置固定条件

在同一个受控 D3 包里加入 `qpnp-power-on.ko`，并确保 SPMI/PON 依赖已加载。目标是让 PON probe 成功并设置 `sys_reset_dev`。若 probe 失败，`pmicwd-pet.ko` 会返回 `-ENODEV`，实验无效。

### 6.2 对照与实验臂

推荐三步，避免把 `qpnp-power-on.ko` 自身当作混杂变量：

1. **C0 原始对照**：现有 D3，不加载 PON/pet。记录是否仍在 UDC 写后约 40–50 s 消失/硬复位。
2. **C1 PON-only 对照**：只新增并加载 `qpnp-power-on.ko`，不加载 pet 模块。若仍同一时间复位，说明 PON probe 本身不是治疗因素；若不再复位，则实验被混杂，需要审查 PON probe 副作用。
3. **T1 pet 单变量**：在 C1 完全相同基础上，仅新增：
   - `insmod pmicwd-pet.ko mode=1 pet_interval_ms=5000`
   - 选择 5 s 是为了显著短于 40–50 s 观测窗口，减少调度抖动影响。

判读：

- 若 T1 能稳定越过既往复位窗口至少 2–3 倍（建议观察到 UDC 写后 ≥120–150 s），支持“失 pet 导致复位”。
- 若 T1 仍在相同 40–50 s 复位，简单 pmicwd 失 pet 假设被强否定，应转向 panic/PSCI/msm-poweroff/电源路径。
- 若 C1 已经不复位，不能归功于 pet；需要审 PON 初始化的副作用。

### 6.3 交叉验证臂

在独立后续实验中可用 `mode=2`（disable WD_EN）替代周期 pet：

- `insmod pmicwd-pet.ko mode=2`
- 若 disable 也防止复位，进一步支持 watchdog 因果；
- 若 disable 无效而 pet 有效，需检查寄存器写入是否失败、subtype/地址是否错、或存在第二个 watchdog。

`mode=0` 可用于只读寄存器，不改变状态，适合先确认 subtype/初始 CTL2。

### 6.4 回退

- 不启用 pet：删除 `pmicwd-pet.ko` 加载行，回到 C0/C1 镜像。
- `mode=2` 后卸载模块默认恢复初始 WD_EN bit（`restore_on_exit=true`）。
- `force_enable` 默认 false；除非明确要测试“原本关闭但强制 enable”的场景，不要打开。
- 所有实验均应复用既有授权 harness/circuit breaker；本报告不授权也不执行任何设备操作。

---

## 7. 最后 200 字内结论

当前证据只能确认直接掉电原因是 PS_HOLD，不能确认 pmicwd；且 Oplus 254 秒配置与 D3 40–50 秒不匹配。但 boot firmware 可能遗留短周期 watchdog，5.15 无人 pet，仍是合理假设。`qpnp-power-on.ko` 只提供 `sys_reset_dev`，本身不 pet/disable。已构建 ABI 合格的 `pmicwd-pet.ko`，下一步用 PON-only 对照加 5 秒 pet 单变量实验验证。
