# SCM readiness S0 r1 — offline repair report plus single authorized runtime result

Date: 2026-11-29  
Directory: `/home/bruce/kernel_build/fx3_device_analysis/scm-readiness-candidate-r1-20261129/`

Scope before authorization was offline-only repair, packaging, host fixture validation and static audit. After root review, exactly one wrapper-controlled temporary boot was authorized and executed. No retry, second boot, manual fastboot/flash, manual recovery, ARTEMIS, or other image was used. The old S0 delivery directory was preserved unchanged.

## 1. r1 repair delta

r1 changes only init relative to the held old S0 candidate. The complete source diff is preserved at `logs/init-diff-old-s0-to-r1.diff` and the regenerated tested-7216-to-r1 patch is `candidate/init_kexecfull.patch`.

### B1 — `download_mode` perm-0 sysfs absence

The v2 module declares `module_param(download_mode, bool, 0)`, so the parameter has no sysfs node. r1 now implements exactly these semantics:

- `read_text_value()` rc `-1` (absent): accepted and logged as `download_mode=<absent:perm0>`;
- rc `1` with an explicit false encoding (`N/n/0/false`): accepted;
- rc `1` true or any other value, rc `-2`, or rc `0` empty: FAIL;
- `diag_skip_dload_query` and `diag_skip_kexec_poweroff_actions` are unchanged: both must exist and encode true.

When the absent path is used, the log adds `download_mode_false_basis=probe_rejects_skip_query_with_download_mode`. The log does not claim that a sysfs value was read. Runtime confirmed this exact line.

### N1 — failure capture preparation

A small `scm_failure_prepare_capture()` helper performs the same two operations as the success path: mount `proc` on `/proc` and write `0` to `/proc/sys/kernel/panic_on_oops`. It is called immediately before each of the three `goto scm_capture_and_handoff` failure branches. Success-path code and ordering are unchanged.

## 2. Final artifact hashes

| artifact | SHA-256 / result |
|---|---|
| boot-v2 image `candidate/usb-cascade-repair.img` | `960802ec7f8dae67bac0deef09b93cf2f58e01bf84437d751b710baae6a6eb16` |
| candidate CPIO | `374f7b942658ace38552f3616d02afb084cc856f47e0c7a673f225207bbffef4` |
| gzip ramdisk | `bf9d7be65f401948d2916ce6cd5fccdcf086def3e20cca265d5853a14eb58b22` |
| init binary / CPIO `init` payload | `ed46a10d36bbe68975f9641f9fccb4d6353f374ac0de8ced9beac457c9b660cf` |
| init source | `0d41476120c0010bcab43b0529711617bf63ade2108064b971b7f2f548e796b7` |
| candidate DTB | `2544c3edd70d34b3e461eea624eddddf3cf5fcb37e5055b4d588a10099cc9611` |
| frozen kernel Image | `0ff4cfba48ec933b9aa5683a3ccd0240e0f1640ea1cd1c544fc261e29448de0d` |
| cmdline | `91fce6a370f0f8d4cba3a7685c3db05a90fae7554498a9d4e19c3024914b1e27` |
| replacement SCM payload | `8eefb6e0332de34f04f2bd20c831e03646d9460e9e9bdec137a061675cbae445` |
| reader kernel `rkernel` | `f069eb0bdc19c5a74f0d87fbe01fa8d35746e7b08fc12101c2e1abf1b7d969dd` |
| reader initrd `rinitrd` | `a05465ade2737fd7ab4850400b80821f41a86f7eb126580d6cda23e22b7bf9bc` |
| `modules.dep` | `991182dc4dfc49b956f609a1bbec0e990e92a07647a10840ee57af0a2d000253` |

Two consecutive rebuilds produced identical image/CPIO/gzip/init-binary/init-source hashes (`logs/rebuild-reproduction.txt`).

## 3. Independent boot-v2/newc readback

`builder/readback_compare.py`, `logs/readback-compare.txt`, and `evidence/readback-compare.json` parse the actual image bytes independently of the builder.

Against the old S0 image:

- kernel bytes identical;
- cmdline bytes identical;
- DTB bytes identical, hash `2544c3edd70d34b3e461eea624eddddf3cf5fcb37e5055b4d588a10099cc9611`;
- all 32 module payloads byte-identical, including `qcom-scm.ko` `8eefb6e0332de34f04f2bd20c831e03646d9460e9e9bdec137a061675cbae445`;
- `modules.dep`, `rkernel`, and `rinitrd` byte-identical;
- entry order and names identical;
- payload changed paths exactly `['init']`;
- boot header differs only at bytes `[16, 17]` (ramdisk size), padding zero.

Against the tested 7216 baseline:

- kernel and cmdline bytes identical;
- `modules.dep`, `rkernel`, and `rinitrd` byte-identical;
- payload changed paths exactly `['init', 'modules/qcom-scm.ko']`;
- DTB is the reviewed candidate DTB versus baseline `2800295f7065db99cca0e1f5daa044bdaab60b0fc126105b3987c6040111381f`;
- boot header differs at `[16, 17, 1648]`.

CPIO entry-count note: the r1 parser reports 45 including the `TRAILER!!!` record and 44 excluding it. The earlier “44 entries” count excludes the trailer. There is no mismatch in archive content.

## 4. Host fixture results

`host-fixture/generate_gate_fixture.py` extracts the exact source text of `scm_platform_scan`, `scm_module_params_valid`, and `scm_postload_gate` (plus their helper functions) from `candidate/init_kexecfull.c`; it does not reimplement them. The host harness redirects absolute `/sys` paths in `openat`/`readlinkat` to per-case fixture roots and stubs `nsleep` as a no-op. Results are in `host-fixture/gate-fixture-results.json` and raw output in `host-fixture/gate-fixture-output.log`.

| case | expected | actual | result |
|---|---:|---:|---|
| a realistic: download_mode absent, dq=Y, kp=Y, exact one bound device | PASS(1) | PASS(1) | PASS |
| b download_mode present `N` | PASS(1) | PASS(1) | PASS |
| c download_mode present `Y` | FAIL(0) | FAIL(0) | PASS |
| d diag_skip_dload_query `N` | FAIL(0) | FAIL(0) | PASS |
| e diag_skip_kexec_poweroff_actions absent | FAIL(0) | FAIL(0) | PASS |
| f device unbound | FAIL(0) | FAIL(0) | PASS |
| g two matching devices | FAIL(0) | FAIL(0) | PASS |
| h download_mode present but empty | FAIL(0) | FAIL(0) | PASS |

The realistic absent case logged exactly:

```text
FX3SCM: SCM-MODULE-PARAMS result=PASS download_mode=<absent:perm0> diag_skip_dload_query=Y diag_skip_kexec_poweroff_actions=Y download_mode_false_basis=probe_rejects_skip_query_with_download_mode accepted_bool_encoding=Y/N/1/0/true/false
```

## 5. Static DT, ABI and closure evidence

- DT semantic diff remains exactly one compatible-only `/firmware/qcom_scm` node; two stock-DTBO merges are byte-identical; 14 IIO references validate (`evidence/dt-validation.json`).
- SCM provider exports: 121 original / 121 replacement, zero missing, zero added, zero CRC mismatch (`evidence/scm-provider-export-audit.json`).
- Strict module ABI audit: 32 modules, 1502 imports, 63 peer imports, 0 mismatch, 0 untracked (`candidate/module-abi-audit.json`).
- Dependency closure: 32 packaged modules, exact 31-module load order, 26 dependency edges, 0 problems, 0 order problems; SSPHY packaged but not loaded (`candidate/module-dependency-closure.json`).
- Final static consistency check after runtime evidence extraction: PASS (`evidence/final-static-check.json`).

## 6. Wrapper pin and diff

`builder/reviewed_run.py` is identical to the old wrapper except for the single arm tuple:

```diff
-    "scm-readiness-s0": ("scm-readiness-s0", "usbfix-scm-readiness-s0-reviewed-20261129", "9367663933073c221b59e282222c32f3d3b793c30b8b5665e378e7223648f249"),
+    "scm-readiness-s0r1": ("scm-readiness-s0r1", "usbfix-scm-readiness-s0r1-reviewed-20261129", "960802ec7f8dae67bac0deef09b93cf2f58e01bf84437d751b710baae6a6eb16"),
```

Full diff: `logs/reviewed-run.diff`. Offline validation invoked only `--help` before authorization.

## 7. Single authorized runtime result

Root authorized exactly one boot after independent review. Preflight showed exactly one device, `7f95dee9` / PEDM00 / OP4E5D / kona, battery 100, stock `4.19.325-perf+` `#155`, `boot_completed=1`; `STOP_ALL_TESTS` was absent. The command executed once:

```sh
python3 /home/bruce/kernel_build/fx3_device_analysis/scm-readiness-candidate-r1-20261129/builder/reviewed_run.py scm-readiness-s0r1 --boot
```

Runner return code 0. Runtime evidence directory:

```text
/home/bruce/kernel_build/fx3_device_analysis/exp-boot1/device-logs/usbfix-scm-readiness-s0r1-reviewed-20261129/
```

Primary artifacts: `scm-readiness-s0r1-runtime-20261129.md`, `.json`, `raw-diagnostic-extract.txt`, and root `SHA256SUMS.txt` (all entries verified OK).

Measured result summary:

- valid raw DBGC capture, 4194304 bytes, SHA-256 `b483c8597d5ad3c18985808abc5b1a744979e0da1a262d46ac0aed4a71b78a93`;
- 5.15 reader banner present: `Linux version 5.15.197-o-g5f6c469e916c-dirty ... #4 SMP PREEMPT Sat Nov 28 11:19:39 CST 2026`;
- `SCM-DT-GATE result=PASS`;
- module load rc 0 (explicitly not probe proof);
- `SCM-MODULE-PARAMS result=PASS download_mode=<absent:perm0> ... download_mode_false_basis=probe_rejects_skip_query_with_download_mode`;
- `SCM-POSTLOAD-GATE result=PASS ... platform_match=1 device=firmware:qcom_scm ... bound=1 params_ok=1`;
- postload/final_diag/pre_kexec `SCM-LIVE` lines all show exactly one bound `firmware:qcom_scm` device and `driver_registered=1`;
- kernel lines include `qcom-scm: __get_convention: qcom_scm: convention: smc arm 64` and `qcom_scm firmware:qcom_scm: diagnostic: skipping SDI and SPMI halt for kexec shutdown`;
- no `SCM-EXPERIMENT` skip line was emitted;
- baseline chain passed: 173 TLMM reads with zero force-input/mismatch, PDC bound, SPMI peripherals 10/10 bound, PMIC GPIO core nodes bound, RTC/ADC5/HSPHY/SMB5/USBPD/PDPHY evidence present, seven final PDPHY IRQ rows complete with one handler each;
- `SSPHY-LOAD skipped=1 reason=scm_s0_provider_only_excluded packaged_not_loaded=1`;
- `FX3ISO: kexec_file_load_rc=0`; FunctionFS reader appeared and capture validation passed;
- stock recovery returned to `4.19.325-perf+` `#155`, `boot_completed=1`, final mode normal; STOP remained absent;
- reserve5 changed slots `[3, 4]`, unchanged `[0, 1, 2, 5, 6, 7]`; slot bootcounts in changed slots advanced from pre 1507/1508 to post 1515/1516, and slot 4 has same-boot `/proc/boot_dmesg` writer binding `[0xc95000, 0xc96000)`;
- no oops, panic, kernel WARNING/BUG, hang, or missing capture was found. Nonfatal baseline noise is preserved in the runtime JSON/raw extract.

Interpretation boundary: this proves the authorized S0 gate/binding experiment and reader handoff/capture occurred. It does not prove SMC/PMIC health, does not solve or exclude WAITQ/EL3 hangs, and does not imply USB PHY/controller/data-path functionality.

## 8. Exclusions

- EUD, DWC3/controller, redriver, IOMMU, UFS and SSPHY activation remain excluded.
- No PHY init, link training, role switching, UDC or USB data transfer was performed.
- No retry or additional boot is authorized by this report.
