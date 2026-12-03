# E5C8 one-run capture

Use this runbook for one temporary E5C8 boot after the candidate and active run gate have been reviewed. Capture reserve5 before stock boots again when a root path exists. Keep every capture in a new host directory. This display image does **not** provide `su`; if no other root path is available, preserve the live sysfs/dmesg evidence and record that reserve5 could not be captured.

Before booting, identify USB serial 7f95dee9 as PEDM00 / OP4E5D, SM8250, stock kernel 4.19.325-perf+ #155, with sys.boot_completed=1. Record the stock boot ID. If stock root is available, stream a full read-only reserve5 preimage directly to the host. The device must have returned to stock #155 after this capture.

    RUN_ROOT=/home/bruce/kernel_build/fx3_device_analysis/review-e5c8-kgsl-stop11-20261203/run1
    RUN="$RUN_ROOT/run-$(date -u +%Y%m%dT%H%M%S)-$$"
    mkdir -p "$RUN"
    adb -s 7f95dee9 shell 'getprop ro.product.model; getprop ro.product.device; getprop ro.soc.model; uname -r; uname -v; getprop sys.boot_completed; cat /proc/sys/kernel/random/boot_id' > "$RUN/identity-pre.txt"
    if adb -s 7f95dee9 shell 'su 0 id 2>/dev/null' | grep -q 'uid=0'; then
      adb -s 7f95dee9 exec-out su -c 'cat /dev/block/sdf17' > "$RUN/oplusreserve5-pre.img"
      test "$(stat -c %s "$RUN/oplusreserve5-pre.img")" -eq 67108864
      sha256sum "$RUN/identity-pre.txt" "$RUN/oplusreserve5-pre.img" > "$RUN/pre.sha256"
    else
      echo 'stock su unavailable; reserve5 preimage not captured' > "$RUN/oplusreserve5-pre-unavailable.txt"
      sha256sum "$RUN/identity-pre.txt" "$RUN/oplusreserve5-pre-unavailable.txt" > "$RUN/pre.sha256"
    fi

Start the single temporary boot with the following host command after confirming the serial is in bootloader mode and the candidate hash matches ALLOW_RUN.

    /home/bruce/platform-tools/fastboot -s 7f95dee9 boot /home/bruce/kernel_build/fx3_device_analysis/review-e5c8-kgsl-stop11-20261203/E5C8-kona-kgsl-stop11.img

Poll ADB until the kernel is 5.15.197-o-g5f6c469e916c-dirty and the boot ID differs from identity-pre.txt. Capture the small live stage sysfs state first, then the preemption marker, dmesg, and full reserve5 stream while that boot is still active if root exists.

    adb -s 7f95dee9 shell '
    printf "boot_id="; cat /proc/sys/kernel/random/boot_id
    printf "uptime="; cat /proc/uptime
    printf "kernel="; uname -r
    printf "firmware_path="; printf "%s\n" "$(cat /sys/module/firmware_class/parameters/path)"
    for p in fx3_kgsl_stop_stage fx3_kgsl_wdt_sec fx3_kgsl_last_stage fx3_kgsl_done_stage; do
      printf "%s=" "$p"
      cat "/sys/module/msm_kgsl/parameters/$p"
    done
    stat /dev/kgsl-3d0
    ' > "$RUN/live-stage.txt" 2>&1
    {
      echo '# shell dmesg attempt'
      adb -s 7f95dee9 shell 'dmesg | grep -F "FX3_KGSL: preemption_init"' 2>&1
      if adb -s 7f95dee9 shell 'su 0 id 2>/dev/null' | grep -q 'uid=0'; then
        echo '# root dmesg attempt'
        adb -s 7f95dee9 exec-out su -c 'dmesg | grep -F "FX3_KGSL: preemption_init"' 2>&1
      else
        echo 'su unavailable in this display image; no root preemption-marker retry'
      fi
    } > "$RUN/preemption-marker.txt" 2>&1
    if adb -s 7f95dee9 shell 'su 0 id 2>/dev/null' | grep -q 'uid=0'; then
      adb -s 7f95dee9 exec-out su -c 'cat /dev/block/sdf17' > "$RUN/oplusreserve5-live.img"
      test "$(stat -c %s "$RUN/oplusreserve5-live.img")" -eq 67108864
      adb -s 7f95dee9 exec-out su -c dmesg > "$RUN/dmesg-early.txt"
    else
      echo 'su unavailable in this display image; reserve5 live capture not possible' > "$RUN/oplusreserve5-live-unavailable.txt"
      adb -s 7f95dee9 shell dmesg > "$RUN/dmesg-early.txt" 2>&1
    fi
    {
      sha256sum "$RUN/live-stage.txt" "$RUN/preemption-marker.txt" "$RUN/dmesg-early.txt"
      test ! -f "$RUN/oplusreserve5-live.img" || sha256sum "$RUN/oplusreserve5-live.img"
      test ! -f "$RUN/oplusreserve5-live-unavailable.txt" || sha256sum "$RUN/oplusreserve5-live-unavailable.txt"
    } > "$RUN/live.sha256"

Check that live-stage.txt identifies the candidate kernel and reports `stop_stage=11` and `wdt_sec=0`. Confirm preemption-marker.txt contains the successful `preemption_init ret=0` line when dmesg is readable. Read dmesg-early.txt for stage 1 exit, stage 2 exit, stage 3 exit, stage 4 exit, stage 5 exit, stage 6 exit, stage 7 exit, stage 8 exit, stage 9 exit, stage 10 exit or its last marker, and the stage 11 stop. Parse any captured raw reserve5 image offline. Preserve it before any reboot to stock. If dmesg lacks the stage records, retain the live sysfs stage state and reserve5 capture status. Do not start another boot from this one-run procedure.

The expected pass is stage 1 EXIT ret=0, stage 2 `gmu_gdsc_clks` EXIT ret=0, stage 3 `gmu_fw_load` EXIT ret=0, stage 4 `gmu_device_start` EXIT ret=0, stage 5 `pdc_rsc_ucode` EXIT ret=0, stage 6 `gmu_hfi_start` EXIT ret=0, stage 7 EXIT ret=0, stage 8 EXIT ret=0, stage 9 `zap_mdt_load` EXIT ret=0, stage 10 `zap_pas_auth_reset` EXIT ret=0, then stage 11 STOP, with `last_stage=10` and `done_stage=10`. Stage 10 (`zap_pas_auth_reset`, PAS authenticate + reset the zap shader) is the newly tested boundary and the true auth gate.

If stage 10 fails or hangs, preserve the first capture and report the exact `FX3_KGSL` marker and return code (or the last ENTER marker if no EXIT appears). An AUTH failure vs an ALIGNMENT failure naming the carveout lead to different fixes: a `zap_pas_auth_reset` failure/return code in the `FX3_KGSL` trace points to PAS/auth investigation, while an MDT-loader / `qcom_mdt_loader` alignment error naming the carveout points to the stock-style dynamic 1 MiB-aligned zap allocation fix. In either failure case **do not proceed to a further stop** and do not move the stop further. This display image has no `su`, so reserve5 capture is expected to be unavailable unless another root path exists.
