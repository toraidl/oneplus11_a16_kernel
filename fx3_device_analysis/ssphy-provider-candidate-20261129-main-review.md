# SS PHY candidate: main review, device execution held

Candidate image: 9073883bb9c3e85afdf39b3fb905c70da4113f952c113947790e456ff249f947.

Reviewed the completed candidate report, all 53 SHA manifest entries, resource observer, conditional load block, baseline-preservation audit, and probe clock-acquisition source. No device operation was performed by the main thread. The completed builder task is closed; the independent OpenCode clock/reset audit remains active.

## Package review

The package retains the proven Image, mapped DTB, cmdline and 31 baseline modules, and adds one SS PHY module. Existing strict ABI evidence checks 32 modules / 1,487 imports with zero mismatch or untracked symbols. The source gate identifies the target by OF full path, compatible and register address instead of inheriting the old 88eb000 directory assumption. Module loading is conditional on PDPHY binding and target DT/platform association.

The seven IRQ actions are observed before SS PHY load; they are not an automated seven-action success gate. Runtime review must still inspect their complete raw rows. Baseline load/bind evidence must remain separate from actual PHY initialization.

## Blocking clock-contract question

The effective target DT aux_clk specifier is GCC 0xc2 (194). The stock gcc-kona header defines GCC_USB3_PRIM_PHY_AUX_CLK as 194. The inspected 5.15 gcc-sm8250 header defines primary AUX as 185 and GCC_USB3_SEC_PHY_PIPE_CLK as 194. The SS PHY probe calls clk_set_rate(aux_clk, clk_round_rate(aux_clk, ULONG_MAX)) before publishing the provider, so this is relevant to the provider-only experiment, not just a later DWC3 PHY-init stage.

Current source header values do not alone prove the actual packed GCC module's dispatch table. The active independent clock audit must verify that exact artifact and its build provenance, including any existing legacy-index compatibility mapping. The audit has received this finding. Until it resolves the actual numeric contract, this candidate is not authorized for a device boot. Do not suppress the normal probe operation or treat ABI CRC success as a clock-ID check.

## Observer robustness follow-up

The metadata loops in source/ssphy_runtime.c.inc use nrefs >= 8 (and nr >= 8) for every iteration, instead of validating that the current indexed eight-byte tuple was actually read. String copying also lacks a remaining-property-length bound. The frozen expected properties have six clock tuples and two reset tuples, but a truncated or inconsistent live property could make the observer report uninitialized bytes or read beyond a string buffer. Before any revised candidate, bound both tuples and names by actual returned property lengths; reject inconsistent shapes and preserve capture without loading SS PHY. This is an observer issue, not evidence of a driver or device failure.

No PHY bind, PHY initialization, UDC, gadget, data transfer, or new device result is claimed. After the clock findings and candidate revision are reviewed, a separately scoped execution subagent will handle preflight, automatic snapshots and at most one temporary boot. The main thread will only review.
