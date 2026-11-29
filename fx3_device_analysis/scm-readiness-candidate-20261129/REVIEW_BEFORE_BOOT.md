# REVIEW BEFORE BOOT — SCM readiness S0

Date: 2026-11-29. This file is for root review only. **No device result exists and no boot is authorized by this candidate delivery.**

## Exact candidate pins

- image: `/home/bruce/kernel_build/fx3_device_analysis/scm-readiness-candidate-20261129/candidate/usb-cascade-repair.img`
- image SHA256: `9367663933073c221b59e282222c32f3d3b793c30b8b5665e378e7223648f249`
- frozen kernel Image SHA256: `0ff4cfba48ec933b9aa5683a3ccd0240e0f1640ea1cd1c544fc261e29448de0d`
- candidate DTB SHA256: `2544c3edd70d34b3e461eea624eddddf3cf5fcb37e5055b4d588a10099cc9611`
- candidate CPIO SHA256: `8917167e5aaed0c324673309719f3c05af8873bbfb05dc06562bef2c42efd346`
- replacement SCM payload SHA256: `8eefb6e0332de34f04f2bd20c831e03646d9460e9e9bdec137a061675cbae445`
- unique future tag: `usbfix-scm-readiness-s0-reviewed-20261129`

## Required interpretation before any execution

1. This is one controlled exact-generic SCM-readiness experiment, not a general SCM lifecycle certification.
2. The module must be loaded exactly once with `download_mode=0 diag_skip_dload_query=1 diag_skip_kexec_poweroff_actions=1`; the private init does this and validates sysfs booleans plus unique OF binding.
3. Failure of the SCM gate stops SCM-dependent peer loading and still preserves capture/handoff; downstream peer failures must not be counted as provider errors.
4. SSPHY payload is packaged but not loaded. EUD/DWC3/redriver/IOMMU/UFS remain excluded. No PHY init or role switch is part of acceptance.
5. A reader result is only a handoff result, not global SMC/PMIC health proof.
6. Generic no-IRQ WAITQ/EL3 hangs are not solved or excluded by this package.
7. Existing strict runner pre/post reserve5 + `/proc/boot_dmesg` same-boot evidence, identity `7f95dee9` / PEDM00 / OP4E5D / kona / stock `4.19.325-perf+ #155` / build `C.3601857-f47121-f4775e`, battery, STOP and no-prior-run guards are required unchanged.

## Offline verification already completed

- DT semantic diff exactly one compatible-only node; two stock-DTBO merges byte-identical; 14 IIO refs pass.
- SCM export set/CRC exactly matches original provider: 121/121, zero drift.
- Strict 32-module kernel-first audit: 1502 imports, zero mismatch, zero untracked.
- Independent dependency closure and 31-module load-order validation pass; SSPHY packaged but unordered/not loaded.
- Two consecutive offline rebuilds reproduce the same candidate hashes.
- `python3 builder/reviewed_run.py --help` was the only wrapper invocation; no prepare/boot was run.

## Commands left for root review — not executed here

See `COMMANDS.md` and `DEVICE_COMMANDS.txt`. Do not run them from this thread.
