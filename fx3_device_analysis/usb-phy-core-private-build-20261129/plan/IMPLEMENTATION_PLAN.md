# Implementation plan (pre-build)

1. Finalize private source copies and revised patch.
2. Build/run host regression before kernel compilation.
3. Execute one bounded unpatched baseline build from exact embedded IKCONFIG.
4. Execute one bounded patched build in the same environment.
5. Produce hash, config, source-lineage, ABI, and module-audit evidence.
6. Conditionally assemble/verify boot-v2 offline candidate only if all gates pass.
7. Append all evidence and a final HOLD/reviewable verdict to `REPORT.md`.

Forbidden throughout: device/ADB/fastboot/ARTEMIS/prepare/boot/SMC/MMIO/module-load
operations; shared tree/output modification; Git checkout/worktree/branch creation;
binary hardpatching; CRC/module-header rewriting; SCM/DWC3/pinctrl scope expansion.
