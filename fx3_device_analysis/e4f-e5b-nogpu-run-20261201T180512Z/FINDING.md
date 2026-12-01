# E5b-noGPU run: early null-display + heap 25 proven, TEE intact

Image `e5b-nogpu.img`
`0efe9cd3c3cdd6f72c02e71d48e94058fadd1b1b301aa5c02cb0f334b7b125c4`
(55 963 648 B), booted once via `fastboot boot` from the 8T. No flash,
no slot/vbmeta change. Stock 4.19 #155 restored.

## Result

- The initramfs helper set `vendor.display.enable_null_display=1` at
  **kernel 3.713 s** (`FX3ADB ev=null_display_prop errno=0 … attempts=1`),
  before the composer's first start at **10.327 s**.
- `fx3-ion` registered `/dev/ion` at 1.835 s with
  `heaps=27,26,25,19`; `QSEE version=0x1402000`.
- The composer service `vendor.qti.hardware.display.composer` starts once
  (pid 816) and stays running; there is no SIGSEGV and no restart.
  IComposer 2.1–2.4 and IQtiComposer 3.0 are registered.
- **ION probe PASS**: heaps 27/26/25/19; 4 KiB uncached, 4 KiB cached and
  2 MiB uncached allocations from heap 25, all `mmap_zero_rw=ok`. The
  kernel logs the first real heap-25 allocation (8 417 280 B, uncached)
  at 11.987 s from a userspace graphics process.
- **TEE gate passes**: qseecomd 401, qseecom-service 402, vold 403,
  keymaster 400/528, keystore2 444; `IKeystoreService/default: found`;
  `/dev/qseecom`, `/dev/sg0`, `/dev/ion` present.
- `cdsprpcd` now opens ION with `system (0x2000000)` configured (the
  E5a blocker), then fails on the missing ADSP device node
  (`open_device_node domain 3`), which is expected without ADSP
  remoteproc.

## Still blocked

- `/dev/dri` and `/dev/kgsl-3d0` are absent by design (no GPU modules).
- `sys.boot_completed` stays empty at 13 s and at ~2 min. The vendor
  audio/sensors/subsys services crash-loop (`qmi_client_notifier_init
  failed -16`, missing ADSP nodes); the GPU/RenderEngine path is not in
  this image. Full E5b (KGSL/GMU) is the next single-variable step.

## Notes / deviations

- The probe at `/fx3-ion-probe` in the initramfs is not visible from the
  post-`switch_root` adb shell (it sees the Android system root). The
  probe was pushed to `/data/local/tmp` and run as shell; root is not
  needed for the query or the heap-25 allocations.
- The post tail has 9409 valid records, 0 lost, 0 seq gaps, but
  `collector_done` is not in the last 2 MiB (the FX3 event ring scrolled
  during the extra minute); the live dmesg loop did see it at 18:06:35.
- Post: `oplusreserve5-post.img` `72310dfa…`, tail `5e6688ec…`, marker
  present. Stock after reboot: `4.19.325-perf+`,
  `sys.boot_completed=1`, boot_id `035878bb-63e8-4c94-908d-438afa80f2cb`.
  SELinux restored to Enforcing.

## Evidence

- `console.log`, `prestate.txt`, `live-state.txt`, `ion-probe.txt`,
  `probe-push.txt`, `live-logcat.txt`, `live-dmesg-2min.txt`
- `8t/run/`: `run.log`, `fx3-events.txt`, `live-dmesg*.txt`,
  `identity-*`, `pre.sha256`, `post.sha256`
- `post-parse/`: `reserve5-log.txt`, `reserve5-parse-report.json`
- Build and gates: `../review-e5b-nogpu-20261202/`
