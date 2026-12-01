# Multi-Agent Cost Optimization (Orca)

## Goal
Minimize monetary cost and premium-model usage
without sacrificing correctness or safety.

## Orchestration Stack

Delegation runs through the local Orca runtime. There is no T3 account and
no `delegate_task` tool here; the equivalents are the commands below.

- Resolve the CLI once per session: use `$ORCA_CLI_COMMAND` when set,
  otherwise `orca`. Type that executable where `ORCA` appears below.
  On this machine it is `/home/bruce/.orca/cli/bin/orca`.
- Load the version-matched guide before using an area for the first time:
  `ORCA skills get orca-cli` and `ORCA skills get orchestration`.
  Do not guess flags; `ORCA <command> --help` is the fallback.
- Discover, never assume:
  `ORCA agent installed --json` (agents this host can launch),
  `ORCA agent list --json` (running agents and `orcaSessionId`),
  and the model picker for exact provider model ids.
- Installed agent ids on this host: `codex`, `opencode`, `opencode2`,
  `devin`, `hermes`, `qwen-code`, `antigravity`, `pi`, `qoder-cn`.

## Model Routing

| Tier | Agent / model | Use for |
|---|---|---|
| 1 | DeepSeek V4.1 Flash `opencode-go/deepseek-v4.1-flash` | Default coordinator, repo edits, light analysis |
| 2 | Codex GPT-6 Luna `opencode-go/gpt-6-luna` | Low-cost implementation, audit, evidence summary |
| 3 | Devin `--agent devin` (SWE-2.1 Max) | Complex implementation and testing while free |
| 4 | Codex GPT-6.2 Sol `openai/gpt-6.2-sol` | Hard debugging, critical review |
| 5 | Codex GPT-6.2 Astra `openai/gpt-6.2-astra` | Architecture, exceptionally difficult work — explicit user approval required |

`--model` takes an exact provider model id and `--effort` (`low`…`max`) only
alongside `--model`. Verify the id, price and availability in Orca before
delegating; never infer that a model is free.

## Execution Rules
- Prefer direct execution over unnecessary delegation.
- Pick the lightest tier that can finish the task; escalate only on evidence.
- Use isolated worktrees for independent code changes; never let two agents
  edit the same checkout.
- No limit on concurrent delegated tasks; parallelize whenever tasks are
  independent (start at most ~4 workers at once).
- Never allow unbounded retries or recursive delegation. A worker may not
  start workers.
- Run tests before escalating to a premium model.
- Pass concise evidence instead of full conversation history.
- Never automatically enable paid overage or API billing.
- Never push, merge or flash devices without approval.

## Delegation Tiers

### 0. Own subagents (same session, no checkout)
The `subagent` tool (`explore`, `general`) for searching, reading and recon
inside this workspace. Cheapest option; use it before starting a worker.
Results return automatically; no polling.

### 1. Supervised worker (default for cross-model work)

```text
ORCA orchestration worker-start --environment local --worktree current \
  --agent codex --spec-file /tmp/opencode/<slug>.md --json
```

- `--environment local` keeps the run on this machine. Pass it on the
  commands that create or list that Run's tasks and workers too.
- Add `--worktree new-child --name <slug>` whenever the worker will edit
  files, so it gets its own checkout nested under the current one.
- Add `--model`/`--effort` only to match the routing table. Omit them to use
  the agent's configured model.
- `--keep-open` only when the user will keep talking to that worker.
- Start independent workers from **one** shell command, then end the turn.
  Orca wakes the coordinator on `worker_done` or `escalation`; never poll,
  never run watch scripts.
- Keep the `dispatch_id` the start returns. Read the worker with
  `ORCA orchestration worker-read --dispatch <id>`; steer it with
  `ORCA orchestration send --to dispatch:<id> --subject "<topic>" --body "<text>"`.
  Never read or type into a worker's terminal.
- One failing command inside a worker is a result to report, not a failed
  task. Send fixes to the same worker; only re-dispatch on an explicit stop
  reason, and never retry a failed `worker-start` as a fresh start.

### 2. Handoff (no result expected back)

```text
ORCA worktree create --name <slug> --no-parent --agent codex \
  --prompt "<brief>" --json
```

Use when ownership transfers and the user will continue in that workspace.
Report the worktree id and agent handle, deliver the prompt, stop. Do not
track or wait.

## Worker Task Spec

Every spec is self-contained and written to a file, never a heredoc:

1. Target: absolute repo path, branch, worktree, relevant files.
2. Change: what to do and what is explicitly out of scope.
3. Constraints: kernel/device rules, style, do not touch unrelated files.
4. Evidence: the exact command or check that proves completion.
5. Deliverable: the report shape (what changed, tests run, risks, blockers).
6. Forbidden: no push, merge, flash, bootloader/vbmeta change, secret
   handling, or new paid billing unless this spec says so and approval is on
   record.

Workers start with fresh context: include paths and facts, not "as we
discussed". Never put credentials, device secrets or private keys in a spec.

## Escalation
DeepSeek → Luna → Devin (when free) → Sol.
Astra requires explicit approval.
Escalate with evidence: failing output, the hypothesis already ruled out, and
the exact question. Report the worker's effort from `--effort`, not from any
numeric `reasoning_effort`.

## Device & Repo Safety
`fx3_device_analysis/DEVICE_AUTHORIZATION.md` grants standing approval for
Find X3 operations, and that approval extends to workers this project
starts. It does not extend past this repo or this device.

- One reviewed run per image; no unbounded retries.
- Preserve first-run evidence; never overwrite a capture.
- Record root cause before clearing `STOP_ALL_TESTS`.
- Bootloader unlock/relock, userdata wipe, slot or vbmeta/verity changes,
  and any operation without a tested path back to stock #155 still need
  explicit approval.

## Reporting
Report changes, tests, risks, delegated agents and models, dispatch ids,
and actual usage when available. Summarize a worker's evidence; rerun a check
only for a gap or a contradiction.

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
- When a delegation produced a committed deliverable, record the dispatch
  spec and id with that evidence.
