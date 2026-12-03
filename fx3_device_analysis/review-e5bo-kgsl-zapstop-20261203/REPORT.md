# E5BO-kona-kgsl-zapstop — deterministic pre-zap KGSL discriminating image

Date: 2026-12-03  
Scope: offline build/package/verification only. No phone was operated, no ADB/fastboot command was run, no partition was written, and no commit/push was made.

## Deliverable

- **Image**: `E5BO-kona-kgsl-zapstop.img`
- **SHA256**: `793acc92b30158190a6b1f5fef7f30e6c3b826e6143a5c8e025b1623facdb3fa`
- **Size**: 80,568,320 bytes
- **Base**: E5BM `01714aba2c37c525603d0aafb33fcc799d9b4c65f1502cc994072212b46f6f09`
- **Purpose**: exactly one diagnostic boot that stops immediately before KGSL stage 9 (`zap_mdt_load`) with the value already compiled into `msm_kgsl.ko`, eliminating the E5BM `/data/local/tmp` userspace race.

This is **not** the production zap fix. The dynamic aligned zap allocation discussed in `review-e5bo-gpu-fix-20261203/GPU-FIX-ANALYSIS.md` is intentionally absent.

---

## 1. Exact changes from E5BM

### 1.1 `lib/modules/5.15/msm_kgsl.ko`

Rebuilt in the private copy `work/graphics-kernel` using:

1. `patches/0001-kgsl-e5b-provider-stubs.patch` — unchanged E5B provider-stub patch;
2. `patches/0002-kgsl-e5bm-stage-probe.patch` — unchanged E5BM 11-stage probe;
3. `patches/0003-kgsl-e5bo-compiled-defaults.patch` — new defaults-only patch.

The third patch changes only the initial values and descriptions:

```diff
-int fx3_kgsl_stop_stage;
+int fx3_kgsl_stop_stage = 9;

-int fx3_kgsl_wdt_sec = 60;
+int fx3_kgsl_wdt_sec = 0;
```

Result:

- compiled `fx3_kgsl_stop_stage = 9`;
- compiled `fx3_kgsl_wdt_sec = 0`;
- the 60 s software watchdog is disabled for this run;
- the stage machine, stage names, cleanup paths, and `pr_emerg` markers remain the E5BM ones.

New module:

```text
49a9e27e78f412c3d7a4c9bf8514bd6d7db9cbfb1015d546937dd209c0baa142  work/msm_kgsl.ko
39,966,384 bytes
vermagic 5.15.197-g8b939bbf6d30-dirty SMP preempt mod_unload modversions aarch64
```

Because `fx3_kgsl_stop_stage` is initialized in the module image itself, the value is already `9` as soon as `msm_kgsl.ko` is loaded by first-stage init. It does not depend on `/data`, ADB, `fx3-drm-test`, `modules.options`, or a later sysfs write. SurfaceFlinger's first `/dev/kgsl-3d0` open therefore enters `a6xx_first_boot()` with `stop_stage=9` already active.

The packed module was checked directly as an ELF relocatable object:

```text
fx3_kgsl_stop_stage = 9 in .data
fx3_kgsl_wdt_sec    = 0 in .bss
```

### 1.2 `fx3-drm-test`

`src/fx3-e5bo-zapstop.c` is the E5BM helper with the legacy KGSL override mechanism removed, not merely bypassed at runtime:

- no `data/local/tmp/fx3_kgsl_stage` path remains;
- no `data/local/tmp/fx3_kgsl_wdt_sec` path remains;
- `apply_kgsl_param_file()` and the early polling loop that wrote KGSL sysfs parameters were deleted;
- there is no direct `write_attr(... KGSL_PARAMS ...)` call in the source;
- display, DRM, DSI, backlight, process/fd, and trace checkpoints remain intact;
- checkpoints still **read** `/sys/module/msm_kgsl/parameters/fx3_kgsl_*` for evidence.

The helper now emits:

```text
FX3SEL E5BO ... kgsl_override_removed compiled_stop_stage=9 compiled_wdt_sec=0
FX3SEL E5BO ... kgsl_params_readonly stop_stage=... wdt_sec=... last_stage=... done_stage=... override=removed
```

The second line is read-only evidence; it does not configure KGSL. Consequently the stale `/data/local/tmp/fx3_kgsl_stage` content (`0` from the E5BM experiment) cannot override the compiled default. There is no opt-in replacement file in this image: the override was removed entirely. The compiled value is the value used by the first open. A deliberate manual root write to the writable sysfs parameter after ADB is still technically possible, but no component shipped in the image performs or consumes such a write.

New helper:

```text
8970747818715372e4209bed2ebc86eed1eb73271f24158f63527a028b49b474  work/fx3-drm-test
2,178,480 bytes
```

### 1.3 Boot command line

E5BM already contained:

```text
reboot=panic_warm
printk.devkmsg=on
log_buf_len=16M
```

Therefore the only required addition was:

```text
panic=5
```

The primary `cmdline[512]` field is byte-identical to E5BM. The extra cmdline changed only by appending ` panic=5`:

```text
firmware_class.path=/vendor/firmware,/vendor/firmware_mnt/image log_buf_len=16M panic=5
```

The display/DSI command-line content and `firmware_class.path` are unchanged. No `pstore.backend` or other extra diagnostic token was added.

### 1.4 Everything else

The exact CPIO delta versus E5BM is two entries:

```text
fx3-drm-test
lib/modules/5.15/msm_kgsl.ko
```

Byte-identical carry-over includes:

- E5BH display `Image`: `94c4cc162a5891b9a116fdfd3e1af230874e5a6faccf829ff9a9ba0c6143ef53`;
- E5BJ GPU DTB: `b38ae4b57d184269f534869e50bdaf482fc7ee335c252c2710eed1f111d94f49`;
- `msm_drm.ko`: `116b63682192c019939c38f3cf9ce619b96a88854cce6e9bdad4a1c2ba27f685`;
- `modules.options`: unchanged and contains no `msm_kgsl` option line;
- the other 70 kernel modules;
- all other initramfs entries.

---

## 2. ABI and offline gate

`kgsl-abi-diff.txt`:

```text
old (E5BM) msm_kgsl.ko: 8c805c0fc3900edcb539c0478f8a4f28c7dcafcb2a27ba9a1d3f8443fd0008ae
new (E5BO) msm_kgsl.ko: 49a9e27e78f412c3d7a4c9bf8514bd6d7db9cbfb1015d546937dd209c0baa142
shared symbols: 473, CRC mismatches: 0
removed imports: none
added imports: none
vermagic: identical
```

`offline-gate.txt` result:

```text
ramdisk modules: 71; modules.load entries: 71
GATE1 export collision vmlinux∩modules = 0; module∩module = 0
GATE2 module name ∈ modules.builtin ∪ built-in param prefixes = 0 []
GATE3 this_module!=960 or vermagic-flag mismatch = 0
GATE4 __versions entries=4910 crc_mismatch=0 unresolved=0
GATE5 unresolved_undefined=0 provider_not_in_dep_closure=0 load_order_errors=0
GATE6 unknown module options = 0
RESULT PASS
```

Independent verification:

```text
PASS kernel Image byte-identical to E5BM/E5BJ/E5BH
PASS GPU DTB byte-identical to E5BM/E5BJ
PASS cmdline[512] byte-identical; extra_cmdline delta is exactly ' panic=5'
PASS firmware_class path, reboot=panic_warm, printk.devkmsg=on and log_buf_len=16M preserved/present
PASS CPIO delta vs E5BM is strictly fx3-drm-test and lib/modules/5.15/msm_kgsl.ko
PASS 71-module set intact; msm_drm.ko and the other 70 modules byte-identical to E5BM
PASS msm_kgsl ABI identical to E5BM (473 import CRCs, vermagic identical)
PASS compiled defaults in packed module: stop_stage=9 (.data), wdt_sec=0 (.bss)
PASS helper legacy /data KGSL override absent in source and packed binary; no direct KGSL sysfs write in source
PASS offline gate RESULT PASS, ALLOW_RUN and SHA256SUMS image hash consistent
```

Full outputs are in `logs/verify-e5bo.log`, `logs/build-kgsl.log`, `logs/pack-run.log`, `payload-readback.txt`, and `SHA256SUMS`.

---

## 3. Exact expected marker sequence

For the first KGSL open, the expected successful discriminating sequence is:

```text
FX3_KGSL: first_boot ENTER attempt=1 stop_stage=9 wdt_sec=0
FX3_KGSL: stage 1 ENTER rb_ucode_gmu_init
FX3_KGSL: stage 1 EXIT rb_ucode_gmu_init ret=0
FX3_KGSL: stage 2 ENTER gmu_gdsc_clks
FX3_KGSL: stage 2 EXIT gmu_gdsc_clks ret=0
FX3_KGSL: stage 3 ENTER gmu_fw_load
FX3_KGSL: stage 3 EXIT gmu_fw_load ret=0
FX3_KGSL: stage 4 ENTER gmu_device_start
FX3_KGSL: stage 4 EXIT gmu_device_start ret=0
FX3_KGSL: stage 5 ENTER pdc_rsc_ucode
FX3_KGSL: stage 5 EXIT pdc_rsc_ucode ret=0
FX3_KGSL: stage 6 ENTER gmu_hfi_start
FX3_KGSL: stage 6 EXIT gmu_hfi_start ret=0
FX3_KGSL: stage 7 ENTER mmu_oob_hfi_msg
FX3_KGSL: stage 7 EXIT mmu_oob_hfi_msg ret=0
FX3_KGSL: stage 8 ENTER gpu_start_rb_cp_init
FX3_KGSL: stage 8 EXIT gpu_start_rb_cp_init ret=0
FX3_KGSL: stage 9 STOP zap_mdt_load (stop_stage=9)
FX3_KGSL: first_boot FAILED ret=-5 last_stage=8 done_stage=8
```

Expected sysfs evidence after the stop:

```text
/sys/module/msm_kgsl/parameters/fx3_kgsl_stop_stage = 9
/sys/module/msm_kgsl/parameters/fx3_kgsl_wdt_sec    = 0
/sys/module/msm_kgsl/parameters/fx3_kgsl_last_stage = 8
/sys/module/msm_kgsl/parameters/fx3_kgsl_done_stage = 8
```

SurfaceFlinger may retry the open. The E5BM probe rate-limits logging to the first three attempts, so repeated `attempt=2`/`attempt=3` lines are not itself a failure. The decisive first-open evidence is whether stage 8 exits and stage 9 is stopped.

If no `FX3_KGSL` line or no parameter evidence exists, treat that as a **module-load/instrumentation failure**, not as GPU evidence.

---

## 4. Exact one-run operator instructions

These instructions are deliverable documentation only; they were not executed here.

1. Confirm the host artifact hash:

   ```bash
   cd /home/bruce/kernel_build/fx3_device_analysis/review-e5bo-kgsl-zapstop-20261203
   sha256sum E5BO-kona-kgsl-zapstop.img
   # must be:
   # 793acc92b30158190a6b1f5fef7f30e6c3b826e6143a5c8e025b1623facdb3fa
   ```

2. Confirm the active `STOP_ALL_TESTS` disposition permits this single run. Do not use a runner loop; do not retry automatically.

3. Do **not** create, delete, or modify either of these files:

   ```text
   /data/local/tmp/fx3_kgsl_stage
   /data/local/tmp/fx3_kgsl_wdt_sec
   ```

   They are irrelevant to E5BO. In particular, the existing stale value `0` in `fx3_kgsl_stage` cannot affect this boot.

4. From the stock `#155` fastboot state, boot once without flashing:

   ```bash
   fastboot boot /home/bruce/kernel_build/fx3_device_analysis/review-e5bo-kgsl-zapstop-20261203/E5BO-kona-kgsl-zapstop.img
   ```

   This must be a temporary `fastboot boot`, not `flash boot`, not a slot change, and not a vbmeta/verity change.

5. As soon as ADB appears, capture the live log and parameters. Example capture commands:

   ```bash
   adb -s 7f95dee9 shell "su -c 'dmesg -w'" | \
     grep --line-buffered -E 'FX3_KGSL|FX3SEL|kgsl|adreno|gmu|zap|pas_|SError|Oops' | \
     tee /home/bruce/kernel_build/fx3_device_analysis/review-e5bo-kgsl-zapstop-20261203/run1-fx3-kgsl-live.txt
   ```

   In a second shell:

   ```bash
   adb -s 7f95dee9 shell "su -c 'for f in /sys/module/msm_kgsl/parameters/fx3_kgsl_*; do echo -n \"\$f=\"; cat \"\$f\"; done'" | \
     tee /home/bruce/kernel_build/fx3_device_analysis/review-e5bo-kgsl-zapstop-20261203/run1-fx3-kgsl-params.txt
   ```

   Also preserve one full dmesg copy once stable:

   ```bash
   adb -s 7f95dee9 shell "su -c 'dmesg'" > \
     /home/bruce/kernel_build/fx3_device_analysis/review-e5bo-kgsl-zapstop-20261203/run1-dmesg.txt
   ```

6. Preserve the helper's read-only diagnostic files if ADB stays up. They are written under `/dev` by the helper and can be pulled read-only, for example:

   ```bash
   adb -s 7f95dee9 shell "su -c 'ls -l /dev/fx3-*'"
   ```

   Pull only the relevant `fx3-e5bh-*` display/backlight traces. No `fx3-e5bm-kgsl-stage.txt` override log will exist in this boot; the E5BO helper never writes KGSL parameters because there is no override.

7. Do not reboot into another experimental image before copying the evidence. If the phone hard-hangs, physically reset to stock `#155` and preserve pstore before any further test.

---

## 5. Decision matrix

### A. ADB survives and the sequence reaches stage 9 STOP

Required facts:

- `stage 8 EXIT gpu_start_rb_cp_init ret=0` present;
- `stage 9 STOP zap_mdt_load (stop_stage=9)` present;
- `fx3_kgsl_done_stage=8`;
- no stage 9 ENTER.

Conclusion: stages 1-8 (ringbuffer/ucode/GMU init, GDSC/clocks, GMU firmware, GMU start, PDC/RSC, HFI, MMU/OOB, GPU start/RB/CP init) are healthy enough to complete once. The wedge is isolated to the zap/PAS/secure-mode portion (stage 9 or later). **Next step:** implement the small stock-compatible dynamically aligned zap allocation in `kgsl_util.c` exactly as recommended in the GPU analysis; do not skip zap as production behavior.

### B. ADB still hard-hangs with deterministic stop_stage=9

Because this image removes the `/data` race, a hard hang now implicates stages 1-8 or a lower platform/bus/power/SMMU path before zap, not the zap SMC. Do not blame zap. Next bisection should compile a new single-purpose image with a lower stop stage (start with `stop_stage=5`, then use stage evidence to choose `2`/`3` or `6`/`7`/`8`).

### C. No `FX3_KGSL` markers or no parameter evidence

Treat the run as invalid instrumentation evidence. Inspect module loading, ramdisk contents, `msm_kgsl.ko` load errors, and whether SurfaceFlinger actually opened KGSL. Do not infer a GPU root cause.

---

## 6. Reproduction/verification commands

From this directory:

```bash
scripts/build-kgsl.sh
./pack.py
scripts/verify-e5bo.py
```

`pack.py` refuses to pack if any of these invariants fail:

- E5BM base hash mismatch;
- unexpected kernel/DTB hash;
- missing compiled `stop_stage=9`/`wdt_sec=0` in the module ELF;
- any msm_kgsl import/CRC drift versus E5BM;
- any CPIO delta other than the two intended files;
- any module other than `msm_kgsl.ko` changed;
- module count not exactly 71;
- cmdline delta different from exactly ` panic=5`;
- offline gate failure.

## 7. Artifact index

- `E5BO-kona-kgsl-zapstop.img` — boot image
- `SHA256SUMS` — artifact hashes
- `ALLOW_RUN` — scope/serial/hash constraint for the one run
- `offline-gate.txt` — 71-module ABI/load gate
- `kgsl-abi-diff.txt` — E5BM/E5BO module ABI comparison and compiled defaults
- `payload-readback.txt` — packed payload readback proof
- `scripts/build-kgsl.sh` — exact module build
- `pack.py` — exact helper build, initramfs edit, cmdline edit, pack, gate, hashes
- `scripts/verify-e5bo.py` — independent packed-image verification
- `patches/` — exact KGSL patch chain
- `src/fx3-e5bo-zapstop.c` — helper source with override removed
