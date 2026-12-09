# Multi-Agent Cost Optimization (T3 Code)

## Goal
Minimize monetary cost and premium-model usage
without sacrificing correctness or safety.

## Orchestration Stack

Delegation runs through T3 Code. The cross-model entry point is
`delegate_task`; same-provider work uses the native `subagent` tool.

- Call `orchestrator_capabilities` once per thread before the first
  `delegate_task` (again only after an error or a user-named provider
  change). Discover exact provider/model IDs there; never guess.
- A cross-model task uses:

  ```text
  delegate_task({
    task: "<self-contained brief>",
    title: "<short title>",
    role: "research" | "implementation" | "review",
    isolation: "shared" | "worktree",
    mode: "async",
    target: {
      providerInstanceId: "<provider>",
      model: "<exact model id>",
      options: { ... }
    }
  })
  ```

  Use `isolation: "worktree"` whenever the child edits files; use
  `shared` for read-only analysis in this checkout.
- The call returns a `taskId` and a `link`. Keep both. Completion arrives
  as a delegated-task message; do not poll with `task_status`, sleep
  loops, watchers or monitors.
- Follow a running delegate's `next` field when it asks for one. A new
  review or re-check is a new `delegate_task`, not a message into the old
  run. Stop work that is replaced or no longer needed with `task_cancel`.
- T3 tools may load late. Try the name once before treating it as absent.
- A child must do the work itself; it may not start further workers unless
  its brief explicitly says so.

## Model Routing

| Tier | Agent / model | Use for |
|---|---|---|
| 1 | DeepSeek V4.1 Flash `opencode-go/deepseek-v4.1-flash` | Default coordinator, repo edits, light analysis |
| 2 | Codex GPT-6 Luna `codex/gpt-6-luna` | Low-cost implementation, audit, evidence summary |
| 3 | Devin SWE-2.1 Max `acpRegistry_devin/swe-2-1-medium` | Complex implementation and testing while free |
| 4 | Codex GPT-6.2 Sol `codex/gpt-6.2-sol`; Claude Opus 5.5; Antigravity Neon Medium | Hard debugging, critical review; Neon is the same tier as Sol/Opus 5.5 and is reserved for genuinely hard problems |
| 5 | Codex GPT-6.2 Astra `codex/gpt-6.2-astra` | Architecture, exceptionally difficult work — explicit user approval required |


Verify the exact model id, price and availability before delegating; never
infer that a model is free. Omit provider-specific effort options only when
the model does not expose them.

## Execution Rules
- Prefer direct execution over unnecessary delegation.
- Pick the lightest tier that can finish the task; escalate only on evidence.
- Use isolated worktrees for independent code changes; never let two agents
  edit the same checkout.
- No limit on concurrent delegated tasks; parallelize whenever tasks are
  independent (start at most ~4 workers at once).
- Never allow unbounded retries or recursive delegation.
- Run tests before escalating to a premium model.
- Pass concise evidence instead of full conversation history.
- Never automatically enable paid overage or API billing.
- Never push, merge or flash devices without approval.

## Delegation Tiers

### 0. Own subagents (same session, no checkout)
The native `subagent` tool (`explore`, `general`) for searching, reading and
recon inside this workspace. Cheapest option; use it before starting a
cross-model worker. Results return automatically; no polling.

### 1. Cross-model delegate (default for specialist work)
Use `delegate_task` with a self-contained brief, an explicit exclusive write
area for edits, and the lightest capable target. For read-only work use
`isolation: "shared"`; for code changes use `isolation: "worktree"`.
Report the returned task link and model in the coordinator response.

### 2. Handoff (no result expected back)
Use a T3 thread/handoff only when the user will continue in that workspace.
Deliver the brief, record the thread or worktree identity, stop. Do not track
or wait.

## Problem Ownership and Context Reuse

Each active problem line has one owner: the agent/model that produced the
current hypothesis or patch. Follow-ups on that line go back to the same
owner before another model is tried.

- **Owner continuation (cost-saving).** For the owner's own refinement —
  new run evidence, a patch revision, a build or log follow-up — continue
  the existing child thread with `t3_thread_send` on its `childThreadId`.
  A send to a finished child starts a new task but keeps that thread's
  earlier context by default; `freshContext: true` would clear it. Reusing
  the thread preserves the provider session/prefix cache and is cheaper
  than a new delegate.
- **Independent review or re-check.** A new review or re-check is a new
  `delegate_task` with a self-contained brief, not a message into the old
  run. This is the harness rule and keeps the review unanchored.
- **Switch owner only on evidence:** a new problem domain, two failed
  owner attempts on the same blocker, an explicitly falsified hypothesis,
  or the owner/model being unavailable. Record the reason, the old owner
  and the new owner's task link with the evidence.
- **Delta brief.** When continuing or re-delegating, send only the prior
  conclusion and report path, the new evidence and one specific question.
  Do not replay the full log or conversation.
- **Independent parallel analysis** is allowed, but it is a separate
  `delegate_task` with a different model/thread and must not edit the
  owner's output directory. Use it to cross-check, not to replace the
  owner silently.
- Native `subagent` may continue a same-provider child with `sessionID`;
  cross-provider T3 delegates continue through the child thread.

## Worker Task Spec

Every brief is self-contained and written to a file or message, never
assembled from conversation memory:

0. Role: open with the **expertise and responsibility** the worker should
   adopt, for example "You are a senior Linux kernel IOMMU/display
   bring-up engineer responsible for…". Do not put the provider, model or
   effort in the prompt (`You are Codex … (reasoningEffort=max)`); those
   are set in `target` and recorded in the task link. Repeating them adds
   no capability and can bias the answer.
1. Target: absolute repo path, branch, worktree, relevant files.
2. Change: what to do and what is explicitly out of scope.
3. Constraints: kernel/device rules, style, do not touch unrelated files.
4. Evidence: the exact command or check that proves completion.
5. Deliverable: the report shape (what changed, tests run, risks, blockers).
6. Forbidden: no push, merge, flash, bootloader/vbmeta change, secret
   handling, or new paid billing unless this brief says so and approval is on
   record.

Workers start with fresh context: include paths and facts, not "as we
discussed". Never put credentials, device secrets or private keys in a brief.

## Escalation
DeepSeek → Luna → Devin (when free) → Sol / Opus 5.5 / Neon Medium for genuinely hard problems.
Astra requires explicit approval.
Escalate with evidence: failing output, the hypothesis already ruled out, and
the exact question. Report the model and its configured effort, not an
invented numeric reasoning setting.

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
Report changes, tests, risks, delegated agents and models, and task links
when available. Summarize a worker's evidence; rerun a check only for a gap
or a contradiction.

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
- When a delegation produced a committed deliverable, record the task link
  and model with that evidence.

## Sub-agent delegation policy (operator-approved 20261204)

- Depth cap: coordinator -> worker -> subworker MAX (2 hops). A
  subworker MUST NOT delegate further. No recursive/autonomous
  fan-out; every delegation is coordinator-authorized in-brief.
- Breadth cap: ~4 concurrent workers. Free-tier models throttle
  (429 seen on DeepSeek) — stagger on limit, do not hammer.
- Leaves prefer free/cheap models (Beam Contributor,
  ninerouter/deepseek-v4.1-flash — resolve exact IDs via
  orchestrator_capabilities at dispatch; Iceman unconfirmed, verify
  before use) for MECHANICAL, file-scoped, artifact-verifiable
  tasks only (per-file port, checklist, log parse). Briefs carry
  full context; results must include unified diffs + exact verify
  commands + logs. Failed verification = rework, never silent
  retry loops.
- Judgment stays premium: Sol reviews + hard problems (mechanism,
  ownership, sign-off). Luna MAX for heavy implementation.
  Coordinator verifies everything cheaply (grep/SHA/make) before
  commit. Model/provider switches need operator approval.

## Free-model pool for simple tasks (operator-approved 20261204)

Single source of truth:
`fx3_device_analysis/MODEL_ROUTING.md` ("Free-model pool"
section) — pool members, random-pick/429-failover, Devin
concurrency note. This file keeps only the principles: depth ≤2
hops, breadth ~4, no recursive delegation; leaves prefer
free/cheap models for mechanical file-scoped artifact-verifiable
tasks; judgment stays premium (Sol reviews + hard problems, Luna
MAX heavy implementation); coordinator verifies cheaply before
commit; model/provider switches need operator approval.

## Find X3 5.15 Enforcing Module Split (boot vs vendor)

Single source of truth: `fx3_device_analysis/MODULE_LAYOUT.md`.
- **SELinux Enforcing is active** (`fx3sel.permissive=0`, KSU-free boot/vendor startup). Legacy `/data/local/tmp/fx3mods` + `u:r:kernel:s0` ramdisk loaders are retired (blocked with `EACCES` under Enforcing).
- **Boot ramdisk (`/lib/modules/5.15/`)** holds ONLY early first-stage modules (core SoC/storage/SPMI/pinctrl, `msm_drm.ko`, `msm_kgsl.ko`, native audio/CDSP DLKMs, `qcom_dma_heaps*`/`qseecom.ko`, `fx3_reboot_mode.ko`). Adding any ramdisk module to `modules.load` MUST also update `modules.dep`.
- **Vendor partition (`/vendor/lib/modules/5.15/` in `vendor.img`)** holds all 25+ late-stage 5.15 modules (Touch, OPLUS platform, Goodix FP, Sensors, PON, UART/BT, PCIe/CNSS/WiFi, `qrtr_mhi.ko`), loaded natively at cold boot by `vendor_modprobe` (`u:r:vendor_modprobe:s0`) gated on `/proc/version`.
- Always check `fx3_device_analysis/MODULE_LAYOUT.md` before updating or adding `.ko` modules so late-stage modules go into `/home/bruce/coloros_port/build/portrom/images/vendor/lib/modules/5.15/` (`mk_erofs.sh vendor` -> `fastbootd` flash `vendor`), not boot ramdisk or `/data/local/tmp/fx3mods`.

## Find X3 崩溃/卡死日志抓取（所有 agent 必读）

不要用 ramoops/pstore：这条路径在本移植上从未成功产出过转储。

实际生效的是 OPPO 的 **PHOENIX2.0 写回**（内核模块 `oplus_kmsg_wb`）：把每次
启动的内核日志持续写入 `opporeserve5`（`/dev/block/sdf17`）的环形槽位。
分区布局与触发开关、快照器、还原工具的一站式说明在
`fx3_device_analysis/bringup-20261207/freeze-20261208/CRASH_LOG_DESIGN.md`。

要点：
- 头在 4 MiB，8 个槽 × 2 MiB，槽号 = `bootcount % 8`；写入是 O_DSYNC，
  panic notifier 会 flush 尾段；不 panic 的 hang 会留下「戛然而止」的日志。
- 触发开关由 `/data/adb/service.d/fx3-crash-capture.sh` 在每次开机打开
  （hung_task 60 s → panic、softlockup/RCU stall/oops panic、panic=20）。
- 每次开机 `/data/adb/service.d/fx3-boot-snapshot.sh` 会把上一槽快照到
  `/data/local/tmp/fx3_crash/<ts>/slot.bin`（保留 10 份）。
- 还原时间线：`python3 fx3_device_analysis/bringup-20261207/freeze-20261208/tools/fx3_slot_timeline.py slot.bin out.txt`
- 备份/取证前先 pull 快照；`/data/vendor` 是 700，必须用 `/data/local/tmp`。

## Single-Coordinator Governance & Regression Control (2026-12-09)

Single sources of truth at repository root:
- `PROJECT_STATE.md` — live subsystem state machine & blockers (**ONLY the single Coordinator thread or user may edit**; `fx3_device_analysis/PROGRESS.md` is append-only historical archive).
- `IMAGE_MANIFEST.md` — authoritative `boot.img` / `vendor.img` / `.ko` SHA256 lineage & test record template.
- `REGRESSION_MATRIX.md` — protected invariants (I1–I8), quality gates (G0–G6), and change→gate mapping.

Non-negotiable rules:
1. **Single Coordinator, Single Device Owner**: Keep **one** top-level Coordinator thread for Find X3 bring-up. Specialist tasks run via `delegate_task` (`isolation: "worktree"` for edits, `"shared"` for read-only) — never run peer top-level threads negotiating device windows or sharing a mutable staging tree.
2. **Evidence Grades Mandatory**: Every technical claim must be labeled `VERIFIED` (code/log/device proven), `REPRODUCED`, `HYPOTHESIS`, `REJECTED`, or `REGRESSION`. Never treat an unverified hypothesis from another thread as fact.
3. **Manifest-Driven Image Packing**: Never rely on residual files in `/home/bruce/coloros_port/build/portrom/images/`. Before packing or flashing any `vendor.img`/`boot.img`, verify every input `.ko` and `WCNSS_qcom_cfg.ini` SHA256 against `IMAGE_MANIFEST.md` (Gate **G0**).
4. **No Premature PASS**: Compilation, booting, or a 2-packet ping right after cold boot is **never** enough to declare a subsystem working. Run the required gates in `REGRESSION_MATRIX.md` (including `fx3-health-check.sh` and `tc -s qdisc show dev rmnet_mhi0` under real load) and record exact `Source Commit` + `Boot/Vendor SHA256`.
5. **Separation of Authoring & Verification**: The agent that writes a patch does not sign off on its own acceptance; independent review or automated device gate output is required.
