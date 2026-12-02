# E5l root cause and recommended next image

**E5l's 5.15 display driver omitted creation of the two Kona display SMMU children. The missing unsecure address space then drove DSI into an encoder teardown path that can free the same physical encoder twice.**

The E5l tail reaches MDP revision `0x60000000`, reports `-22` for REG_DMA and DSI aspace lookup, and ends at a SLUB freelist BUG immediately after the DSI bridge error. The source identifies the duplicate physical encoder destroy. The capture lacks the stack needed to confirm its exact runtime free. Both readable 4.19 trees create the SMMU child on demand in `msm_smmu_device_create()`. The archived stock log shows both children probing after MDP revision. The 5.15 path only searches an existing client list.

Build **E5m MDP-only plus patch 1** for one reviewed temporary boot. Patch 1 creates only matching direct context-bank children and makes their readiness a condition for aggregate bind. Expect both domains, successful KMS/IRQ registration, stable USB ADB and `/dev/dri/card0` with zero connectors. The boot still exercises SMMU attach and translation enable plus MDP power and MMIO. Patch 2 fixes the double destroy independently for later DSI work.

Both patches passed `git apply --check --whitespace=error-all` against Stage C and the E5m MDP-only source snapshots. Build and hardware behavior remain unverified. [Analysis](ANALYSIS.md) · [Patch 1](patches/0001-drm-msm-populate-sde-smmu-children.patch) · [Patch 2](patches/0002-drm-msm-sde-destroy-physical-encoders-once.patch) · [Single-run plan](TEST-PLAN.md) · [Risk review](RISKS.md)
