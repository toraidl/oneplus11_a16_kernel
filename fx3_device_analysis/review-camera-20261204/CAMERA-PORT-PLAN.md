# Find X3 camera stack port plan for the E5 5.15 kernel

Date: 2026-12-04  
Scope: research/plan only. No code, build, phone, commit, or delegation performed here.

Inputs used:

- Prior triage: `/home/bruce/kernel_build/fx3_device_analysis/review-camera-20261204/CAMERA-TRIAGE.md`
- Origin 4.19 era-correct tree: `/home/bruce/android_kernel_oneplus_sm8250`
- Target E5 5.15 tree: `/home/bruce/kernel_build/oneplus11_a16`
- E5D9 build output: `/home/bruce/kernel_build/fx3_device_analysis/review-e5d9-display-apriv-bracket-20261203/work/vendor-out`
- Run2 log: `/home/bruce/kernel_build/fx3_device_analysis/review-e5d9-display-apriv-bracket-20261203/run2/logcat-all.txt`

## 1. Executive summary / recommended port strategy

Do **not** wholesale-copy the 4.19 `techpack/camera-oppo` driver into E5 as the first attempt. The E5 tree already carries a newer Spectra camera driver at:

- `/home/bruce/kernel_build/oneplus11_a16/vendor/qcom/opensource/camera-kernel`

That target driver explicitly supports Kona hardware generation: CSIPHY v1.2.1, CSID/VFE 480, ICP v1, IPE/BPS, JPEG, FD600, CCI, CPAS/CDM and the Kona SMMU context-bank map. Its build file already has a Kona selector:

- `/home/bruce/kernel_build/oneplus11_a16/vendor/qcom/opensource/camera-kernel/config/kona.mk`
- `/home/bruce/kernel_build/oneplus11_a16/vendor/qcom/opensource/camera-kernel/Kbuild` lines 17-19 include that file when `CONFIG_ARCH_KONA=y`.

The correct first port is therefore a **hybrid**:

1. Build the existing E5 `camera.ko` for Kona.
2. Add the missing Kona camera devicetree build selector.
3. Create a Find X3/PEDM00 board camera overlay by translating the active Oplus block from the origin file `arch/arm64/boot/dts/vendor/20061/camera/kona-camera-sensor-mtp.dtsi` lines 678-1216 into the E5 overlay style.
4. Enable the target driver's Oplus sensor extensions for Kona and reconcile any missing Find X3-specific OIS/EEPROM behavior from `techpack/camera-oppo`.
5. Use the 4.19 `camera-oppo` tree as the behavioral reference and fallback source, not as the default import.

Reason for choosing `camera-oppo` as the origin reference: `/home/bruce/android_kernel_oneplus_sm8250/techpack/Kconfig` describes `CONFIG_TECHPACK_CAMERA_OPPO` as "OPPO camera for find x3/gt neo2 etc". `camera-oneplus` is the OnePlus 8/8P/8T variant; `camera` is the plainer Qualcomm base variant.

Important correction to the working assumption in the triage: the E5 **source** does not lack the Spectra driver. It is present but not built/staged in the inspected E5D9 output. The missing pieces are build integration, camera DT selection, board DT, and possibly Oplus/Find-X3-specific behavior.

## 2. Current target-build facts

From `/home/bruce/kernel_build/fx3_device_analysis/review-e5d9-display-apriv-bracket-20261203/work/vendor-out/.config`:

- `CONFIG_ARCH_KONA=y`
- `CONFIG_MEDIA_CAMERA_SUPPORT=y`
- `CONFIG_MEDIA_CONTROLLER=y`
- `CONFIG_SM_CAMCC_8250=m`
- `CONFIG_LEDS_QPNP_FLASH_V2=m`
- `CONFIG_MSM_GLOBAL_SYNX=m`
- `CONFIG_INTERCONNECT_QCOM=m`
- `CONFIG_I2C_QCOM_CCI` is not set (this is the in-kernel Qualcomm CCI driver, not the Spectra CCI submodule)
- No `CONFIG_SPECTRA*` symbols in the kernel `.config`; this is expected for the external-module Kbuild, whose architecture mk files set local `CONFIG_SPECTRA_*` variables.

From `work/vendor-out/modules.order`:

- Only `drivers/clk/qcom/camcc-sm8250.ko` is present for camera clocking.
- No `camera.ko` and no `cam_*.ko` cohort.

Target camera devicetree state:

- `/home/bruce/kernel_build/oneplus11_a16/vendor/qcom/proprietary/camera-devicetree/kona-camera.dtsi` exists.
- `/home/bruce/kernel_build/oneplus11_a16/vendor/qcom/proprietary/camera-devicetree/kona-camera-sensor-{cdp,mtp,qrd,xr}.dtsi` exist.
- `/home/bruce/kernel_build/oneplus11_a16/vendor/qcom/proprietary/camera-devicetree/config/` contains only `kalama.mk`, `parrot.mk`, `waipio.mk`; there is **no** `kona.mk`.
- Therefore the `camera-devicetree/Kbuild` `$(MSM_ARCH)` selector takes the warning/driver-disabled path for Kona. There is also no `kona-camera.dts` wrapper, only the `.dtsi` files.

Target platform DT state relevant to camera:

- `/home/bruce/kernel_build/oneplus11_a16/kernel_platform/qcom/proprietary/devicetree/qcom/kona.dtsi` already contains `titan_top_gdsc`, `ife_0_gdsc`, `ife_1_gdsc`, `bps_gdsc`, `ipe_0_gdsc` labels.
- `/home/bruce/kernel_build/oneplus11_a16/kernel_platform/qcom/proprietary/devicetree/qcom/kona-pinctrl.dtsi` contains camera MCLK pinctrl state names including `cam_sensor_mclk0_active`.
- `/home/bruce/kernel_build/oneplus11_a16/kernel_platform/qcom/proprietary/devicetree/qcom/kona-regulators.dtsi` contains the Kona PMIC regulator namespace used by camera DT.
- Missing is the PEDM00/20061 board-specific sensor power routing, GPIO-regulator pair, CCI device routing, sensor/OIS/EEPROM/flash nodes, and the top-level board overlay selection.

## 3. Origin camera-stack inventory

### 3.1 Origin package selection and build chain

Origin package roots:

| Package | Path | Role |
|---|---|---|
| Generic Qualcomm Spectra reference | `/home/bruce/android_kernel_oneplus_sm8250/techpack/camera` | base camera techpack |
| OnePlus variant | `/home/bruce/android_kernel_oneplus_sm8250/techpack/camera-oneplus` | OnePlus 8/8P/8T camera customization |
| OPPO/Find X3 variant | `/home/bruce/android_kernel_oneplus_sm8250/techpack/camera-oppo` | correct Find X3 reference |

Build selection:

- `/home/bruce/android_kernel_oneplus_sm8250/techpack/Kbuild` excludes all `camera*` dirs by default, then selects exactly one of `camera-oneplus` or `camera-oppo` when `CONFIG_TECHPACK_CAMERA_ONEPLUS=y` or `CONFIG_TECHPACK_CAMERA_OPPO=y`.
- `/home/bruce/android_kernel_oneplus_sm8250/techpack/Kconfig` defines those two package-selection symbols.
- `/home/bruce/android_kernel_oneplus_sm8250/techpack/camera-oppo/Makefile` includes `config/konacamera.conf` and force-includes `config/konacameraconf.h` for `CONFIG_ARCH_KONA=y`.
- `/home/bruce/android_kernel_oneplus_sm8250/techpack/camera-oppo/config/konacamera.conf` sets `CONFIG_SPECTRA_CAMERA=y`.
- `/home/bruce/android_kernel_oneplus_sm8250/techpack/camera-oppo/drivers/Makefile` then builds all driver subdirs with `obj-$(CONFIG_SPECTRA_CAMERA)`.

Unlike the E5 external-module design, the origin techpack is built into the kernel image through `obj-y`; there is no separate origin `camera.ko` in this source arrangement.

### 3.2 Origin driver inventory, Find X3-relevant package

All paths below are under:

`/home/bruce/android_kernel_oneplus_sm8250/techpack/camera-oppo`

| Subsystem | Source paths | Function |
|---|---|---|
| request/session/memory manager | `drivers/cam_req_mgr/` | `cam_req_mgr_core.c`, `cam_req_mgr_dev.c`, `cam_req_mgr_util.c`, `cam_mem_mgr.c`, `cam_req_mgr_workq.c`, `cam_req_mgr_timer.c`, `cam_req_mgr_debug.c`; creates the central CamX-facing request manager |
| core framework | `drivers/cam_core/` | context, node, subdev, hw manager interfaces |
| utilities | `drivers/cam_utils/` | SOC/clock/regulator/interconnect helpers, packet/debug/trace/compat/io helpers |
| synchronization | `drivers/cam_sync/` | CamX sync objects and dma-fence integration |
| SMMU glue | `drivers/cam_smmu/cam_smmu_api.c` | camera context-bank creation, IOVA allocation, secure/non-secure mappings, ICP firmware memory |
| CPAS/top power/clock | `drivers/cam_cpas/` | CPAS/CAMSS top, AHB/AXI/vdd-corner control; includes `cpas_top/` and `camss_top/` |
| CDM | `drivers/cam_cdm/` | command DMA engines used by IFE/CPAS |
| CSI PHY | `drivers/cam_sensor_module/cam_csiphy/` | CSIPHY v1.2.1 support for Kona |
| CCI/I2C | `drivers/cam_sensor_module/cam_cci/`, `drivers/cam_sensor_module/cam_sensor_io/` | camera control interface, I2C/SPI transactions |
| sensor | `drivers/cam_sensor_module/cam_sensor/` plus Oplus override `drivers/cam_sensor_module/oplus/cam_sensor/` | power/probe/stream control and Oplus sensor-specific initialization |
| EEPROM/OTP | `drivers/cam_sensor_module/cam_eeprom/` plus `drivers/cam_sensor_module/oplus/cam_eeprom/` | calibration/OTP access and Oplus EEPROM quirks |
| actuator | `drivers/cam_sensor_module/cam_actuator/` plus `drivers/cam_sensor_module/oplus/cam_actuator/` | AF actuator control, Oplus PID handling |
| flash/torch | `drivers/cam_sensor_module/cam_flash/` plus `drivers/cam_sensor_module/oplus/cam_flash/` | PMIC flash/torch control |
| OIS | `drivers/cam_sensor_module/cam_ois/` plus `drivers/cam_sensor_module/oplus/cam_ois/` | OIS control and firmware download |
| resource manager | `drivers/cam_sensor_module/cam_res_mgr/` | shared hardware resource arbitration |
| ISP/IFE | `drivers/cam_isp/` | IFE/CSID/VFE manager and Kona 480-series hardware support |
| ICP/IPE/BPS/A5 | `drivers/cam_icp/` | image coprocessor, IPE/BPS/A5 firmware/HFI path |
| JPEG | `drivers/cam_jpeg/` | JPEG encoder and JPEG DMA |
| FD | `drivers/cam_fd/` | face-detection hardware |
| LRME | `drivers/cam_lrme/` | low-resolution motion estimation; built in origin but no Kona LRME DT node was found |
| custom HW | `drivers/cam_cust/` | Qualcomm custom hardware hook; built in origin but not part of the Find X3 minimum path |
| UAPI | `include/uapi/media/*.h` | CamX-facing ioctl/command-buffer ABI |

### 3.3 Find X3 sensor and module inventory from origin

The active board sensor/power block is not the commented-out Qualcomm MTP block at the top of the file. It is the Oplus replacement block in:

- `/home/bruce/android_kernel_oneplus_sm8250/arch/arm64/boot/dts/vendor/20061/camera/kona-camera-sensor-mtp.dtsi` lines 678-1216.

That active block contains:

| Logical camera/index | Origin DT node | Routing | Notes |
|---|---|---|---|
| rear main, cell-index 0 | `qcom,cam-sensor0` | `cam_cci0`, csiphy index 3, MCLK0/GPIO94, reset GPIO90 | actuator `actuator_rear`, EEPROM `eeprom_rear`, flash `led_flash_rear`, OIS `ois_rear` |
| rear aux/ultrawide, cell-index 1 | `qcom,cam-sensor1` | `cam_cci0`, csiphy index 0, MCLK1/GPIO95, reset GPIO78 | actuator `actuator_rear_aux`, EEPROM `eeprom_rear_aux` |
| front, cell-index 2 | `qcom,cam-sensor2` | `cam_cci1`, csiphy index 2, MCLK2/GPIO96, reset GPIO76 | EEPROM `eeprom_front` |
| rear tele, cell-index 3 | `qcom,cam-sensor3` | `cam_cci1`, csiphy index 1, MCLK3/GPIO97, reset GPIO93 | actuator `actuator_rear_aux1`, EEPROM `eeprom_tele` |
| rear mono/macro, cell-index 4 | `qcom,cam-sensor4` | `cam_cci1`, csiphy index 4, MCLK4/GPIO98, reset GPIO74 | EEPROM `eeprom_mono` |
| OIS | `ois_rear: qcom,ois0` | `cam_cci0` | `ois,name="bu63169"`, `ois,fw=<1>`, gyro type/position properties |
| flash | `led_flash_rear`, `led_flash_rear_aux`, `led_flash_rear_tele`, `led_flash_rear_mono` | PM8150L flash/torch/switch sources | active block uses PMIC flash nodes |
| board GPIO regulators | `camera_dvig0_ldo`, `camera_dvig1_ldo` | GPIO144/GPIO145 fixed regulators | required for rear digital rails |

The comments in that DT say `IMX686`, `imx616`, `3m5`, and `GC5035`, but these comments are not authoritative sensor identification. Kernel sensor names are primarily driven by CamX probe data and runtime sensor ID matching. The Oplus origin driver contains explicit support/settings for:

- `imx766` — main/ultrawide candidate, in `drivers/cam_sensor_module/oplus/cam_sensor/CAM_SENSOR_SETTINGS.h`, `oplus_cam_sensor_core.c`, `oplus_cam_sensor_dev.c`
- `imx615`, `imx616`, `imx471` — front-camera variants
- `imx686`, `s5k3m5`, `ov64b`, `gc5035` — rear/tele/mono variants
- `bu63169` OIS handling in `drivers/cam_sensor_module/oplus/cam_ois/oplus_cam_ois_core.c`
- LC898124/LC898128 OIS firmware download code under `drivers/cam_sensor_module/oplus/cam_ois/onsemi_fw/`

The reference logs in `/home/bruce/android_kernel_oneplus_sm8250/artifacts/attention_keep_screen_20260924/` are **not Find X3 reference logs**: `getprop.txt` identifies KB2000/OnePlus8T. They may be useful for comparing CamX/dumpsys shape, but not for validating Find X3 sensor enumeration.

### 3.4 Origin devicetree inventory

Core Kona camera hardware DT:

- `/home/bruce/android_kernel_oneplus_sm8250/arch/arm64/boot/dts/vendor/20061/camera/kona-camera.dtsi`

It describes:

- six CSIPHY instances, compatible `qcom,csiphy-v1.2.1`
- two CCI instances, compatible `qcom,cci`
- camera SMMU root `qcom,msm-cam-smmu` and context banks:
  - `msm_cam_smmu_ife`
  - `msm_cam_smmu_jpeg`
  - `msm_cam_smmu_icp`
  - `msm_cam_smmu_cpas_cdm`
  - `msm_cam_smmu_secure`
  - `msm_cam_smmu_fd`
- CPAS `qcom,cam-cpas@ac40000`
- CDM interface `qcom,cam-cdm-intf` plus Kona CDM compatibles `qcom,cam170-cpas-cdm0`, `qcom,cam480-cpas-cdm1`, `qcom,cam480-cpas-cdm2`
- IFE/CSID/VFE 480 and lite 480 nodes
- ICP/A5/IPE/BPS nodes
- JPEG encoder and JPEG DMA nodes
- FD600 node

Binding documents:

- `/home/bruce/android_kernel_oneplus_sm8250/arch/arm64/boot/dts/vendor/20061/camera/bindings/msm-cam-*.txt`
- `/home/bruce/android_kernel_oneplus_sm8250/arch/arm64/boot/dts/vendor/20061/camera/bindings/msm-camera*.txt`

Board inclusion:

- `/home/bruce/android_kernel_oneplus_sm8250/arch/arm64/boot/dts/vendor/20061/Makefile` builds `kona-mtp-overlay.dtbo` with `kona-v2.1.dtb` as its base for `CONFIG_ARCH_KONA`.
- The camera sensor include is part of the 20061 vendor board DT chain, not a standalone camera-devicetree module as in E5.

### 3.5 Firmware inventory

Kernel-visible firmware dependencies found in origin:

| Firmware | User | Origin evidence | Staging consequence |
|---|---|---|---|
| `CAMERA_ICP.elf` | ICP/A5 processor | `drivers/cam_icp/icp_hw/a5_hw/a5_core.c` calls `request_firmware(..., "CAMERA_ICP.elf", ...)`; Kona DT `fw_name` also names it | must exist in the booted vendor firmware path, normally `/vendor/firmware/` or the kernel firmware search path |
| OIS program/coefficient firmware | OIS | `drivers/cam_sensor_module/oplus/cam_ois/oplus_cam_ois_core.c` and generic `cam_ois_core.c` use `request_firmware()` with names supplied through CamX/DT control flow | exact binary names must be recovered from stock vendor image or CamX XML; not present as standalone files in kernel source |
| Embedded LC898124/LC898128 firmware arrays | OIS download path | `drivers/cam_sensor_module/oplus/cam_ois/onsemi_fw/LC898124/`, `.../LC898128/` | compiled into the driver, no external staging needed for those arrays |
| `ois_sem1215s_19066_dvt.bin` | SEM OIS update path | literal in `oplus_cam_sensor_core.c` | probably not Find X3 required; verify before staging |
| ICP firmware memory | SMMU | `drivers/cam_smmu/cam_smmu_api.c` allocates/maps the ICP firmware buffer | requires correct camera SMMU context banks and memory permissions |

## 4. Target inventory and diff vs origin

### 4.1 Target driver inventory/status

Target driver root:

`/home/bruce/kernel_build/oneplus11_a16/vendor/qcom/opensource/camera-kernel`

| Item | Origin path | Target path/status | Diff verdict |
|---|---|---|---|
| request manager/core/sync/smmu/cpas/cdm | `techpack/camera-oppo/drivers/cam_{req_mgr,core,utils,sync,smmu,cpas,cdm}` | same module names under target `drivers/` | present in source; unbuilt in inspected output |
| CSIPHY/CCI/sensor/eeprom/flash/actuator/ois | origin `drivers/cam_sensor_module/` | target `drivers/cam_sensor_module/` plus `drivers/oplus/cam_sensor_module/` | present in source; unbuilt; Oplus extensions not enabled by stock `kona.mk` |
| ISP/IFE | origin `drivers/cam_isp/` | target `drivers/cam_isp/` | present; target is newer and still includes Kona VFE/CSID 480 support |
| ICP/IPE/BPS | origin `drivers/cam_icp/` | target `drivers/cam_icp/` | present; target uses ICP v1/v2 abstraction and still has `cam_icp_v1` for Kona |
| JPEG | origin `drivers/cam_jpeg/` | target `drivers/cam_jpeg/` | present |
| FD | origin `drivers/cam_fd/` | target `drivers/cam_fd/` | present |
| LRME | origin `drivers/cam_lrme/` | target `drivers/cam_lrme/` | present in source but not enabled by target `config/kona.mk`; no Kona DT node found, so not phase-1/2 critical |
| custom HW | origin `drivers/cam_cust/` | target `drivers/cam_cust/` | present but only needed if a Kona custom DT node is introduced; not minimum |
| OPE/CRE/TFE/SFE | absent or irrelevant in origin Kona | target `drivers/cam_ope/`, `cam_cre/`, newer TFE/SFE files | target-only newer blocks; do not enable for Kona unless DT requires them |
| UAPI | origin `include/uapi/media/*.h` | target `include/uapi/camera/media/*.h` plus `include/uapi/camera/oplus/media/*.h` | present but newer; ABI compatibility must be verified |
| module wrapper | origin built-in techpack | target `drivers/camera_main.c`, `Kbuild`, `Makefile`, `Android.mk` | target produces monolithic `camera.ko` |

Target `Kbuild` base object list always includes:

- `drivers/cam_req_mgr/*.o`
- `drivers/cam_utils/*.o`
- `drivers/cam_core/*.o`
- `drivers/cam_smmu/cam_smmu_api.o`
- `drivers/cam_sync/*.o`
- `drivers/cam_cpas/*.o`
- `drivers/cam_cdm/*.o`
- `drivers/camera_main.o`

Target `config/kona.mk` currently enables:

- `CONFIG_SPECTRA_FD := y`
- `CONFIG_SPECTRA_ISP := y`
- `CONFIG_SPECTRA_ICP := y`
- `CONFIG_SPECTRA_JPEG := y`
- `CONFIG_SPECTRA_SENSOR := y`

Target `config/kalama.mk`, by contrast, also enables `CONFIG_SPECTRA_OPLUS := y` and `OPLUS_FEATURE_CAMERA_COMMON := y`. Kona does not currently do so. That is a required port delta because the Find X3 needs the Oplus sensor/EEPROM/OIS behavior.

### 4.2 Target Oplus sensor support status

Target already contains Oplus sensor support for the important sensor names:

- `imx766`, `imx615`, `imx616`, `imx471`, `imx686`, `s5k3m5`, `ov64b`, `gc5035` in `drivers/oplus/cam_sensor_module/cam_sensor/`
- LC898124 and LC898128 embedded firmware trees in `drivers/oplus/cam_sensor_module/cam_ois/onsemi_fw/`
- additional newer BU24721, LC898129, SEM1217S firmware support

Notable gap: no `bu63169` string was found in the target camera driver, while origin has explicit `bu63169` handling. Since the Find X3 DT names `ois,name="bu63169"`, this is a high-priority port delta/open question. It may be handled through a generic OIS firmware-download path or may require selective backport of origin logic from:

- `/home/bruce/android_kernel_oneplus_sm8250/techpack/camera-oppo/drivers/cam_sensor_module/oplus/cam_ois/oplus_cam_ois_core.c`
- `/home/bruce/android_kernel_oneplus_sm8250/techpack/camera-oppo/drivers/cam_sensor_module/oplus/cam_ois/oplus_cam_ois_core.h`
- `/home/bruce/android_kernel_oneplus_sm8250/techpack/camera-oppo/drivers/cam_sensor_module/oplus/cam_ois/onsemi_fw/fw_download_interface.c`

### 4.3 Target DT inventory/status

| Item | Origin | Target | Verdict |
|---|---|---|---|
| Kona core camera DT | `arch/arm64/boot/dts/vendor/20061/camera/kona-camera.dtsi` | `vendor/qcom/proprietary/camera-devicetree/kona-camera.dtsi` | present but build-dead and newer binding style |
| Kona generic sensor DT | origin `camera/kona-camera-sensor-*.dtsi` | target same filenames | present but generic Qualcomm MTP/CDP/QRD/XR, not Find X3 |
| Find X3 active sensor/power block | origin `camera/kona-camera-sensor-mtp.dtsi` lines 678-1216 | no equivalent | missing |
| camera devicetree build selector | origin board Makefile built camera into board overlay chain | target `camera-devicetree/config/` lacks `kona.mk` | missing |
| camera wrapper DTS | not needed in origin's monolithic vendor DT layout | no `kona-camera.dts` wrapper exists | missing if generic Kona DTBO is desired |
| Oplus board overlay examples | none in old layout | `camera-devicetree/oplus/salami-camera-overlay.dts`, `xueying-*`, `xigua-*`, `aston-*` | present as style references for the new Find X3 overlay |
| bindings | origin `camera/bindings/*.txt` | target `camera-devicetree/bindings/*.txt` | target is newer superset |
| base Kona power/clock/pinctrl labels | origin vendor 20061 `kona*.dtsi` | target `kernel_platform/qcom/proprietary/devicetree/qcom/kona*.dtsi` | base labels mostly present; board routing missing |

Target Kona DT hardware compatibles differ slightly from origin but remain appropriate for the newer driver:

- `qcom,cam-cpas-cdm1_2` and `qcom,cam-ife-cdm1_2` replace origin `qcom,cam170-cpas-cdm0`, `qcom,cam480-cpas-cdm1`, `qcom,cam480-cpas-cdm2`
- `qcom,cam-icp_v1` replaces origin `qcom,cam-a5`
- SMMU context banks gain `cam-smmu-label` properties and use fewer IFE streams in the target file

Do not mechanically copy origin compatible strings into the target overlay; use target `kona-camera.dtsi` compatibles unless driver probing proves otherwise.

### 4.4 CamX/userspace HAL interface

There is no single numeric "CamX interface version" exposed in the kernel source. The contract is the Spectra KMD UAPI in the `cam_*` headers plus the private opcode sequence.

Origin UAPI root:

- `/home/bruce/android_kernel_oneplus_sm8250/techpack/camera-oppo/include/uapi/media/`

Target UAPI root:

- `/home/bruce/kernel_build/oneplus11_a16/vendor/qcom/opensource/camera-kernel/include/uapi/camera/media/`
- `/home/bruce/kernel_build/oneplus11_a16/vendor/qcom/opensource/camera-kernel/include/uapi/camera/oplus/media/`

Compatibility evidence:

- Legacy device type numbering is preserved through `CAM_CUSTOM_DEVICE_TYPE` (`CAM_DEVICE_TYPE_BASE + 14`); target then appends OPE/TFE/CRE/TPG at +15..+18.
- Legacy request-manager opcodes `CAM_REQ_MGR_CREATE_DEV_NODES` through `CAM_REQ_MGR_LINK_V2` remain `CAM_COMMON_OPCODE_MAX + 1` through `+ 14` in both trees.
- Target adds newer opcodes `+15` through `+21` and enlarges `CAM_REQ_MGR_MAX_HANDLES_V2` from origin 128 to target 256.
- Target headers are substantially newer (`cam_req_mgr.h` 31 KiB vs 15 KiB origin; `cam_isp.h` 43 KiB vs 28 KiB origin; `cam_sensor.h` 29 KiB vs 15 KiB origin).

Therefore target KMD is probably intended to be backwards-compatible at the opcode level, but this is **unproven** for the closed-stock Find X3 `camera.qcom.so`. The exact aborting line inside `CamX::HwEnvironment::GetInstance()` remains unknowable from available evidence. The phase gates below treat UAPI skew as an explicit failure branch: if probe succeeds but CamX still aborts before enumeration, the next step is selective import/reversion of legacy UAPI behavior, not random userspace replacement.

## 5. Phased port plan

### Phase 1 — kernel probe and camera enumeration gate

Goal: load camera clock + Spectra driver + Find X3 camera DT, probe hardware blocks, expose the media/video nodes, and get the camera provider past `HwEnvironment::GetInstance()` far enough to report cameras. Preview is explicitly **not** the gate for this phase.

#### 1A. Build integration

Files/directories to use or modify:

1. Existing driver, do not copy initially:
   - `/home/bruce/kernel_build/oneplus11_a16/vendor/qcom/opensource/camera-kernel/`
2. Modify target Kona config:
   - `/home/bruce/kernel_build/oneplus11_a16/vendor/qcom/opensource/camera-kernel/config/kona.mk`
   - add `CONFIG_SPECTRA_OPLUS := y`, `OPLUS_FEATURE_CAMERA_COMMON := y`, and matching `-DCONFIG_SPECTRA_OPLUS=1` / `-DOPLUS_FEATURE_CAMERA_COMMON=1` flags, mirroring `config/kalama.mk`.
   - do **not** initially enable `CONFIG_SPECTRA_CUSTOM`, `CONFIG_SPECTRA_LRME`, `CONFIG_SPECTRA_TFE`, `CONFIG_SPECTRA_OPE`, or `CONFIG_SPECTRA_CRE`.
3. Integrate `camera.ko` into the E5 external-module build. Exact integration files to inspect/edit in implementation:
   - `/home/bruce/kernel_build/oneplus11_a16/vendor/qcom/opensource/camera-kernel/Android.mk`
   - `/home/bruce/kernel_build/oneplus11_a16/vendor/qcom/opensource/camera-kernel/board.mk`
   - `/home/bruce/kernel_build/oneplus11_a16/vendor/qcom/opensource/camera-kernel/product.mk`
   - `/home/bruce/kernel_build/oneplus11_a16/kernel_platform/oplus/config/modules.ext.oplus`
   - `/home/bruce/kernel_build/oneplus11_a16/kernel_platform/oplus/config/modules.ext.5.15.oplus`
   - `/home/bruce/kernel_build/oneplus11_a16/kernel_platform/oplus/build/oplus_build_ko.sh`
   The two `modules.ext*` files currently have no camera entries. The implementation task must choose the E5 tree's supported mechanism for Qualcomm DLKM modules rather than only adding the Oplus list blindly.
4. Keep `camera.ko` as a module. Do not builtin the whole Spectra driver unless the E5 boot architecture cannot load vendor modules; the target design is explicitly `obj-m += camera.o` and `BOARD_VENDOR_KERNEL_MODULES += camera.ko`.
5. Keep `drivers/clk/qcom/camcc-sm8250.ko` as a module if already working, but load ordering must place it before `camera.ko`. It is already present in the inspected `modules.order`.

Module-vs-builtin decision:

- `camera.ko`: module (target-native design; easier recovery and symbol iteration).
- `camcc-sm8250.ko`: module, as current E5D9 build already does.
- `leds-qpnp-flash-v2.ko`: module is acceptable because Spectra flash code is inside `camera.ko`, but the PMIC flash driver must be loaded before torch/flash verification.
- No origin techpack built-in conversion in phase 1.

#### 1B. Devicetree integration

Files to create/modify:

1. Create:
   - `/home/bruce/kernel_build/oneplus11_a16/vendor/qcom/proprietary/camera-devicetree/config/kona.mk`
2. In that file, follow the pattern of `config/kalama.mk` and emit at least:
   - `dtbo-$(CONFIG_ARCH_KONA) := kona-camera.dtbo` if a generic Kona base camera DTBO is wanted;
   - plus `dtbo-$(CONFIG_ARCH_KONA) += oplus/findx3-camera-overlay.dtbo` for the board overlay.
3. Create wrapper if the target layout requires it:
   - `/home/bruce/kernel_build/oneplus11_a16/vendor/qcom/proprietary/camera-devicetree/kona-camera.dts`
   - model it on `kalama-camera.dts`; include Kona clock/interconnect/rpmh headers and `kona-camera.dtsi`; use Kona `qcom,msm-id` values already used by the E5 Kona base DT.
4. Create board overlay:
   - `/home/bruce/kernel_build/oneplus11_a16/vendor/qcom/proprietary/camera-devicetree/oplus/findx3-camera-overlay.dts`
   - `/home/bruce/kernel_build/oneplus11_a16/vendor/qcom/proprietary/camera-devicetree/oplus/findx3_camera_overlay_common.dtsi`
   - model the overlay shell on `oplus/salami-camera-overlay.dts`, but use Kona headers (`qcom,gcc-kona.h`, `qcom,camcc-kona.h`, Kona interconnect headers if required) and `oplus,project-id = <20061 20062>` unless the implementation finds a more precise stock project-ID list.
5. Translate, do not blindly copy, the active origin block:
   - source: `/home/bruce/android_kernel_oneplus_sm8250/arch/arm64/boot/dts/vendor/20061/camera/kona-camera-sensor-mtp.dtsi` lines 678-1216
   - into the new `findx3_camera_overlay_common.dtsi`.
   - preserve exact cell indexes, csiphy indexes, CCI/master routing, GPIOs, regulators, voltages, clocks, MCLK rates (19200000), flash routing, `ois_rear` properties, and the two GPIO fixed regulators.
   - do not import the commented-out lines 4-677 except as a reference.
6. Use target-compatible core hardware nodes from:
   - `/home/bruce/kernel_build/oneplus11_a16/vendor/qcom/proprietary/camera-devicetree/kona-camera.dtsi`
   Do not replace them wholesale with the 4.19 file.
7. Check base labels against:
   - `/home/bruce/kernel_build/oneplus11_a16/kernel_platform/qcom/proprietary/devicetree/qcom/kona.dtsi`
   - `/home/bruce/kernel_build/oneplus11_a16/kernel_platform/qcom/proprietary/devicetree/qcom/kona-pinctrl.dtsi`
   - `/home/bruce/kernel_build/oneplus11_a16/kernel_platform/qcom/proprietary/devicetree/qcom/kona-regulators.dtsi`
   Add missing pinctrl states/regulator labels only where the Find X3 overlay references them.

#### 1C. Firmware staging for phase 1

Required before expecting ICP/CamX initialization:

- Confirm `CAMERA_ICP.elf` exists in the booted vendor firmware image/path. The Kona DT and driver request this exact name.
- Confirm the kernel module can read it after module load; a missing file is not necessarily fatal to sensor enumeration but will break the ICP path later.
- Do not invent OIS firmware names. Recover the stock vendor firmware list or CamX XML references first. The DT says `ois,fw=<1>` and `ois,name="bu63169"`; firmware may be external or selected through the Oplus download path.

#### 1D. Sensor policy for phase 1

Use **real sensor DT**, not a dummy sensor, as the primary phase-1 target.

Rationale: CamX enumeration depends on successful powered probe/sensor-ID matching. A dummy/TPG-only configuration is useful to validate CSID/VFE pipeline mechanics but cannot prove that the Find X3 camera stack is correct. A temporary TPG or reduced overlay may be kept as a debug branch only, not as the acceptance configuration.

#### 1E. Phase-1 verification gates

Build gates:

1. `camera.ko` exists in the module output and appears in `modules.order`/`modules.load` as appropriate.
2. Kona camera DTBOs exist: `kona-camera.dtbo` if used, plus `oplus/findx3-camera-overlay.dtbo` or the final installed dtbo equivalent.
3. No unresolved symbols involving `cam_*`, `camcc`, `qcom synx`, or flash at module load.

Kernel probe gates, captured from `dmesg`/`logcat -b kernel`:

1. camera clock driver probes: `camcc-sm8250` present with no probe deferral loop.
2. `Camera-Banner` or Spectra camera driver init line from `drivers/camera_main.c`.
3. CPAS probe completion and no continuous `cam-cpas` probe failure.
4. CSIPHY/CSI/CCI/SENSOR/EEPROM/ACTUATOR/OIS/FLASH platform nodes bind without `-EPROBE_DEFER` loops.
5. Camera SMMU context banks attach without `iommu` translation or context-bank errors.

Node gates:

1. `/dev/media*` exists and contains the camera media device.
2. `/dev/video*` and/or `/dev/v4l-subdev*` nodes exist for camera request manager/subdevices. Exact numbering is not important; presence and media topology are.
3. `media-ctl -p` (if available) or `/sys/kernel/debug` camera state shows the expected camera entities.

HAL gate:

1. `android.hardware.camera.provider@2.4-service_64` no longer dies at the same two early `CamX::HwEnvironment::GetInstance()+7520` SIGABRTs.
2. `get_number_of_cameras` returns a nonzero value or at minimum the provider reaches later CamX sensor enumeration logs.
3. If it still SIGABRTs but kernel probes are clean, classify as UAPI/CamX compatibility or firmware/CDSP issue and do not declare phase 1 complete.

### Phase 2 — preview path / realtime pipeline

Goal: reliable preview frames from at least rear main and front camera; then all physical sensors if logically exposed.

Additional driver/DT work beyond phase 1:

1. Validate and tune the full IFE pipeline in target source:
   - `vendor/qcom/opensource/camera-kernel/drivers/cam_isp/`
   - especially `isp_hw_mgr/isp_hw/ife_csid_hw/` and `isp_hw_mgr/isp_hw/vfe_hw/`
2. Validate CSIPHY lane configuration against CamX sensor XML:
   - target `drivers/cam_sensor_module/cam_csiphy/`
   - Find X3 overlay csiphy indexes 3/0/2/1/4 from origin.
3. Validate CCI transactions and sensor power sequencing:
   - target `drivers/cam_sensor_module/cam_cci/`
   - target `drivers/cam_sensor_module/cam_sensor_io/`
   - target `drivers/oplus/cam_sensor_module/cam_sensor/`
4. Validate ICP path if CamX uses it for preview statistics or processing:
   - target `drivers/cam_icp/`
   - firmware `CAMERA_ICP.elf`
5. Validate memory path:
   - target `drivers/cam_smmu/cam_smmu_api.c`
   - target `drivers/cam_req_mgr/cam_mem_mgr.c`
   - target `drivers/cam_cdm/`
6. If the sensor output format requires the Oplus custom init/settings, reconcile target consolidated files with origin behavior:
   - target: `drivers/oplus/cam_sensor_module/cam_sensor/cam_sensor_settings.h`, `cam_sensor_initsettings.h`, `oplus_cam_sensor_core.c`
   - origin reference: `techpack/camera-oppo/drivers/cam_sensor_module/oplus/cam_sensor/CAM_SENSOR_SETTINGS.h`, `oplus_cam_sensor_core.c`, `oplus_cam_sensor_dev.c`
7. If `bu63169` blocks main-sensor streaming, port only the missing origin behavior into target `drivers/oplus/cam_sensor_module/cam_ois/`; do not replace the whole target OIS stack.

Phase-2 verification gates:

1. Camera app or test client can open rear main and front camera without provider restart.
2. CamX logs show sensor probe success and stream-on for the selected sensor.
3. No CSID fatal errors, VFE overflow loops, CDM flush errors, or recurring SMMU page faults in `dmesg`.
4. Preview frames survive for at least 60 seconds per camera without frame freeze.
5. `dumpsys media.camera`/`dumpsys camera` output can be compared structurally with a known-good reference. The existing `artifacts/attention_keep_screen_20260924/dumpsys_camera*.txt` files are zero-byte and KB2000-derived, so they are not valid Find X3 golden evidence; a real Find X3 stock dump remains an open dependency.
6. If available, captured frame checksums/resolution/format match the requested preview stream rather than a black-frame-only success.

### Phase 3 — full CamX feature set

Goal: feature parity expected from the stock Find X3 CamX/CHI stack.

Additional areas:

1. JPEG encode path:
   - target `drivers/cam_jpeg/`
   - validate still capture and thumbnail paths.
2. FD path:
   - target `drivers/cam_fd/`
   - validate face detection metadata if CamX enables it.
3. ICP/IPE/BPS processing:
   - target `drivers/cam_icp/`
   - validate multi-frame processing, reprocessing, noise reduction, and any CamX use of IPE/BPS.
4. OIS/EIS:
   - target `drivers/cam_sensor_module/cam_ois/`
   - target `drivers/oplus/cam_sensor_module/cam_ois/`
   - resolve `bu63169` definitively.
5. Flash/torch:
   - target `drivers/cam_sensor_module/cam_flash/`
   - target `drivers/oplus/cam_sensor_module/cam_flash/`
   - PMIC flash kernel driver `drivers/leds/leds-qpnp-flash-v2.c` / module `leds-qpnp-flash-v2.ko` as integrated in E5.
6. EEPROM/OTP calibration:
   - target `drivers/oplus/cam_sensor_module/cam_eeprom/`
   - verify OTP reads, actuator PID data, AWB/AF calibration use.
7. Optional/not-minimum blocks:
   - `drivers/cam_lrme/` only if a real Kona LRME DT node or CamX requirement is demonstrated.
   - `drivers/cam_cust/` only if a custom hardware node is deliberately introduced; do not enable merely because origin built it.
   - `drivers/cam_ope/`, `drivers/cam_cre/`, TFE/SFE: target-newer blocks, not part of Kona Find X3 unless a binding says otherwise.
8. CDSP/FastRPC-dependent CamX features:
   - confirm the exact libraries and domains used by stock Find X3 CamX before enabling feature flags.
   - do not conflate ADSP audio FastRPC health with CDSP camera FastRPC health.

Phase-3 verification gates:

1. Still capture produces valid JPEG files with expected resolution and no JPEG/DMA timeout.
2. Flash/torch actuation works in the intended modes and power-safe state is restored.
3. OIS does not produce firmware-download errors, excessive CCI errors, or stream instability.
4. Multi-camera switching does not deadlock `cam_req_mgr` or leak contexts.
5. Video/preview/capture repetition survives a stress loop without provider crash or camera service wedging.
6. `dumpsys media.camera` and CamX/CHI logs show expected logical camera topology and feature metadata.

## 6. Risk list and open questions

### High risks

1. **UAPI/version skew.** Target UAPI is newer than stock-era origin. Legacy opcodes are preserved, but struct-level compatibility is not proven. Gate: phase-1 provider behavior after clean kernel probe.
2. **`bu63169` OIS missing in target source.** Origin explicitly handles it; target has no string hit. This can block main-camera initialization or OIS calibration. Needs source comparison and possibly selective backport.
3. **Board DT mistranslation.** The active origin sensor block is easy to misread because a large Qualcomm MTP block above it is commented out. Only lines 678-1216 are active. GPIO/regulator/clock mistakes can produce power-on failures or hardware stress.
4. **SMMU context banks.** IFE/ICP/JPEG/FD/CPAS-CDM mappings differ between 4.19 and 5.15 target DT. Use target driver expectations; watch for page faults and secure-context failures.
5. **Clock/power domains.** `titan_top_gdsc`, `ife_0_gdsc`, `ife_1_gdsc`, `ipe_0_gdsc`, `bps_gdsc`, camcc clocks, AHB/AXI rates and RPMH vdd-corners must match target clock driver names. Incorrect mappings typically produce probe deferral or stream-on timeouts.
6. **Closed-source CamX abort remains opaque.** The exact `GetInstance()+7520` source line cannot be recovered from current evidence.

### CDSP/FastRPC claim check

The unconfirmed third-party claim was specifically an `adsprpcd` **SIGSEGV**. Checked file:

- `/home/bruce/kernel_build/fx3_device_analysis/review-e5d9-display-apriv-bracket-20261203/run2/logcat-all.txt`

Result: **not found**. There are many `adsprpcd` FastRPC error lines (`open_device_node failed`, `open_dev failed`, daemon restart messages), but no `adsprpcd` SIGSEGV evidence was found by the check. Therefore this plan does not assert an adsprpcd crash. CDSP/FastRPC suitability for CamX remains an open functional question, not a confirmed crash.

### Open questions requiring evidence before or during implementation

1. Exact stock Find X3 sensor XML/chromatix tuple and final sensor-name mapping. Kernel source supports the candidates, but CamX chooses the actual probe tables.
2. Exact OIS firmware filenames and whether `bu63169` uses external firmware, embedded arrays, or a vendor-specific EEPROM/OTP flow.
3. Whether stock `camera.qcom.so` tolerates target UAPI struct expansions and `CAM_REQ_MGR_MAX_HANDLES_V2=256` behavior.
4. Whether E5 boot image already includes a usable `/vendor/firmware/CAMERA_ICP.elf`.
5. Whether the CDSP device node and FastRPC domain required by CamX exist and are healthy on the E5 build; inspect `/dev/fastrpc-*`, logcat FastRPC lines, and CamX CDSP errors during phase 2/3.
6. Whether `CONFIG_SPECTRA_OPLUS` for Kona introduces compile conflicts in the newer target driver when `BOARD_PLATFORM` is not kalama.
7. Whether project IDs should be only `20061 20062` or include downstream board variants; verify against stock dtbo identity before final overlay selection.
8. No valid Find X3 stock `dumpsys camera` golden file is currently available. The OnePlus8T artifacts are not a substitute.

## 7. Implementation ordering checklist

1. Build-only bring-up: compile existing target `camera.ko` for Kona with `config/kona.mk` + Oplus flag delta; fix compile errors before touching DT.
2. Add `camera-devicetree/config/kona.mk` and compile a generic `kona-camera.dtbo` if needed.
3. Add the Find X3 overlay with real active sensor/power data translated from origin lines 678-1216.
4. Boot once with enhanced logging; capture full `dmesg`, `logcat`, `/proc/device-tree` or dtbo evidence, module list, media topology.
5. Only after probe/enumeration is clean, debug preview. Do not start chromatix/CamX feature work before sensor probe and IFE stream-on are real.
6. Treat any userspace-library replacement as out of scope unless kernel-clean evidence proves ABI skew; the target userspace is stock and should be preserved.

## 8. Fallback plan if target-native driver fails

If target `camera.ko` cannot be made compatible after two evidence-backed iterations, use the origin driver as a selective reference in this order:

1. Compare and port missing Oplus behavior only:
   - origin `drivers/cam_sensor_module/oplus/` into/near target `drivers/oplus/cam_sensor_module/`
2. Compare legacy UAPI behavior only:
   - origin `include/uapi/media/cam_req_mgr.h`, `cam_defs.h`, `cam_sensor.h`, `cam_isp.h` against target equivalents
3. Compare Kona hardware register programming only:
   - origin `drivers/cam_isp/isp_hw_mgr/isp_hw/ife_csid_hw/`
   - origin `drivers/cam_isp/isp_hw_mgr/isp_hw/vfe_hw/`
   - origin `drivers/cam_sensor_module/cam_csiphy/`
   - origin `drivers/cam_cpas/`
   - origin `drivers/cam_cdm/`
4. Wholesale 4.19 techpack import is the last resort because it reintroduces 4.19 APIs, built-in techpack Makefiles, old dma-buf/dma-fence/ION assumptions, and old component/probe infrastructure that the 5.15 target driver has already modernized.
