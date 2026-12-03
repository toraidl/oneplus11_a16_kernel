# E5D0 run 1: all 11 KGSL stages pass — done_stage=11

Image `e92079192ddc89a2cef32e4848497c230879d9e349d83e64c55ba6dcea4ae262`.
Booted once from stock #155 (`593786df...`); candidate
`5.15.197-o-g5f6c469e916c-dirty` (`c9c18300...`) alive past 71 s
with ADB. Watchdog was disabled for this first un-gated boot, so
the phone stayed up; returned to stock manually afterwards.
No partition was written.

## Result

From live sysfs (dmesg ring had wrapped past the ~2–6 s probe
window by the 71 s capture — 137 kB covering only 69–71 s):

- `fx3_kgsl_stop_stage = 0`
- `fx3_kgsl_done_stage = 11`
- `fx3_kgsl_last_stage = 11`
- `/dev/kgsl-3d0` present (`505, 0`), `msm_kgsl` loaded (3 users),
  `/sys/kernel/debug/kgsl/kgsl-3d0/` + `/sys/class/kgsl/kgsl-3d0/`
  populated, SurfaceFlinger up with the panel identified.

All 11 staged-probe markers EXIT ret=0: stages 1–10 (proven
individually by E5BT–E5C8) plus **stage 11 `cp_set_secure_mode`
for the first time**. Full GMU boot on the first un-gated run —
no hang, no stage failure, no watchdog needed.

## What this closes

The entire KGSL/GMU bring-up ladder is now proven on 5.15.197:
`rb_ucode_gmu_init` → `gmu_gdsc_clks` → `gmu_fw_load` →
`gmu_device_start` → `pdc_rsc_ucode` → `gmu_hfi_start` →
`mmu_oob_hfi_msg` → `gpu_start_rb_cp_init` → `zap_mdt_load` →
`zap_pas_auth_reset` → `cp_set_secure_mode`. The zap dynamic-1 MiB
question stays parked (stage 9 passed with `0x8e21a000` vs
`p_align=0x100000` on E5C6, and the full chain passes here).

## Next

Per the plan: validate DRM modeset/atomic commit and the first
non-zero GLES frame on this proven GPU foundation (display E5AT
color bars already lit the panel; DSI `0x29`/DBV/ESD/SDE proven).
No further stop build is needed or proposed.

## Preserved

`run1/identity-pre.txt`, `run1/image.sha256`,
`run1/fastboot-boot.txt`, `run1/identity-candidate.txt`,
`run1/dmesg-mid.txt` (137 kB, post-wrap 69–71 s window),
`run1/uptime-mid.txt`, `run1/kgsl-state.txt`,
`run1/gpu-state.txt`, `run1/surfaceflinger.txt`,
`run1/identity-after.txt` (stock, after manual reboot).
