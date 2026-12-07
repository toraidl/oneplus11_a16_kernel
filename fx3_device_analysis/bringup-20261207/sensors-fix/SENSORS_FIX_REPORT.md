# Find X3 (PEDM00 / OP4E5D / kona) 5.15 — sensor enumeration root cause and fix

Date: 2026-12-07
Scope: offline analysis and candidate build only. No `adb`/`fastboot`, no
device writes, no git operations. Every artifact is under
`fx3_device_analysis/bringup-20261207/sensors-fix/`.

Live base: `boot-27-enforcing` + `vendor-5.15-enforcing.img`, SELinux
Enforcing. The patch is built on `boot-28-enforcing` (same DTB, same kernel,
validated live at 14:11) and is equally applicable to boot-27.

---

## 1. Symptom and already-collected state

From `diag-20261207-1407/sensors_autobrightness.txt`:

```text
=== SENSORS_PROCS ===
u:r:vendor_sensors:s0     system  538  1  ... fastrpc_check_pd_status 0 S sscrpcd
...
u:r:vendor_sensors_qti:s0 system  959  1  ... __arm64_sys_nanosleep  0 S sensors.qti
u:r:hal_sensors_default:s0 system 842 1  ... binder_wait_for_work   0 S android.hardware.sensors@2.0-service.multihal
u:r:oplus_sensor_fb:s0    system 1569  1 ... futex_wait_queue_me    0 S oplus_sensor_fb
=== SENSORS_DUMPSYS ===
No Sensors on the device
devInitCheck : 0
```

and from the same file, `dumpsys display`:

```text
  mLightSensor=null
  mLightSensor=null
  mLightSensor=null
  mScreenBrightnessDozeConfig=0.0
AutomaticBrightnessStrategy:
...
LightSensorController
  mLightSensor=null
  mRegisteredLightSensor=null
  mAmbientLux=-1.0
```

`devInitCheck : 0` is the HAL's `initCheck()` **succeeding** — the sensors
HAL opened and is being serviced. The sub-HAL simply returns an **empty
sensor list**, so `sensorservice` has nothing to register and DisplayPower
gets no `TYPE_LIGHT` sensor.

State that is already correct (so it is *not* the fault):

| Layer | Evidence |
|---|---|
| `/dev/sensors` exists, `500,0 system:system u:object_r:sensors_device:s0` | `diag-20261207-1407/sensors_detail.txt:123` |
| `sensors_ssc.ko` loaded, probe succeeded (it created the chrdev and `boot_slpi`) | `enforcing-full/live/vendor-final-root.txt:70` |
| `frpc_adsprpc.ko` loaded (5.15 msm-kernel adsprpc) | `enforcing-full/live/vendor-final-root.txt:107` |
| SLPI remoteproc `5c00000.qcom,ssc` = `running` | `enforcing-full/live/vendor-final-root.txt:371-373` |
| SLPI GLINK edge + `IPCRTR` + `fastrpcglink-apps-dsp` rpmsg devices exist (the boot-19 DT fix) | `boot19/live-verify-boot19d-sensors.txt:14-18` |
| SLPI QRTR traffic flows (`src=9:…`) | `boot20/live-slpi-diag.txt:31-60` |
| OPLUS sensor metadata module probes (`oplus_sensor ... [permanent], Live`) | `enforcing-full/live/vendor-final-root.txt:54` |
| `/mnt/vendor/persist/sensors` + `registry/` + `sensors_list.txt` present and correctly labelled | `diag-20261207-1407/sensors_detail.txt:125-131` |

No SELinux denial for sensors/fastrpc appears in any capture; the failure is
a kernel-side wait, not a permission denial.

---

## 2. The stack below `sensors.ssc.so`

The Find X3 vendor sensor stack (ColorOS 12, `ro.vendor.build.version.sdk=30`)
enumerates sensors through a **FastRPC static PD on SLPI**, not through
`/dev/sensors` and not through QMI alone:

- `vendor/etc/sensors/hals.conf` = `sensors.ssc.so`.
- `sensors.ssc.so` NEEDED `libsns_fastRPC_util.so`, `libssc.so`, `libsnsapi.so`.
- `libsns_fastRPC_util.so` `stat()`s `/sys/kernel/boot_slpi` and, if it
  exists, `dlopen("libsdsprpc.so")`; otherwise `libadsprpc.so`
  (verified by disassembly of the selection at file offset `0x1050`/`0x1094`:
  `csel x0, x11, x8, eq` with `x11` = `"libsdsprpc.so"`).
- `sscrpcd` (`vendor.sensors`, `early_hal`) does the same selection for its
  PD listener (`bin/sscrpcd`, `stat("/sys/kernel/boot_slpi")` at `0x1154`,
  `csel` → `libssc_default_listener.so` when the stat succeeds, else
  `libadsp_default_listener.so`). `libssc_default_listener.so` NEEDED
  `libsdsprpc.so` and contains `createstaticpd:sensorspd`.
- `sensors_ssc.ko` creates `/sys/kernel/boot_slpi`
  (`msm-kernel/drivers/soc/qcom/sensors_ssc.c:228`) and
  `init.vendor.sensors.rc` writes `1` to `/sys/kernel/boot_slpi/boot` on
  `early-boot`. So on this device `/sys/kernel/boot_slpi` **exists** and both
  the HAL and `sscrpcd` take the **SLPI / SDSP** path (`libsdsprpc`,
  domain `cid=2`).

`libsdsprpc` performs `FASTRPC_INIT_ATTACH_SENSORS` against the SLPI
"sensorspd" static process. In the 5.15 adsprpc driver that sets
`fl->servloc_name = "sensors_pdr_sdsprpc"`
(`msm-kernel/drivers/char/adsprpc.c:4346-4356`), after which **every**
fastrpc ioctl first calls `fastrpc_check_pd_status()` (line 7197-7203).

---

## 3. Root cause

`fastrpc_check_pd_status()` for a sensors PD client blocks on the PD's
`ispdup` flag:

```c
/* drivers/char/adsprpc.c:6664-6675 (5.15 msm-kernel) */
if (!strcmp(fl->servloc_name, AUDIO_PDR_SERVICE_LOCATION_CLIENT_NAME) ||
    !strcmp(fl->servloc_name, SENSORS_PDR_ADSP_SERVICE_LOCATION_CLIENT_NAME) ||
    !strcmp(fl->servloc_name, SENSORS_PDR_SLPI_SERVICE_LOCATION_CLIENT_NAME)) {
        err = wait_event_interruptible(
                me->channel[cid].spd[session].wait_for_pdup,
                atomic_read(&me->channel[cid].spd[session].ispdup));
        goto bail;
}
```

In the 5.15 driver `ispdup` is set **only** by the PDR callback
(`fastrpc_pdr_cb`, `SERVREG_SERVICE_STATE_UP` → `atomic_set(&spd->ispdup, 1)`,
`drivers/char/adsprpc.c:7763-7769`). The SLPI ("dsps") static PD is wired to
a PDR lookup only when the msm_fastrpc DT node has the property
`qcom,fastrpc-slpi-sensors-pdr`:

```c
/* drivers/char/adsprpc.c:8254-8270, fastrpc_probe() */
err = fastrpc_setup_service_locator(dev, AUDIO_PDR_ADSP_DTSI_PROPERTY_NAME, ...);
err = fastrpc_setup_service_locator(dev, SENSORS_PDR_ADSP_DTSI_PROPERTY_NAME, ...);
err = fastrpc_setup_service_locator(dev, SENSORS_PDR_SLPI_DTSI_PROPERTY_NAME, ...);
```

```c
/* drivers/char/adsprpc.c:8112-8127, fastrpc_setup_service_locator() */
if (of_property_read_bool(dev->of_node, propname)) {
        handle = pdr_handle_alloc(fastrpc_pdr_cb, &me->channel[cid].spd[session]);
        me->channel[cid].spd[session].pdrhandle = handle;
        service = pdr_add_lookup(handle, service_name, service_path);
}
```

**The running effective DT does not contain `qcom,fastrpc-slpi-sensors-pdr`.**
`/soc/qcom,msm_fastrpc` carries only the 4.19-era properties
(`work/base-28.dts:18975-18982`, and identical in the DTBO-merged
`work/base-effective.dts`):

```dts
qcom,msm_fastrpc {
        compatible = "qcom,msm-fastrpc-compute";
        phandle = <0x3a3>;
        qcom,adsp-remoteheap-vmid = <0x16 0x25>;
        qcom,fastrpc-adsp-audio-pdr;
        qcom,fastrpc-adsp-sensors-pdr;      <-- 4.19 property only
        qcom,qos-cores = <0x00 0x01 0x02 0x03>;
        qcom,rpc-latency-us = <0xeb>;
```

Therefore `pdr_add_lookup("tms/servreg", "msm/slpi/sensor_pd")` is never
called, `channel[SDSP].spd[0].ispdup` stays 0 forever, and the first fastrpc
ioctl from the SSC listener parks in `wait_event_interruptible()` inside
`fastrpc_check_pd_status`. That kernel frame is exactly the sampled
`sscrpcd` wchan. Consequences:

1. `sscrpcd` never creates/attaches the SLPI `sensorspd` process.
2. `libsns_fastRPC_util` in the HAL cannot open the remote sensor handle.
3. `sensors.ssc.so::getSensorsList()` returns an empty list
   (`"No Sensors on the device"`, `mLightSensor=null`, `mAmbientLux=-1.0`).

### Direct live proof that the property is the switch

An earlier 5.15 boot with instrumentation (`review-e5d4-audio-glinkhold-20261203/run1/dmesg-first.txt`)
shows the locator code running for the properties that *are* present, and
failing for the ADSP sensor PD (the ADSP firmware does not publish it):

```text
[ 2.735903] adsprpc: fastrpc_setup_service_locator: pdr_add_lookup enabled
            for tms/servreg (sensors_pdr_adsprpc, msm/adsp/sensor_pd),
            DTSI (qcom,fastrpc-adsp-sensors-pdr)
[ 2.747871] adsprpc: fastrpc_device_init: SSR notifier registered for dsps
[ 6.966784] FX3E5BV pdr_locate service=tms/servreg path=msm/adsp/sensor_pd instance=0 rc=-6
[ 6.966791] PDR: service lookup for msm/adsp/sensor_pd:tms/servreg failed: -6
```

- `-6` = `ENXIO`: the ADSP has no `msm/adsp/sensor_pd` domain on kona.
  The `qcom,fastrpc-adsp-sensors-pdr` property is therefore inert on this
  device and can never set `ispdup`.
- There is **no** corresponding `pdr_add_lookup ... sensors_pdr_sdsprpc` line,
  because the DT property is absent — the SLPI PD can never come up.
- The same run shows `sscrpcd` opening a sensors-PD session
  (`FX3E5BN buf_limit_pass ... cid=0 ... pd=2 ... comm=sscrpcd`); that run had
  no `sensors_ssc.ko`, hence no `/sys/kernel/boot_slpi`, so `sscrpcd` took the
  ADSP listener. On the current boot `sensors_ssc.ko` is loaded and the code
  deterministically takes the SSC/SLPI listener (`cid=2`), which is the PD
  this patch registers.

### Why stock 4.19 never needed the SLPI property

All 54 DTBs in the stock `PEDM00_14.0.0.2000` `boot.img` carry
`qcom,fastrpc-adsp-sensors-pdr` + `qcom,fastrpc-adsp-audio-pdr` and **none**
carries `qcom,fastrpc-slpi-sensors-pdr` (checked directly against the OTA
image; likewise the DTBO merge of the shipped `dtbo.0` does not add it).
The 4.19 adsprpc used a different service-location flow and an error-return
(`-ENOTCONN`) instead of the 5.15 blocking wait, so the sensor PD did not
depend on the SLPI PDR notification there.

The aligned 5.15 kona reference uses the opposite set:

```dts
/* oneplus11_a16/kernel_platform/qcom/proprietary/devicetree/qcom/kona.dtsi:2906-2911 */
msm_fastrpc: qcom,msm_fastrpc {
        compatible = "qcom,msm-fastrpc-compute";
        qcom,adsp-remoteheap-vmid = <22 37>;
        qcom,fastrpc-adsp-audio-pdr;
        qcom,fastrpc-slpi-sensors-pdr;   <-- required on 5.15
        qcom,rpc-latency-us = <235>;
        qcom,qos-cores = <0 1 2 3>;
```

This is a property-set mismatch inherited from the 4.19 `kona.dtsi`
(`android_kernel_oneplus_sm8250/arch/arm64/boot/dts/vendor/qcom/kona.dtsi:3988`
also has only the adsp variant), not a hardware or firmware defect.

---

## 4. Fix

**One boolean property added to the base DTB in the boot image:**

```dts
qcom,msm_fastrpc {
        ...
        qcom,fastrpc-adsp-sensors-pdr;
+       qcom,fastrpc-slpi-sensors-pdr;
        ...
};
```

No module is rebuilt or replaced, so there is no vermagic/CFI/CRC surface:
the whole 5.15 module cohort (boot ramdisk and
`/vendor/lib/modules/5.15/`) stays byte-identical. The adsp property is kept
to avoid unrelated churn (it is inert here — see the `-6` lookup above).

Staged artifacts:

| Path | Purpose |
|---|---|
| `dt/qcom-fastrpc-slpi-sensors-pdr.dtsi` | the exact edit, with source-level rationale |
| `out/DT-PATCH.diff` | unified diff of the decompiled DTB (one added line) |
| `pack-boot29-sensors.py` | self-contained packer + offline validator |
| `out/boot-integrated-29-sensors.img` | candidate boot image |
| `out/validation.json` | machine-checked gates |
| `live-test-boot29.sh` | exact live checks for `7f95dee9` (not executed here) |

Apply/rebuild: `./pack-boot29-sensors.py` (base = boot-28) or
`./pack-boot29-sensors.py --base 27`. The script pins both base images by
SHA-256 and refuses anything else.

### Offline verification (all gates pass)

```text
base_image      fx3_device_analysis/bringup-20261207/boot28/boot-integrated-28-enforcing.img
base_sha256     802db247a7b23a16d6d40e386b0aad2a139d076d7ba402e0514ef45619b3857d
image           out/boot-integrated-29-sensors.img
image_sha256    0aa30e7934a2fd1c34d2f28f2340f9d0cffc24d264cee9365b49301370920d3d
image_size      90685440  (cap 100663296, headroom 9977856)
kernel          unchanged 6f1c834c48037d43175b3632437ddc2bf80ec042d2c0438ba2fa2c5cad2247f5
ramdisk         unchanged 712130a6523729d519a2ac1275b2f3ceb7d7617fbc346d349cc7d256639d7e67
cmdline         unchanged (fx3sel.permissive=0, fx3sel.lazy_label=1, ...)
raw DTB         only line: + qcom,fastrpc-slpi-sensors-pdr;  (inside /soc/qcom,msm_fastrpc)
effective DTB   only line: + qcom,fastrpc-slpi-sensors-pdr;  (after stock dtbo.0 merge)
phandles        unchanged; no node added/removed
```

Readback re-parses the produced image with the same boot-header parser used by
the boot-27/28 packers, re-extracts the DTB, merges the shipped `dtbo.0`, and
diffs both decompiled trees. Checks performed by the script:

- base image and size pinned; boot header `(page=4096, version=2, header=1660)`;
  no `second`/`recovery_dtbo` payloads;
- exactly one `qcom,msm_fastrpc` node, the anchor property present once, the
  new property absent before the patch;
- recompiled DTB magic and `totalsize`; the raw and DTBO-merged decompiled
  outputs differ from the base by exactly the single added line and nothing
  else, and the line sits directly inside `qcom,msm_fastrpc`;
- output kernel and ramdisk are byte-identical; header differs only in the
  two length fields (ramdisk size unchanged, dtb size 577086 → 577128);
- size within the 100,663,296-byte boot cap.

An independent raw-FDT structure parse (no libfdt/dtc involvement) of the
produced `work/final.dtb` reports the `/soc/qcom,msm_fastrpc` boolean
properties as zero-length:

```text
base    {'qcom,fastrpc-adsp-audio-pdr': 0, 'qcom,fastrpc-adsp-sensors-pdr': 0}
final   {'qcom,fastrpc-adsp-audio-pdr': 0, 'qcom,fastrpc-adsp-sensors-pdr': 0,
         'qcom,fastrpc-slpi-sensors-pdr': 0}
```

`sha256sum -c SHA256SUMS` is clean (see section 8).

---

## 5. Live verification on `7f95dee9` (human-run; not executed here)

Precondition: boot `out/boot-integrated-29-sensors.img` (fastboot/fastbootd
`boot` partition), keep `boot-28-enforcing` as the rollback image
`802db247…b3857d`.

Expected after the fix, in this order:

1. **DT property visible to userspace**

```sh
adb -s 7f95dee9 shell 'ls -l /proc/device-tree/soc/qcom,msm_fastrpc/ | grep fastrpc'
```

Expected: both `qcom,fastrpc-adsp-sensors-pdr` and
`qcom,fastrpc-slpi-sensors-pdr` (boolean: file size 0).

2. **PDR registration and PD up in dmesg**

```sh
adb -s 7f95dee9 shell 'dmesg | grep -E "adsprpc:.*(pdr_add_lookup|PDR|ispdup)"'
```

Expected (exact strings from the driver):

```text
adsprpc: fastrpc_setup_service_locator: pdr_add_lookup enabled for tms/servreg (sensors_pdr_sdsprpc, msm/slpi/sensor_pd), DTSI (qcom,fastrpc-slpi-sensors-pdr)
adsprpc: fastrpc_pdr_cb: msm/slpi/sensor_pd (sensors_pdr_sdsprpc) is up for PDR on dsps
```

Failure signature to look for instead: `pdr_locate ... path=msm/slpi/sensor_pd ... rc=-6`
(the SLPI firmware would then not publish the domain — outside this patch's scope).

3. **`sscrpcd` no longer parked in the kernel wait**

```sh
adb -s 7f95dee9 shell 'for p in $(pidof sscrpcd); do echo "$p $(cat /proc/$p/wchan)"; done'
adb -s 7f95dee9 shell 'ls -l /proc/$(pidof -s sscrpcd)/fd | grep -E "rpc|sensors"'
```

Expected: no `fastrpc_check_pd_status`; the PD fd is the slpi/sdsp transport.

4. **Android sees sensors and lux**

```sh
adb -s 7f95dee9 shell dumpsys sensorservice | head -40
adb -s 7f95dee9 shell dumpsys display | grep -E "mLightSensor|mAmbientLux|mRegisteredLightSensor"
```

Expected: a populated sensor list (accelerometer/gyro/mag/proximity/light…),
`mLightSensor` non-null, `mAmbientLux` >= 0, and lux changing when a torch or
the room light changes. Auto-brightness should then ramp brightness.

5. **Regression spot checks** (must stay green): `remoteproc0/1/2` all
`running`, `kona-mtp-snd-card` present, `dumpsys battery` sane, WiFi/HAL logs
unchanged.

Abort/revert: reflash `boot28` (`802db247…`) and re-collect
`dmesg | grep -E "adsprpc|pdr|fastrpc"`, `for p in $(pidof sscrpcd); do cat /proc/$p/wchan; done`,
and `dumpsys sensorservice`. If `mLightSensor` is still null with the PDR up
line present, the next suspect is the SLPI-side PD image/registry, not this DT
property.

---

## 6. Residual risks and secondary observations

1. **PD-up timing vs HAL startup.** `sscrpcd` starts early (`early_hal`) and
   may attach before the SLPI PDR callback fires. This is benign: the 5.15
   path uses `wait_event_interruptible()`, and the PDR `UP` callback wakes it.
   Only a *never* arriving callback breaks it, which is the pre-fix state.
2. **Keep `qcom,fastrpc-adsp-sensors-pdr`.** It is inert on this firmware
   (`msm/adsp/sensor_pd` lookup returns `-6`). Removing it would be a
   larger, unverified change; leaving it cannot hurt the SLPI path.
3. **`/dev/sdsprpc-smd` naming.** `vendor/ueventd.rc:207` declares it with
   `0660 system system`, but the 5.15 driver exposes only
   `adsprpc-smd`/`adsprpc-smd-secure` and selects the domain via
   `FASTRPC_IOCTL_GET_INFO`; `libsdsprpc` already reached `INIT`
   (the observed kernel wait proves it). No node change is needed.
4. **Unrelated crash loop.** `vendor.oplus.hardware.oplusSensor@1.0-service`
   dies every ~5 s with
   `fastrpc_create_persistent_headers: failed to map len 102400, flags 16384,
   user concurrency 25, num headers 25 with err -2147482604`
   (`diag-20261207-1407/sensors_detail.txt:133-146`). It is the OPLUS
   vendor-extension HAL, not the sensor enumerator; fix separately if needed.
5. **SELinux was not implicated.** No `avc` denial touches
   `sensors_device`, fastrpc, SSC or the persist sensors directory. The
   Enforcing domain assignments in the dump are all correct
   (`vendor_sensors`, `vendor_sensors_qti`, `hal_sensors_default`).
6. **Do not confuse with the boot-19 fix.** The missing SLPI `glink-edge`
   (fixed in boot-19) and this missing SLPI sensor PDR are different layers;
   the rpmsg inventory now shows the SLPI edge, so only the PDR property was
   still missing.
7. **`init.qcom.sensors.sh` exits 1** because `/vendor/etc/sensors/scripts/`
   is absent from this vendor image (`enforcing-full/live/vendor-v3-early-dmesg.txt:198-199`,
   `Service 'vendor-sensor-sh' ... exited with status 1`); it only copies
   diag scripts and is not on the enumeration path.

---

## 7. Rebuild / revalidate offline

```sh
cd /home/bruce/kernel_build/fx3_device_analysis/bringup-20261207/sensors-fix
./pack-boot29-sensors.py            # base boot-28, writes out/ + validation.json + SHA256SUMS
sha256sum -c SHA256SUMS
```

Tools pinned by the script: `dtc` and `fdtoverlay` from
`review-ksu-20261205/build-v3.2.2/out-ksu/scripts/dtc/`, overlay
`fx3_device_analysis/dtbo/dtbo.0`.

## 8. File inventory

```text
SENSORS_FIX_REPORT.md                 this report
pack-boot29-sensors.py                packer + validator
SHA256SUMS                            digests, `sha256sum -c` clean
dt/qcom-fastrpc-slpi-sensors-pdr.dtsi  exact DT edit and rationale
out/boot-integrated-29-sensors.img    candidate boot image
out/DT-PATCH.diff                     one-line DTB diff
out/validation.json                   machine-checked result
live-test-boot29.sh                   live commands for 7f95dee9
work/                                 decompiled base/patched raw and effective DTS/DTB
SENSORS_FIX_REPORT-boot19-superseded.md   prior boot-19 glink analysis (superseded, kept for history)
DT-REQUIRED-EDIT.dtsi                 boot-19 SLPI glink-edge fragment (already landed, kept)
```

SHA-256 (also in `SHA256SUMS`):

```text
0aa30e7934a2fd1c34d2f28f2340f9d0cffc24d264cee9365b49301370920d3d  out/boot-integrated-29-sensors.img
```

Image size 90,685,440 bytes (identical to boot-28; the 42-byte DTB growth is
absorbed by page padding).
