# arm-smmu pinned-CB 初始化失败清理评审

日期：2026-11-30。范围：只读检查交接报告、handoff/combined PASS、合并 `arm-smmu.c`、相关补丁和 UFS 静态证据；未操作设备、未构建、未修改任何既有文件、未提交。新建输出仅本目录。

## 结论

- **CONFIRMED：** handoff 扫描对有效 TRANS SME 置 `s2crs[i].pinned=true` 并设置 `context_map[cbndx]`。当前 combined 实机捕获的 pinned CB 是 0、1、2、3、5（对应 SME idx 0、1、2、3、6）。
- **CONFIRMED：** 匹配 pinned SME 的 `__arm_smmu_alloc_cb()` 返回该 SME 的 `cbndx`，不通过 bitmap 分配器；之后 `arm_smmu_init_domain_context()` 的页表分配、实现钩子或 `arm_smmu_set_pt_format()` 可失败并进入 `out_clear_smmu`。该 label 无条件清 `context_map[cfg->cbndx]`，却未清或重置任一 `s2crs[].pinned`。
- **CONFIRMED（静态状态效果）：** 失败后 pinned 标志保留，map reservation 被释放。普通 bitmap consumer 只有在该 CB 落入它的 `[start, num_context_banks)` 范围且成为首个可用位时，才会取得这个 CB；因此 CB0/1/2/3/5 均可被复用，但不是每次失败后“下一 consumer 必然”复用。一个再次命中原 pinned SME 的 consumer 则无视 bitmap 直接得到该 CB。
- **HYPOTHESIS：** 若 pinned domain init 实际失败，且后续非 pinned consumer 的扫描先遇到该 released CB，两个 domain 可指向同一 CB；随后初始化/attach 可能覆盖仍由 handoff SME 指向的上下文。现有 combined PASS 未触发此错误路径。
- **UNKNOWN：** 真实设备上是否有 consumer 命中五个 pinned SME 后发生此类初始化失败；实际是否已有 CB 多 domain 共享；其他运行态 DT 是否给 UFS 加入 IOMMU fwspec。
- **处置建议：** 用 CB 级 pinned-owner 检查保护失败释放，且与正常 destroy 复用同一判定逻辑；不建议引入 refcount。不要在当前生产设备上通过构造真实 pinned-SID consumer 和故意失败来验证。

## 1. 失败清理与后续分配的精确路径

1. `arm_smmu_scan_handoff_hw()` 对合法 TRANS CB 设置 `count=1`、`pinned=true`，并 `bitmap_set(context_map, cbndx, 1)`；合并源码 3572–3579。扫描前已有硬件 S2CR/SMR 读取，因此此状态是从现场 mapping 导入的软件影子，不是新建 CB。
2. `__arm_smmu_alloc_cb()` 遍历该 consumer 的 SME；碰到 `s2crs[idx].pinned` 就取 `s2crs[idx].cbndx` 并返回，源码 453–479。这个分支不会验证 map 位仍被占用。S1 domain 的起始 CB 由 `num_s2_context_banks` 决定，S2 从 0 开始，源码 1495–1525；普通分配最终使用 `context_map` bitmap。
3. `arm_smmu_init_domain_context()` 先分配 CB 并写入 `cfg->cbndx`，源码 1557–1567。其后实现初始化钩子失败、`qcom_alloc_io_pgtable_ops()` 返回 NULL，或 `arm_smmu_set_pt_format()` 失败都会进入 `out_clear_smmu`，源码 1611–1624、1660–1672。
4. `out_clear_smmu` 在源码 1708–1712 无条件调用 `__arm_smmu_free_bitmap(context_map, cbndx)`。该 helper 实际是 `clear_bit()`；此处既没按 pinned SME 扫描，也没保存该位由谁预留。`s2crs[].pinned` 在失败清理中不变。
5. 正常 destroy 已实现 CB 级保护：扫描全部 `s2crs[]`，若某项 pinned 且 `cbndx` 相同，就不 clear map，源码 1724–1762。失败路径没有沿用此保护，是生命周期不一致。
6. 后续非 pinned consumer 走 `__arm_smmu_alloc_bitmap()`：`find_next_zero_bit()` 找首个空位并用 `test_and_set_bit()` 占位（合并构建头文件 659–669）。被清位只有在其分配扫描范围内且排在其他 clear CB 之前时才可复用。若例如 CB0 的 pinned-domain 失败、下个普通 S1/S2 consumer 从 0 扫描且 CB0 是首个可用位，它会得到 CB0。若失败 CB5 而 CB4 仍空闲、start=0，则下一次可能先得 CB4；CB5 要等更低空位被占用或扫描范围使其成为首位。当前 combined PASS 中 DWC3 已实际占用 CB4（COMBINED-PASS.md:24–29），这只影响发生顺序，不恢复被清掉的 pinned reservation。

### 当前设备证据边界

`HANDOFF-AB-PASS.md:13–24` 记录 handoff-only 的五个 pinned CB 0/1/2/3/5。`COMBINED-PASS.md:10–15,24–36` 记录 combined 的相同 scan summary、DWC3 实际 idx4/CB4 和 ADB echo。它们证明正常启动/分配，不证明 pinned domain 初始化失败或 bitmap 复用。现有只读日志 hook 记录 `cb_alloc`、`alloc_skip_pinned`、attach S2CR 前后值，但没有 `context_map` before/after 的失败路径记录；不得把预期日志模板写成已有观测。

## 2. 修复选项评估（仅建议，不实现）

| 方案 | 评估 |
|---|---|
| 只有在目标 CB 没有 pinned owner 时才 clear | **推荐最小方向。** 做 CB 级 helper，扫描所有 mapping group：`s2crs[i].pinned && s2crs[i].cbndx == cbndx`。失败路径和正常 destroy 共用；若有 pinned owner，保留 `context_map`。只看当前 consumer 的 SME index 不够，因为不同 SME 可指向同一 CB。 |
| pinned refcount | 暂不推荐。`pinned` 是 per-SME firmware reservation 标志，扫描使用 `count=1` sentinel；真正需要查询的是“任意 pinned SME 是否持有这个 CB”。新增计数必须处理启动导入、同 CB 多 SME、consumer attach/detach、失败回滚、模块卸载和 secure/static-CB 路径，容易引入第二套生命周期错误。 |
| 失败时恢复 bitmap 原值 | 可行但需要改分配接口携带 ownership/previous-state 信息。CB 分配成功后位图已为 1，失败时仅读取当前位无法区分原先 handoff 预留与本次新分配；简单 snapshot 必须发生在分配之前，且需要覆盖实现回调。比 pinned-owner guard 范围更大。 |
| 禁止 pinned CB 参与失败清理 | 如果指“只要 CB 被任何 pinned SME 引用就不释放”，与第一方案等价，是首选语义。若不论 owner 一律不释放任何失败 CB，会造成普通失败 CB 泄漏，不推荐。 |

另外，`out_clear_smmu` 对 `secure_context_map` 也可能无条件清位（源码 1709–1711）。若 static/secure CB 会经过此分支，应分别明确其 reservation/ownership 语义；不能因为修复 `context_map` 就默认 secure map 也正确。此处属于**待专项确认**，不将其混同为已复现的 pinned 普通 CB 结果。

## 3. 安全 synthetic 测试设计

**生产设备上不可安全做真实 consumer 故障注入。** 匹配 pinned SME 后会直接复用真实 firmware CB；即使随后触发 init failure，init 路径在某些失败点之前已可能写 CB。成功继续到 attach 还可能改写该 SME 的 S2CR。对应硬件 master / CB 的真实 owner 未知，不能用“合成设备无 DMA”作为不影响现有流量的保证。

建议先做**无 MMIO 的 KUnit/host-side fake-SMMU 状态测试**，只调用抽出的 CB pinned-owner/失败释放逻辑，并将 pgtable allocator、寄存器访问替换成 stub。测试前置状态：fake `context_map` 仅保留 pinned 集合 `{0,1,2,3,5}`；fake SME idx0 是 pinned TRANS→CB0（其他用例循环 idx1→CB1、idx2→CB2、idx3→CB3、idx6→CB5）；模拟匹配 consumer 取得 pinned CB，注入 `qcom_alloc_io_pgtable_ops()` 失败（`-ENOMEM`），该失败点早于 `arm_smmu_init_context_bank()` / `arm_smmu_write_context_bank()`；随后请求一个独立、非 pinned fake SME 的普通 bitmap CB。

- **旧逻辑预期（复现）：** cleanup 后 `pinned=1` 但 `context_map[CB]=0`；当 CB 是扫描首个空位时，下一 allocation 返回该 CB。
- **修复逻辑预期：** cleanup 后 `pinned=1` 且 `context_map[CB]=1`；下一普通 allocation 返回其他 clear CB；五个 pinned CB 逐一覆盖。
- **日志模板（测试 harness 新增，不是现有 kernel 日志）：**

```text
PINCB_TEST phase=pre pinned_sme=0 cb=0 context_bit=1
PINCB_TEST event=alloc consumer=synthetic-pinned sid=0x04a0 idx=0 cb=0 owner=pinned
PINCB_TEST event=init_fail point=pgtable_alloc ret=-12 mmio_writes=0
PINCB_TEST event=cleanup cb=0 pinned_owner=1 map_before=1 map_after=<旧逻辑0/修复逻辑1>
PINCB_TEST event=alloc consumer=synthetic-free sid=0x777 idx=<free-sme> cb=<旧逻辑0/修复逻辑其他CB>
PINCB_TEST event=final cb=0 pinned=1 context_bit=<旧逻辑0/修复逻辑1> mmio_reads=0 mmio_writes=0
```

寄存器预期：测试过程完全没有实际 SMMU MMIO；fake S2CR/SMR 保持初值不变，不读取或写入 CBAR、SCTLR、S2CR。allocator 的实际 `CBNDX` 是主要断言。只有这种纯 fake 测试证明 helper 逻辑；它不等同于设备运行验收。若需驱动集成级故障注入，应在可丢弃的虚拟 SMMU/实验环境进行，当前没有证据表明生产设备可作为安全靶机。

## 4. UFS + SMMU 验收边界

- **CONFIRMED（静态 DTS）：** base+stock-DTBO effective UFS host `/soc/ufshc@1d84000` 的 6118–6159 行无 `iommus` 属性；相关评审明确记录当前 host 未注册为 Linux IOMMU consumer。见 `review-ufs-smmu-20261130/report.md:39,70–74`。因此目前不能把 UFS 说成命中 pinned SME/CB，也不能把 UFS 正常 I/O 当作 pinned-CB 生命周期测试。
- **CONFIRMED（已有分离验收）：** SMMU combined PASS 证明 handoff+readonly、DWC3 idx4/CB4 和 ADB；UFS clockfix PASS 是另一个镜像。离线拼出的 `phase2-ufs-smmu.img` 尚无本次实机共存结果（其 `REPORT.md:23–27` 将运行共存列为 HYPOTHESIS/UNKNOWN）。
- **结论：该 cleanup 风险本身不阻止一个边界清楚的“UFS I/O 与 DWC3 使用 SMMU 并发”实机共存验收**，因为当前静态 UFS host 未声明 `iommus`，且只要不人为触发 pinned-domain init failure，路径不会由 UFS 普通 IOMMU attach 命中。该验收仍必须单独跑组合镜像并验证 UFS I/O、DWC3/ADB/ACM 和 SMMU fault；现有材料不构成 PASS。
- **阻塞的结论范围：** 在修复/验证前，不能宣称 pinned-CB 错误回滚安全、任意多 consumer 的 SMMU 生命周期已验收，或 UFS 本身通过 SMMU 翻译。运行态可能不同，测试前应确认 live DT、UFS fwspec/iommu group；若发现 UFS 有 IOMMU mapping，应按真实 SID 重新评估。

推荐表述：“已验证/待验证 UFS 数据路径与 DWC3 SMMU handoff 并发共存；当前可见 DT 未将 UFS 注册为 Linux IOMMU consumer，因此这不是 UFS pinned-CB 路径验收。pinned-CB init-failure cleanup 仍是独立未关闭的软件生命周期风险。”

## 5. 证据索引与 SHA-256

| 对象 | SHA-256 | 行号/用途 |
|---|---|---|
| 合并 `arm-smmu.c` | `5757523a2b6e6780ade150ee28dbc15ac5a9ed160baa371072e152c5646949b1` | 453–479、1413–1715、1724–1762、2088–2111、2174–2201、3532–3599 |
| allocator 头文件 | `bb3edb0d56f1bb17aee60fc2504e219b32ce2242ef3c268561a9cb3589ebb487` | 构建输入 `arm-smmu.h:659–669`；`find_next_zero_bit` + `test_and_set_bit` 的首个空位分配语义 |
| 组合 patch | `baa417865fb8616927eaf3c0bb53e2aa8c77b4e6e2e224bde4dc35ffe9c26aff` | handoff 与 pinned allocation guard 的组合变更；需与最终 merged source 一起读 |
| handoff+readonly PASS | `3b7f1cacb9dbb291fbec2d149741f614d6f86318d606ee1af9e5d09d92a53668` | `COMBINED-PASS.md:9–45` |
| handoff A/B PASS | `dff406d8d54dbc4ef577ec9194828b6c9188a778237821d28bc514d3588b7b7a` | `HANDOFF-AB-PASS.md:10–45` |
| 前置 SMMU handoff review | `51f2b9caec2bd3aa59e2c56683a9cdb9c937dc6d14effe25e5547461c22d9814` | `review.md:8–12,53–59,71–93`；本评审补充失败清理和后续 allocator 顺序条件 |
| base+stock-DTBO effective DTS | `32eeb2ce81ea687bb6503126e257d2b7357cd854851c068af5d7e27a6a4ffef9` | UFS host `:6118–6159` 无 `iommus` |
| UFS/SMMU integration review | `56cca5235e1dcf17b1132165f08dcfe2254d44e034411cdf411b7de098e7368b` | `review-ufs-smmu-20261130/report.md:39,47,53–62,70–74` |
| 离线 UFS+SMMU image report | `phase2-ufs-smmu-20261130/REPORT.md` | `:15–27`；该候选有产物但未设备验收，未在本轮重新计算大镜像哈希 |

## 约 200 字中文总结

**CONFIRMED：** handoff 把 CB0/1/2/3/5 pin 入 map；匹配 pinned SME 的 domain init 若后续失败，`out_clear_smmu` 无条件清 map 位，`s2crs[].pinned` 仍真。普通 consumer 仅在该位成为扫描首个空位时才会复用，不能断言必然立即复用。最小修复是按 CB 扫描全部 pinned SME，失败清理和 destroy 共用保护。生产机真实故障注入可能改写共享 CB，不安全；先用无 MMIO fake 测试。UFS 当前静态 DTS 无 `iommus`，风险不挡“UFS I/O 与 DWC3 SMMU 并发”窄验收，但不得宣称 UFS 是 SMMU consumer，也不能据此关闭多 consumer 生命周期风险。
