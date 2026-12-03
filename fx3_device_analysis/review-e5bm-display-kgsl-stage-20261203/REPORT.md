# E5BM-display-kgsl-stage — 11-Stage KGSL Probe & Bisection Image

- **Image**: [E5BM-display-kgsl-stage.img](/home/bruce/kernel_build/fx3_device_analysis/review-e5bm-display-kgsl-stage-20261203/E5BM-display-kgsl-stage.img) (`01714aba2c37c525603d0aafb33fcc799d9b4c65f1502cc994072212b46f6f09`, 80,568,320 bytes)
- **Base**: [E5BL-display-gpu2.img](/home/bruce/kernel_build/fx3_device_analysis/review-e5bl-display-gpu2-20261203/E5BL-display-gpu2.img) (`db60ae110e512c47f6eaf2f337d86528a630490a7463fd0895d3c5e72c6b4b43`)
- **Offline gate**: [offline-gate.txt](/home/bruce/kernel_build/fx3_device_analysis/review-e5bm-display-kgsl-stage-20261203/offline-gate.txt) — **GATE1–GATE6 PASS** (71 modules, 4910 `__versions` entries, `crc_mismatch=0`, `unresolved=0`)
- **Payload & CPIO parity**: [payload-readback.txt](/home/bruce/kernel_build/fx3_device_analysis/review-e5bm-display-kgsl-stage-20261203/payload-readback.txt) and [verify-e5bm.py](/home/bruce/kernel_build/fx3_device_analysis/review-e5bm-display-kgsl-stage-20261203/scripts/verify-e5bm.py) — E5BH display `Image`, E5BJ GPU `dtb`, `cmdline[512]`, `extra_cmdline[1024]` (`firmware_class.path=/vendor/firmware,/vendor/firmware_mnt/image log_buf_len=16M`), `msm_drm.ko`, and the other 70 modules are **byte-identical** to E5BL. Strictly 2 CPIO entries changed:
  1. `lib/modules/5.15/msm_kgsl.ko` (`8c805c0fc3900edcb539c0478f8a4f28c7dcafcb2a27ba9a1d3f8443fd0008ae`, 39,980,376 B)
  2. `fx3-drm-test` (`974340a0df3e78c33e41556f9b8d0da4822e24f38389eb67a807afd359ce4871`, 2,179,688 B)

---

## 1. Instrumentation Summary

### A. `msm_kgsl.ko` (`0001-kgsl-e5b-provider-stubs.patch` + `0002-kgsl-e5bm-stage-probe.patch`)
- **Patches**: [0001-kgsl-e5b-provider-stubs.patch](/home/bruce/kernel_build/fx3_device_analysis/review-e5bm-display-kgsl-stage-20261203/patches/0001-kgsl-e5b-provider-stubs.patch), [0002-kgsl-e5bm-stage-probe.patch](/home/bruce/kernel_build/fx3_device_analysis/review-e5bm-display-kgsl-stage-20261203/patches/0002-kgsl-e5bm-stage-probe.patch)
- **ABI verification** ([kgsl-abi-diff.txt](/home/bruce/kernel_build/fx3_device_analysis/review-e5bm-display-kgsl-stage-20261203/kgsl-abi-diff.txt)):
  - `vermagic`: `5.15.197-g8b939bbf6d30-dirty SMP preempt mod_unload modversions aarch64` (identical to E5BL)
  - 471 shared symbols, **0 CRC mismatches**, 0 removed imports, 2 added `vmlinux` imports (`emergency_restart`, `param_ops_int`).
- **Module parameters** (`/sys/module/msm_kgsl/parameters/`):
  - `fx3_kgsl_stop_stage` (`int`, `0644`, default `0`): `0` = run all 11 stages; `1..11` = return `-EIO` cleanly immediately before executing stage `N` (with full cleanup of any prior GDSC/clocks/OOB/memremap) so the phone stays alive and ADB stays up.
  - `fx3_kgsl_wdt_sec` (`int`, `0644`, default `60`): arms a `timer_list` watchdog on `a6xx_first_boot()` entry and disarms (`del_timer_sync`) on exit. If `a6xx_first_boot()` stalls for `fx3_kgsl_wdt_sec` seconds in a non-SMC hang (where timer IRQs still fire), it prints `FX3_KGSL: WATCHDOG timeout ... — calling emergency_restart()` and calls `emergency_restart()` to return to stock `#155`. When `stop_stage=N` returns `-EIO` cleanly or boot completes, the watchdog is disarmed so ADB stays up indefinitely. Set `0` to disable. Note: cannot rescue an EL3/SMC hard wedge (stop-stage bisection is the primary safety mechanism).
  - `fx3_kgsl_last_stage` (`int`, `0444`): highest stage entered (`0..11`).
  - `fx3_kgsl_done_stage` (`int`, `0444`): highest stage exited with `ret=0` (`0..11`).
- **Log rate-limiting**: `FX3_KGSL:` `pr_emerg` lines are emitted for the first 3 attempts of `a6xx_first_boot()` so repeated SurfaceFlinger open retries after `-EIO` do not flood `dmesg`.

### B. Stage Marker Strings (All 11 Stages)

| Stage | Name | Source | Enter marker | Exit marker | Stop marker (`stop_stage=N`) |
|---:|---|---|---|---|---|
| — | `first_boot` | `adreno_a6xx_gmu.c` | `FX3_KGSL: first_boot ENTER attempt=<k> stop_stage=<N> wdt_sec=<S>` | `FX3_KGSL: first_boot COMPLETE ret=0 last_stage=11 done_stage=11` (or `FAILED ret=<r>`) | — |
| 1 | `rb_ucode_gmu_init` | `adreno_a6xx_gmu.c` | `FX3_KGSL: stage 1 ENTER rb_ucode_gmu_init` | `FX3_KGSL: stage 1 EXIT rb_ucode_gmu_init ret=<r>` | `FX3_KGSL: stage 1 STOP rb_ucode_gmu_init (stop_stage=1)` |
| 2 | `gmu_gdsc_clks` | `adreno_a6xx_gmu.c` | `FX3_KGSL: stage 2 ENTER gmu_gdsc_clks` | `FX3_KGSL: stage 2 EXIT gmu_gdsc_clks ret=<r>` | `FX3_KGSL: stage 2 STOP gmu_gdsc_clks (stop_stage=2)` |
| 3 | `gmu_fw_load` | `adreno_a6xx_gmu.c` | `FX3_KGSL: stage 3 ENTER gmu_fw_load` | `FX3_KGSL: stage 3 EXIT gmu_fw_load ret=<r>` | `FX3_KGSL: stage 3 STOP gmu_fw_load (stop_stage=3)` |
| 4 | `gmu_device_start` | `adreno_a6xx_gmu.c` | `FX3_KGSL: stage 4 ENTER gmu_device_start` | `FX3_KGSL: stage 4 EXIT gmu_device_start ret=<r>` | `FX3_KGSL: stage 4 STOP gmu_device_start (stop_stage=4)` |
| 5 | `pdc_rsc_ucode` | `adreno_a6xx_gmu.c` | `FX3_KGSL: stage 5 ENTER pdc_rsc_ucode` | `FX3_KGSL: stage 5 EXIT pdc_rsc_ucode ret=<r>` | `FX3_KGSL: stage 5 STOP pdc_rsc_ucode (stop_stage=5)` |
| 6 | `gmu_hfi_start` | `adreno_a6xx_gmu.c` | `FX3_KGSL: stage 6 ENTER gmu_hfi_start` | `FX3_KGSL: stage 6 EXIT gmu_hfi_start ret=<r>` | `FX3_KGSL: stage 6 STOP gmu_hfi_start (stop_stage=6)` |
| 7 | `mmu_oob_hfi_msg` | `adreno_a6xx_gmu.c` | `FX3_KGSL: stage 7 ENTER mmu_oob_hfi_msg` | `FX3_KGSL: stage 7 EXIT mmu_oob_hfi_msg ret=<r>` | `FX3_KGSL: stage 7 STOP mmu_oob_hfi_msg (stop_stage=7)` |
| 8 | `gpu_start_rb_cp_init` | `adreno_a6xx_gmu.c` → `adreno_a6xx.c` | `FX3_KGSL: stage 8 ENTER gpu_start_rb_cp_init` | `FX3_KGSL: stage 8 EXIT gpu_start_rb_cp_init ret=<r>` | `FX3_KGSL: stage 8 STOP gpu_start_rb_cp_init (stop_stage=8)` |
| 9 | `zap_mdt_load` | `kgsl_util.c` | `FX3_KGSL: stage 9 ENTER zap_mdt_load` | `FX3_KGSL: stage 9 EXIT zap_mdt_load ret=<r>` | `FX3_KGSL: stage 9 STOP zap_mdt_load (stop_stage=9)` |
| 10 | `zap_pas_auth_reset` | `kgsl_util.c` | `FX3_KGSL: stage 10 ENTER zap_pas_auth_reset` | `FX3_KGSL: stage 10 EXIT zap_pas_auth_reset ret=<r>` | `FX3_KGSL: stage 10 STOP zap_pas_auth_reset (stop_stage=10)` |
| 11 | `cp_set_secure_mode` | `adreno_a6xx.c` | `FX3_KGSL: stage 11 ENTER cp_set_secure_mode` | `FX3_KGSL: stage 11 EXIT cp_set_secure_mode ret=<r>` | `FX3_KGSL: stage 11 STOP cp_set_secure_mode (stop_stage=11)` |

- **Expected last marker for a full successful run (`stop_stage=0`)**:
  ```
  FX3_KGSL: stage 11 EXIT cp_set_secure_mode ret=0
  FX3_KGSL: first_boot COMPLETE ret=0 last_stage=11 done_stage=11
  ```

---

## 2. Deterministic Boot-Time Stop-Stage Mechanism (`fx3-drm-test`)

[fx3-e5bm-kgsl-stage.c](/home/bruce/kernel_build/fx3_device_analysis/review-e5bm-display-kgsl-stage-20261203/src/fx3-e5bm-kgsl-stage.c) preserves all E5BH display/backlight/trace diagnostics and adds an early polling loop (every 150 ms from `T = 0` through `T = 16 s`) that reads:
- `/data/local/tmp/fx3_kgsl_stage` (`0..11`) → writes `/sys/module/msm_kgsl/parameters/fx3_kgsl_stop_stage`
- `/data/local/tmp/fx3_kgsl_wdt_sec` (`0..600`, optional) → writes `/sys/module/msm_kgsl/parameters/fx3_kgsl_wdt_sec`

The instant `/data` mounts (`~4–6 s`, well before SurfaceFlinger opens `/dev/kgsl-3d0` at `~14 s`), `fx3-drm-test` applies the value, verifies readback, logs `FX3SEL E5BM t_ms=<ms> kgsl_stage_apply val=<N> readback=<N> rc=0` to `/dev/kmsg`, and appends to `/dev/fx3-e5bm-kgsl-stage.txt`. Every `fx3-e5bh-disp-trace.txt` checkpoint also dumps all four `fx3_kgsl_*` sysfs parameters.

### How the coordinator sets `stop_stage` with `adb` before boot
Because `/data/local/tmp` persists across reboots and is unencrypted under FBE, set the stage **on stock `#155` before `adb reboot bootloader`**:

```bash
# Set stop_stage=N (e.g. 0 for full run, or 9 to stop right before zap-shader)
adb -s 7f95dee9 shell 'echo 0 > /data/local/tmp/fx3_kgsl_stage && chmod 644 /data/local/tmp/fx3_kgsl_stage && sync'
adb -s 7f95dee9 shell 'cat /data/local/tmp/fx3_kgsl_stage'

# (Optional) override watchdog timeout (default is 60 s; 0 disables)
# adb -s 7f95dee9 shell 'echo 60 > /data/local/tmp/fx3_kgsl_wdt_sec && chmod 644 /data/local/tmp/fx3_kgsl_wdt_sec && sync'

# (Cleanup after testing)
# adb -s 7f95dee9 shell 'rm -f /data/local/tmp/fx3_kgsl_stage /data/local/tmp/fx3_kgsl_wdt_sec'
```

*(Backup live path if ADB connects at `T ≈ 7.7 s` before first open at `~14 s`: `adb -s 7f95dee9 shell "su -c 'echo N > /sys/module/msm_kgsl/parameters/fx3_kgsl_stop_stage'"`.)*

---

## 3. First-Run & Bisection Plan

1. **Run 1 (`stop_stage=0`, full run + live kmsg tail)**:
   - On stock `#155`, write `0` to `/data/local/tmp/fx3_kgsl_stage` (or remove it), then `fastboot boot E5BM-display-kgsl-stage.img`.
   - As soon as ADB connects (`~7.7 s`), immediately stream `FX3_KGSL` lines over ADB (`adb -s 7f95dee9 shell "su -c 'dmesg -w'" | grep --line-buffered -E 'FX3_KGSL|FX3SEL|kgsl|adreno|gmu|zap|pas_|SError|Oops'`):
     - If it reaches `FX3_KGSL: first_boot COMPLETE ret=0 last_stage=11 done_stage=11`, GPU first-boot succeeded.
     - If it hangs, note the **last `FX3_KGSL: stage K ENTER ...` printed** before ADB drops (and check `/sys/fs/pstore` after reset in case `emergency_restart()` or `pr_emerg` survived).
2. **Run 2 (`stop_stage=N` confirmation / bisection)**:
   - If Run 1 hung before ADB streamed any `FX3_KGSL:` line (or hung in stage `K`), write `N = 9` (to test Rank 1 `zap_mdt_load` / `zap_pas_auth_reset` vs stages 1–8) or `N = K` to `/data/local/tmp/fx3_kgsl_stage` on stock `#155` and boot `E5BM-display-kgsl-stage.img`.
   - With `stop_stage=N`, `msm_kgsl` returns `-EIO` cleanly before stage `N`, ADB stays alive, and `dmesg | grep FX3_KGSL` + `/sys/module/msm_kgsl/parameters/fx3_kgsl_done_stage` prove stage `N - 1` completed cleanly.
   - Binary-search `N` (`9 → 5` or `9 → 10 → 11`) until `stop_stage=N` stays alive (`done_stage = N - 1`) while `stop_stage=N+1` hangs — isolating the exact hanging stage `N` in at most 2–3 boots.

---

## 4. Build, Pack, and Verify Scripts

- [scripts/build-kgsl.sh](/home/bruce/kernel_build/fx3_device_analysis/review-e5bm-display-kgsl-stage-20261203/scripts/build-kgsl.sh) — applies `0001` + `0002`, compiles `msm_kgsl.ko` against `review-e5av-hwc-first-commit-20261202/work/vendor-out`.
- [pack.py](/home/bruce/kernel_build/fx3_device_analysis/review-e5bm-display-kgsl-stage-20261203/pack.py) — compiles `fx3-e5bm-kgsl-stage.c`, verifies `msm_kgsl.ko` vermagic & 471 shared CRCs, edits E5BL ramdisk (strictly 2 replacements), packs `E5BM-display-kgsl-stage.img`, runs `offline-gate.py`, writes `payload-readback.txt`, `SHA256SUMS`, and `ALLOW_RUN`.
- [scripts/verify-e5bm.py](/home/bruce/kernel_build/fx3_device_analysis/review-e5bm-display-kgsl-stage-20261203/scripts/verify-e5bm.py) — independent byte-for-byte check vs E5BL/E5BJ/E5BH and 71-module count verification.
