# touch-neon3 5.15: touch OK, then home-screen corruption + reboot to stock

Local time is CST (UTC+8). Kernel: 5.15.197-o-g5f6c469e916c-dirty.
Image: review-touch-geni-20261205/touch-neon3/boot-stage13-touch-neon3.img
(sha256 8c78faeb...f181). Patched modules loaded from /data/local/tmp/fx3mods:
16-oplus_bsp_tp_custom.ko sha 4384db7a, 17-oplus_bsp_tp_comon.ko sha f7aa11c3.
The live loader does not read the ramdisk fx3_override.

## What worked (verified on hardware)

- 12:29:19 fastboot boot of touch-neon3; boot_completed=1.
- /sys/bus/i2c/devices/3-004b/driver -> synaptics-s3908.
- /proc/bus/input/devices: touchpanel at a94000.i2c/i2c-3/3-004b/input/input1
  (event1, ABS_MT_POSITION_X 0..5759, Y 0..12863) and touchpanel_kpd input2.
- /proc/interrupts: 466 msmgpio 39 Level touch-00, counting.
- 12:39:38-12:40:05 user touched: 998 getevent lines, IRQ 17 -> 456,
  BTN_TOUCH DOWN/MOVE/UP with coherent X/Y tracks (panel coords 5760x12864,
  display-coords DT 1440x3216).
- kona-mtp-snd-card still present; no SoundTrigger -19.

## What failed

- ~12:43-12:44 the home screen showed one icon jittering while the other
  icons disappeared.
- Last logcat line: 12:44:10.  The device rebooted at ~12:44:28 and came back
  on stock 4.19.325-perf+ (only fastboot boot was used, so a reboot falls back
  to the installed stock boot).
- ro.boot.bootreason=reboot. /sys/fs/pstore empty, /proc/last_kmsg absent,
  no SYSTEM_RESTART/SYSTEM_LAST_KMSG dropbox entry -> no captured kernel
  panic and no system_server watchdog restart record.
- Whether the user force-rebooted the hung UI or the device rebooted by
  itself is not yet confirmed.

## Loud but probably unrelated: camera HAL crash loop

From ~12:43:09 until the reboot, and earlier at a slower cadence, the camera
provider aborts every ~5 s:

  Process: /vendor/bin/hw/android.hardware.camera.provider@2.4-service_64
  uid 1047, SIGABRT (SI_QUEUE)
  #01 CamX::HwEnvironment::GetInstance() (.cfi)+7520  camera.qcom.so
  #02 CamX::HAL3Module::GetInstance()+664
  #03 CamX::get_number_of_cameras() (.cfi)+84
  #04 CameraModule::init()
  #08..13 libhidlbase registerPassthroughServiceImplementation

dropbox has a SYSTEM_TOMBSTONE every ~5 s from 12:29 to 12:44 (tombstones
17..21 on /data/tombstones), all this camera provider.  Camera is not ported
to this 5.15 image, so the HAL init abort is expected; it is unclear whether
its crash loop can trigger a userspace reboot (OPLUS crashbox/init retry).

## Other observations

- dmesg is full of `FX3_KGSL: stage 7/8/11 ENTER/EXIT` instrumentation prints
  (from review-e5c2-kgsl-stop7-20261203/work/graphics-kernel, i.e. the KGSL
  stop-7 debug build), firing on GPU wake-ups every ~1 s.  No KGSL fault,
  IOMMU fault, SDE/DSI underrun or ESD message was found in the 5.15 kmsg.
- logcat repeats `OplusGpuMinidump: gpu minidump control openfile error`
  every second (userspace poller missing its debugfs node).
- Many missing vendor services are logged as usual for this hybrid image
  (qspmhal, nfc, hvdcp_opti, ...).

## Evidence files

- kmsg-all.txt.gz       full 5.15 dmesg capture, 157155 lines, 0..737.6 s
- kmsg-5.15-tail.txt    last 6000 lines of the above
- logcat-crash-tail.txt last 4000 lines of logcat.txt.1 plus logcat.txt
                        (covers 12:42:57..12:44:10, endpoint truncated)
- tombstone-camera.txt  /data/tombstones/tombstone_21 (12:44:09 camera abort)
- boot.txt              capture.sh boot markers (last = 04:29:38Z 5.15 boot)
- boot.txt / dropbox.txt  boot markers and dropbox listing

## Questions for analysis

1. Is there any evidence of a GPU (KGSL), display (SDE/DSI), IOMMU or
   SurfaceFlinger hang in the last kmsg/logcat window that could explain the
   icon corruption and/or the reboot?
2. Could the camera HAL abort loop (crashbox / init retry) reboot the device,
   or is the reboot more likely a user force-reboot of a hung UI?
3. Is the KGSL stop-7 instrumentation expected to be in this image, and can
   its prints / GPU wake pattern hide or cause the glitch?
4. Recommended next image: stop/disable the camera provider on this hybrid
   boot, strip the KGSL stop-7 prints, add ramoops/pstore so the next reboot
   leaves a panic reason, or something else?
