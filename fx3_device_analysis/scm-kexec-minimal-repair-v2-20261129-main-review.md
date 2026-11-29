# Main review: controlled generic SCM diagnostic v2

2026-11-29. Host-only review. No device action.

Decision: accept v2 for offline packaging of one controlled exact-generic SCM-readiness candidate. This does not authorize a boot or certify the default/v1.1 driver lifecycle generally.

All 46 manifest entries match. Independently read the actual module's modversion/undefined sections: 96 imports match frozen kernel-first CRCs; zero unknown/mismatched or unversioned undefined symbols. SHA256 `8eefb6e0332de34f04f2bd20c831e03646d9460e9e9bdec137a061675cbae445`.

The reviewed v1 IRQ/work release issue is addressed on the new teardown paths: producer IRQ is explicitly freed before cancel_work_sync, with driver data and IDR retained until after that cancellation. WAITQ lookups reject teardown, sleepers are awakened before sleepable drains, and spinlocks are not held across those drains. Reset registration is explicit, callbacks use the instance and a sleepable gate, and publication is after the last failing setup step. These are source-order observations, not execution proofs. The five host model cases are abstract ordering checks rather than kernel concurrency tests.

The narrow accepted usage is one single-compatible `qcom,scm` node, both diagnostic parameters explicitly enabled and download_mode explicitly false. That usage rejects v1.1 compatibility and has no v1.1 IRQ producer. No unload, rebind, reset-control operation or unrelated SCM client is part of the planned experiment. Existing ordinary restart/halt/poweroff action policy remains; string-based kexec discrimination remains diagnostic only.

SMC documentation now correctly separates INFO availability-query a0 from the BOOT target passed as a2. Skip-query does not fake firmware results: convention probing still makes a real firmware call, and EL3 liveness is not guaranteed. No new SysRq or recovery mechanism was approved.

Before any execution review, the builder must pin the actual new SCM provider's exports/CRCs for the dependent modules, not simply reuse old peer-provider CRC assumptions. Use a stable provider-only baseline with no DWC3/PHY-init/DMA activity; retain known working capture and stock recovery components. Adding the node changes global SCM readiness, so audit conditional callers and TEE/extra-SCM DT nodes in the exact resulting effective tree. A missing convention log must remain an unknown, not be inferred from binding.

A separate offline builder is authorized to produce source/diff/ABI/DT/readback/hash-pinned wrapper evidence. EUD, controller, redriver, IOMMU and UFS activation remain excluded. Candidate delivery must precede a new main-thread boot decision.
