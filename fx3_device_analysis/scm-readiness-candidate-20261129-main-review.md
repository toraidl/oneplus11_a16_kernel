# Main review — scm-readiness-candidate-20261129 (S0)

Date: 2026-11-29. Host-only root review. No ADB/fastboot/ARTEMIS/device action was performed.

## Verdict: HOLD — not authorized for boot

The packaging is correct, but the init post-load gate fails deterministically on any real device, so a boot would always end with `SCM-POSTLOAD-GATE result=FAIL` and skip the dependent chain. A boot would therefore be wasted and its result misread. An offline r1 is required.

## Independently verified (accepted)

- `sha256sum -c SHA256SUMS.txt`: all entries OK.
- Independent boot-v2 readback from the raw image bytes (`/tmp/scm_s0_review/readback.py`, not using delivery helpers):
  - image `9367663933073c221b59e282222c32f3d3b793c30b8b5665e378e7223648f249`; kernel `0ff4cfba…de0d` identical to 7216; cmdline identical (`91fce6a3…`); zero padding valid.
  - Header differs from 7216 only at offsets 16-17 (ramdisk_size) and 1648 (dtb_size).
  - newc CPIO 44/44 entries, same names. Only `init` (`6fcb5e61…` -> `a9c01f0f…`) and `modules/qcom-scm.ko` (`7a658862…` -> `8eefb6e0…`) changed, modes unchanged. 32 `.ko`.
  - `dtc -s` DTS diff of the packed DTB vs 7216: exactly one added `/firmware/qcom_scm { compatible = "qcom,scm"; }`. The `/firmware` parent already exists, and frozen `drivers/of/platform.c` populates `/firmware`.
- The `cmdline.txt` mtime of 2026-11-28 18:03 is a preserved timestamp shared with the 7216 source copy. Content hash is identical, so this is not drift.
- The init load order and SSPHY removal match the report. `phy-msm-ssusb-qmp.ko` is packaged but not loaded.

## Blocking defect B1 — `download_mode` has no sysfs node

- v2 source keeps `module_param(download_mode, bool, 0);`.
- The actual packaged `qcom-scm.ko` `__param` section shows entry 0 (`.rodata+0xc53` = `download_mode`) with perm `0x0000`. The two diagnostic params are `0444`.
- Frozen `kernel/params.c:714` and `:839` skip sysfs creation when `perm == 0`.
- Therefore `/sys/module/qcom_scm/parameters/download_mode` never exists. In init, `read_text_value()` returns -1, so `scm_module_params_valid()` returns 0, and `scm_postload_gate()` reports FAIL even when probe/binding succeed. REVIEW_BEFORE_BOOT's claim that the init "validates sysfs booleans" is wrong for this parameter. No host fixture exercised a realistic sysfs layout.
- Safety note: the defect is not hazardous. Both skip params are still applied at load, so kexec shutdown skip remains active. However, the experiment cannot produce its intended result.
- Accepted substitute evidence: v2 probe rejects `diag_skip_dload_query && download_mode` with -EINVAL (patch lines 377-382). Unique binding plus `diag_skip_dload_query=Y` therefore implies `download_mode` is false under the reviewed source. r1 must require the `download_mode` node to be absent (ENOENT, perm 0) or explicitly false. It must log the inference basis and must not pretend that a sysfs value was read.

## Non-blocking defect N1 — failure path skips `/proc` mount and `panic_on_oops=0`

All three `goto scm_capture_and_handoff` branches bypass `mount proc` and `panic_on_oops=0`. On the failure path, `diag()` then reads `/proc/interrupts` and logs a spurious `PDPHY-IRQ-ACTIONS ... OPENFAIL`, and the capture/kexec phase runs with the default oops policy, unlike the success path. r1 should perform the same proc mount and `panic_on_oops=0` write on each failure branch before the goto. The success-path ordering stays unchanged.

## Required r1 (offline only, new private directory; this delivery preserved unchanged)

1. Fix B1 and N1 in init only. Keep the kernel, DTB, cmdline, 32 module payloads (including v2 `8eefb6e0…`), and modules.dep byte-identical.
2. Add a host fixture for the post-load gate on a fake sysfs root, including the realistic case where `download_mode` is absent.
3. Rebuild twice reproducibly. Pin a new image hash and a new unique tag in the wrapper. Regenerate the manifests.

No boot is authorized by this review.

## Addendum — r1 review and single-run authorization (2026-11-29)

Root independently re-parsed `scm-readiness-candidate-r1-20261129/candidate/usb-cascade-repair.img` (`960802ec7f8dae67bac0deef09b93cf2f58e01bf84437d751b710baae6a6eb16`) against the old S0 image. The kernel, DTB and cmdline are identical, and the header differs only in ramdisk_size. All 44 CPIO entries match by name, and only `init` changed (`a9c01f0f…` -> `ed46a10d…`). The `qcom-scm.ko` payload is still `8eefb6e0…`.

The init source diff is exactly the B1 fix (`download_mode` absent or false accepted, with the basis logged) plus the N1 fix (proc mount and `panic_on_oops=0` before each of the three failure gotos). The host fixture extracts the gate functions from the real source, and cases a–h all match their expected results. The wrapper differs from S0 only in the ARMS pin: arm `scm-readiness-s0r1`, tag `usbfix-scm-readiness-s0r1-reviewed-20261129`.

Accepted for exactly one execution-agent boot via `reviewed_run.py scm-readiness-s0r1 --boot`. There is no retry and no second boot. The user authorized subagent phone operation.
