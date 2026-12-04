# Model routing notes (project-local)

The workspace AGENTS.md defines the general cost policy. These are the
project-specific overrides agreed during the Find X3 5.15 bring-up.

## Delegation defaults

| Role | Provider / model | Options |
|---|---|---|
| Coordinator / light implementation | `opencode` `deepseek-v4.1-flash` | variant as configured |
| Free implementation and builds | `acpRegistry_devin` `swe-2-1-medium` | mode=accept-edits, thought_level=max |
| Cost-effective analysis (cheap but slow) | `codex` `gpt-6-luna` | reasoningEffort=max, serviceTier=default |
| Cheap config/diff analysis | `opencode` `opencode-go/deepseek-v4.1-flash` | variant=high; **use opencode provider, not codex's opencode-go model** |
| Structural/source analysis | `opencode` `opencode-go/glm-5.3` | variant=high; **use opencode provider, not codex's opencode-go model** |
| Hard debugging / critical review | `codex` `gpt-6.2-sol` | **reasoningEffort=high** (not max) |
| Strong model alternative | `acpRegistry_devin` `claude-opus-5-5-medium` | mode=accept-edits, thought_level=high (max only for the hardest root-cause) |
| Strong model with explicit high | `codex` `ninerouter/kiro-a/claude-opus-5.5` | reasoningEffort=high (only value) |
| Strong model via opencode | `opencode` `opencode/claude-opus-5-5` | variant=high |
| Architecture / exceptional risk | `codex` `gpt-6.2-astra` | requires explicit user approval |

## Tier clarification (2026-11-29)

Luna MAX is a **cost-performance** model, not a strong model. It is cheap
and slow; use it when latency does not matter and the task needs a lot of
reading. Strong models are Sol, Gemini 4 Neon and Opus 5.5 (see below).

## User instruction (2026-11-29)

> "强模型后续不用 MAX 哈，用 High 就行，本次算了"

- Applies to strong models (Sol, Astra): use `reasoningEffort=high`.
- The Sol blocker analysis started before this instruction (`max`) was
  allowed to finish as a one-off.
- Luna keeps `max`; it is the cheap tier and the difference is small.
- Never enable paid overage or API billing without the user's approval.

## Opus 5.5 note (2026-11-29, corrected 2026-11-30)

Devin exposes `claude-opus-5-5-medium` with `mode` plus a real
`thought_level` option (`low|medium|high|xhigh|max`, default high). The
earlier note that effort was fixed at medium was wrong. Use
`thought_level=high` for strong-model work and `max` only when the
problem genuinely needs it.

Other approved Opus routes:

- `codex` / `ninerouter/kiro-a/claude-opus-5.5` (reasoningEffort=high)
- `opencode` / `opencode/claude-opus-5-5` (variant=high)
- `claudeAgent` / `claude-opus-5-5` (effort=high)

All are available; pick by cost and availability, and record which one
ran.

## Opus usage policy (2026-11-30)

User instruction: **only genuinely hard problems may use Opus.** Routine
analysis, log reading, ICC/provider checks, builds and ordinary
implementation go to Luna MAX or SWE-2.1 MAX. Escalate to Opus only for
hard hardware/protocol root-cause work where cheaper models have already
produced evidence and are stuck; report why Opus was needed.

## Free-model pool for simple tasks (operator-approved 20261204)

Simple/file-scoped, artifact-verifiable tasks draw RANDOMLY from
this pool (spread load, dodge per-model throttles). On 429/overload,
retry the SAME brief on a different pool member (failover, no
re-briefing). Resolve exact IDs via orchestrator_capabilities at
dispatch — they rotate.

| Model | Provider | Options | Notes |
|---|---|---|---|
| `opencode/deepseek-v4.1-flash-free` | opencode | variant low/high/max | pool主力 |
| `opencode/flint-40b-free` | opencode | variant …/max | |
| `custom/dgg/grok-4.6-free` | BANNED (operator 20261204, never dispatch) | |
| `opencode/hy4-flash-free` | opencode | variant none/high | |
| `opencode-go/iceman-contributor-free` | opencode | (none) | |
| `opencode/iceman-free` | opencode | (none) | |
| `opencode/mimo-v2.6-flash-free` | opencode | (none) | |
| `opencode/nemotron-3.5-lightning-free` | opencode | (none) | |
| `opencode-go/beam-contributor` | opencode | variant … | Beam Contributor, 免费额度 |
| `acpRegistry_devin` `swe-2-1-medium` | devin | thought_level=max | 免费；思考久，并发≤2，派长活不派急活 |
| `acpRegistry_devin` `swe-2-flash-medium` | devin | thought_level=max | 免费；flash 快版 (20261204 加入) |

Concurrent worker pool (operator-approved 20261204) — all four
approved for parallel implementation work (breadth cap ~4 total):

| Worker | Provider | Model | Setting |
|---|---|---|---|
| Luna MAX | codex | `gpt-6-luna` | reasoningEffort=max |
| Devin SWE 2.1 MAX | acpRegistry_devin | `swe-2-1-medium` | thought_level=max (thinks long; ≤2 concurrent Devin) |
| DeepSeek V4.1 Flash MAX | opencode | `opencode-go/deepseek-v4.1-flash` | variant=max |
| Spark 1.3 XHigh | opencode | `opencode-go/muse-spark-1.3-contributor` | variant=xhigh |

Depth ≤2 hops, no recursive delegation; coordinator verifies
cheaply (grep/SHA/make) before commit; model/provider switches
need operator approval.

## Additional worker lanes (operator-approved 20261204)

| Lane | Provider | Model ID | Options | Use |
|---|---|---|---|---|
| Kiro Haiku 5.5 | `acpRegistry_kiro_cli` | `claude-haiku-5.5` | `mode` (vibe/spec/quick-spec/bug-fix/plan/autonomous/semantic_reviewer), `effortLevel` (low..max), `thinking` on/off | Preferred fast lane for bounded, mechanical, file-scoped work (marker-only edits, repacks, checklist/doc updates) where Luna MAX is overkill |

Rationale (operator): Luna MAX is thorough but slow on marker-only tasks; try Kiro Haiku 5.5 for those.
Judgment/forensics stay with Sol; heavy integration stays with Spark XHigh.
