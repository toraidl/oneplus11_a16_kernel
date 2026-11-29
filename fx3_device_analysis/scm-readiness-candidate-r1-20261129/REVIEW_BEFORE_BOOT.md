# REVIEW BEFORE BOOT — SCM readiness S0 r1

Date: 2026-11-29.

Root review first held the original S0 candidate, then reviewed this r1 repair and authorized **exactly one** reviewed boot. That single boot has now been executed. This file is a historical review record, not authorization for another boot. **No additional boot is authorized; any further execution requires fresh root review.**

## Exact r1 pins

- image: `/home/bruce/kernel_build/fx3_device_analysis/scm-readiness-candidate-r1-20261129/candidate/usb-cascade-repair.img`
- image SHA256: `960802ec7f8dae67bac0deef09b93cf2f58e01bf84437d751b710baae6a6eb16`
- frozen kernel Image SHA256: `0ff4cfba48ec933b9aa5683a3ccd0240e0f1640ea1cd1c544fc261e29448de0d`
- candidate DTB SHA256: `2544c3edd70d34b3e461eea624eddddf3cf5fcb37e5055b4d588a10099cc9611`
- candidate CPIO SHA256: `374f7b942658ace38552f3616d02afb084cc856f47e0c7a673f225207bbffef4`
- replacement SCM payload SHA256: `8eefb6e0332de34f04f2bd20c831e03646d9460e9e9bdec137a061675cbae445`
- tag: `usbfix-scm-readiness-s0r1-reviewed-20261129`

## Pre-boot repair review facts

1. B1 was fixed: absent perm-0 `download_mode` is accepted only as `<absent:perm0>` with explicit inference basis; explicit false is accepted; true/empty/read-error/unexpected values fail.
2. N1 was fixed: all three failure branches prepare `/proc` and `panic_on_oops=0` before capture/handoff; success ordering is unchanged.
3. r1 differs from old S0 in exactly the CPIO `init` payload. Kernel, cmdline, DTB, all 32 module payloads, `modules.dep`, `rkernel`, and `rinitrd` are byte-identical.
4. Host fixture cases a–h all pass using the exact extracted gate functions.
5. ABI/closure remain clean: 32 modules, 1502 imports, zero mismatch/untracked; exact 31-module order.

## Authorized execution result

The single authorized command was run once and returned 0:

```sh
python3 /home/bruce/kernel_build/fx3_device_analysis/scm-readiness-candidate-r1-20261129/builder/reviewed_run.py scm-readiness-s0r1 --boot
```

Runtime evidence: `/home/bruce/kernel_build/fx3_device_analysis/exp-boot1/device-logs/usbfix-scm-readiness-s0r1-reviewed-20261129/`.

Result boundaries remain mandatory:

- SCM binding/probe gate passed; this is not WAITQ/EL3 exclusion or a solution claim.
- Reader handoff/capture occurred; this is not SMC/PMIC health proof.
- SSPHY was packaged but not loaded; no PHY init, controller, role switch, UDC or USB data-path claim exists.
- Stock `4.19.325-perf+` `#155` returned with `boot_completed=1`; runner rc 0; STOP absent.
