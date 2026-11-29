# Model routing notes (project-local)

The workspace AGENTS.md defines the general cost policy. These are the
project-specific overrides agreed during the Find X3 5.15 bring-up.

## Delegation defaults

| Role | Provider / model | Options |
|---|---|---|
| Coordinator / light implementation | `opencode` `deepseek-v4.1-flash` | variant as configured |
| Free implementation and builds | `acpRegistry_devin` `swe-2-1-medium` | mode=accept-edits, thought_level=max |
| Cost-effective analysis (cheap but slow) | `codex` `gpt-6-luna` | reasoningEffort=max, serviceTier=default |
| Hard debugging / critical review | `codex` `gpt-6.2-sol` | **reasoningEffort=high** (not max) |
| Strong model alternative | `acpRegistry_devin` `claude-opus-5-5-medium` | mode=accept-edits; no effort option, fixed medium |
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

## Opus 5.5 note (2026-11-29)

User asked to add "Devin's Opus 5.5 high" to the strong-model list.
Checked capabilities: Devin exposes `claude-opus-5-5-medium` with only a
`mode` option, so its effort is fixed at medium; there is no high knob on
that entry. If a real "high" is required, use one of:

- `codex` / `ninerouter/kiro-a/claude-opus-5.5` (reasoningEffort=high)
- `opencode` / `opencode/claude-opus-5-5` (variant=high)

All three are approved for future use as strong models; pick by cost and
availability, and record which one ran.
