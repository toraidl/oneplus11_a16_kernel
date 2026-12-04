# PEDM00 Touch + Power-Key Follow-up r1

## Result

Built a follow-up boot image from the pinned `slice-battery-stage6/boot.img`. It contains the prior Synaptics S3908 touch stack and PMIC power-key module, a repaired `oplus_project.ko`, and the Qualcomm GENI I²C controller module with an additional Find X3 DT-compatible alias. Build, ABI, symbol/CRC closure, Image/DTB/footer identity, and CPIO-delta verification pass offline. No device was accessed, so this image has no live-boot or input-device acceptance claim.

- Candidate: [boot.img](boot.img), SHA-256 `4f3faf81def57369b488a0a644a26d105b88ca781c8a36f8e1dcaf8edf10741d` (100,319,232 bytes).
- Base: `slice-battery-stage6/boot.img`, SHA-256 `4ca8cc64082d37b366cacbbcc98291de276d29a27ccd534e29484d1bf0156748`.
- Kernel release: `5.15.197-o-g5f6c469e916c-dirty`.
- All 13 staged modules have exact vermagic `5.15.197-o-g5f6c469e916c-dirty SMP preempt mod_unload modversions aarch64`.
- The prior touch/power module rationale and source adaptations are in [the initial report](../INPUT-REPORT.md); this follow-up retains those 11 module bytes and the in-place `smem.ko` replacement, except for the rebuilt `oplus_project.ko`.

## Device evidence supplied for this follow-up

The reported three-boot reserve5 evidence says the original candidate hit an `InitFatalReboot` at about 4.3 seconds while loading `oplus_project.ko`, with a `proc_register <- proc_mkdir <- init_module` call trace. It also says the earlier attempt to change `arch_initcall()` to `late_initcall()` still failed, and that a prior successful boot had no I²C adapters. This evidence is user-provided and was not re-collected here.

The pinned Stage 6 image adds a relevant static fact: its boot header command line contains `fx3.odm_manifest_dsds=1`. The pinned output's `fs/proc/root.c` checks this flag in `fx3_add_odm_manifest_link()` and calls `proc_mkdir("oplusVersion", NULL)` during `proc_root_init()`. The root directory is therefore created by the kernel on this image. The module now registers its proc files under that existing directory by full path; it does not try to register the directory a second time. The extracted command line and source excerpts are in [kernel command-line evidence](logs/base-kernel-cmdline.txt) and [procfs directory evidence](logs/procfs-dir-evidence.txt).

## `oplus_project` change

Scratch source: [oplus_project.c](work/oplus-project/oplus_project.c). The original vendor source tree was not edited.

- Lines 14–15 include workqueue and jiffies support.
- Lines 509–526 define the existing 11 proc-file names and IDs.
- Lines 531–552 move proc-file creation to `oplus_project_proc_work()`. It uses `proc_create_data("oplusVersion/<entry>", ...)` against the kernel-created directory and removes partial entries if creation fails.
- Lines 557–569 make `oplus_project_init()` do CDT setup, prime `init_project_version()` for the exported getters, queue work for 5000 ms later, and return `0`. It contains no procfs calls and cannot propagate a proc-file creation error to module loading.
- Lines 571–585 cancel pending work and remove the files on module unload.
- `module_init()` replaces the ineffective initcall-level change. For a loadable module, the init function runs synchronously when `finit_module()` loads it; changing from `arch_initcall()` to `late_initcall()` does not defer that module load. Returning success after queuing delayed work lets init continue before any procfs registration occurs.

The directory creation detail matters for this pinned image: the delayed work creates the module's entries under `/proc/oplusVersion`, which `proc_root_init()` has already created due to the preserved command line. This avoids another `proc_mkdir()` registration against the same name and retains the kernel-created DSDS manifest symlinks. The exact scratch-source delta is [oplus_project-delay.patch](logs/oplus_project-delay.patch).

## Modules and load order

The following 12 new module records are appended in this order. `smem.ko` is a thirteenth staged module and replaces the existing Stage 6 record at its original load-list position.

```text
buildvariant.ko
oplusboot.ko
oplus_project.ko
oplus_bsp_fw_update.ko
panel_event_notifier.ko
fingerprint_spi.ko
i2c-qcom-geni.ko
oplus_bsp_tp_custom.ko
oplus_bsp_tp_comon.ko
oplus_bsp_tp_syna_comnon.ko
oplus_bsp_tp_tcm_oncell.ko
qpnp-power-on.ko
```

`i2c-qcom-geni.ko` is loaded before the touch framework and Synaptics driver so the I²C platform driver can register its adapters before those consumers probe. Its generated `modules.dep` row has no module dependencies; its imports close against the pinned kernel symbol/CRC table. The `oplus_project.ko` dependency row remains `oplus_project.ko: buildvariant.ko oplusboot.ko smem.ko`.

The existing `modules.load` order is preserved. `qpnp-smb5-main.ko` remains at line 44, `fx3_battery_bringup.ko` remains absent, and no battery or boot marker is changed. Exact appended rows are in [modules.load](logs/modules.load.added.txt) and [modules.dep](logs/modules.dep.added.txt).

## I²C and Synaptics device-tree match

The selected TCM driver has this `of_match_table` entry: `{ .compatible = "synaptics-s3908", }` at `synaptics_tcm_oncell.c:7707`. The Find X3 effective DTBO targets `qupv3_se13_i2c`; the effective merged tree identifies that controller as `/soc/i2c@a94000`, enabled with `compatible = "qcom,i2c-geni"`. Its child is expected at:

```text
/soc/i2c@a94000/synaptics20061@4B
```

The child has `compatible = "synaptics-s3908"`, `reg = <0x4b>`, and `chip-name = "S3908"`. The requested platform source's GENI OF table originally matched `qcom,geni-i2c`, while this device tree uses `qcom,i2c-geni`. The scratch copy adds `qcom,i2c-geni` to that table at `work/i2c-geni/i2c-qcom-geni.c:726`; the built module exports the target alias, verified in [module aliases](logs/i2c-qcom-geni-aliases.txt). The original `qcom,geni-i2c` alias remains. The Makefile remains the requested one-line `obj-m += i2c-qcom-geni.o`. The exact source delta, node path, and both driver match tables are in [DT node evidence](logs/dt-node-evidence.txt) and [the alias patch](logs/i2c-qcom-geni-compatible.patch).

## Verification

- Pinned `/tmp/e5d9-v8-kernel-out` hashes for `vmlinux`, `.config`, and `Module.symvers` were checked before and after module builds.
- The boot verifier checks exact vermagic on all 13 modules, confirms the GENI module carries the target `qcom,i2c-geni` modalias, and checks every imported symbol/CRC against the pinned kernel table, staged module symbol tables, and the two byte-identical Stage 6 provider modules.
- Image SHA-256: `4f3faf81def57369b488a0a644a26d105b88ca781c8a36f8e1dcaf8edf10741d`.
- Kernel Image SHA-256 is unchanged: `94c4cc162a5891b9a116fdfd3e1af230874e5a6faccf829ff9a9ba0c6143ef53`.
- DTB SHA-256 is unchanged: `8f5378f8da963857d58a7c5ddf65acfb29fcc399015355915b617d354b45dfae`.
- The 140-byte bootconfig/footer is unchanged: `87929f6a915f38953e0bccf23099acbce703c95e6d8981e7c6d7d7d2fa02a22c`. The boot header changes only the ramdisk-size field.
- CPIO delta: add exactly the 12 modules above; change only `modules.load`, `modules.dep`, `modules.options`, and the existing `smem.ko`; remove nothing. [CPIO-DELTA.txt](CPIO-DELTA.txt) and [the verifier transcript](logs/pack-verify.log) contain the readback proof.
- `sha256sum -c SHA256SUMS` covers every staged `.ko` and `boot.img`.

## Next boot success criteria and remaining limits

The next device boot must show all of the following:

1. `/sys/class/i2c-adapter` is non-empty.
2. `/sys/bus/i2c/devices` contains the touch client at address `0x4b` under the expected controller.
3. `/proc/bus/input/devices` contains a touchpanel/Synaptics input entry.
4. Boot logs contain no `InitFatalReboot`, module-load fatal, or duplicate `/proc/oplusVersion` registration.

The full read-only command checklist is in [FIRST-BOOT-CHECKLIST.md](FIRST-BOOT-CHECKLIST.md). The S3908 firmware is still not packaged; its expected project path is `tp/20061/FW_S3908_SAMSUNG.img`. Stage 6 `msm_drm.ko` also still lacks the QCOM panel-event trigger import, so screen-off/on touch resume remains a live check. No touch, key, I²C enumeration, reboot, or user-visible behavior is claimed from this offline build.
