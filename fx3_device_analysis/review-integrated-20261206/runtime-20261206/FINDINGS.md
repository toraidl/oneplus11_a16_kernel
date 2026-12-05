# Integrated image boot loop (2026-12-06)

Image: boot-integrated-pedm00-5.15.img SHA 96de6464..., boot id
4c78879e-745e-4e73-8e90-9ecf099c442a.

## Symptom

The kernel boots and Android userspace starts, but sys.boot_completed never
becomes 1. system_server is killed by its Watchdog every ~2 minutes and
re-launched; boot_progress restarts at 05:54, 05:57, 05:59, 06:01.

## Root cause (captured stack)

system_server main thread blocks 70 s in
`SoundTriggerMiddlewareService.onStart` -> `SoundTriggerModule.attachToHal` ->
`DefaultHalFactory.create` -> `ServiceManager.isDeclared`
(`android.hardware.soundtrigger3.ISoundTriggerHw/default`), then Watchdog kills
the system process. The stock 4.19 vendor provides soundtrigger v2.1-2.3 and
the VINTF manifest declares android.hardware.soundtrigger (v2), not v3.
See watchdog-soundtrigger.txt and stock-soundtrigger.txt.

## Secondary observations

- camera provider @2.4 SIGABRT loop continues (expected without camera nodes).
- HANS daemon runs but `IHansComunication: Failed to connect to FW, err=111`.
- adsprpc logs "max concurrent sessions limit (3)" repeatedly.
- heartbeat shows hans=running, cap=blank, bl=400, no suspend; kernel alive.
These may add binder/servicer load but the captured critical path is the
soundtrigger isDeclared wait.

## Recovery

Temporary boot only; `adb reboot` returned to stock 4.19 #155, boot_completed=1.
No partition write was performed.
