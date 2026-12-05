# Stage-1 Camera Kernel-Integration Candidate — `camera-neon1`

**Offline implementation complete. No device access, adb/fastboot, push, partition write, service operation, kernel rebuild, DTBO-partition change, or git commit was performed.**

Authoritative plan: `../SOL-PLAN.md`. Base: `../../../../review-touch-geni-20261205/touch-neon4/boot-stage13-touch-neon4.img`.

## 1. Deliverable and exact hashes

| artifact | bytes | SHA-256 |
|---|---:|---|
| `boot-stage13-camera-neon1.img` | 98,693,120 | `6573fa4b6ad8b5092c0624fa158e2e3bd105ef0e10ce533deb750802510b787e` |
| embedded kernel `Image` | 41,875,968 | `c64f82f99ab3632425696ecd05cb28cbe0e8937e87d3fa947ea2cbc982cca5ce` |
| embedded raw camera DTB | 576,911 | `56179574c6f6e4049dcd732fc8894529ef4e76495c3ca5f6a5571826ed6c6a69` |
| embedded ramdisk including bootconfig | 56,233,976 | `69b77e4d160bb714c6a7a0ae5b61536527cca7d228f0b545f6364106bcfb2db7` |
| bootconfig footer | 140 | `87929f6a915f38953e0bccf23099acbce703c95e6d8981e7c6d7d7d2fa02a22c` |
| `camera-stage1-20261205/camcc-sm8250.ko` | 509,584 | `11151a1849c561a0ed4fa1469b950999e0f617dcb004af4faff1da34d410b93f` |
| `camera-stage1-20261205/camera.ko` | 46,413,152 | `c7fe85a0fdaf22d04e6ff7cd69673e1be8ede5355a038ab6ee59ddd869988c25` |

The image length is unchanged from touch-neon4 and remains below the 100,663,296-byte cap. The image sidecar is `boot-stage13-camera-neon1.img.sha256`; module-side hashes are in `camera-stage1-20261205/SHA256SUMS`. Full machine-readable evidence is in `validation.json` (`result: PASS`, zero failures).

## 2. What changed relative to touch-neon4

Base image contract verified before packing:

- touch-neon4 image: 98,693,120 B, SHA-256 `775f4250d68dc3707e9a390bf19d4a8a21b001e078e2bcae113217b17bee2209`
- original raw DTB: `3157c2de649fd5fe1124e6203709c13b57244a2445235947d4e8803ca38160d2`
- original ramdisk: `4934fc3d80d72d77a680d983d1b431aefdd54d1720d87b59349a498d6869c1ce`
- original kernel and footer as listed above

Final image readback contract:

- boot-v2, 4 KiB page layout; section extents consume exactly the file length;
- header differs only in the ramdisk-size bytes and DTB-size bytes;
- kernel bytes are byte-identical;
- second and recovery-DTBO sections are unchanged;
- bootconfig/footer bytes are byte-identical;
- raw DTB is exactly the camera-raw merge, not the stock-effective merge;
- CPIO member order and count are unchanged: 157 entries; `added=[]`, `removed=[]`, `changed=["fx3-persist.sh"]`;
- every shipped `.ko` CPIO record is byte-identical;
- the two camera ELFs are **not** in the real ramdisk; they are coordinator-staged data files only;
- 126 top-level ramdisk ELFs and 125 active `modules.load` entries remain; `i2c-qcom-geni.ko` remains shipped but inactive because the touch driver is built in. The two nested `fx3_override` touch ELFs are also byte-identical.

### Ramdisk loader delta

`fx3-persist.sh.camera-neon1.patch` is the exact patch. The new script:

- keeps the existing QUP binding and sorted top-level `/data/local/tmp/fx3mods/*.ko` loader;
- keeps the watchdog-cancel path `/dev/fx3-e5bq-watchdog.cancel` and its boot logging;
- removes both `/system/bin/stop vendor.camera-provider-2-4` calls and the five-second retry block completely; there is no replacement service stop/start or data-side shadow logic;
- leaves `vendor.camera-provider-2-4` under stock init management;
- adds one asynchronous, 150-second-hard-bounded Stage-1 camera attempt after the capture loops are running;
- expects exact files in `/data/local/tmp/fx3mods/camera-stage1-20261205/`, outside the top-level glob;
- verifies exact sizes and SHA-256 values before any insertion;
- waits for the resident provider modules `clk_qcom`, `qcom_scm`, `qcom_iommu_util`, and `mem_buf_dev`, plus GCC/RPMh, GDSC, TLMM, apps-SMMU, and Kona ICC supplier binding evidence;
- logs deferred-device state, monotonic uptime, return codes, and binding results to both `modload.log` and `boot.txt`;
- refuses unexpected duplicate `camcc_sm8250`/`camera` modules;
- inserts `camcc-sm8250.ko` first, requires insmod rc 0 **and** a bound `qcom,camcc-kona-v2` platform device, then inserts `camera.ko`;
- does not force-bind, bypass vermagic/CRC/module policy, or re-enable the legacy late GENI driver.

## 3. DTB merge evidence

Inputs:

| input | SHA-256 |
|---|---|
| stock DTBO entry 0 | `568bfdda1182c544dff3c6b3d5f1aeed0c75210b4c59b5435527c967792c1cf6` |
| Stage-1 camera DTBO, 3,147 B | `c8722abf92f80b68b9a655a8d4506b01cb54153d5ba809fafca3b94a7190a435` |

The exact plan sequence was rerun with `/tmp/e5d9-v8-kernel-out/scripts/dtc/fdtoverlay`:

1. touch-neon4 raw + stock DTBO → baseline stock-effective `906216d3b19356b18e8d15589b892ddca8b7550631728cebe37c5252dd885049`;
2. touch-neon4 raw + camera Stage-1 DTBO → camera-raw `56179574c6f6e4049dcd732fc8894529ef4e76495c3ca5f6a5571826ed6c6a69` (576,911 B);
3. camera-raw + stock DTBO → camera stock-effective `e840d743696800ba5866a659a818a1e9862b29c2d8b1cf7adc96a7d1c1189d6d`.

Evidence files:

- `work/dt-validation.txt` — hash and semantic-validation summary, `RESULT PASS`;
- `work/dt-diff.tsv` — exact 31 semantic diff rows with old/new property bytes;
- `work/final-camera-effective.dtb` — stock merge repeated from the DTB extracted out of the final image, hash exactly `e840d743...`.

Both raw and stock-effective comparisons reproduce exactly the same 31-row Stage-1 allowlist. `validate_stage1_tree` reports zero errors for both trees. The stock sensor/EEPROM/OIS/actuator/flash/resource-manager subtrees are unchanged by subtree digest. The final-image DTB was re-overlaid with the stock DTBO as an independent readback and passed the same contract.

The intended delta remains: add/enabled SYNC; camera SMMU `simple-bus` fallback and five labelled active context banks; ICP context/firmware and ICP/A5/IPE/BPS disabled; CPAS CDM0 updated to `qcom,cam-cpas-cdm1_2`; CAMCC/GCC clock IDs corrected; CPAS AHB and MNOC HF/SF/ICP ICC paths/votes supplied; legacy GDSC regulator nodes remain the DT-visible owners of titan/IFE GDSCs.

## 4. ABI and module evidence

Independent host readbacks in `work/`:

- `modinfo -F vermagic` for both ELFs: exact `5.15.197-o-g5f6c469e916c-dirty SMP preempt mod_unload modversions aarch64`;
- `modinfo -F depends camcc-sm8250.ko`: `clk-qcom`;
- `modinfo -F depends camera.ko`: `qcom-scm,qcom_iommu_util,clk-qcom,mem_buf_dev`;
- `modprobe --show-modversions camcc-sm8250.ko`: 29 records;
- `modprobe --show-modversions camera.ko`: 351 records;
- both `.gnu.linkonce.this_module` sections are 960 bytes;
- CAMCC aliases include both `qcom,sm8250-camcc` and `qcom,camcc-kona-v2`;
- CAMCC Kona-v2 `qcom_cc_desc num_gdscs=0` (legacy control descriptor 6) and no direct undefined GDSC symbols;
- camera.ko exports CRM/SYNC OF aliases.

Focused ABI evidence (`work/abi-focus.json`, `work/abi-focus-summary.txt`) against the actual touch-neon4 vmlinux `3be7416fe1766c92040a9735c495182d77c9800b6e617427fe657925f8d33341` and shipped ramdisk cohort:

- CAMCC owner histogram: `{'vmlinux': 12, 'clk-qcom.ko': 17}`;
- camera owner histogram: `{'vmlinux': 342, 'qcom-scm.ko': 6, 'qcom_iommu_util.ko': 1, 'clk-qcom.ko': 1, 'mem_buf_dev.ko': 1}`;
- camera non-vmlinux imports are exactly the planned six SCM symbols, `qcom_iommu_get_fault_ids`, `qcom_clk_dump`, and `mem_buf_lend`;
- CRC mismatches: 0;
- unresolved version records: 0;
- unresolved undefined imports: 0;
- ambiguous import owners: 0;
- export-name collisions across vmlinux, all 128 shipped ramdisk ELFs (including the nested override cohort), and the two camera ELFs: 0.

The active first-stage provider order in the candidate is unchanged and exact: `qcom_rpmh` 14, `clk-rpmh` 15, `gdsc-regulator` 16, `rpmh-regulator` 17, `clk-qcom` 18, `qcom-scm` 19, `qcom_iommu_util` 22, `arm_smmu` 23, `gcc-sm8250` 24, ICC voter/RPMh/QoS/qnoc 37–40, `pinctrl-kona` 42, and `mem_buf_dev` 58.

A separate test-only closure artifact, `work/offline-gate-active-cohort-only.img`, was constructed solely for ABI validation. It appends the two camera names to a copy of the active load list, adds their two dependency rows, and excludes the inactive built-in GENI ELF plus the data-loader override cohort. It is **not** a boot candidate. Its `work/offline-gate.log` reports:

```text
ramdisk modules: 127; modules.load entries: 127
GATE1 export collision vmlinux∩modules = 0; module∩module = 0
GATE2 module name ∈ modules.builtin ∪ built-in param prefixes = 0
GATE3 this_module!=960 or vermagic-flag mismatch = 0
GATE4 __versions entries=8678 crc_mismatch=0 unresolved=0
GATE5 unresolved_undefined=0 provider_not_in_dep_closure=0 load_order_errors=0
GATE6 unknown module options = 0
RESULT PASS
```

## 5. Scripts and staged coordinator files

Implementation/validation scripts used:

- `camera_neon1_common.py`
- `pack-camera-neon1.py`
- `validate-camera-neon1.py`

Console/evidence logs:

- `work/pack-console.log`
- `work/validate-run.log`
- `work/validation-console.log`
- `work/offline-gate.log`

Coordinator staging directory:

- `camera-stage1-20261205/camcc-sm8250.ko`
- `camera-stage1-20261205/camera.ko`
- `camera-stage1-20261205/SHA256SUMS`
- `camera-stage1-20261205/LOADER-INSTRUCTIONS.md`

The loader instructions use a temporary directory, verify exact sizes/hashes, and publish the versioned directory only after verification. They do not overwrite a mismatched existing target.

## 6. Exact fastboot command for the one reviewed run

Do not run this as part of implementation; it is the coordinator-facing command after device identity, slot, authorization, free space, rollback route, and evidence preservation are confirmed:

```sh
adb -s 7f95dee9 reboot bootloader
fastboot devices
fastboot -s <verified-fastboot-serial> boot /home/bruce/kernel_build/fx3_device_analysis/review-camera-20261204/merge-20261205/impl/boot-stage13-camera-neon1.img
```

The candidate hash that must be bound to the run is `6573fa4b6ad8b5092c0624fa158e2e3bd105ef0e10ce533deb750802510b787e`.

## 7. Coordinator runtime checklist (from SOL-PLAN §6)

1. Record the candidate hash, readback contract, module hashes, and tested route back to stock #155. Use `DEVICE_AUTHORIZATION.md` and the current runner/STOP decision for one reviewed run of this hash; preserve first-run captures. Before staging or rebooting, verify `adb devices -l`, serial `7f95dee9`, PEDM00/OP4E5D, kona/SM8250, current slot, firmware/build, and USB transport. Save current boot ID, uptime, rollback evidence, free space, the planned data directory, and any loader overrides. Stage and verify the two modules exactly as above.
2. Use the reviewed one-run runner and its capture/recovery logic. Bind the temporary boot to the proven identity with the exact commands in §6 above. Observe early boot and use `adb -s 7f95dee9 wait-for-device`. Record new boot ID, `uname -r`, `getprop sys.boot_completed`, uptime, SELinux mode, and provider state. Preserve logs before rollover or crash.
3. Save same-boot dmesg through the established privileged capture route (`/data/local/tmp/fx3log/kmsg.txt` if shell dmesg is restricted), full epoch logcat, `modload.log`, `/proc/modules`, platform driver bindings, `/sys/kernel/debug/devices_deferred`, and `/sys/kernel/debug/device_component/` if readable. Read live DT compatibility/status under `/sys/firmware/devicetree/base/soc` to confirm SYNC, CAMCC, and stock-overlay board additions. Look for the expected `Registered CAM CC clocks`, `Camera-Banner:`, component `bound ... (ops ...)`, and `All components bound successfully, Spectra camera driver initialized` lines, and for the first `Unknown symbol`, `disagrees about version`, `failed to bind`, `Failed in AHB vote`, `Failed in soc_enable_resources`, `failed to setup cb`, IOMMU fault, or supplier deferral. On any reboot, preserve the first failed run and STOP status before retry consideration.
4. On the same boot, inspect `/dev/video*`, `/dev/media*`, `/dev/v4l-subdev*`, `/sys/class/video4linux/*/name`, and `/sys/class/media/*/model` (or the actual media sysfs path / `MEDIA_IOC_DEVICE_INFO` using a compatible utility). Cross-check minors, char devices, both CCI bindings, and the complete supplier set. Require CRM `cam-req-mgr` and SYNC `cam_sync` video/media evidence, ISP/JPEG/FD/CSIPHY subdevices, both full and Lite CSID/VFE pairs, camera SMMU context banks, CPAS/CDM, JPEG hardware, and FD hardware. Repeat after a settled interval because CRM can unwind nodes after a later bind failure.
5. From CRM readiness onward, record `init.svc.vendor.camera-provider-2-4`, its PID, `lshal` registration for the 2.4 provider, and `dumpsys media.camera` camera IDs/count. If the service is permanently stopped and did not auto-start, only one operator-authorized `start vendor.camera-provider-2-4` is allowed, with the result recorded. Observe at least 60 seconds, sampling every 5 seconds. A stable provider with zero cameras passes only the crash-loop gate; camera functionality requires positive enumeration plus open and preview/capture evidence.
6. Confirm no base regressions: `/proc/asound/cards` still lists `kona-mtp-snd-card` and playback works, Synaptics S3908 remains bound at `/sys/bus/i2c/devices/3-004b/driver` and responds, and the visible display path is intact. Verify the watchdog-cancel marker after boot completion and the same boot ID beyond the original watchdog deadline per the touch-neon4 report. If any gate fails, preserve Android/kernel evidence, recover through the reviewed stock route, and classify the first failing layer before proposing a new hash. Keep vendor, boot/dtbo partitions, slot, and vbmeta/verity state unchanged.

## 8. What Stage 1 explicitly leaves open

Stage 1 is only the kernel media-graph binding gate. It does **not** claim sensor enumeration, camera enumeration, preview, or capture.

Explicitly open for later reviewed stages:

- CCI sensor children are still unpopulated in the Stage-1 overlay even though the five stock sensor descriptions/peripheral subtrees are preserved;
- ICP/A5/IPE/BPS and the ICP SMMU context/firmware children remain disabled;
- no `CAMERA_ICP.elf`/A5/HFI compatibility, memory-map, OIS firmware, or firmware-name validation is claimed;
- zero usable cameras or a sensor/ICP-dependent CamX abort remain possible even if the kernel graph binds;
- no camera open, preview, capture, or CamX packet/UAPI compatibility is proven by this package.

## 9. Regression basis and residual risk

Display, native audio, and touch are not re-proven by this offline package; structurally, their kernel, ramdisk modules, bootconfig, and scripts are byte-identical except for the reviewed camera-loader delta. The camera DTB delta touches camera-only nodes and preserves the stock board sensor/peripheral subtrees. Runtime confirmation remains mandatory in SOL-PLAN §6 item 6.

The most important residual runtime risks are supplier probe deferral, CAMCC/CPAS electrical or ICC failures, camera SMMU context-bank/domain failures, component aggregate unwind after initial CRM node creation, and the unchanged proprietary CamX minimum. The loader deliberately fails closed and preserves evidence rather than forcing bindings or weakening module policy.
