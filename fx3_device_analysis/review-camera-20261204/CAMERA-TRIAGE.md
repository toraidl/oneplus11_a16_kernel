# Camera SIGABRT triage — coordinator-verified (20261204)

Verdict: **(a) 5.15-missing kernel camera driver + DT.**
Not a userspace regression, not stock-proven pre-existing
(stock tombstones unreadable — null-filled placeholders).

## Failing call (from run2 logcat-all.txt, 2 identical tombstones ~13.5s/~18.4s)

`CamX::HwEnvironment::GetInstance() (+7520, camera.qcom.so
BuildId f25d5673)` → `raise()` (SIGABRT), via
`HAL3Module::GetInstance` → `get_number_of_cameras` →
`CameraModule::init` → `LegacyCameraProviderImpl_2_4`. 28
identical `GetInstance+7520` hits in run2 logcat, zero
preceding CamX log lines, no abort message: aborts in the
early init path that opens kernel camera devices.

## Gaps (each independently fatal, all coordinator-verified by grep)

1. E5 build `.config` (`review-e5d9-display-apriv-bracket-20261203/work/vendor-out/.config`):
   `ARCH_KONA=y`, `CONFIG_MEDIA_CAMERA_SUPPORT=y`, but only
   ONE `CONFIG_*CAMERA*/SPECTRA*` symbol set — no Spectra/CAMSS
   drivers enabled.
2. E5 vendor-out module set: zero `camera.ko`/`cam_*.ko`.
3. `oneplus11_a16/vendor/qcom/proprietary/camera-devicetree/config/`:
   only `kalama.mk parrot.mk waipio.mk` — no `kona.mk`, so the
   Kbuild `$(MSM_ARCH)` selector takes the driver-disabled branch;
   `kona-camera.dtsi` exists but is build-dead.
4. No Find X3 board DTS in E5 (kalama/crow oplus boards + kona
   IoT DTBs only).

## Open / explicitly NOT claimed

- Exact aborting source line inside GetInstance (closed-source
  `.so`; unrecoverable from candidate evidence).
- Stock comparison (tombstones null-filled via adb, twice verified).
- Unverified third-party claim of an `adsprpcd` SIGSEGV at 18.851s:
  NOT present in run2 logcat-all.txt (grep clean); not pursued.
- Userspace-lib mismatch kept secondary/OPEN (stock blob, no skew evidence).

## Port checklist (when camera is scheduled)

1. Enable Spectra/CAMSS Kconfig + build `camera.ko`/`cam_*.ko` cohort for Kona.
2. Add `kona.mk` to camera-devicetree/config (mirror kalama.mk structure).
3. Add Find X3 board DTS wiring the sensor set (era-correct tree:
   `/home/bruce/android_kernel_oneplus_sm8250`).
4. Pass criteria on a camera boot: provider registers without SIGABRT,
   `get_number_of_cameras` > 0, preview frame.

Provenance: initial machine triage ran on a banned model and was
discarded uncommitted per operator order; every claim above was
re-established by the coordinator's own greps on 20261204.
