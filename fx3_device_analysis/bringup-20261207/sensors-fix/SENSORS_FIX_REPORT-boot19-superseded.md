> **Restored copy.** The original `SENSORS_FIX_REPORT.md` (boot-19, 2026-12-07
> 04:04) was superseded and replaced in place by the boot-29 sensor-PDR
> analysis. This is its content, preserved verbatim from the pre-existing
> file; `live-sensors-state.txt` and `rootcause-evidence.txt` in this
> directory remain the untouched original evidence. The boot-19 GLINK
> conclusion has since landed and is *not* the current failure (see the new
> `SENSORS_FIX_REPORT.md`, section 1).

# Find X3 boot-19 sensors enumeration root cause and `oplus_sensor` build report

Date: 2026-12-07
Scope: offline analysis/build only. No `adb`, no device access, no writes outside
`fx3_device_analysis/bringup-20261207/sensors-fix/`.

## Executive summary

`dumpsys sensorservice` reports `No Sensors on the device` on boot-19 because the
SLPI QRTR/RPMSG control channel is never instantiated, even though the SLPI
remoteproc itself reaches `running` and `sensors_ssc.ko` creates `/dev/sensors`.

The immediate missing object is the SLPI GLINK edge: the live boot-19 RPMSG
inventory contains only ADSP channels (`soc:adsp.IPCRTR`, `apr_audio_svc`,
`fastrpcglink-apps-dsp`, etc.) and contains **no** `dsps`/`slpi` `IPCRTR` RPMSG
device. Without the SLPI `IPCRTR` channel, QRTR cannot carry the sensor service
discovery traffic between Android userspace and SLPI, so `sensors.qti`,
`sscrpcd`, and the sensors HAL can all be running while Android sensor
enumeration remains empty.

There are two independent DT/software facts behind this:

1. The 5.15 `qcom,kona-slpi-pas` remoteproc driver only creates its native
   GLINK subdevice when the remoteproc DT node has a child named
   **`glink-edge`**. Neither the boot-18 effective DT nor the boot-19 DT diff
   contains any `glink-edge` node.
2. The legacy central `/soc/qcom,glink/dsps` node does exist and does describe
   the correct IPCRTR channel, but it is keyed by `label = "slpi"` through the
   legacy `glink_probe` SSR-notifier path. The 5.15 `qcom,kona-slpi-pas`
   driver advertises SSR name **`dsps`** (`sysmon_name`/`qmp_name` are
   `"slpi"`, but `ssr_name` is `"dsps"`). Therefore the legacy central node is
   dormant after the boot-19 PAS conversion and does not fire for SLPI.

The aligned 5.15 Kona reference fixes this by placing a `glink-edge` child
inside the SLPI remoteproc node. That exact DT addition is specified in
`DT-REQUIRED-EDIT.dtsi` in this directory.

Separately, this directory now contains a strict-CFI 5.15.197 build of the
OPLUS sensor metadata/calibration module:

- artifact: `oplus_sensor.ko`
- SHA256: `a72e77ddd8f52233b60b2ab9c1f2ec1a274f1bb8df753c927321500116d5274c`
- validation: `ok=41 mism=0 miss=0 cfi_check=yes`
- module dependency: `smem`
- vermagic: `5.15.197-o-g5f6c469e916c-dirty SMP preempt mod_unload modversions aarch64`

This module matches the existing effective-DT node
`oplus_sensor { compatible = "oplus,sensor-devinfo"; ... }`, allocates/publishes
`SMEM_SENSOR` item 130, parses the Find X3 sensor inventory into
`struct sensor_info`, and creates `/proc/sensor/als_cali/*` plus the pressure
calibration proc node. It is required for OPLUS/ColorOS sensor metadata and ALS
calibration parity, but it is **not** the reason basic sensor enumeration is
empty: the GLINK/QRTR transport fix above must land first or the HAL still
cannot discover the SLPI sensor services.

## Evidence chain

### Live boot-19 state

From `live-sensors-state.txt`:

- `sscrpcd sensorspd`, `sscrpcd`, `sensors.qti`,
  `android.hardware.sensors@2.0-service.multihal`,
  `vendor.qti.hardware.sensorscalibrate@1.0-service`, and
  `vendor.oplus.hardware.oplusSensor@1.0-service` are running.
- `remoteproc1` is `/sys/devices/platform/soc/5c00000.qcom,ssc`.
- `/dev/sensors` was reported online by the boot-19 integration.
- The captured RPMSG devices are only ADSP-side entries:
  - `soc:adsp.IPCRTR.-1.-1`
  - `soc:adsp.LOOPBACK_CTL_LPASS.-1.-1`
  - `soc:adsp.apr_audio_svc.-1.-1`
  - `soc:adsp.fastrpcglink-apps-dsp.-1.-1`
  - `soc:adsp.mhi_sat.-1.-1`
  - `soc:adsp.pcie_drv.-1.-1`
  - `soc:adsp.rpmsg_ctrl.0.0`
- There is no corresponding `dsps` or `slpi` `IPCRTR` RPMSG device.

The same evidence is preserved in `rootcause-evidence.txt`.

### Kernel mechanism

Relevant 5.15 implementation. The running cohort is the vendor msm-kernel
remoteproc/GLINK stack, not the dormant in-tree e5 mainline implementation:
`all-exports.symvers` shows `qcom_q6v5_pas`, `rproc_qcom_common`,
`qcom_glink`, `qcom_glink_smem`, `qrtr`, and `smem` as loaded module providers;
only the msm-kernel source contains the `qcom,kona-slpi-pas` compatible used by
boot-19.

- `oneplus11_a16/kernel_platform/msm-kernel/drivers/remoteproc/qcom_common.c`
  `qcom_add_glink_subdev()` performs:
  `of_get_child_by_name(dev->parent->of_node, "glink-edge")`; if no child is
  present it returns without adding the GLINK rproc subdevice.
- `oneplus11_a16/kernel_platform/msm-kernel/drivers/remoteproc/qcom_q6v5_pas.c`
  `kona_slpi_resource` uses:
  - `.ssr_name = "dsps"`
  - `.sysmon_name = "slpi"`
  - `.qmp_name = "slpi"`
- `oneplus11_a16/kernel_platform/msm-kernel/drivers/soc/qcom/glink_probe.c`
  legacy central-node probing reads each central child's `label` into
  `einfo->ssr_label` and registers for an SSR notifier under that exact label.

The effective DT central node is:

```dts
/soc/qcom,glink/dsps {
	label = "slpi";
	qcom,glink-label = "dsps";
	qcom,remote-pid = <0x03>;
	transport = "smem";
	mboxes = <0x89 0x04 0x00>;
	interrupt-parent = <0x89>;
	interrupts = <0x04 0x00 0x01>;
	qcom,slpi_qrtr { qcom,glink-channels = "IPCRTR"; ... };
	...
};
```

That central node worked in the 4.19/PIL world where the SLPI SSR notifier was
`slpi`. After the boot-19 conversion to `qcom,kona-slpi-pas`, the notifier name
is `dsps`, so a callback for `slpi` never occurs. The node therefore remains
only inert DT data.

## Required DT fix

Use the 5.15 Kona-remoteproc model: add a `glink-edge` child inside the
`qcom,kona-slpi-pas` remoteproc node (`/soc/qcom,ssc@5c00000` in the effective
DT). The full source-form fragment is in `DT-REQUIRED-EDIT.dtsi`; its core is:

```dts
glink-edge {
	qcom,remote-pid = <3>;
	transport = "smem";
	mboxes = <&ipcc_mproc IPCC_CLIENT_SLPI
		  IPCC_MPROC_SIGNAL_GLINK_QMP>;
	mbox-names = "dsps_smem";
	interrupt-parent = <&ipcc_mproc>;
	interrupts = <IPCC_CLIENT_SLPI
		      IPCC_MPROC_SIGNAL_GLINK_QMP
		      IRQ_TYPE_EDGE_RISING>;
	label = "slpi";
	qcom,glink-label = "dsps";

	qcom,slpi_qrtr {
		qcom,glink-channels = "IPCRTR";
		qcom,net-id = <2>;
		qcom,low-latency;
		qcom,intents = <0x800 5 0x2000 3 0x4400 2>;
	};

	qcom,msm_fastrpc_rpmsg {
		compatible = "qcom,msm-fastrpc-rpmsg";
		qcom,glink-channels = "fastrpcglink-apps-dsp";
		qcom,intents = <0x64 64>;
	};

	qcom,slpi_glink_ssr {
		qcom,glink-channels = "glink_ssr";
	};
};
```

In the decompiled boot-19 effective-DT numbering, the mailbox/irq tuples are
already proven by the central `dsps` node:

- `mboxes = <0x89 0x04 0x00>`
- `interrupt-parent = <0x89>`
- `interrupts = <0x04 0x00 0x01>`

Do **not** delete the central `/soc/qcom,glink/dsps` node as part of this fix.
It becomes harmless/dormant once the authoritative remoteproc-child edge is
present. Removing it is unnecessary churn and is not required for the failure.

A theoretically smaller hack would be changing the central node's
`label = "slpi"` to `"dsps"` so the legacy SSR notifier fires, but that is not
the recommended fix: it relies on the legacy central `glink_probe` path rather
than the native 5.15 `qcom_q6v5_pas` rproc-subdevice path and changes the edge
name visible to GLINK/SSR logic. The reference Kona 5.15 DT uses the
remoteproc-child `glink-edge` form, so that is the deterministic integration
target.

## `oplus_sensor.ko` port

### Source and DT match

Source base: `oneplus11_a16/vendor/oplus/sensor/kernel/qcom/sensor/`

Objects in the module:

- `oplus_sensor_devinfo.c`
- `oplus_press_cali_info.c`
- `oplus_pad_als_info.c`

Effective-DT match already present:

```dts
oplus_sensor {
	compatible = "oplus,sensor-devinfo";
	als-row-coe = <0x6e>;
	lsensor@0 { sensor-type = <0x03>; als-type = <0x01>; als-factor = <0x6e>; ... };
	psensor@0 { sensor-type = <0x04>; bus-number = <0x05>; irq-number = <0x81>; ... };
	gsensor/msensor/cct/cctr/pickup/lux_aod/fp_display/free_fall children ...
};
```

The resulting module alias is `of:N*T*Coplus,sensor-devinfo*`, so normal
platform-driver module autoloading can match the node once the module is in the
module tree. Its `depends: smem` line reflects use of `qcom_smem_alloc()` and
`qcom_smem_get()`.

### 5.15/CFI state

The OPLUS qcom 5.15 source already uses `struct proc_ops` behind
`LINUX_VERSION_CODE >= KERNEL_VERSION(5, 10, 0)` for all proc nodes. No legacy
`file_operations` proc conversion was needed. The strict-CFI objects contain
typed `.cfi_jt` entries for the proc callbacks, platform probe/remove, and
module init entry points.

### Local adaptations

The exact adaptation diff is stored in `PORT.diff`.

1. Added a minimal vendored header
   `include/soc/oplus/boot/oplus_project.h` because the target kernel source
   tree does not carry the OPLUS boot-project include.
2. Added a weak local `get_project()` fallback returning zero. The boot-19
   module cohort does not export `get_project`; without this adaptation the
   module would build with an unsatisfiable runtime symbol. This is safe for
   the effective Find X3 DT because both `msensor@0` and `msensor@1` provide
   explicit `soft-mag-parameter` arrays, so the per-project magnetic-parameter
   fallback path is not used. No device behavior is intentionally changed.
3. Kept the stock 5.15 qcom sensor-devinfo logic otherwise unchanged.

`oplus_pad_als_info.c` is linked into the same OPLUS module as in the vendor
Makefile. Find X3 has no `pad_light` DT child, so pad-ALS compensation is not
part of this device's runtime path; the required normal-ALS proc nodes are
under `/proc/sensor/als_cali/` and are created by `oplus_sensor_devinfo.c`.

### Runtime effects after insertion

On successful probe the module should:

- allocate SMEM item `SMEM_SENSOR = 130` with size
  `ALIGN4(struct sensor_info)` when needed;
- zero and populate that SMEM region from `/soc/oplus_sensor` DT children;
- expose sensor metadata for the OPLUS SSC/HAL stack;
- create `/proc/sensor/als_cali/` with:
  - `red_max_lux`
  - `green_max_lux`
  - `blue_max_lux`
  - `white_max_lux`
  - `cali_coe`
  - `row_coe` (DT default 110 from `als-row-coe = <0x6e>`)
  - `als_type` (DT result 1, normal ALS)
- create `/proc/sensor/pressure_cali/offset`.

Probe can defer if the `smem` module is not yet loaded/ready; that is normal
because the module dependency is `smem`.

## Build command and output

Exact build environment used:

```sh
E=/home/bruce/kernel_build/.kernel-sources/e5-src
O=/tmp/e5d9-v8-kernel-out
SYM=/home/bruce/kernel_build/fx3_device_analysis/bringup-20261207/all-exports.symvers
D=/home/bruce/kernel_build/fx3_device_analysis/bringup-20261207/sensors-fix
export PATH="/home/bruce/kernel_build/oneplus11_a16/kernel_platform/prebuilts/clang/host/linux-x86/clang-r450784e/bin:$PATH"
make -C "$E" O="$O" M="$D" ARCH=arm64 CROSS_COMPILE=aarch64-linux-gnu- \
  LLVM=1 LLVM_IAS=1 KBUILD_EXTRA_SYMBOLS="$SYM" -j8 modules
```

Note: `KBUILD_EXTRA_SYMBOLS` deliberately uses only `all-exports.symvers` for
the build. Passing `vmlinux.symvers` as an extra symbol file duplicates exports
already present in the prepared kernel output and makes modpost fail with
`'media_entity_pads_init' exported twice`. Verification below nevertheless
checks the final module imports against **both** `vmlinux.symvers` and
`all-exports.symvers`, as required.

`build.log` shows a clean rebuild:

- `CC [M] src/oplus_sensor_devinfo.o`
- `CC [M] src/oplus_press_cali_info.o`
- `CC [M] src/oplus_pad_als_info.o`
- `AR [M] oplus_sensor.o`
- `LTO [M] oplus_sensor.lto.o`
- `MODPOST Module.symvers`
- `LD [M] oplus_sensor.ko`
- `BTF [M] oplus_sensor.ko`

No compiler warnings were emitted in the final rebuild log.

## CRC/CFI verification

Validation script: `validate_module.py`
Raw output: `modvalidation.txt`

```text
oplus_sensor: ok=41 mism=0 miss=0 cfi_check=yes depends=smem vermagic=5.15.197-o-g5f6c469e916c-dirty SMP preempt mod_unload modversions aarch64
cfi_jump_table_entries=31
```

SHA256:

```text
a72e77ddd8f52233b60b2ab9c1f2ec1a274f1bb8df753c927321500116d5274c  oplus_sensor.ko
```

Important imported symbols resolved with exact CRCs include:

- `qcom_smem_alloc` -> `lib/modules/5.15/smem`, CRC `0x34b57571`
- `qcom_smem_get` -> `lib/modules/5.15/smem`, CRC `0x5899664c`
- core proc/OF/platform/memory/pinctrl/gpio symbols -> `vmlinux`

`llvm-nm` confirms `__cfi_check` is present. The module's undefined symbols are
only normal kernel/`smem` imports; there is no unresolved `get_project` import.

## Integration checklist for the next boot image

1. Add the `glink-edge` child from `DT-REQUIRED-EDIT.dtsi` inside the SLPI
   remoteproc node. Keep the existing `qcom,rproc-handle` on
   `qcom,msm-ssc-sensors`; boot-19 already added it and it is still required by
   `sensors_ssc.ko`.
2. Pack `oplus_sensor.ko` with the other vendor modules, ensuring `smem.ko` is
   loaded before it or available to the module loader dependency resolver.
3. Do not treat `oplus_sensor.ko` as a substitute for the GLINK DT fix. The
   enumeration transport and metadata provider solve different parts of the
   chain.
4. After the next boot, expected offline observable evidence is:
   - a new RPMSG `IPCRTR` device whose parent chain is the SLPI/DSPS GLINK edge;
   - QRTR sensor services visible to userspace;
   - `dumpsys sensorservice` listing physical/virtual sensors rather than
     `No Sensors on the device`;
   - `/proc/sensor/als_cali/row_coe` reading `110` after `oplus_sensor` probes.

## Residual risks / non-blockers

- No runtime/device validation was performed because device access was outside
  scope. The conclusion is supported by live sysfs absence plus the exact
  kernel DT lookup and SSR-name mismatch.
- The boot-19 SLPI remoteproc node still lacks the `shutdown-ack` interrupt
  tuple/name found in the 5.15 reference. It evidently reached `running`, so
  this is not the current sensors-enumeration blocker, but it should be
  reviewed separately before SSR/power-collapse hardening.
- `oplus_sensor.ko` exposes metadata/calibration only. It does not generate
  sensor events itself; events still require the SLPI GLINK/QRTR path and the
  vendor sensors HAL.
- The weak `get_project()` fallback returns zero. This is appropriate for the
  current effective DT because magnetic parameters are explicit; if future DT
  uses `match-projects` children without explicit parameters, the real OPLUS
  boot-project provider must be exported or the module linked against it.
