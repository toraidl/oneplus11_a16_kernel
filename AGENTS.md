# Multi-Agent Cost Optimization

## Goal
Minimize monetary cost and premium-model usage
without sacrificing correctness or safety.

## Model Routing
1. DeepSeek V4.1 Flash:
   Default coordinator and lightweight executor.
2. Codex gpt-6-luna Max:
   Low-cost implementation, audit and analysis.
3. Devin SWE-2.1 Max:
   Complex implementation and testing while free.
4. Codex 6.2 Sol:
   Complex debugging and critical code review.
5. Codex 6.2 Astra:
   Architecture and exceptionally difficult tasks.
   Explicit user approval required.

## Execution Rules
- Prefer direct execution over unnecessary delegation.
- Query available T3 providers and models first.
- Use delegate_task for supported cross-model delegation.
- Never assume a model is free without verification.
- No limit on concurrent delegated tasks; parallelize whenever tasks are independent.
- Use isolated worktrees for independent code changes.
- Never allow unbounded retries or recursive delegation.
- Run tests before escalating to premium models.
- Pass concise evidence instead of full conversation history.
- Never automatically enable paid overage or API billing.
- Never push, merge or flash devices without approval.

## Escalation
DeepSeek → Devin (when free) → Codex Sol
Codex Astra requires explicit approval.

## Reporting
Report changes, tests, risks, delegated models,
and actual usage when available.
