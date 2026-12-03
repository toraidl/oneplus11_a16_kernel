# E5BW one-run capture

Use this runbook for one temporary E5BW boot after the candidate and active run gate have been reviewed. Capture reserve5 before stock boots again. Keep every capture in a new host directory.

Before booting, identify USB serial 7f95dee9 as PEDM00 / OP4E5D, SM8250, stock kernel 4.19.325-perf+ #155, with sys.boot_completed=1. Record the stock boot ID and stream a full read-only reserve5 preimage directly to the host. The device must have returned to stock #155 after this capture.

    RUN_ROOT=/home/bruce/kernel_build/fx3_device_analysis/review-e5bw-kgsl-stop3-20261203/run1
    RUN="$RUN_ROOT/run-$(date -u +%Y%m%dT%H%M%S)-$$"
    mkdir -p "$RUN"
    adb -s 7f95dee9 shell 'getprop ro.product.model; getprop ro.product.device; getprop ro.soc.model; uname -r; uname -v; getprop sys.boot_completed; cat /proc/sys/kernel/random/boot_id' > "$RUN/identity-pre.txt"
    adb -s 7f95dee9 exec-out su -c 'cat /dev/block/sdf17' > "$RUN/oplusreserve5-pre.img"
    test "$(stat -c %s "$RUN/oplusreserve5-pre.img")" -eq 67108864
    sha256sum "$RUN/identity-pre.txt" "$RUN/oplusreserve5-pre.img" > "$RUN/pre.sha256"

Start the single temporary boot with the following host command after confirming the serial is in bootloader mode and the candidate hash matches ALLOW_RUN.

    /home/bruce/platform-tools/fastboot -s 7f95dee9 boot /home/bruce/kernel_build/fx3_device_analysis/review-e5bw-kgsl-stop3-20261203/E5BW-kona-kgsl-stop3.img

Poll ADB until the kernel is 5.15.197-o-g5f6c469e916c-dirty and the boot ID differs from identity-pre.txt. Capture the small live state first, then the preemption marker and full reserve5 stream while that boot is still active.

    adb -s 7f95dee9 shell '
    printf "boot_id="; cat /proc/sys/kernel/random/boot_id
    printf "uptime="; cat /proc/uptime
    printf "kernel="; uname -r
    printf "firmware_path="; cat /sys/module/firmware_class/parameters/path
    for p in fx3_kgsl_stop_stage fx3_kgsl_wdt_sec fx3_kgsl_last_stage fx3_kgsl_done_stage; do
      printf "%s=" "$p"
      cat "/sys/module/msm_kgsl/parameters/$p"
    done
    stat /dev/kgsl-3d0
    ' > "$RUN/live-stage.txt" 2>&1
    adb -s 7f95dee9 exec-out su -c 'dmesg | grep -F "FX3_KGSL: preemption_init"' > "$RUN/preemption-marker.txt" 2>&1
    adb -s 7f95dee9 exec-out su -c 'cat /dev/block/sdf17' > "$RUN/oplusreserve5-live.img"
    test "$(stat -c %s "$RUN/oplusreserve5-live.img")" -eq 67108864
    adb -s 7f95dee9 exec-out su -c dmesg > "$RUN/dmesg-early.txt"
    sha256sum "$RUN/live-stage.txt" "$RUN/preemption-marker.txt" "$RUN/oplusreserve5-live.img" "$RUN/dmesg-early.txt" > "$RUN/live.sha256"

Check that live-stage.txt identifies the candidate kernel and reports stop_stage=3 and wdt_sec=0. Confirm preemption-marker.txt contains the successful `preemption_init ret=0` line. Read dmesg-early.txt for stage 1 exit, stage 2 exit or its last marker, and stage 3 stop. Parse the already captured raw reserve5 image offline. Preserve it before any reboot to stock. If dmesg lacks the stage records, retain the live sysfs state and reserve5 capture. Do not start another boot from this one-run procedure.

The expected pass is stage 1 EXIT ret=0, stage 2 gmu_gdsc_clks EXIT ret=0, stage 3 STOP, and done_stage=2. Missing stage 2 exit or a reset during stage 2 leaves the GMU GDSC/clocks boundary as the next blocker.
