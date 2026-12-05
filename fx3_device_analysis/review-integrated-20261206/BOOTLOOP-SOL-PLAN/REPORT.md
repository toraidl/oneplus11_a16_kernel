# PEDM00 integrated 5.15 boot loop

## Decision

The recorded boot fails because the system_server main thread waits synchronously for the **platform Binder service manager's AIDL `isDeclared` reply** during SoundTrigger startup. Watchdog sees the main thread blocked for 30 s and then 70 s, kills system_server, and the same kernel boot goes through multiple new system_server PIDs. The evidence localizes the failed transaction at its caller. It cannot distinguish a request queued in Binder, a stalled servicemanager handler, or a reply that failed to reach the caller. Capture the request, manager thread, and reply path in the one reviewed diagnostic boot before choosing a permanent kernel or userspace fix. If the team needs boot containment, publish a zero-module SoundTrigger middleware on the affected boot, using the exact patch below. [Watchdog stack and PID sequence](../runtime-20261206/watchdog-soundtrigger.txt#L3-L28)

Image SHA-256 `96de6464ecbabfb46c6778884e55adbfb34f8e13c63bc4284f4b6d7595a92c1a` matches the host image and pack ledger. Failing boot ID was `4c78879e-745e-4e73-8e90-9ecf099c442a`. The archived heartbeat is zero bytes. Use the stack and restart sequence for same-boot evidence and treat secondary observations as the findings summary's observations. [Pack ledger](../impl/PACK-INPUTS.txt#L3-L7) · [Runtime findings](../runtime-20261206/FINDINGS.md#L3-L29)

## Evidence and differential diagnosis

**Live stock baseline, collected read-only through the 8T.** The nested ADB USB device was `7f95dee9`, PEDM00/OP4E5D, SM8250, running `4.19.325-perf+ #155`, fingerprint `OnePlus/PEDM00/OP4E5D:17/CP2A.260605.016/C.3601857-f47121-f4775e:user/release-keys`, boot ID `d48ede3d-3c3d-48c2-925c-2b71e64dc7c1`, `sys.boot_completed=1`. Slot properties and the command-line slot search returned empty. `service list` showed `soundtrigger` and `soundtrigger_middleware`. `lshal` showed the live HIDL 2.3 default server PID 1575, matching `init.svc_debug_pid.vendor.audio-hal`. The camera provider 2.4 legacy/0 was at PID 1612. `/vendor/etc/init/android.hardware.audio.service.rc:1` maps `vendor.audio-hal` to `/vendor/bin/hw/android.hardware.audio.service`. `/vendor/etc/vintf/manifest.xml:112–121` declares SoundTrigger HIDL 2.3 over hwbinder. The inspected stock VINTF trees matched `soundtrigger3` in compatibility matrices only. `/proc/asound/cards` contained `kona-mtp-snd-card` and `/dev/snd/hwC0D1000` existed. The mock-HAL property was empty. Stock middleware's dump said “Modules have not yet been enumerated.” This establishes startup and HAL registration. Functional recognition still needs validation.

**Exact stock code.** The read-only `/system/framework/services.jar` capture hashes to `56b41de0c48eb9bf7b3d1095ee8e6531977b35887eb8664e3a05118350bb21c5`. The relevant `classes3.dex` hashes to `94bc7bf1d17174b50a3c32b0bc4ea129a4d1589db5bfc67477458597207c7d65`. REA reported a JADX provider version mismatch (expected 0.8.0, installed 0.7.1). Baksmali 3.0.5 disassembly of the captured DEX established the following. Source line numbers come from DEX line records.

- `DefaultHalFactory.java:55–76` reads `debug.soundtrigger_middleware.use_mock_hal` with default 0. In that normal branch it builds the AIDL `ISoundTriggerHw/default` name, calls `ServiceManager.isDeclared` at line 64, calls `waitForService` only on true, and takes `android.hardware.soundtrigger.V2_0.ISoundTriggerHw.getService(true)` on false. The HIDL driver is wrapped by `SoundTriggerHw2Compat`. The integrated stack's line 64 matches the normal stock path. Collect the integrated jar hash and property for direct parity. [Integrated stack](../runtime-20261206/watchdog-soundtrigger.txt#L7-L16)
- `SoundTriggerMiddlewareService.java:242–255` builds a two-element array with `DefaultHalFactory` and `FakeHalFactory`, constructs the middleware with that array, and publishes `soundtrigger_middleware`. `SoundTriggerMiddlewareImpl.java:81–92` constructs a module for each factory and accepts an empty array. This makes zero-module publication possible without changing SystemServer's service order.
- Android 17 reference `ServiceManager.cpp:708–724` checks caller access and resolves declaration from VINTF. `ServiceManager.cpp:88–110,162–195` reads device/framework HAL manifests and tests for the AIDL instance. An absent entry can return false when the manager is responsive. This path does not invoke the HAL or wait for its process. A manager actually stuck in VINTF resolution is a distinct hypothesis. Use the reference for API semantics and compare the on-device native binary if the stall is inside its handler. [AOSP ServiceManager.cpp](https://android.googlesource.com/platform/frameworks/native/+/refs/heads/android17-release/cmds/servicemanager/ServiceManager.cpp#708)

| Candidate explanation | Disposition and discriminator |
| --- | --- |
| Missing AIDL SoundTrigger declaration | Expected for stock HIDL. A responsive declaration miss selects the existing HIDL branch. Adding a declaration without a compatible, registering implementation can turn that miss into an unbounded `waitForService`. An AIDL shim also leaves the failing Binder transaction in place. See the DEX and AOSP paths above. |
| Different HAL selected by property or overlay | The captured line is the normal branch, and stock also contains it. The mock property selects mock/test paths, not a production HIDL-only or disable mode. The bytecode reads no overlay for that branch. A kernel-dependent overlay affecting some other startup dependency remains possible. Compare jar hashes, the exact property, and enabled overlays. |
| Camera crash loop exhausts Binder threads | Camera provider 2.4 is on the HIDL side. The observed blocked lookup goes to platform servicemanager, on `/dev/binder`. In the Android 17 reference, the manager runs a polling looper with max Binder pool threads set to zero, so a stalled manager loop or queue is plausible. Camera churn could contribute through CPU pressure or platform-side clients. SIGABRT alone identifies neither the manager's blocked work nor queue pressure. Capture transaction contexts and scheduling while leaving camera enabled. [Runtime secondary observations](../runtime-20261206/FINDINGS.md#L22-L29) · [AOSP manager polling](https://android.googlesource.com/platform/frameworks/native/+/refs/heads/android17-release/cmds/servicemanager/main.cpp#153) |
| Blocked servicemanager transaction | Confirmed at the caller, ownership unresolved. First distinguish pending request/manager wakeup, manager executing or blocked in access/VINTF/another call, and reply queued or missed. The same Java stack can represent any of those. Compare a bounded platform service-list query and the separate HIDL manager. [Watchdog stack](../runtime-20261206/watchdog-soundtrigger.txt#L3-L19) |
| ADSP, ALSA, or vendor HIDL registration dependency | Can cause a subsequent HIDL lookup or properties failure after the AIDL probe has returned. A previous, different gate-based image showed this pattern through `getProperties_2_3 = -19`, with same-device recovery after the three triggers were supplied. The integrated stack never reaches that HIDL operation. More importantly, readback of `impl/work/baseline-audio.cpio.gz` and `impl/work/integrated.cpio.gz` found identical `adsp_loader_dlkm.ko` (`a5464111…`), `q6_dlkm.ko` (`944fb06f…`), and `bolero_cdc_dlkm.ko` (`436bfa08…`). They contain `FX3_NATIVE_AUDIO` and the two kernel gate strings were absent from those modules. The old trigger strings remain in helper/init payloads, including the charging replacement. Neither baseline nor integrated stage-4 probe contains the auto-plant sentinel. Those strings alone cannot establish active gate dependence. Check native bring-up and HIDL server/properties on the integrated boot before proposing a driver change. [Historical gated image](../../review-touch-geni-20261205/soundtrigger/CONFIRMED.md#L15-L47) · [Native audio changes](../../review-touch-geni-20261205/audio-native/REPORT.md#L9-L23) · [Charging substitution](../impl/pack-integrated.py#L325-L341) |

The stock kernel completes with the same normal framework decision path and a registered HIDL backend. The difference established so far is progress through that path on stock versus the synchronous declaration transaction stalling in the integrated environment. Attributing that difference to a specific 5.15 Binder change, camera, or ADSP requires a same-boot transaction capture.

## One reviewed read-only diagnostic boot

Coordinator only. Review the full image hash, the applicable `STOP_ALL_TESTS` and first-capture record, and the tested stock #155 recovery path before the separately approved temporary boot. Use the existing image for this discriminator. Capture from first ADB availability, with dense early snapshots (roughly every 3–5 s through the first watchdog) and stop after the first observed kill or after 150 s if no kill occurs. If the stall appears later, retain the preceding timeline and run no second boot in this diagnostic. Run the same read commands on stock first when possible. The commands below send output to the host. Existing already-authorized root may be used for denied paths. Record permission and timeout errors and preserve the earliest available sample. [Device scope](../../DEVICE_AUTHORIZATION.md#L21-L52) · [Recorded stock recovery](../runtime-20261206/FINDINGS.md#L31-L34)

Use the authorized nested transport. A direct already-connected PEDM00 endpoint may substitute after checking serial and identity. Use a fresh host directory per boot. The initial continuous log streams and repeated Binder snapshot can run in separate host terminals. Stop capture with the host process deadline or Ctrl-C.

```bash
B=/data/adb/modules/adb-ndk/system/bin
fx3() {
  local bridge_args
  printf -v bridge_args '%q ' "$@"
  timeout 12s adb -s 192.168.144.228:5555 shell -T "$B/adb -s 7f95dee9 $bridge_args"
}
out=$(mktemp -d /tmp/pedm00-soundtrigger.XXXXXX)
timeout 155s adb -s 192.168.144.228:5555 shell -T \
  "$B/adb -s 7f95dee9 logcat -b all -v monotonic" >"$out/logcat" 2>&1 &
```

Snapshot before invoking any service-manager queries. Repeat this block into a new host file per sample. The first reads identify boot and transaction owners even if application-level probes subsequently hang.

```bash
host_snap=$(mktemp "$out/binder.XXXXXX")
timeout 12s adb -s 192.168.144.228:5555 shell -T \
  "$B/adb -s 7f95dee9 shell -T sh" >"$host_snap" 2>&1 <<'SH'
date; cat /proc/uptime /proc/sys/kernel/random/boot_id; uname -a
for prop in ro.product.model ro.product.device ro.soc.model ro.boot.slot_suffix \
  ro.build.fingerprint sys.boot_completed servicemanager.ready \
  debug.soundtrigger_middleware.use_mock_hal; do
  printf '%s=' "$prop"; getprop "$prop"
done
ps -A -T -o PID,TID,STAT,WCHAN,NAME | grep -E 'servicemanager|system_server|camera|audio'
for name in system_server servicemanager hwservicemanager vndservicemanager; do
  for p in $(pidof "$name"); do
    echo "process=$name pid=$p"; cat "/proc/$p/stat"
    for root in /dev/binderfs/binder_logs /sys/kernel/debug/binder; do
      if [ -d "$root/proc" ]; then cat "$root/proc/$p"; fi
    done
    for t in /proc/"$p"/task/*; do
      if [ "$name" = system_server ] && [ "${t##*/}" != "$p" ]; then continue; fi
      echo "thread=$t"; cat "$t/wchan" "$t/schedstat" "$t/stack"
    done
  done
done
for root in /dev/binderfs/binder_logs /sys/kernel/debug/binder; do
  if [ -d "$root" ]; then
    for f in transactions transaction_log failed_transaction_log stats; do
      echo "$root/$f"; cat "$root/$f"
    done
  fi
done
SH
```

One bounded set of secondary reads during the stall and, if possible, another after the surviving/new process is identified. Save each command's output, elapsed time, and exit status separately. `lshal -i` alone mixes declarations and registrations. Use full `lshal` rows with server PIDs and distinguish live rows from manifest and passthrough listings. Use `service check` as an independent platform manager round trip, without a lazy-service wait.

```bash
fx3 shell 'timeout 3 service check activity'
fx3 shell 'timeout 3 service list'
fx3 shell 'timeout 3 lshal'
fx3 shell 'timeout 4 dumpsys -t 3 soundtrigger_middleware'
fx3 shell 'timeout 4 cmd overlay list android'
fx3 shell 'getprop | grep -Ei "soundtrigger|init.svc.*(servicemanager|camera|audio|adsprpc)|ro.boot.*sku"'
fx3 shell 'sha256sum /system/framework/services.jar /system/bin/servicemanager'
fx3 shell 'for d in /system/etc /system_ext/etc /product/etc /vendor/etc /odm/etc /apex/*/etc; do
  grep -r -n -E "android.hardware.soundtrigger3|<name>android.hardware.soundtrigger</name>" "$d/vintf" 2>/dev/null
done'
fx3 shell 'cat /proc/asound/cards; ls -l /dev/snd/hwC0D1000 /dev/*adsprpc* /dev/*fastrpc*'
fx3 shell 'for r in /sys/class/remoteproc/remoteproc*; do
  [ -d "$r" ] && cat "$r/name" "$r/state" "$r/firmware"
done; ls -l /sys/bus/rpmsg/devices; cat /sys/kernel/debug/devices_deferred'
fx3 shell 'dmesg | grep -Ei "FX3_NATIVE_AUDIO|FX3E5D9|bolero|remoteproc|adsprpc|fastrpc|kona-mtp-snd|binder|avc:"'
fx3 shell 'ls -l /sys/kernel/tracing /sys/kernel/debug/tracing; cat /sys/kernel/tracing/trace | grep -E "binder_transaction|binder_transaction_received" | tail -150'
```

If a probe lacks a device-side `timeout`, bound it with host `timeout` around the full adb invocation. For the VINTF comparison, retain the matching XML files or blocks, the SKU properties, and mount context. Matrices are compatibility requirements, whereas HAL manifests are declarations. The trace command reads existing trace data only. If no Binder events were already enabled, use Binder state and its transaction logs. No tracefs writes or mount changes are needed for this run.

Interpret the result by matching **boot ID, system_server main TID (equal to its PID), manager PID/TID, Binder context, transaction debug ID, code and timestamps**. Determine the numeric `isDeclared` transaction code from the shipped AIDL stub if a code needs resolving. The transaction log's presence indicates recorded transaction activity. Use pending state, request delivery, and reply evidence to establish progress.

1. Main has a synchronous outgoing request and platform servicemanager has it pending. If the polling thread remains asleep across samples and independent platform requests also stall, investigate the Binder poll/wakeup path for the queued work. If it is runnable with no CPU progress, inspect scheduler evidence. If another transaction occupies the manager, follow that transaction's owner. A different hwbinder workload is causal only if the timeline links it to this platform wait.
2. Request delivered to the manager without reply. Its thread stack/wchan and the last logs should narrow the work to an already-running handler, declaration lookup, access checks, or filesystem or kernel wait. A userspace stack may be unavailable under the authorized capture. In that case record the gap and leave the handler-level cause open.
3. Reply recorded while the exact caller remains blocked. Check transaction IDs, reply queue/receive events and main TID scheduling before blaming the return path. Distinguish reply creation from actual reply delivery.
4. Platform list/check are responsive while the SoundTrigger transaction is stuck. Prioritize that request's precise timeline, caller identity, manager-side logs and reply. If the stack has moved to HIDL lookup or `getProperties`, classify that as a separate audio/HwBinder failure and follow live HAL PID, remoteproc/APR/ALSA bring-up, and the first vendor error. Missing debug visibility is inconclusive.

## Prioritized fixes

1. **Permanent fix, conditional on the capture.** Repair the proven owner of the platform request/reply delay and leave the normal HIDL fallback intact. For queued work with missed delivery, use the exact integrated KSU kernel tree pinned by the build manifest and audit `drivers/android/binder.c` around `binder_poll`, `binder_has_work_ilocked`, `binder_wakeup_poll_threads_ilocked`, `binder_wakeup_thread_ilocked` and `binder_thread_read`. Use `git log -p -- drivers/android/binder.c` and `git diff <known-good-compatible-5.15-ref> -- drivers/android/binder.c drivers/android/binder_alloc.c` after resolving and verifying both refs. Match the manager's observed state to the relevant queue/wake or reply edge before changing code. For a delivered request stuck in the manager's VINTF access, use `frameworks/native/cmds/servicemanager/ServiceManager.cpp` and the exact blocking manifest file/mount or libvintf stack to find the fix. The captured Java stack alone cannot justify a specific Binder or VINTF patch. [Manager implementation reference](https://android.googlesource.com/platform/frameworks/native/+/refs/heads/android17-release/cmds/servicemanager/ServiceManager.cpp#708)

2. **Minimal implementable containment if boot is needed before root repair.** In the matching PEDM00 framework, gate only the factory array in `frameworks/base/services/core/java/com/android/server/soundtrigger_middleware/SoundTriggerMiddlewareService.java`, `Lifecycle.onStart()`. Preserve all permission/validation/logging wrappers, audio session provider, injection object and the existing Binder publication. The temporary product-scoped switch below is proposed new code. There is no existing skip switch in the observed lookup. Source equivalent at line 243:

   ```java
   HalFactory[] factories = android.os.SystemProperties.getBoolean(
           "ro.fx3.soundtrigger_bypass", false)
           ? new HalFactory[0]
           : new HalFactory[] {new DefaultHalFactory(), new FakeHalFactory(injection)};
   ```

   For this exact prebuilt, the target is `services.jar!/classes3.dex`, class `SoundTriggerMiddlewareService$Lifecycle`, method `onStart()V`. After `SoundTriggerInjection.<init>` and before the original `const/4 v1, 0x2`, insert the following. Put `:fx3_factories_ready` after the second original `aput-object` and before `.line 246`. Registers v1/v2 are assigned by the original code on the normal path. The bypass assigns v1 an empty array and reaches the original publication code.

   ```smali
       const-string v1, "ro.fx3.soundtrigger_bypass"
       const/4 v2, 0x0
       invoke-static {v1, v2}, Landroid/os/SystemProperties;->getBoolean(Ljava/lang/String;Z)Z
       move-result v1
       if-eqz v1, :fx3_normal_factories
       const/4 v1, 0x0
       new-array v1, v1, [Lcom/android/server/soundtrigger_middleware/HalFactory;
       goto :fx3_factories_ready
       :fx3_normal_factories
   ```

   Review the diff against the exact DEX and verify the new read-only property is supplied to system_server by the reviewed product build, with matching property context/policy and no runtime property write. If there is no approved property configuration path, use the same empty-array selection unconditionally **only in a separately identified lab framework artifact**. For future offline inspection, extract with `unzip -p services.jar classes3.dex > classes3.dex` and disassemble with `java -jar /home/bruce/coloros_port/bin/apktool/baksmali-3.0.5.jar d classes3.dex --classes 'Lcom/android/server/soundtrigger_middleware/SoundTriggerMiddlewareService$Lifecycle;' -o smali`. In a later authorized implementation, use the matching product's services build or reassemble only this DEX and verify the installed code is picked up instead of a stale preopt artifact. No framework build or repack was performed here.

   Expected effect is normal middleware publication and zero enumerated modules, with hardware hotword and sound recognition unavailable during containment. Binder publication still needs responsive platform servicemanager. If that publication or the next SystemServer discovery stalls, stop and repair the platform transaction path. Avoid skipping the entire service or simply moving synchronous startup to an unbounded worker. The former drops the Binder endpoint, and the latter can leave the service unavailable or strand blocked calls. The exact switch-off path reuses the original factory array. Risk and regression checks follow below. [Captured position of the stall](../runtime-20261206/watchdog-soundtrigger.txt#L7-L19)

3. **HIDL-only routing is optional after evidence.** If the platform manager can consistently publish/check services, only the declaration probe stalls, and HIDL 2.3 is proven ready with successful properties, a switch scoped to PEDM00 can route directly to the existing `DefaultHalFactory.java:75–86` HIDL branch. This preserves the hardware backend. It still exposes synchronous HIDL lookup and module attachment, and would conceal the unresolved declaration failure. Prefer restoring normal AIDL-first detection once the manager is fixed. If HIDL fails on a healthy manager, repair the first demonstrated audio break in the existing native cohort, beginning with `adsp_loader_dlkm` remoteproc boot, then `q6_dlkm` APR readiness/populate, then Bolero children, machine card/Listen nodes, and finally audio HAL properties. Check the existing patch files `audio-native/patches/01-adsp-loader-native-rproc.patch`, `02-q6-apr-populator-no-gate.patch`, and `03-bolero-native-child-work.patch` against the integrated members. Repair vendor RC or registration only if matched runtime logs show that failure. Do not restore the historical trigger planting based solely on helper strings. [Native audio sequence](../../review-touch-geni-20261205/audio-native/REPORT.md#L9-L23)

4. **Camera stays enabled.** Fix camera probe/driver failure in its own work item once the earliest missing camera node or failing ioctl is sourced. Preserve the camera provider and cameraserver during every diagnostic and fix. Only consider camera load causal to this watchdog after same-boot evidence connects it to the stuck manager or its scheduling. Keep the same KSU Image and KGSL module in the framework containment candidate. If the permanent Binder fix requires a changed kernel hash, retain the KSU code/config and validate the complete module ABI, including KGSL, against that kernel. [Integrated component constraints](../impl/REPORT.md#L5-L15) · [Camera and ABI decisions](../impl/REPORT.md#L53-L68)

## Runtime gate for the later fix candidate

Collect a fresh boot ID, exact tested image hash and framework hash. Require `sys.boot_completed=1`, then more than 600 s with the same system_server PID **and start time**, no Watchdog kill or repeat boot-progress sequence, and successful bounded platform-manager queries throughout. Record raw logs and process identities at first pass and across the interval. SoundTrigger passes in one of two states:

- **Healthy:** framework endpoints published, registered HIDL 2.3 backend owned by the expected process, real middleware module enumeration/properties without `-19`, and a reviewed recognition scenario if claiming functional hotword support. Use fresh module enumeration results for this gate.
- **Contained:** framework endpoints published, module enumeration returns zero promptly, no attach retries or Watchdog stall, and hardware recognition recorded as disabled. Exercise the permissioned enumeration path in the later approved validation if dumpsys alone does not enumerate modules.

Verify `vendor.camera-provider-2-4` remains enabled, `cameraserver` and `media.camera` remain available, and the patch added no service stops or extra provider failures relative to the integrated baseline. Preserve any pre-existing SIGABRT signature and classify camera function separately. Verify KSU with the approved existing `su -c id` path. Verify KGSL with the module/device-node state and a real UI rendering check, including SurfaceFlinger and kernel logs for GPU errors. Recheck charging safety and stable observability before declaring the ten-minute run passed. On any watchdog, process restart, or lost diagnostic access, preserve first-run evidence and use the coordinator's reviewed recovery path. [Integrated runtime checklist](../impl/RUNTIME-CHECKLIST.md#L31-L47) · [KSU/GPU and camera checks](../impl/RUNTIME-CHECKLIST.md#L110-L116)
