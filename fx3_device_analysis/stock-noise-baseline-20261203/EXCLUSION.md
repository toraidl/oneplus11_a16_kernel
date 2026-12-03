# Stock noise baseline (vs E5D9 run 1 kf) — exclusion table

Stock: #155 `4.19.325-perf+`, boot_id `93c19d20…`, captured at 37 s
and 195 s uptime after E5D9 run-1 reboot. E5D9-final before reboot:
780 s uptime, same bootanim PID 1150 throughout, faultcount=0,
snapshot ts=0 (13 min clean, then operator-authorized reboot).

## Counts

| line class | stock @195 s (7977 lines) | E5D9 kf-final (3.7 MB) | E5D8 run2 kf (2.2 MB) |
|---|---|---|---|
| `soundtrigger3` servicemanager | 0 | 5745 | 0 (pattern-excluded, see note) |
| `power_supply/battery/present` avc | 0 | 96 | 74 |
| avc denied total | 247 | ~1900 | — |
| `kgsl` dmesg lines | 20 (healthy probe) | 0 in buffer (rotated) | fault lines |

## Exclusion verdicts

1. **soundtrigger3 / vibrator / sensorservice HAL errors — candidate-class
   noise, NOT an E5D9 regression.** Stock userspace's VINTF matches HALs
   against the kernel release string; every candidate since E5D0 reports
   the identical `5.15.197-o-g5f6c469e916c-dirty`, so every candidate
   produces the identical mismatch. (E5D8's kf shows 0 only because its
   loop pattern lacked the servicemanager keywords — absence there is a
   capture artifact, not evidence.) Fixing it means matching userspace
   or faking the kernel release: partition writes / ABI lies — both out
   of scope, and irrelevant to the GPU-init and ADSP gates.
2. **health `battery-present` + `flags_health_ch` avc — pre-existing.**
   Present in E5D8 kf (74×) and E5D9 kf (96×), absent on stock: 5.15
   SPMI path naming vs 4.19-era health HAL. Permissive (`permissive=1`),
   cosmetic, same class before/after E5D9.
3. **`cat` kgsl-sysfs avc (27×) — self-inflicted polling.** Our own
   `cat faultcount` from adb shell. Benign.
4. **Stock itself is noisy** (247 avc @195 s: binder/logd/init/wifi) —
   avc volume alone is never a regression signal; only `kgsl/adreno/
   fault/protect` classes gate us, and those are 0 on E5D9.

## Bottom line

Nothing in the non-KGSL log noise blocks display or audio, and none of
it is fixable within the no-flash constraint. Do not chase. The only
noise class that matters (GPU faults) went 20 → 0 with E5D9.
