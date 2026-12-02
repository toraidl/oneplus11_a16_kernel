# Risks and limits

| Risk | Gate or expected failure |
|---|---|
| Source comparison versus actual packaged kernel | Confirm the exact GKI binary uses the inspected DMA direct-map and IOVA reservation path, and the unsecure child resolves to the default translated DMA domain. Check KMI/CRC and module dependency order after rebuild. |
| Legacy DTBO may alter effective properties | Verify after applying the actual stock DTBO to the candidate boot DTB offline. The only intended effective DT delta is the opt-in phandle on the unsecure child. Check target, range, SID and early-map. |
| Firmware fetches outside the reserved region, unexpected mapping semantics, or a pre-enable issue | The software check verifies identity for every granule before S1. It does not prove hardware walk, actual stream matching, or that this range accounts for all live traffic. Any repeated splash fault or watchdog fails the run. |
| DMA allocator overlap | The stock DMA pool spans the splash address. The direct reserved region is necessary for both PTEs and allocator exclusion. Verify the exact runtime provider and core path. |
| Module removal with live firmware scanout | The patch covers bind-error and wrapper lifetime. It does not establish safe runtime removal of the whole driver stack while firmware is still fetching. Leave the stack loaded during this test and return through the reviewed stock reboot path. |
| Legacy DGM idx fallback | 0004 is gated to the observed legacy topology for this test. Check child order and index coverage offline. A mixed explicit/implicit future DT needs separate indexing review. |
| Valid connector result | This test has no DSI display. DSI splash clocks, power votes, RM handoff, secure path and first atomic commit require later targeted validation. Remove the temporary DT opt-in before that stage. |
| Incomplete first-fault capture | Preserve first-run evidence and read the kmsg sequence gaps. Do not infer first-fault order from the oldest retained record. |
