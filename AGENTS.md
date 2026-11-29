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

## Version Control Discipline

The workspace `/home/bruce/kernel_build` is a git repository
(remote: `git@github.com:toraidl/oneplus11_a16_kernel.git`, branch `master`).
It tracks text evidence only; large binaries are excluded via `.gitignore`
and remain hash-pinned in SHA256SUMS/diagnostic manifests.

- **Every major update is committed atomically.** One PROGRESS.md entry,
  one device-run record, one completed offline delivery or one review
  decision = one commit. Do not batch unrelated events.
- A commit includes: the report/summary, its supporting text evidence
  (manifests, validator JSON, logs, builder scripts, patches) and the
  PROGRESS.md entry — nothing else.
- Commit promptly after the milestone is recorded; do not leave completed
  milestones uncommitted while starting new work.
- Do not commit in-flight/incomplete work. If a stage is interrupted,
  say so in the commit message rather than pretending completion.
- Never commit device secrets, credentials, or partition images.
  Large binaries stay out of git; verify `.gitignore` before adding
  new artifact types.
- Push to origin after each atomic commit unless the user says otherwise.
