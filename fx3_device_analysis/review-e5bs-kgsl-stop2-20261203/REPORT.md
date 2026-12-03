# E5BS-kona-kgsl-stop2 — deterministic stage-2 KGSL bisection image

Date: 2026-12-03  
Scope: offline build/package/verification only. No phone was operated, no ADB or fastboot command was run, no partition was written, and no commit/push was made.

## Deliverable

- **Image**: `E5BS-kona-kgsl-stop2.img`
- **SHA256**: `f23cf6d58f64a28344b7d0837e5bb7395a03f3f736df53aa817f97cd59e91d7a`
- **Size**: 80,564,224 bytes
- **Base**: E5BO `793acc92b30158190a6b1f5fef7f30e6c3b826e6143a5c8e025b1623facdb3fa`
- **Purpose**: exactly one diagnostic boot that completes KGSL stage 1 and returns `-EIO` immediately before stage 2 (`gmu_gdsc_clks`) with the stop value compiled into `msm_kgsl.ko`.

This is a bisection image, not a production GPU fix. It exists because E5BO's compiled `stop_stage=9` still hard-hung at the first GPU open, reserve5 proved that the KGSL probe/IOMMU/GMU bind completed, pstore was empty, and runtime sysfs control was unusable (`write_rc=127`, no `su`). Stop2 keeps the GDSC/clock/GMU firmware/HFI/zap path unexecuted so ADB and the reserve5 writer are expected to survive long enough to expose `fx3_kgsl_done_stage`.

---

## 1. Exact changes from E5BO

### 1.1 `lib/modules/5.15/msm_kgsl.ko`

Rebuilt in the private copy `work/graphics-kernel` using:

1. `patches/0001-kgsl-e5b-provider-stubs.patch` — unchanged E5B provider-stub patch;
2. `patches/0002-kgsl-e5bm-stage-probe.patch` — unchanged E5BM 11-stage probe;
3. `patches/0003-kgsl-e5bs-compiled-defaults.patch` — new defaults-only patch.

The third patch changes only the initial values and descriptions:

```diff
-int fx3_kgsl_stop_stage;
+int fx3_kgsl_stop_stage = 2;

-int fx3_kgsl_wdt_sec = 60;
+int fx3_kgsl_wdt_sec = 0;
```

Result:

- compiled `fx3_kgsl_stop_stage = 2`;
- compiled `fx3_kgsl_wdt_sec = 0`;
- the 60 s software watchdog remains disabled for this bisection;
- the stage machine, stage names, cleanup paths, rate limiting, and `pr_emerg` markers remain the E5BM/E5BO ones.

New module:

```text
75a1d304d584779fcaa0cd3e030b965cc73717c949d7f8c463f4ffafe4a1be87  work/msm_kgsl.ko
39,961,872 bytes
vermagic 5.15.197-g8b939bbf6d30-dirty SMP preempt mod_unload modversions aarch64
```

The packed module was checked directly as an ELF relocatable object:

```text
fx3_kgsl_stop_stage = 2 in .data
fx3_kgsl_wdt_sec    = 0 in .bss
```

Because `fx3_kgsl_stop_stage` is initialized in the module image itself, the value is already `2` as soon as `msm_kgsl.ko` is loaded by first-stage init. It does not depend on `/data`, ADB, `fx3-drm-test`, `modules.options`, a kernel-command-line override, or a later sysfs write. SurfaceFlinger's first `/dev/kgsl-3d0` open therefore enters `a6xx_first_boot()` with `stop_stage=2` already active.

### 1.2 Everything else is byte-identical to E5BO

The exact CPIO delta versus E5BO is one entry:

```text
lib/modules/5.15/msm_kgsl.ko
```

Byte-identical carry-over includes:

- E5BH display `Image`: `94c4cc162a5891b9a116fdfd3e1af230874e5a6faccf829ff9a9ba0c6143ef53`;
- E5BJ GPU DTB: `b38ae4b57d184269f534869e50bdaf482fc7ee335c252c2710eed1f111d94f49`;
- `msm_drm.ko`: `116b63682192c019939c38f3cf9ce619b96a88854cce6e9bdad4a1c2ba27f685`;
- `fx3-drm-test`: `8970747818715372e4209bed2ebc86eed1eb73271f24158f63527a028b49b474` — the E5BO helper with the legacy `/data` KGSL override removed;
- `modules.options`: unchanged and contains no `msm_kgsl` option line;
- the complete command line, including `firmware_class.path=/vendor/firmware,/vendor/firmware_mnt/image`, `log_buf_len=16M`, and `panic=5`;
- the other 70 kernel modules;
- all other initramfs entries.

The packed image is one 4096-byte page smaller than E5BO because the replacement module compresses to a slightly smaller ramdisk image. The unpacked payload and boot-header fields were verified directly; this size difference is padding/packing only, not a content substitution.

### 1.3 Removed `/data` override remains removed

The helper source and packed helper binary still have:

- no `data/local/tmp/fx3_kgsl_stage` path;
- no `data/local/tmp/fx3_kgsl_wdt_sec` path;
- no `apply_kgsl_param_file()` override mechanism;
- no direct `write_attr(... KGSL_PARAMS ...)` call;
- read-only checkpoints that only **read** `/sys/module/msm_kgsl/parameters/fx3_kgsl_*` for evidence.

Thus stale `/data/local/tmp/fx3_kgsl_stage` content cannot influence this boot.

---

## 2. ABI and offline gate

`kgsl-abi-diff.txt`:

```text
old (E5BM) msm_kgsl.ko: 8c805c0fc3900edcb539c0478f8a4f28c7dcafcb2a27ba9a1d3f8443fd0008ae
reference (E5BO) msm_kgsl.ko: 49a9e27e78f412c3d7a4c9bf8514bd6d7db9cbfb1015d546937dd209c0baa142
new (E5BS) msm_kgsl.ko: 75a1d304d584779fcaa0cd3e030b965cc73717c949d7f8c463f4ffafe4a1be87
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
PASS kernel Image byte-identical to E5BO/E5BM/E5BJ/E5BH
PASS GPU DTB byte-identical to E5BO/E5BM/E5BJ
PASS complete cmdline byte-identical to E5BO; E5BM delta remains exactly ' panic=5'
PASS firmware_class path, panic=5, reboot=panic_warm, printk.devkmsg=on and log_buf_len=16M preserved/present
PASS CPIO delta vs E5BO is strictly lib/modules/5.15/msm_kgsl.ko
PASS CPIO delta vs E5BM is strictly fx3-drm-test and lib/modules/5.15/msm_kgsl.ko
PASS 71-module set intact; msm_drm.ko and the other 70 modules byte-identical to E5BO/E5BM
PASS msm_kgsl ABI identical to E5BM/E5BO (473 import CRCs, vermagic identical)
PASS compiled defaults in packed module: stop_stage=2 (.data), wdt_sec=0 (.bss)
PASS probe numbering unchanged: stage 1=rb_ucode_gmu_init, stage 2=gmu_gdsc_clks
PASS helper byte-identical to E5BO; legacy /data KGSL override absent in source and packed binary
PASS offline gate RESULT PASS, ALLOW_RUN and SHA256SUMS image hash consistent
```

Full outputs are in `logs/build-kgsl.log`, `logs/pack-run.log`, `logs/verify-e5bs.log`, `payload-readback.txt`, `kgsl-abi-diff.txt`, `offline-gate.txt`, and `SHA256SUMS`.

---

## 3. Exact expected marker sequence

For the first KGSL open, the expected successful discriminating sequence is:

```text
FX3_KGSL: first_boot ENTER attempt=1 stop_stage=2 wdt_sec=0
FX3_KGSL: stage 1 ENTER rb_ucode_gmu_init
FX3_KGSL: stage 1 EXIT rb_ucode_gmu_init ret=0
FX3_KGSL: stage 2 STOP gmu_gdsc_clks (stop_stage=2)
FX3_KGSL: first_boot FAILED ret=-5 last_stage=1 done_stage=1
```

Expected sysfs evidence after the stop:

```text
/sys/module/msm_kgsl/parameters/fx3_kgsl_stop_stage = 2
/sys/module/msm_kgsl/parameters/fx3_kgsl_wdt_sec    = 0
/sys/module/msm_kgsl/parameters/fx3_kgsl_last_stage = 1
/sys/module/msm_kgsl/parameters/fx3_kgsl_done_stage = 1
```

There must be **no** `stage 2 ENTER` or `stage 2 EXIT` line for the stopped attempt: the stop occurs before entering the GDSC/clock body. SurfaceFlinger may retry the open. The probe rate-limits logging to the first three attempts, so repeated `attempt=2`/`attempt=3` lines are not themselves a failure. The decisive first-open evidence is whether stage 1 exits with `ret=0`, stage 2 is stopped, and `done_stage=1` remains readable.

If no `FX3_KGSL` line or no parameter evidence exists, treat that as a **module-load/instrumentation failure**, not as GPU stage evidence.

---

## 4. Exact one-run operator instructions

These instructions are deliverable documentation only; they were not executed here.

1. Confirm the host artifact hash:

   ```bash
   cd /home/bruce/kernel_build/fx3_device_analysis/review-e5bs-kgsl-stop2-20261203
   sha256sum E5BS-kona-kgsl-stop2.img
   # must be:
   # f23cf6d58f64a28344b7d0837e5bb7395a03f3f736df53aa817f97cd59e91d7a
   ```

2. Confirm the active `STOP_ALL_TESTS` disposition permits this single run. Do not use a runner loop; do not retry automatically.

3. Do **not** create, delete, or modify either of these files:

   ```text
   /data/local/tmp/fx3_kgsl_stage
   /data/local/tmp/fx3_kgsl_wdt_sec
   ```

   They are irrelevant to E5BS. The image neither consumes nor writes them.

4. From the stock `#155` fastboot state, boot once without flashing:

   ```bash
   fastboot boot /home/bruce/kernel_build/fx3_device_analysis/review-e5bs-kgsl-stop2-20261203/E5BS-kona-kgsl-stop2.img
   ```

   This must be a temporary `fastboot boot`, not `flash boot`, not a slot change, and not a vbmeta/verity change.

5. As soon as ADB appears, read the KGSL parameters. These parameters are world-readable and must not depend on `su`:

   ```bash
   adb -s 7f95dee9 shell 'for f in /sys/module/msm_kgsl/parameters/fx3_kgsl_*; do echo -n "$f="; cat "$f"; done' | \
     tee /home/bruce/kernel_build/fx3_device_analysis/review-e5bs-kgsl-stop2-20261203/run1-fx3-kgsl-params.txt
   ```

   Preserve the helper's read-only diagnostic files as shell-readable evidence:

   ```bash
   adb -s 7f95dee9 shell 'ls -l /dev/fx3-e5bh-* 2>/dev/null; for f in /dev/fx3-e5bh-*; do echo "=== $f"; cat "$f"; done' | \
     tee /home/bruce/kernel_build/fx3_device_analysis/review-e5bs-kgsl-stop2-20261203/run1-fx3-helper-files.txt
   ```

   If direct `dmesg` is permitted in the early image, preserve it too; do not treat failure of this optional command as a GPU result because the image is known not to provide `su`:

   ```bash
   adb -s 7f95dee9 shell 'dmesg' > \
     /home/bruce/kernel_build/fx3_device_analysis/review-e5bs-kgsl-stop2-20261203/run1-dmesg-shell.txt
   ```

6. Whether ADB survives or the phone hard-hangs, the persistent kernel-log record is reserve5, not pstore. If the phone wedges, physically reset to stock `#155`; at the stock boundary, stream the reserve5 partition read-only to the host before any further experiment:

   ```bash
   BLK=$(adb -s 7f95dee9 shell su -c 'readlink -f /dev/block/by-name/oplusreserve5 2>/dev/null' | tr -d '\r')
   adb -s 7f95dee9 exec-out su -c "cat $BLK" > \
     /home/bruce/kernel_build/fx3_device_analysis/review-e5bs-kgsl-stop2-20261203/run1-oplusreserve5.img
   sha256sum /home/bruce/kernel_build/fx3_device_analysis/review-e5bs-kgsl-stop2-20261203/run1-oplusreserve5.img > \
     /home/bruce/kernel_build/fx3_device_analysis/review-e5bs-kgsl-stop2-20261203/run1-oplusreserve5.sha256
   python3 /home/bruce/kernel_build/fx3_device_analysis/phase2-ufs-e4f-reserve5-20261130/tools/parse_reserve5_log.py \
     /home/bruce/kernel_build/fx3_device_analysis/review-e5bs-kgsl-stop2-20261203/run1-oplusreserve5.img > \
     /home/bruce/kernel_build/fx3_device_analysis/review-e5bs-kgsl-stop2-20261203/run1-parse.json 2> \
     /home/bruce/kernel_build/fx3_device_analysis/review-e5bs-kgsl-stop2-20261203/run1-parse.err
   ```

   Do not overwrite the first capture. If ADB survives in the experimental image, it is still useful to capture reserve5 after returning to stock so the complete `pr_emerg` sequence is preserved independent of shell `dmesg` permissions.

7. Do not reboot into another experimental image before copying the evidence. Exactly one boot is authorized by `ALLOW_RUN`.

---

## 5. Decision matrix

### A. ADB survives and the sequence reaches stage 2 STOP

Required facts:

- `stage 1 ENTER rb_ucode_gmu_init` present;
- `stage 1 EXIT rb_ucode_gmu_init ret=0` present;
- `stage 2 STOP gmu_gdsc_clks (stop_stage=2)` present;
- no `stage 2 ENTER`;
- `fx3_kgsl_last_stage=1` and `fx3_kgsl_done_stage=1`.

Conclusion: stage 1 (`a6xx_ringbuffer_init`, microcode read, `a6xx_init`, and `a6xx_gmu_init`) completed once and is not the hard-hang site. The next bisection step is a compiled stop3/stop4/stop5 image, chosen according to the evidence; do not jump directly to a full/zap image.

### B. The phone still hard-hangs

Because the compiled stop prevents the stage-2 GDSC/clock body, a hard hang implicates stage 1 itself, the first-open path before the instrumented body, error-return cleanup, or a lower platform/bus/power/SMMU interaction. Use the reserve5 last marker:

- `first_boot ENTER` but no `stage 1 ENTER`: before the instrumented stage-1 body;
- `stage 1 ENTER` but no `stage 1 EXIT`: inside ringbuffer/ucode/`a6xx_init`/`a6xx_gmu_init`;
- `stage 1 EXIT` and `stage 2 STOP` but still a wedge: the `-EIO` return/cleanup or userspace interaction, not the GDSC/clock body;
- no new `FX3_KGSL` lines at all: module-load/instrumentation failure or reserve5 flush loss, not stage evidence.

### C. ADB survives but there are no `FX3_KGSL` markers

Treat the run as invalid instrumentation evidence. Inspect module loading, ramdisk contents, `msm_kgsl.ko` load errors, and whether SurfaceFlinger actually opened KGSL. Do not infer a GPU root cause.

### D. `fx3_kgsl_done_stage` is not `1` despite marker evidence

Treat the run as inconsistent and preserve evidence before further boots. The stage machine is simple integer state; a mismatch suggests multiple concurrent opens/retries, an instrumentation misunderstanding, or memory corruption and must not be silently averaged away.

---

## 6. Reproduction/verification commands

From this directory:

```bash
scripts/build-kgsl.sh
./pack.py
scripts/verify-e5bs.py
```

`pack.py` refuses to pack if any of these invariants fail:

- E5BO or E5BM reference hash mismatch;
- unexpected kernel/DTB hash;
- missing compiled `stop_stage=2`/`wdt_sec=0` in the module ELF;
- any msm_kgsl import/CRC drift versus E5BM/E5BO;
- any CPIO delta versus E5BO other than `lib/modules/5.15/msm_kgsl.ko`;
- any module other than `msm_kgsl.ko` changed;
- module count not exactly 71;
- cmdline not byte-identical to E5BO, including `firmware_class.path` and `panic=5`;
- helper not byte-identical to the E5BO no-override helper;
- offline gate failure.

## 7. Artifact index

- `E5BS-kona-kgsl-stop2.img` — boot image
- `SHA256SUMS` — artifact hashes
- `ALLOW_RUN` — scope/serial/hash constraint for the one run
- `offline-gate.txt` — 71-module ABI/load gate
- `kgsl-abi-diff.txt` — E5BM/E5BO/E5BS module ABI comparison and compiled defaults
- `payload-readback.txt` — packed payload readback proof
- `scripts/build-kgsl.sh` — exact module build
- `pack.py` — exact E5BO-base unpack, initramfs edit, pack, gate, hashes
- `scripts/verify-e5bs.py` — independent packed-image verification
- `patches/` — exact KGSL patch chain
- `src/fx3-e5bo-zapstop.c` — unchanged E5BO helper source with override removed
