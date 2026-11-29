# Find X3 TLMM GPIO0–45 静态审计（2026-11-28）

## 范围与结论

只读检查 Linux 5.15 Kona pinctrl、Find X3 stock 4.19 Kona pinctrl、提取的 stock boot DT/DTBO/live DT，以及 v30b/c/d 已保存诊断。没有执行 ADB、fastboot、ARTEMIS 或任何设备操作；没有修改源码、构建产物、配置或设备文件。

**已证实：**

- 两份 Kona 源码的 GPIO0–45 group 数据完全一致：引脚序号、复用功能、South/North 基址、寄存器偏移公式及 OE 位相同。源码的 pinctrl 数据差异从 GPIO180 开始，外加 `.ngpios` 从 180 变为 181。
- 5.15 新增的 gpiochip 注册期 `.get_direction` 扫描会对每个有效 GPIO 读 TLMM ctl；stock 4.19 的注册路径不会做这轮扫描。v30b skip-all 证明该 5.15 运行时 DT 下没有静态/DT valid mask，181 个 offset 都是有效扫描对象；0–45 对应地址均落在 TLMM 映射窗口内。
- Find X3 的 stock base/live DT 和 v30b 运行时 DT 都没有 TLMM reserved/protected mask 或 gpio-hog 证据。没有本地目标板证据指出 GPIO0–45 哪一根被 secure firmware 禁止普通世界读取。
- 实测区间结果把问题相关性缩到实际读取/方向缓存的 GPIO0–45，但没有确定单 pin。不能据此推断整个 0–45 都应保留。

## 1. GPIO0–45 地址与两版本对照

5.15 [pinctrl-kona.c] 在 L21–26 定义 `NORTH=0x00900000`、`SOUTH=0x00500000`、`REG_SIZE=0x1000`；L27–68 的 `PINGROUP` 生成：

```
ctl_reg = base + 0x1000 * gpio
io_reg  = ctl_reg + 4
oe_bit  = 9
```

L1430–1509 的 GPIO0–45 对应项使用以下 South/North 分布。所有组未填写非零 tile，结构体静态初始化后 tile=0。物理地址按实测 DT resource base 0x0f000000 加 ctl offset 计算。表中逐 pin 列出 5.15 与 4.19 相同的 ctl/io 偏移。

| GPIO | tile | base offset | ctl offset | io offset | ctl physical |
|---:|---:|---:|---:|---:|---:|
| 0 | 0 | 0x500000 | 0x500000 | 0x500004 | 0xf500000 |
| 1 | 0 | 0x500000 | 0x501000 | 0x501004 | 0xf501000 |
| 2 | 0 | 0x500000 | 0x502000 | 0x502004 | 0xf502000 |
| 3 | 0 | 0x500000 | 0x503000 | 0x503004 | 0xf503000 |
| 4 | 0 | 0x900000 | 0x904000 | 0x904004 | 0xf904000 |
| 5 | 0 | 0x900000 | 0x905000 | 0x905004 | 0xf905000 |
| 6 | 0 | 0x900000 | 0x906000 | 0x906004 | 0xf906000 |
| 7 | 0 | 0x900000 | 0x907000 | 0x907004 | 0xf907000 |
| 8 | 0 | 0x900000 | 0x908000 | 0x908004 | 0xf908000 |
| 9 | 0 | 0x900000 | 0x909000 | 0x909004 | 0xf909000 |
| 10 | 0 | 0x900000 | 0x90a000 | 0x90a004 | 0xf90a000 |
| 11 | 0 | 0x900000 | 0x90b000 | 0x90b004 | 0xf90b000 |
| 12 | 0 | 0x900000 | 0x90c000 | 0x90c004 | 0xf90c000 |
| 13 | 0 | 0x900000 | 0x90d000 | 0x90d004 | 0xf90d000 |
| 14 | 0 | 0x900000 | 0x90e000 | 0x90e004 | 0xf90e000 |
| 15 | 0 | 0x900000 | 0x90f000 | 0x90f004 | 0xf90f000 |
| 16 | 0 | 0x900000 | 0x910000 | 0x910004 | 0xf910000 |
| 17 | 0 | 0x900000 | 0x911000 | 0x911004 | 0xf911000 |
| 18 | 0 | 0x900000 | 0x912000 | 0x912004 | 0xf912000 |
| 19 | 0 | 0x900000 | 0x913000 | 0x913004 | 0xf913000 |
| 20 | 0 | 0x900000 | 0x914000 | 0x914004 | 0xf914000 |
| 21 | 0 | 0x900000 | 0x915000 | 0x915004 | 0xf915000 |
| 22 | 0 | 0x900000 | 0x916000 | 0x916004 | 0xf916000 |
| 23 | 0 | 0x900000 | 0x917000 | 0x917004 | 0xf917000 |
| 24 | 0 | 0x500000 | 0x518000 | 0x518004 | 0xf518000 |
| 25 | 0 | 0x500000 | 0x519000 | 0x519004 | 0xf519000 |
| 26 | 0 | 0x500000 | 0x51a000 | 0x51a004 | 0xf51a000 |
| 27 | 0 | 0x500000 | 0x51b000 | 0x51b004 | 0xf51b000 |
| 28 | 0 | 0x900000 | 0x91c000 | 0x91c004 | 0xf91c000 |
| 29 | 0 | 0x900000 | 0x91d000 | 0x91d004 | 0xf91d000 |
| 30 | 0 | 0x900000 | 0x91e000 | 0x91e004 | 0xf91e000 |
| 31 | 0 | 0x900000 | 0x91f000 | 0x91f004 | 0xf91f000 |
| 32 | 0 | 0x500000 | 0x520000 | 0x520004 | 0xf520000 |
| 33 | 0 | 0x500000 | 0x521000 | 0x521004 | 0xf521000 |
| 34 | 0 | 0x500000 | 0x522000 | 0x522004 | 0xf522000 |
| 35 | 0 | 0x500000 | 0x523000 | 0x523004 | 0xf523000 |
| 36 | 0 | 0x500000 | 0x524000 | 0x524004 | 0xf524000 |
| 37 | 0 | 0x500000 | 0x525000 | 0x525004 | 0xf525000 |
| 38 | 0 | 0x500000 | 0x526000 | 0x526004 | 0xf526000 |
| 39 | 0 | 0x500000 | 0x527000 | 0x527004 | 0xf527000 |
| 40 | 0 | 0x500000 | 0x528000 | 0x528004 | 0xf528000 |
| 41 | 0 | 0x500000 | 0x529000 | 0x529004 | 0xf529000 |
| 42 | 0 | 0x500000 | 0x52a000 | 0x52a004 | 0xf52a000 |
| 43 | 0 | 0x500000 | 0x52b000 | 0x52b004 | 0xf52b000 |
| 44 | 0 | 0x500000 | 0x52c000 | 0x52c004 | 0xf52c000 |
| 45 | 0 | 0x500000 | 0x52d000 | 0x52d004 | 0xf52d000 |

4.19 对照源 [stock pinctrl-kona.c] 的 GPIO0–45 定义在 L1429–1508，与 5.15 的 L1430–1509 逐项相同。完整文件 diff 的实际 pinctrl-data 改动只有：

| 范围 | 4.19 | 5.15 | 意义 |
|---|---|---|---|
| pin descriptors 180–183 | 180–182=SDC2，183=UFS_RESET | 180=UFS_RESET，181–183=SDC2 | 重排尾部特殊 pin 编号 |
| groups 180–183 | 180–182=SDC2 registers，183=UFS_RESET ctl 0x5b8000 | 180=UFS_RESET ctl 0x5b8000，181–183=SDC2 | 尾部 group 重排 |
| `.ngpios` | 180 | 181 | 5.15 把 offset 180 纳入 gpiochip |
| driver `.owner` | 有 | 移除 | 与 GPIO0–45 映射无关 |

因此源码映射差异不能解释 GPIO0–45 的 bisect 相关性。GPIO0–45 不是空 tile、缺失 group 或 dummy index：每个 index 都有对应的 `PINGROUP`，它们的 ctl 地址按上述公式落在 16 MiB TLMM resource 中。

## 2. DT reserve / secure / protected 证据

| 证据源 | 直接观察 | 结论边界 |
|---|---|---|
| stock boot base [boot-dtb.dts] L9804–9812 | `pinctrl@f000000` 为 `qcom,kona-pinctrl`，`reg=<0xf000000 0x1000000>`；该 node 有 gpio/interrupt controller 与 wakeup-parent，无 `qcom,gpios-reserved`、`gpio-reserved-ranges`、`gpio-ranges`、`ngpios` | base 没表达 TLMM 有效 pin mask |
| original base + stock DTBO 合并结果 | `overlay-tests/orig-base0-plus-dtbo.dtb` 由本地 dtc 只读解码时，`pinctrl@f000000` 节点仍只有 compatible/reg/interrupts/gpio-controller/#gpio-cells/interrupt-controller/#interrupt-cells/wakeup-parent/irqdomain 属性；整份合并树未发现 reserved mask、gpio-hog 或 `tlmm-vm-gpio-list`。原 stock overlay 应用成功记录在 `PROGRESS.md` L414 | 覆盖了“overlay 可能新增 TLMM mask”的疑问；合并 DT 仍没有目标 pin mask |
| stock live DT | `live/device-tree.tar` 中该 node 导出 compatible、reg、wakeup-parent；未发现 reserved mask 或 gpio-hog 子节点 | 是已保存的 stock live tree；没有推出所有 firmware 访问控制都能由 DT 表示 |
| stock DTBO | 唯一 entry 解码为 `dtbo/dtbo.0.dts`。可见的 `qcom,gpios-disallowed` 位于 PMIC SPMI GPIO 子节点（例如 L77–85），不是 TLMM Kona GPIO 编号；DTBO 未给 TLMM 加 reserved/protected mask | 不能把 PMIC 的 GPIO mask 当成 TLMM mask |
| v30b 5.15 live 诊断 | 捕获 `device-logs/usbfix-tlmm-v30b-skip-all/ffs-capture.bin` 中：runtime `ngpios`、`qcom,gpios-reserved`、`gpio-reserved-ranges`、`gpio-ranges`、`gpios` 均 absent；gpio-hog count=0；`static_reserved=0`、`has_valid_mask=0`、`gpio180_valid=1`。`ffs-validation.txt` L17 保存 resource `0f00000001000000` 与 compatible | 对本次 5.15 诊断启动的有效 DT，181 个 GPIO 全部参与扫描；skip-all 是测量扰动，不是 mask 修复 |

### 可能的 VM / secure 旁证（不能迁移为目标结论）

5.15 树的相邻 Kalama 平台在 [kalama.dtsi] L2940–2946 把 GPIO13、24、25、44、45 等列入 `qcom,tlmm-vm-mem-access` 的 `tlmm-vm-gpio-list`。同树 [gh_tlmm_vm_mem_access.c] L34–55、79–100、222–257 表明这些条目被解析成 TLMM IO ranges，并通过 Gunyah memory share 给 Trusted VM 读权限、Primary VM 保留读写权限。

这是“某些相近 Qualcomm 平台会对 GPIO13/24/25/44/45 建立 VM 共享”的源码证据；**它不是 Find X3/Kona 目标 DT，不能证明这些 pin 在 Find X3 上由 secure firmware 独占、不可读或会 fault**。Find X3 保存的 stock DT/DTBO/live node 里没有对应 `tlmm-vm-mem-access` node 或 pin list。GPIO被消费者引用、进入 VM share list，也都不能单独推出读取 ctl 必然崩溃。

## 3. 启动期新增 MMIO 读取与可疑映射审查

- 5.15 [gpiolib.c] L751–765 在初始化 valid mask 后，遍历 `0..ngpio-1`，对每个 valid offset 调 `gc->get_direction`。v30b capture 的运行时数值为 `ngpios=181`、没有 valid mask，因此这轮读包括 GPIO0–180。
- [pinctrl-msm.c] L652–664 用 group index 取 `soc->groups[offset]`，读取 `g->ctl_reg`，再测 OE bit。5.15 的 GPIO0–45 ctl 地址就是表中列出的 46 个地址；这轮启动时读取在 stock 4.19 注册路径中不存在。
- stock 4.19 [gpiolib.c] L1376–1388 只设初始化方向缓存，不调用每根线的 `.get_direction`。它以后仍可能按实际 GPIO 请求调用方向回调；这里差异是“注册期扫全线”。
- 地址 0x0f000000–0x0fffffff 的 16 MiB resource 覆盖表中所有 ctl。5 个 base/index 区段虽不连续，但都在映射范围；没有发现 GPIO0–45 指到窗口外、未映射 tile 或重复错位 ctl 的情况。
- 5.15 相较 4.19 唯一额外进入 `ngpios` 的 group 是 offset 180：UFS_RESET ctl 0x5b8000 / io 0x5b8004。它在有效窗口内。其 initializer 的 `.oe_bit=-1` 存到 `unsigned oe_bit:5` 后为 31；这是 direction 语义需要谨慎审查的尾部特殊 group，不是负移位。v30c 已成功真实读取 GPIO180（ctl=0x0000000b、bit31=0、返回 input），所以当前材料不支持 GPIO180 是单独失败点。
- v30c upper 实际读取 91–180 成功，v30d 实际读取 46–90 成功；0–45 实际读窗口失败。skip-all 成功只能把“真实读或 direction-cache 行为”与失败相关联，不能识别 pin，也不能证明某根线是 secure-protected。0–45 失败运行没有保留下来可用于逐 pin 确认的读数或 fault PC。

## 4. 可接受的最小原生修复入口与前提

1. **若进一步 bisect 确认某个确切 GPIO 不归 Linux 读取/控制，且目标硬件或 firmware 证据确认它不可访问：**在 Kona 的 SoC data 中用显式 `reserved_gpios` 仅排除该 index（[pinctrl-msm.c] L788–800 展示静态列表按明确 pin number 清 valid bit）；或在目标 DT 用受支持的 reserve 语义。valid mask 在 gpiolib 扫描前初始化（[gpiolib.c] L743–760），能阻止该 pin 进入注册期 get_direction。必须验证该 pin 不由 Linux consumer 使用；reserve 可能让这些 consumer 取 GPIO 失败。
2. **若确认 ctl 可读，但 direction 位对某个特殊组不适用：**修复该 pin 的 direction 语义/驱动回调，依据该 pin 的硬件寄存器定义与正确运行时 readback；不要对整个 0–45 返回假定 input。skip-all 的方向缓存与真实硬件不一致风险未被验收。
3. 目前唯一安全的下一步是拿到 0–22 / 23–45 后续 bisect 的单 pin 或更窄区间结果，再对照 target-specific secure/firmware ownership。不要把邻近 SoC 的 VM list 或一般 pin consumer 引用当成修复依据；不要将诊断 skip 标志固化为生产行为。

## 文件与行号索引

- 5.15 Kona: `oneplus11_a16/kernel_platform/msm-kernel/drivers/pinctrl/qcom/pinctrl-kona.c` L21–68, L131–177, L1429–1509, L1782–1796
- stock 4.19 Kona: `/home/bruce/android_kernel_oneplus_sm8250/drivers/pinctrl/qcom/pinctrl-kona.c` L20–67, L130–176, L1428–1508, L1781–1796
- 5.15 direction callback: `oneplus11_a16/kernel_platform/msm-kernel/drivers/pinctrl/qcom/pinctrl-msm.c` L652–664, valid mask L780–838
- 5.15 GPIO registration scan: `oneplus11_a16/kernel_platform/common/drivers/gpio/gpiolib.c` L743–765
- stock GPIO registration setup: `/home/bruce/android_kernel_oneplus_sm8250/drivers/gpio/gpiolib.c` L1376–1388
- stock DT node: `fx3_device_analysis/boot-unpack/boot-dtb.dts` L9804–9814; original base+DTBO: `fx3_device_analysis/overlay-tests/orig-base0-plus-dtbo.dtb` (read-only dtc decode), application status `fx3_device_analysis/PROGRESS.md` L414
- valid DTBO decode: `fx3_device_analysis/dtbo/dtbo.0.dts`; PMIC mask example L77–85
- 5.15 adjacent-platform VM example: `oneplus11_a16/kernel_platform/msm-kernel/arch/arm64/boot/dts/vendor/qcom/kalama.dtsi` L2940–2953; sharing semantics `.../drivers/soc/qcom/gh_tlmm_vm_mem_access.c` L34–55, L79–113, L186–262
- runtime evidence: `fx3_device_analysis/exp-boot1/device-logs/usbfix-tlmm-v30b-skip-all/ffs-capture.bin`, `ffs-validation.txt` L13–20; v30c/d per-pin artifacts and run results are summarized in `fx3_device_analysis/PROGRESS.md` 的 “MAIN_REVIEW_V30B_DIRECTION_SCAN_TEST_AUTHORIZED” 与 “MAIN_REVIEW_V30B_DEVICE_DIAGNOSTIC_AND_V30C_WINDOW_SPLIT” sections (near tail).

[pinctrl-kona.c]: oneplus11_a16/kernel_platform/msm-kernel/drivers/pinctrl/qcom/pinctrl-kona.c
[ stock pinctrl-kona.c ]: /home/bruce/android_kernel_oneplus_sm8250/drivers/pinctrl/qcom/pinctrl-kona.c
[ boot-dtb.dts ]: fx3_device_analysis/boot-unpack/boot-dtb.dts
[ kalama.dtsi ]: oneplus11_a16/kernel_platform/msm-kernel/arch/arm64/boot/dts/vendor/qcom/kalama.dtsi

