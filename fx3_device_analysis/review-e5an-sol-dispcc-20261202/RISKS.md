# E5an risk and disposition

| Condition | Response |
|---|---|
| Build, source identity, modversion, import or packed gate fails | Hold the image. Inspect the staged config, source revision, symbol owners and embedded bytes. Repair the build inputs and reproduce the applicable check. No edit to version bytes, no forced load. |
| CCF hold branch change drops inherited clocks too early | Keep the existing guarded helper and boot recorder. Treat unexpected loss before takeover_off as a new regression. Recover to stock after the one attempt and inspect supplier and first-failure records. |
| Cached bit-clock log remains 0 with successful full A | Record zero as diagnostic context. The log prints a field initialized to zero and is independent of calculated rates. It is not a reason to replace the mode or add the SDE quiesce patch. |
| Underflow/PANEL_DEAD or actual link clock remains unready | Preserve first FIFO, timed PHY/clock/revote, panel status and optical traces. Compare checked link votes and hardware lock/order before proposing the separate DRM change. If the helper leaves an active inherited route or cold setup is skipped, review the quiesce approach. If the route is retired, instrument stream/ROI/PPS and supplier votes before changing panel timings. |
| Stalled display, missing ADB or slow reboot | Independent 34-second candidate / 90-second stock deadlines, one bounded soft reboot where applicable, operator at handset for proven physical reset. Keep reserve5/video and stock validation. |
| Helpers/log scanner obscure the failure | Retain raw logs and filter adbd's command echo only for decisions. Record guard verification and stage timings. Preserve STOP and classify forced stock recovery separately. |
