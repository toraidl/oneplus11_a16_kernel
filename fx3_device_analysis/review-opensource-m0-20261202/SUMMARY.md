# M0/M1 package summary

E5s is the first accepted Find X3 SM8250 5.15 boot to ADB and an MDP-only DRM card. It proves SMMU handoff, splash identity mapping/S1 enable and a clean return to stock for that exact image; it does not prove the release plan's M0 normal-boot exit conditions. Android init launched zygote/services, but the captured `sys.boot_completed` value is absent, and stable visible UI, physical interaction and normal data/mount path were not established. **M0 is a precursor.**

The complete accepted payload has been hash-pinned with its config, module ABI record, DT and ramdisk inputs, tool binaries, packaging scripts and E5s patch series. Source provenance is not yet complete: the kernel banner is `-dirty`, the kernel/common worktrees contain local changes, display source is a copied tree with generated products and no pinned source revision, and the 69-module image lacks an item-by-item corresponding-source/license ledger. E5s MDP splash patches remain bring-up-only; selected lifecycle/error-path patches are production candidates pending independent review, not release-approved changes.

The proposed staging allowlist is limited to rights-reviewed kernel/common source, clean vendor driver source, editable authorized DTS, reviewed config/build tooling and sanitized documentation. Stock-derived artifacts, raw evidence, device identity, lab runners/ADB trust, firmware and uncertain-origin binaries remain private or excluded. M1 remains open until the ten actions are completed and compliance/security approve the exact private allowlist.

**Recommendation:** preserve E5s as the frozen MDP-only milestone, record M0 as precursor, and keep staging blocked until the exact 69-module/source/license ledger and dirty-source reconciliation close under M1.
