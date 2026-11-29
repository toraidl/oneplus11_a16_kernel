# EARLY ALERT：USB0 clock 数字契约错配，DWC3 glue 阶段前必须处理

日期：2026-11-29。离线静态 + 打包工件审计，未操作设备、未改共享树。

## 一句话

打包 base DTB（`fbbc3359…`）的 USB0 clock specifier 仍是 stock 4.19
`gcc-kona` 的数字（182/15/8/184/187/199），但 candidate 已把 provider 改成
5.15 `gcc-sm8250`。这些数字在 5.15 模块里对应的是 **SEC/USB1、VIDEO、UFS
对象或未注册空槽**，不是 USB0 的 PRIM 时钟。**reset 全部正确。**

## 直接影响

- `dwc3-msm.ko` 的 probe **不会报 clock 错**：错误 id 大多是已注册对象，
  空槽也返回 NULL（`qcom_cc_clk_hw_get()` → NULL；`devm_clk_get()` 只查
  `IS_ERR`；`clk_prepare_enable(NULL)` 是 no-op）。所以"probe 成功"不能证明
  clock 契约正确。
- 真正的问题在 enable/init 阶段：runtime resume 投的是 SEC/VIDEO 时钟，
  **PRIM master（0xf010）从未被 vote**；随后 `dwc3_msm_core_init()` 初始化
  PHY 并 populate DWC3 child，child 的寄存器访问就可能在没有 master clock
  的情况下发生（hang/abort 风险；bootloader 是否遗留开启状态未知，不能当作
  契约）。
- 因此：**在修正 USB0 六个 clock 之前，不要 boot DWC3 glue 阶段。**
  SSPHY-only 候选可以继续，但它的 bind 只证明 `devm_clk_get()` 成功，
  `usb_phy_init()` 的 clock enable 还没发生，不能拿 bind 当作 clock 验证。

## 对 candidate 9073883（SSPHY provider）的直接结论

该候选与基线使用**同一** DTB `fbbc3359…` 和**同一** `gcc-sm8250.ko`
`fd5e24de…`（新加的只有 `phy-msm-ssusb-qmp.ko` `a7c0f5db…`）。从候选自己的
GCC ELF 直接解析：`gcc_sm8250_clocks[194]` 的 `clk_init_data.name` 是
`gcc_usb3_sec_phy_pipe_clk`（enable_reg `0x1005c`）；185 才是
`gcc_usb3_prim_phy_aux_clk`（`0xf054`）。不是 header 推断，也不是旧模块兼容表。

SSPHY probe 在 `msm_ssphy_qmp_get_clks()` 里**立刻**执行
`clk_set_rate(aux, clk_round_rate(aux, ULONG_MAX))`：

- 不会 enable，也不会调用 `usb_phy_init()`（所以不会写 USB0 PHY 寄存器）；
- 但 194 是 SEC PHY pipe branch，会对 SEC pipe mux（`0x10060`）做错误的
  rate/parent 请求，返回值被忽略；USB0 aux（185）从未被 get/enable；
- 同一模块在 supply 解析成功时还会 bind `ssphy@88eb000`（controller disabled，PHY enabled），
  其 aux=200 是 UFS-card AXI branch（`0x750cc`），probe 时 rate 请求可传播到
  UFS-card AXI RCG（不是主 UFS-PHY 存储树，但仍是跨子系统写）。候选的
  loader 只 gate 88e8000，没有 disable 88eb000。

因此：**probe 不会失败，bind 成功不代表 clock 契约正确**；不要把这个候选
当作"已验证 SS PHY"来 boot。若只作为只读 bind/资源观察，至少要预期上述
错误 rate 触碰；最小降风险是改 id 或先 disable 88eb000。

候选的 runtime gate (`ssphy_target_dt_ready()`, `source/ssphy_runtime.c.inc:388-455`)
只校验 compatible/reg/extcon/status，并把 `clocks_hex`/`resets_hex` 打印出来，
**没有把 clock id 与 5.15 期望值比较**。所以 gate 会在 `aux_clk=194` 时通过；
除非有人拿它和本表逐项对照，否则日志里的错误 `clocks_hex` 不会自动阻断。

HS 的 "BOUND" 只证明 get：RPMh CXO（clock 0）和 GCC reset 27 解析成功、驱动
绑定；`clk_prepare_enable(ref_clk_src)` 和 reset assert/deassert 在
`msm_hsphy_init()` 里，由 glue 的 `usb_phy_init()` 调用，尚未执行。enable/init
仍未测。

## 最小修正（目标 DT，未应用）

私有草稿：`draft/usb0-clock-reset-fix.dtsi`，已在 `/tmp` 编译并解码验证。

- `ssusb@a600000` clocks：`182→173, 15→14, 8→7, 184→175, 187→178, 199→190`
- `ssphy@88e8000` clocks：`194→185, 197→188, 198→189, 196→187`；
  `<&gcc 1>` 要改成 5.15 的 fixed-clock phandle
  `usb3_phy_wrapper_gcc_usb30_pipe_clk`（base DTB 里不存在该节点）。
- `gcc@100000` 的 `clocks`/`clock-names` 要补上
  `usb3_phy_wrapper_gcc_usb30_pipe_clk`（USB1 再加
  `usb3_uni_phy_sec_gcc_usb30_pipe_clk`），否则 pipe mux 的 5.15 parent
  解析不到。
- resets 不要动：27/34/36/38/39/41 在 4.19 与 5.15 中同名同 offset。
- `ssphy@88eb000`（USB1 QMP，controller 是 disabled 但 PHY 节点 enabled）
  也全是旧 id；若 SSPHY 模块加载，它会 bind 并 `clk_set_rate()` 到 UFS
  clock。USB0-only 工作建议修 id 或给它 `status="disabled"`。
- EUD clock 42：5.15 是未注册 NPU_CFG 空槽，且没有可替换 id；它不阻塞
  probe（NULL + no vote）。按既有 EUD/SCM 结论处理，不在本告警范围。

## 证据入口

- `report.md` §4–§7
- `perresource-clock-reset.csv`
- `evidence/gcc-sm8250-elf-clock-table.json`（从实际打包 `.ko` relocation 还原的 id→object）
- `evidence/gcc-sm8250-elf-reset-table.json`（实际 `.ko` `.rodata` reset offset）
- `evidence/dtb-vs-stock-usb-props.txt`（candidate USB 属性与 stock 4.19 逐字节相同）
- `evidence/runtime-capture-excerpt.txt`（HS PHY 是唯一 runtime-proven get 的行）

## 边界

- 不宣称 controller/UDC 已失败；glue 从未加载，`UDC absent` 仍是"未尝试"。
- 不重复 EUD/SCM 实现审计；不改变 GLM 的 dr_mode/role-switch 结论。
- 未使用污染的 `common/.config`。
- 设备实际 FDT 只在 HS PHY 节点有 live dump；ssusb/ssphy/EUD 的实际 FDT
  未取得，结论基于 packed base DTB + 离线 stock overlay merge。
