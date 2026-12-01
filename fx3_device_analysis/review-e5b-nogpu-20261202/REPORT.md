# E5b-noGPU: early null-display + ION heap 25 on the original DTB

Single-variable subset of E5b, built and booted once on the Find X3
(`7f95dee9`). No GPU modules, no GPU DT change. This isolates the
`fx3-ion`/`qseecom` split and heap 25 from the KGSL/GMU probe risk.

**Image:** `e5b-nogpu.img`
`0efe9cd3c3cdd6f72c02e71d48e94058fadd1b1b301aa5c02cb0f334b7b125c4`
(55 963 648 B).

## Contents

- r47m `Image` `e1b813fd…`, unchanged (`#8`, 5.15.197-o-g5f6c469e916c-dirty).
- Initramfs `6d12cc58…`: r47m-sg base (`dd761e97…`) plus:
  - `fx3-early-adb` `aa79957c…` (null-display property at 3.4 s, firmware path);
  - `fx3-ion.ko` `1440c738…` (new `/dev/ion`, heap 25);
  - `qseecom.ko` `dab05841…` (takes regions from fx3-ion, no `/dev/ion`);
  - `modules.load` 53 entries, `fx3-ion → qseecom → sg`;
  - `fx3-ion-probe` `95f24e22…` at `/` (static, 100755).
- DTB: the original `f7686af1…` byte-for-byte. No DT patch.
- r38 cmdline `737a83ca…` (header), unchanged.

The image is 55 963 648 B. It is deliberately smaller than full E5b
(65 138 688 B) because the three GPU modules, the GPU DT delta and the
larger module list are absent.

## Offline gates

- Payload readback PASS: kernel, ramdisk and DTB byte-identical, zero
  padding, header equal to r47m-sg except the three size fields; cpio
  delta exactly the four replaced records plus `fx3-ion.ko` and
  `fx3-ion-probe`.
- Module gate PASS: 53 modules, 2855 `__versions`, 0 CRC mismatch,
  0 unresolved, 0 load-order errors, 0 unknown options, `this_module`
  960 for both new modules.
- `fx3-ion` has no aliases, so `modules.alias` is unchanged.

## Runtime (one reviewed run, 2026-12-02 02:05–02:09 local)

- **Early helper:** `null_display_prop errno=0
  vendor.display.enable_null_display=1 attempts=1` at **3.713 s**, and
  `firmware_path=/vendor/firmware,/vendor/firmware_mnt/image`. Composer
  first starts at **10.327 s**, so the property is in place before it.
- **ION:** `fx3-ion: qsee_regions=0 system_heap=0 /dev/ion=0
  heaps=27,26,25,19` at 1.835 s. The probe (run as shell from
  `/data/local/tmp`, no root needed) prints:

  ```text
  FX3ION heap id=27 type=4 name=qsecom
  FX3ION heap id=26 type=4 name=user_contig
  FX3ION heap id=25 type=0 name=system
  FX3ION heap id=19 type=4 name=qsecom_ta
  FX3ION alloc heap=25 flags=0 len=4096 fd=4 mmap_zero_rw=ok
  FX3ION alloc heap=25 flags=1 len=4096 fd=4 mmap_zero_rw=ok
  FX3ION alloc heap=25 flags=0 len=2097152 fd=4 mmap_zero_rw=ok
  FX3ION result=PASS
  ```

  The kernel also logs `fx3-ion: first heap 25 allocation len=8417280
  cached=0` at 11.987 s (T835, a userspace graphics process), so the
  heap is used by the real stack, not only by the probe.
- **Composer:** `vendor.qti.hardware.display.composer` starts once at
  10.327 s as pid 816 and stays `running`; no SIGSEGV, no restart. The
  init action on `init.svc.…=running` fires at 14.686 s. `lshal` shows
  IComposer 2.1–2.4 and IQtiComposer 3.0.
- **TEE gate (unchanged):** qseecomd pid 401, qseecom-service 402,
  vold 403, keymaster 400/528, keystore2 444; `QSEE version=0x1402000`;
  `IKeystoreService/default: found`; `/dev/qseecom`, `/dev/sg0`,
  `/dev/ion` present. The fx3-ion/qseecom split does not regress TEE.
- **Still absent:** `/dev/dri`, `/dev/kgsl-3d0`; `sys.boot_completed`
  empty at 13 s and at ~2 min. The collector tail shows the ADSP/audio/
  sensors/subsys vendor services crash-looping (`qmi_client_notifier_init
  failed -16`, `open_device_node` for domain 3 missing), which is
  expected without ADSP remoteproc; the GPU/RenderEngine path is absent
  by design in this image.

## Recovery

Stock 4.19 #155 was restored by `adb reboot` from 5.15 (direct, no
flash). Stock identity after the run: `4.19.325-perf+`,
`sys.boot_completed=1`, boot_id `035878bb-63e8-4c94-908d-438afa80f2cb`.
The reserve5 tail parsed valid: 9409 records, 0 lost, 0 seq gaps;
post image `72310dfa…`, tail `5e6688ec…`, marker present. SELinux was
restored to Enforcing.

## Verdict

The early-property + ION-heap-25 + qseecom/fx3-ion split is proven. It
does not regress TEE and it lets the composer survive on its first
start. Full E5b (KGSL/GMU) is the next single-variable step; E5c stays
the real display probe. No display or `boot_completed` success is
claimed here.

## Evidence

- [REPORT.md](REPORT.md), [BUILD.md](BUILD.md), [verification.txt](verification.txt), [SHA256SUMS](SHA256SUMS)
- `initramfs-lists/`, `patches/`, `scripts/`, `logs/`
- Run: `../e4f-e5b-nogpu-run-20261201T180512Z/`
