# IOMMU provider contract fix — offline DT implementation and GDSC static adjudication

2026-11-29. 本目录 `fx3_device_analysis/iommu-provider-contract-fix-20261129/` 为独占输出。未修改/回滚共享源码、Kbuild、PROGRESS、原报告或既有候选；未创建 checkout/worktree/子代理；未做 ADB/fastboot/ARTEMIS/设备/SMC/MMIO/模块加载；未做 kernel/module build 或 boot image 打包；不输出设备执行 wrapper。本报告只授权后续 root review，不授权上机。

## Bottom line

1. **DT transform PASS**：以已实测 7216 系 `ssphy-reg-contract-repair-20261129/candidate/dtb-v3e.dtb` 和同一任务 stock DTBO entry0 为唯一基线，生成 `out/after-base.dtb` 与 `out/after-effective.dtb`。没有使用旧 3ff6 草稿整树覆盖，没有恢复 15 项寄存器表或 `ffffffff` init sentinel。
2. **PCIE TBU clock 已从 stale GCC index 3 修为 index 4**，并用 actual `gcc-sm8250.ko` ELF relocation validator 验证：slot 3 落在 `gpll9+0x40`，slot 4 落在 `gcc_aggre_noc_pcie_tbu_clk+0x18`。negative fixture 中保留 index 3 的 effective DTB 被 validator 明确拒绝；这不是 header-only 断言。
3. **10 个 TBU `qcom,iova-width`、 `dma_dev`/CMA 和 14 个 USBPD IIO 动态 rebasing 已合并**。最终 SMB5 effective phandle fixed point 为 `0x7ad`；IIO provider 仍解析到 `/soc/qcom,spmi@c440000/qcom,pm8150b@2/qcom,qpnp-smb5`。
4. **base semantic diff 严格限定为 13 个条目**：10 个 TBU 各加 `qcom,iova-width`（PCIe TBU 同节点另改 `clocks`）、`linux,cma` 加 `phandle`、新增 `/soc/dma_dev`、PDPHY `io-channels` 动态重指向。无新增/猜造 power-domain、reset、TCSR 或 reg 地址。effective diff 中另有一个已分类的 stock-DTBO phandle 机械 rebase 集合：398 个条目的所有变化 u32 均严格 `+1`，源于 `linux,cma` 消耗一个新增 base phandle；它不改变逻辑 provider/consumer 关系。
5. **GDSC 静态裁定不是 “ownership unknown” 的重复**：
   - 独立 `qcom,gdsc` regulator probe 若绑定会无条件写 GDSCR：整寄存器 read+write，清 `HW_CONTROL(bit1)` 和 `SW_OVERRIDE(bit2)`。
   - GCC probe 的 `gdsc_init()` 若绑定会对四个同地址 GDSCR 执行 locked RMW：`HW_CONTROL/SW_OVERRIDE/EN_REST_WAIT/EN_FEW_WAIT/CLK_DIS_WAIT` mask；actual MMIO write 仅在当前 masked bits 已不同步时发生。若硬件已 ON，VOTABLE 分支另以 bit0=0 为目标做 RMW vote，实际写同样仅在 bit 不同时发生。
   - 当前 32 模块 baseline 中 **genpd late-unused poweroff: static NO**。`genpd_power_off_unused` 是 built-in `late_initcall_sync`；GCC 是 userspace initramfs 之后才加载的模块，GDSC domains 注册时该 late initcall 已过去。
   - 当前 effective DT 中 **genpd consumer/runtime callback: static NO current consumer**。GCC node 没有 `#power-domain-cells`，且没有任何 `power-domains` specifier 指向 GCC；唯一 specifier 是 disabled `qcom,mdss_rotator@aea8800` 指向 `qcom,mdss_mdp@ae00000`（cells=0）。
   - 两个软件接口共享同一硬件寄存器且无跨接口锁/统一 vote/keepalive。当前没有真实 simultaneous genpd+regulator consumer pair；但一旦未来加入 power-domain consumer 或 manual attach，同时 TBU regulator enable/disable，就存在真实 bit0 ownership 冲突风险。此任务是审查建议：**不要删除任一接口，也不要新增 power-domain consumer**。

## 1. DT artifacts and validation

| artifact | SHA-256 |
|---|---|
| `out/before-base.dtb` | `2800295f7065db99cca0e1f5daa044bdaab60b0fc126105b3987c6040111381f` |
| `out/before-effective.dtb` | `9b5596ee794a7323aac4f3b09cdeb2441d0f71625174f4d7457da7394e512c27` |
| `out/after-base.dtb` | `712f5f1e832b36b7c69c485deec35020d06d704e89106230b2f7935ac12420e0` |
| `out/after-effective.dtb` | `6fa540c7c0e2109ae1de99e70b4bd472b6c73a1188efe2f8ca178595a4942f23` |

Host validation artifacts:

- transform/validator: `tools/dt_transform.py`, reusable FDT parser `tools/fdtlib.py`
- base diff: `evidence/semantic-diff-base.json`
- complete effective diff: `evidence/semantic-diff-effective.json`
- classified mechanical rebase subset: `evidence/semantic-diff-effective-phandle-rebase.json`
- aggregate validation: `evidence/dt-transform-validation.json`

Preservation checks are PASS:

- SSPHY0 `qcom,qmp-phy-reg-offset`: exact 13 entries, byte hash pinned.
- SSPHY0 `qcom,qmp-phy-init-seq`: exact 144 pairs, no `ffffffff`, byte hash pinned.
- SSPHY1 remains `status="disabled"`.
- TLMM `gpio-reserved-ranges` remains `<28,4,40,4>`.
- SSPHY/USB clock and reset properties were not part of the logical delta.
- `/reserved-memory/linux,cma` remains `shared-dma-pool`, reusable, 4 MiB alignment, 32 MiB size, `linux,cma-default`, no `no-map`; only one phandle was added.
- `/soc/dma_dev` contains only `compatible="qcom,iommu-dma"` and `memory-region` to that CMA node; no `dma-coherent`.

## 2. Actual-ELF clock validator and negative fixture

Validator: `tools/elf_clock_validator.py`. It parses `readelf -sW/-rW` output from the pinned unstripped actual provider `gcc-sm8250.ko` sha256 `fd5e24de433c4b9b22098928c626fdf08751696d9ad27d5311277aa23e9603b2` and decodes the `.data` `gcc_sm8250_clocks` relocation table.

Machine results:

- positive: `evidence/elf-clock-validation-positive.json` — PASS, DT uses `<gcc 4>`.
- negative: `evidence/elf-clock-validation-negative-old3.json` — FAIL/reject, fixture uses stale `<gcc 3>`.
- fixture summary: `fixtures/clock-validator-fixture-results.json`.

Exact decoded facts:

| slot | relocation offset | target | resolved object |
|---:|---:|---:|---|
| 3 | `.data+0x108` | `.data+0xa60` | `gpll9+0x40` |
| 4 | `.data+0x110` | `.data+0xb00` | `gcc_aggre_noc_pcie_tbu_clk+0x18` |

Therefore stale `<gcc 3>` is a real provider-contract defect, but still not a proven device failure because the SMMU/TBU consumer was not loaded in the measured baseline.

## 3. GDSC write-path machine table

Machine table: `evidence/gdsc-writepath-consumer-machine.json`; compact row table: `evidence/gdsc-consumer-machine.tsv`.

### 3.1 DT consumer/provider scan

Four independent regulator nodes exist, have no `status` property (DT-enabled), and are linked exactly from the four MNOC TBUs:

| TBU | regulator node | physical GDSCR | GCC genpd index | DT consumer class |
|---|---|---:|---:|---|
| `mnoc_hf_0_tbu@1518d000` | `/soc/qcom,gdsc@17d050` | `0x17d050` | 7 | possible-declared-not-active-bound |
| `mnoc_hf_1_tbu@15191000` | `/soc/qcom,gdsc@17d058` | `0x17d058` | 8 | possible-declared-not-active-bound |
| `mnoc_sf_0_tbu@151a5000` | `/soc/qcom,gdsc@17d054` | `0x17d054` | 9 | possible-declared-not-active-bound |
| `mnoc_sf_1_tbu@151a9000` | `/soc/qcom,gdsc@17d06c` | `0x17d06c` | 10 | possible-declared-not-active-bound |

“possible” here is precise: node status is enabled-by-absence and `gdsc-regulator.ko`/`gcc-sm8250.ko` are in the measured 32-module baseline, but offline evidence does **not** equate module load with driver bind, regulator enable, or TBU consumer activity. `arm_smmu.ko` is not in that 32-module baseline.

The effective DT contains exactly one `power-domains` property:

- consumer `/soc/qcom,mdss_rotator@aea8800`, status `disabled`;
- provider `/soc/qcom,mdss_mdp@ae00000`, `#power-domain-cells=0`, raw specifier `<0x24b>`;
- it does not map to any of the four GCC TBU GDSCs.

GCC `/soc/qcom,gcc@100000` has `#clock-cells=1` and `#reset-cells=1`, but **no** `#power-domain-cells`.

### 3.2 Write-path verdicts

| path | static verdict | fields/semantics | lock/vote/keepalive adjudication |
|---|---|---|---|
| independent gdsc regulator probe | **conditional yes: yes iff probe/bind runs** | read GDSCR; write whole register with bits 1/2 cleared. No clk-dis-wait property, so no wait-field write; no bit0 vote in probe. | no proxy properties on these nodes, so no proxy keepalive vote. Whole-register software RMW; no lock shared with GCC. |
| independent regulator enable | **conditional: only if a consumer enables it** | read GDSCR, reject if HW-control set, write whole register with `SW_COLLAPSE(bit0)=0`, poll PWR_ON. | regulator/ww mutex serializes this regulator only; no coordination with GCC genpd. |
| independent regulator disable | **conditional: only if consumer disable/cleanup runs** | write whole register with `SW_COLLAPSE(bit0)=1`; `qcom,no-status-check-on-disable` means no status poll. | direct bit0 write; no collapse-vote property, no cross-interface arbitration. |
| GCC `gdsc_init()` | **conditional yes: yes iff GCC probe/bind runs** | true `regmap_update_bits` locked RMW on mask bits 1/2 and wait fields 12–23; the actual MMIO write is conditional on the current masked bits differing. Then it reads PWR_ON. If already ON, the VOTABLE path targets bit0=0 as an HLOS vote, again with write suppression if the bit already matches. | GCC regmap locking is private to GCC regmap; not shared with independent gdsc regmap. |
| genpd late-unused poweroff | **NO in actual 32-module baseline** | would write bit0=1 only if domain existed before built-in `late_initcall_sync` and met unused/ON conditions. GCC module registers after that point in this boot design. | missing runtime gate only for a changed future design: prove registration time relative to late init and command-line `pd_ignore_unused`. Current cmdline has no `pd_ignore_unused`, but it is moot after late init passes. |
| genpd attach/runtime resume/suspend | **NO current consumer** | if ever attached, power-on writes bit0=0 and power-off writes bit0=1. | no current DT parse path: no GCC `#power-domain-cells`, no GCC specifier, no consumer. Future addition requires policy review before implementation. |

### 3.3 Collision/ownership adjudication

Static answers:

- **Do the two interfaces cover the same physical registers? YES.** The independent nodes use `reg=0x17d050/58/54/6c`; GCC objects use offsets `0x7d050/58/54/6c` relative to GCC base `0x100000`, yielding the same addresses.
- **Is there a current simultaneous real consumer pair? NO.** There is no genpd consumer at all; the regulator consumer is declared by DT but not runtime-active in the baseline.
- **Can both interfaces write overlapping fields if their respective paths run? YES.** Probe initialization paths both target bits 1/2/wait fields: the independent regulator probe always issues its whole-register write, while GCC update_bits writes only if the masked value differs; runtime power operations can both target bit0.
- **Is there a shared kernel lock, common vote count, or keepalive preventing a race? NO.** Each side has only its private framework/regmap serialization. VOTABLE in GCC means HLOS vote semantics for bit0, but the independent regulator driver treats the same bit as its direct collapse control and has no collapse-vote property here.
- **May we infer “no consumer therefore never writes”? NO.** Even with zero consumers, regulator probe and GCC `gdsc_init()` each have unconditional-if-probe writes. Consumer absence only rules out later enable/disable/runtime callbacks, not initialization writes.
- **May we infer an active device failure? NO.** Actual bind state, initial hardware PWR_ON state, other-master votes, and timing are runtime facts not available offline.

Policy consequence: retain both existing interfaces unchanged in this DT. Do not delete the independent regulator nodes, do not remove GCC GDSC objects, and do not add `power-domains` to TBUs. Any future provider-only or consumer design must first implement an ownership gate proving either exclusive use of one interface or a safe hardware voting model/order for bit0.

## 4. SMMU/provider-only boundary that remains

Accepted ABI is field-layout-only as reviewed; this task did not rescan DWARF. `register_iommu_sec_ptbl` remains a compiled inline zero stub in this configuration and is not reopened as an SCM blocker.

The following remain true and are not weakened by the DT fix:

1. `arm_smmu_device_reset()` performs broad SMR/S2CR/context-bank reprogramming in the non-GVM configuration; `qcom,skip-init` is not consumed by this 5.15 driver.
2. Bootloader-entry SMR/S2CR/CB/TLB state, active masters relying on old translations, and SMMU/TBU power/clock state are unknown offline. This task does not pretend to prove them.
3. A future provider-only stage must contain **no USB controller or other DMA consumer**. Required static ordering is GDSC/regulator/clock providers first, then `iommu-logger.ko`, `qcom_iommu_util.ko` bound to `/soc/dma_dev`, and only then `arm_smmu.ko`; DWC3 or other consumers may be allowed only after the provider gate.
4. Do not change bypass policy, do not use `qcom,skip-init`, and do not add any skip-init/bypass hack merely to pass a gate.

Remaining on-device gates, expressed as required evidence rather than commands:

- exact provider registration/bind evidence for `qcom,gcc-sm8250`, all four `qcom,gdsc` regulator nodes, `/soc/dma_dev`, ten TBUs, and apps-SMMU;
- regulator acquisition result for each MNOC TBU and whether any regulator enable actually occurs;
- GDSCR read-only before/after evidence around each write path, including bit0/bit1/bit2/wait fields and other-master vote implications;
- proof that no genpd consumer attached to the four GCC TBU domains before any future policy change;
- first SMMU cfg/reset error or success evidence, plus ownership impact assessment before any consumer probe.

These are gates for a separately authorized execution agent; this task supplies no device command wrapper.

## 5. Files

Primary outputs are under `out/`, `evidence/`, `fixtures/`, `tools/`, and `logs/` in this private directory. Input/output SHA-256 inventory is `SHA256SUMS.txt` plus category detail in `input-output-sha-manifest.json` (both generated after this report; the checksum file excludes itself).
