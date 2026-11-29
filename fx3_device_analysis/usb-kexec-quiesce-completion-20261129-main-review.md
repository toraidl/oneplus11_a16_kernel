# Main review: USB teardown before kexec

2026-11-29. Main-thread review only. No device action or source/build change.

Decision: accept the report as a static call-path analysis, with corrections below. Do not execute the shell draft or treat it as an approved bounded teardown implementation. DWC3/controller release remains gated by DMA setup, teardown and SCM requirements.

All 36 input/output SHA entries matched. Source checks independently confirmed:

- Neither the frozen core DWC3 platform driver nor the vendor MSM glue platform driver has a shutdown callback. The kexec device_shutdown path therefore supplies no dedicated stop callback for these two drivers. This alone does not prove DMA continues.
- Configfs unbind discards the disconnect error and can report success despite the controller RUN/STOP timeout. Event-buffer cleanup separately returns early unless DEVCTRLHLT is set.
- For a real DEVICE current role, child runtime suspend reaches dwc3_core_exit. An OTG hardware current role takes a different runtime branch, so the proposed child OTG plus role-switch DEVICE configuration must actually be observed.
- Parent mode none and child role-switch NONE are different operations; the latter can select default DEVICE.
- dynamic_disable_store queues and flushes work, then loops on WAIT_FOR_LPM without a bound before setting its flag. It can also reject a subsequent power-collapse resume; its scope exceeds a passive observation flag.

Required corrections for any future implementation:

1. A failed sysfs/configfs read must fail the gate, even when the expected value is empty. The draft's `-z "$(cat ... 2>/dev/null)"` accepts both a successful empty read and a missing/failed read. The correct conceptual operation is `read_checked(path) -> {rc, bytes}` followed by exact comparison only when rc is success. Do not silently turn absent UDC/function files into a pass.
2. Use one monotonic absolute deadline for the entire teardown, with remaining time passed to each step. The draft gives each of two runtime attributes its own 5-second window; its sleep fallback can stretch each to 50 seconds. Neither the claimed total 5-second wait nor the proposed full budget is enforced by that script.
3. A deadline around userspace polling cannot bound a blocked sysfs write in the kernel. Checking suspended state before dynamic_disable does not remove the race before its unbounded WAIT_FOR_LPM loop. Do not approve this write merely by placing it late. A future bounded driver path or separately reviewed recovery arrangement is needed before relying on it in the unattended handoff.
4. Under the reviewed unmodified source, a successful literal `1` write either finds dynamic_disable already true or sets it true before returning. The absence of a readback attribute does not by itself erase this software postcondition. That postcondition still proves neither hardware halt nor absence of all rearm races.
5. Runtime suspended/LPM markers describe software state. They do not expose the skipped cleanup return, event-register contents or completed memory transactions. Keep this limit explicit rather than labeling a multi-marker result DMA-complete. GSI count clearing is also distinct from removing all programmed DMA addresses.

The report's useful result is a conditional normal-API path and explicit remaining gaps. It does not close the controller handoff gate. The preloaded-reader idea and T+100 budget remain future designs; neither changes the current candidate or authorizes an extra boot. The current SS PHY provider-only experiment does not load DWC3 or exercise this path. SCM shutdown's SDI/SPMI operations remain a separate pending repair.
