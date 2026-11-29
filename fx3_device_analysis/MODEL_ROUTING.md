# Model routing notes (project-local)

The workspace AGENTS.md defines the general cost policy. These are the
project-specific overrides agreed during the Find X3 5.15 bring-up.

## Delegation defaults

| Role | Provider / model | Options |
|---|---|---|
| Coordinator / light implementation | `opencode` `deepseek-v4.1-flash` | variant as configured |
| Free implementation and builds | `acpRegistry_devin` `swe-2-1-medium` | mode=accept-edits, thought_level=max |
| Static research / review | `codex` `gpt-6-luna` | reasoningEffort=max, serviceTier=default |
| Hard debugging / critical review | `codex` `gpt-6.2-sol` | **reasoningEffort=high** (not max) |
| Architecture / exceptional risk | `codex` `gpt-6.2-astra` | requires explicit user approval |

## User instruction (2026-11-29)

> "强模型后续不用 MAX 哈，用 High 就行，本次算了"

- Applies to strong models (Sol, Astra): use `reasoningEffort=high`.
- The Sol blocker analysis started before this instruction (`max`) was
  allowed to finish as a one-off.
- Luna keeps `max`; it is the cheap tier and the difference is small.
- Never enable paid overage or API billing without the user's approval.
