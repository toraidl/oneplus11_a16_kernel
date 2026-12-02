# E5ai risks and containment

| Risk | Mitigation and remaining exposure |
| --- | --- |
| Repeat hard stall or panic | Drop B and use a single flags-zero plane-only commit after a no-modeset check. The first A can still enter the vendor timeout/dump path. Keep an independent 34 s host deadline, an operator who has verified the physical reset, and the tested #155 recovery path. Stop at the first hardware fault. |
| Panel/link corruption or damage | Stay within the existing advertised and active software mode. Leave PHY/voltage/clock programming, ESD policy and panel commands with the existing board driver. Use full-panel video. End on corruption, repeated errors or stalled transfers. The earlier band does not establish permanent damage. |
| ADB transport survives but work stalls | Require a fresh shell reply with boot ID and uptime, never just ADB transport state. Bound each command and the entire candidate session. Retain independent reserve5 logging and camera evidence. |
| Closing FB triggers another display operation | Hold the owner fd through the capture and recover before 50 s. The fallback fd close may invoke display cleanup, and software cannot abort all driver paths on a wedged kernel. |
| Stock does not come back | Use one temporary boot with invariant slot/verity/vbmeta and confirmed physical recovery. After reset verify #155, changed boot ID and full panel recovery. Stop if stock recovery or evidence attribution fails. |
| Inconclusive pass or wrong mode attribution | Log complete timing, legacy target comparison, stage-specific return and commit/status callers. An active software mode says nothing conclusive about bootloader hardware programming. Record a guarded abort separately from an executed scanout. |
