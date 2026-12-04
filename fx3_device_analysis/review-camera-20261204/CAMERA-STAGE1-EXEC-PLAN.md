# Find X3 PEDM00 camera Stage 1 execution plan

Baseline is the E5D9 image used for camera triage, with the shipped E5 Image and ramdisk cohort and the PEDM00 stock DTBO entry 0. Source and packed-input inspection are complete. The proposed module and DT changes still require implementation, a strict build, and one separately authorized acceptance boot. The existing CamX tombstones establish the abort location and timing. The specific failing operation inside CamX remains unknown. See `CAMERA-TRIAGE.md:7–15,17–37` and `CAMERA-PORT-PLAN.md:37–68,303–350`.

Paths below are relative to these roots.

| Prefix | Root |
|---|---|
| `C` | `oneplus11_a16/vendor/qcom/opensource/camera-kernel` |
| `D` | `oneplus11_a16/vendor/qcom/proprietary/camera-devicetree` |
| `K` | `oneplus11_a16/kernel_platform/msm-kernel` |
| `A` | `fx3_device_analysis/review-e5d9-display-apriv-bracket-20261203` |
| `V` | `fx3_device_analysis/review-e5d9-audio-integration-v8-20261203` |
| `R` | `/home/bruce/android_kernel_oneplus_sm8250` |

## 1. Stage 1 scope

Build and early-load one Spectra `camera.ko` and its camera clock provider, then bind the request-manager aggregate with SYNC, camera SMMU, CPAS/CDM, both CCI controllers, Kona CSIPHY/CSID/VFE (including the existing Lite instances), ISP, JPEG and FD. Require all of these in the same boot.

- `dmesg` contains `Registered CAM CC clocks`, `Camera-Banner:`, and `All components bound successfully, Spectra camera driver initialized`. The component framework also emits `bound <device> (ops ...)` lines for the suppliers registered with CRM. Require the actual block instances listed in §3 and persistent nodes after the boot settles. A module banner by itself only proves module init started. `K/drivers/clk/qcom/camcc-sm8250.c:2785–2794`, `C/drivers/camera_main.c:295–329`, `C/drivers/cam_req_mgr/cam_req_mgr_dev.c:976–1061`, `K/drivers/base/component.c:585–609`.
- Two `/dev/videoN` character devices named `cam-req-mgr` and `cam_sync` in sysfs. Two `/dev/mediaN` character devices with models `cam-req-mgr-devnode` and `cam_sync_device`. Require `/dev/v4l-subdevN` for `cam-isp`, `cam-jpeg`, `cam-fd`, and the `cam-csiphy-driver0` through `5` cohort. CCI registers subdevices with `HAS_EVENTS` only, so prove those by the bound platform components and their CCI debugfs entries. CSID/VFE, the SMMU, and CPAS/CDM are kernel components. No independent character node is expected for each. Use sysfs names and media models because the minors are dynamic. `C/drivers/cam_req_mgr/cam_req_mgr_dev.c:60–85,795–806,913–943`, `C/include/uapi/camera/media/cam_req_mgr.h:16`, `C/include/uapi/camera/media/cam_sync.h:15`, `C/drivers/cam_sync/cam_sync_private.h:41`, `C/drivers/cam_sync/cam_sync.c:1750–1763,1931–1949`, `C/drivers/cam_core/cam_subdev.c:145–169`, `C/drivers/cam_sensor_module/cam_cci/cam_cci_dev.c:431–455,493–507`, `C/drivers/cam_sensor_module/cam_csiphy/cam_csiphy_dev.c:397–405`.

Scope ends at kernel probe and bind. Sensor ID reads, sensor streaming, ISP requests and image capture, OIS/EEPROM/flash, ICP firmware start, DMA traffic, and a CamX registration or camera-count result are later gates. Basic ISP/FD/JPEG bind is in scope. Their functional pipelines are outside this gate. The module can keep its existing Kona ICP objects while the ICP devices stay disabled for this candidate.

## 2. Build wiring and ramdisk

### Driver selection and actual E5 entry point

The two `kona.mk` paths have different roles. `C/config/kona.mk:3–15` already sets `CONFIG_SPECTRA_FD/ISP/ICP/JPEG/SENSOR := y` and the five matching `-D...` flags. `C/Kbuild:17–19,77–109,125–244,324–327` consumes them and links one `camera.ko` with CRM, SYNC, SMMU, CPAS and CDM in its base object list. The camera source directory has no Kconfig. There is no Spectra, MSM_CAMERA or CAMERA kernel Kconfig switch to add. `D/config/kona.mk` is separately missing and gates **DTBO generation** through `D/Kbuild:1–18`. Adding it alone has zero effect on driver compilation. The 4.19 `TECHPACK_CAMERA_OPPO` route is specific to that tree. `R/techpack/Kconfig:7–17`, `R/techpack/Kbuild:1–17`, `R/techpack/camera-oppo/Makefile:1–19`.

E5D9 uses a frozen Image and a module build plus ramdisk repack. Its build invokes `make ... M="$GPU" ... modules` for the external GPU producer and has no analogous camera invocation. Add the camera invocation to a **new Stage 1** `build-modules.sh`, then consume its output in the new Stage 1 packer. `K/Makefile:130–144,1884–1913` descends through `M=`, and `K/scripts/Makefile.build:39–48` reads kernel `auto.conf` then the external Kbuild. Android `Android.mk:18–25,38–42,56–75` under `C` describes a separate Android DLKM build. The Android generic `EXT_MODULES` loop is in `oneplus11_a16/kernel_platform/build/kernel/build.sh:936–981`. Neither drives the E5D9 slice. Leave `modules.ext*.oplus`, Android product lists, and the kernel's top-level Kconfig/Makefile alone for this image. Keep the driver and CAMCC modular. `A/build-modules.sh:19–28,43–59`, `A/build.sh:5–13`, `A/payload-readback.txt:1–14`.

| Kernel config or local setting | Stage 1 treatment |
|---|---|
| `CONFIG_MODULES=y`, `CONFIG_MODVERSIONS=y` | Retain the deployed GKI ABI. Definitions in `K/init/Kconfig:2100,2149`. |
| `CONFIG_ARCH_KONA=y` | Already set in the E5D9 **vendor** output. Pass it as a make variable to camera and camera-DT targets when using the pinned GKI external build. This selects the existing local flags. `K/arch/arm64/Kconfig.platforms:259`, `A/work/vendor-out/.config:367`, `C/Kbuild:17–19`. |
| `MEDIA_SUPPORT=y`, `MEDIA_CAMERA_SUPPORT=y`, `VIDEO_DEV=y`, `MEDIA_CONTROLLER=y`, `VIDEO_V4L2_SUBDEV_API=y` | Existing prerequisites. No fragment changes. `K/drivers/media/Kconfig:12,67,153,160`, `K/drivers/media/v4l2-core/Kconfig:19`, `A/work/vendor-out/.config:3841–3870`, pinned GKI `.config:3505–3533`. |
| `INTERCONNECT=y` with existing `qnoc-kona.ko` | Retain real generic ICC with the ramdisk Qualcomm provider. The vendor build had `INTERCONNECT_QCOM=m` and `INTERCONNECT_QCOM_KONA=m`. The GKI header has `INTERCONNECT=y` with `INTERCONNECT_QCOM` unset. Use the camera-local selector below with the pinned GKI headers. `K/drivers/interconnect/qcom/Kconfig:2,312`, `A/work/vendor-out/.config:6852–6876`, pinned GKI `.config:6048–6049`. |
| `SM_CAMCC_8250=m`, `IOMMU_DMA=y`, `ARM_SMMU=m`, `ARM_SMMU_QCOM=m`, `DMABUF_HEAPS=y` | CAMCC is already selected in the vendor build and emitted in its `modules.order`. Stage the repaired CAMCC and reuse the approved image's actual SMMU/heap providers. The pinned GKI and ramdisk constitute the running set. `K/drivers/clk/qcom/Kconfig:567`, `K/drivers/iommu/Kconfig:176,353,421`, `K/drivers/dma-buf/Kconfig:68`, `A/work/vendor-out/.config:5472,5723,5820–5848`, `A/work/vendor-out/modules.order:27`. |
| `MSM_GLOBAL_SYNX`, `LEDS_QPNP_FLASH_V2`, `LEDS_QTI_FLASH`, `I2C_QCOM_CCI` | No additions to the pinned GKI configuration or Stage 1 payload. The vendor output selected Synx and QPNP flash as modules, while the E5D9 packed ramdisk excludes both and pinned GKI headers exclude those code paths. Camera sync has a native dma-fence path before its optional Synx registration. Spectra CCI belongs to `SPECTRA_SENSOR`. `K/drivers/media/platform/msm/synx/Kconfig:3`, `K/drivers/leds/Kconfig:289`, `A/work/vendor-out/.config:3078,3978,5222`, `C/Kbuild:213–244,268–276`, `C/drivers/cam_sync/cam_sync.c:1989–2007`. |

### Exact source changes for the camera external build

1. Keep the five selectors in `C/config/kona.mk:4–15`. Keep `CONFIG_SPECTRA_OPLUS`, `OPLUS_FEATURE_CAMERA_COMMON`, and other SoC feature flags off. Fix their unguarded TOF references in `C/drivers/camera_main.c:27–30,115–129` and `C/drivers/camera_main.h:31–54,113–129,166–174`:
   - Use `#ifdef CONFIG_SPECTRA_OPLUS` / `#endif` around the TOF headers, TOF forward declarations, TOF init/exit table entry and `&tof_pltf_driver,` match entry. The TOF object definitions are gated by exactly that variable in `C/Kbuild:246–266`. The present comments are inert.
   - Put the flash init/exit table entry and the `&cam_flash_i2c_driver,` match entry inside the same `#if IS_REACHABLE(CONFIG_LEDS_QPNP_FLASH_V2) || IS_REACHABLE(CONFIG_LEDS_QTI_FLASH)` guard already used for `&cam_flash_platform_driver,`. Group the corresponding flash declarations under that guard. The flash objects follow those Kbuild variables at `C/Kbuild:268–276`.
2. Immediately below the existing ICC object selection at `C/Kbuild:121–123`, add the following. The flag applies only to the Stage 1 Kona invocation, which uses the ICC code against the existing `CONFIG_INTERCONNECT=y` kernel core and external Qualcomm provider. Keep the native vendor-config branch available.

   ```make
   ifeq ($(CONFIG_ARCH_KONA):$(CAMERA_KONA_E5),y:1)
   ccflags-y += -DCAM_KONA_E5_ICC=1
   ifeq ($(filter y m,$(CONFIG_INTERCONNECT_QCOM)),)
   camera-y += drivers/cam_utils/cam_soc_icc.o
   endif
   endif
   ```

   Extend the condition in `C/drivers/cam_utils/cam_soc_bus.h:67–68` to `#if IS_REACHABLE(CONFIG_QCOM_BUS_SCALING) || \` followed by `IS_REACHABLE(CONFIG_INTERCONNECT_QCOM) || defined(CAM_KONA_E5_ICC)`. CPAS powers hardware and reads caps during bind, after default AHB and AXI votes. A build with the no-interconnect stubs can produce misleading success. The real 5.15 `icc_get`, `icc_put`, `icc_set_bw` and `icc_set_tag` are present in pinned GKI `Module.symvers:109,5792,6718,7483`. `C/drivers/cam_utils/cam_soc_icc.c:95–175`, `C/drivers/cam_cpas/cam_cpas_hw.c:3634–3685`.
3. Use the prepared pinned GKI output `/tmp/e5d9-v8-kernel-out` if its identity still matches `V/slice-combined-v2.18/build-machine.sh:6–10,17–26` and the selected E5D9 Image. Its release is `5.15.197-o-g5f6c469e916c-dirty`. The E5D9 vendor output supplies source/config evidence and peer symbols, but its release is `5.15.197-g8b939bbf6d30-dirty`. Existing E5 modules already include that vendor release. Require matching full vermagic for the **new** modules and validate all versions for the complete ramdisk. Use the strict E5 ABI gate and do not regenerate either kernel output. `A/run2/identity-candidate.txt:1`, both outputs' `include/config/kernel.release:1`, `A/verify.py:417–447`, `fx3_device_analysis/review-r47-qseecom-module-20261201/tools/offline-gate.py:195–255`. If the pinned output is missing or drifts, restore its matching prepared output and establish its Image/vmlinux provenance before building.
4. In a fresh Stage 1 working directory, copy the patched camera source to `$WORK/camera-kernel`. Build exactly by the following entry point. `$PEER_SYMVERS` is a space-separated list of absolute paths to the actual ramdisk providers' symvers. Seed it from `A/build-modules.sh:43–54`, then reconcile every retained module-owned export with the extracted E5D9 ramdisk ELF and the GKI export set. This catches e.g. the vendor peer file's Synx entry with no corresponding baseline ramdisk ELF. The actual ramdisk `qcom-scm.ko` supplies `qcom_scm_camera_protect_phy_lanes` and `qcom_scm_smmu_notify_secure_lut`, and `qcom_iommu_util.ko` supplies the camera fault API. `C/drivers/cam_utils/cam_compat.c:157–201,385–401`, `A/work/provider-peers.symvers:195,272`, `fx3_device_analysis/review-r47-qseecom-module-20261201/qcom-scm.Module.symvers:26,31,92`.

   ```bash
   set -euo pipefail
   ROOT=/home/bruce/kernel_build
   PLATFORM="$ROOT/oneplus11_a16/kernel_platform"
   KS="$PLATFORM/msm-kernel"
   OUT=/tmp/e5d9-v8-kernel-out
   CAM="$WORK/camera-kernel"
   export PATH="$PLATFORM/prebuilts/clang/host/linux-x86/clang-r450784e/bin:$PATH"
   export ARCH=arm64 LLVM=1 LLVM_IAS=1 CROSS_COMPILE=aarch64-linux-gnu-
   test "$(cat "$OUT/include/config/kernel.release")" = 5.15.197-o-g5f6c469e916c-dirty
   make -C "$CAM" cam_generated_h
   make -C "$OUT" -j12 M="$CAM" CAMERA_KERNEL_ROOT="$CAM" KERNEL_ROOT="$KS" \
     MODNAME=camera CONFIG_ARCH_KONA=y BOARD_PLATFORM=kona CAMERA_KONA_E5=1 \
     KBUILD_EXTRA_SYMBOLS="$PEER_SYMVERS" modules 2>&1 | tee "$WORK/camera-build.log"
   test -s "$CAM/camera.ko"
   test "$(wc -l < "$CAM/modules.order")" -eq 1
   rg -n '(^|/)camera\.ko$' "$CAM/modules.order"
   test "$(modinfo -F name "$CAM/camera.ko")" = camera
   test "$(modinfo -F vermagic "$CAM/camera.ko")" = \
     '5.15.197-o-g5f6c469e916c-dirty SMP preempt mod_unload modversions aarch64'
   modinfo -F depends "$CAM/camera.ko"
   modprobe --show-modversions "$CAM/camera.ko"
   ```

   `cam_generated_h` is a real prerequisite (`C/Makefile:9–21`, `C/drivers/camera_main.c:65–70`). Verify `camera.mod` or the link command contains `cam_soc_icc.o`. Kbuild records the `.ko` name in `modules.order` (`K/scripts/Makefile.build:464–476`). Strict MODPOST and the complete ramdisk ABI gate must pass without unresolved symbols.

### CAMCC companion build

The packed DTB has `/soc/qcom,camcc@ad00000` with `"qcom,camcc-kona-v2", "syscon"`. The emitted 5.15 module's only OF match is `"qcom,sm8250-camcc"`. Also, the 5.15 descriptor registers genpd for the same CAM GDSCs already served as regulators by E5D9. Retain those regulator phandles and assign each register one owner. This is why the Stage 1 CAMCC cannot be just the existing unmodified `.ko`. See `K/drivers/clk/qcom/camcc-sm8250.c:2541–2597,2712–2719,2738–2754`, `K/drivers/clk/qcom/gdsc-regulator.c:1170–1188`, and the packed readback in §3. The target default PLL2 settings and frequency tables for BPS, FD/ICP, IFE0/1, IFE Lite, JPEG and MCLK match the corresponding 4.19 Kona-v2 selections. `K/drivers/clk/qcom/camcc-sm8250.c:203,462,790,828,848,913,971,1065,1086`, `R/drivers/clk/qcom/camcc-kona.c:2716–2736,2787–2797`.

- In a staged copy of `K/drivers/clk/qcom/camcc-sm8250.c`, add an OF entry for `"qcom,camcc-kona-v2"` next to the existing match and a second mutable descriptor with the same `.config`, `.clks`, `.num_clks`, `.resets`, `.num_resets`, `.clk_regulators`, `.num_clk_regulators`. Omit `.gdscs` and `.num_gdscs` from that descriptor. Select it precisely for that compatible using `of_device_is_compatible(pdev->dev.of_node, "qcom,camcc-kona-v2")`; use the selected descriptor in `qcom_cc_map`, `qcom_cc_runtime_init`, `qcom_cc_really_probe`, and `qcom_cc_sync_state`. Keep the existing descriptor and match behavior for `qcom,sm8250-camcc`. Preserve CLK/GDSC behavior for every other controller in E5.
- Build the staged CAMCC file as `camcc-sm8250.ko` with the same `$OUT`, compiler and peer symvers. Staged `$WORK/camcc/Kbuild` contents are:

  ```make
  obj-m += camcc-sm8250.o
  ccflags-y += -I$(srctree)/drivers/clk/qcom
  ```

  ```bash
  make -C "$OUT" -j12 M="$WORK/camcc" \
    KBUILD_EXTRA_SYMBOLS="$PEER_SYMVERS" modules 2>&1 | tee "$WORK/camcc-build.log"
  test -s "$WORK/camcc/camcc-sm8250.ko"
  modinfo -F alias "$WORK/camcc/camcc-sm8250.ko" | grep -F qcom,camcc-kona-v2
  test "$(modinfo -F vermagic "$WORK/camcc/camcc-sm8250.ko")" = \
    "$(modinfo -F vermagic "$CAM/camera.ko")"
  ```

### Ramdisk delta

Preserve the 71 E5D9 members and their order. Append these two entries to `lib/modules/5.15/modules.load` after all verified external providers:

```text
camcc-sm8250.ko
camera.ko
```

Add the two ELFs at the same flattened path. For `modules.dep`, derive exactly one row per new module from `modinfo -F depends` plus the unique ownership of actual undefined symbols versus the pinned GKI and the packed ELF set. The CAMCC row must include `clk-qcom.ko`; for camera, expect `qcom-scm.ko` and `qcom_iommu_util.ko` among the direct owners if their calls survive the link. The exact camera row is build-derived. OF suppliers such as CAMCC, RPMh/regulators, TLMM, ICC and apps SMMU can have no imported symbol edge, so enforce their earlier order in `modules.load` independently. Merge the new aliases from `modinfo -F alias`. If strict checking proves a new required peer, add it before both consumers with its verified dependency closure. Keep all existing load entries, aliases and options as derived from the chosen baseline. Use the E5 repacker pattern at `V/slice-combined-v2/pack-combined.py:167–208,262–288`, and retain the bootconfig footer, header metadata and selected original Image. The `A` slice verifier encodes a different 71-member expectation and its evidence remains historical. `A/payload-readback.txt:3–14`.

## 3. PEDM00 minimum DT delta

### Packed-input readback

The raw E5D9 boot DTB hashes to `75cf7557c5bb300086b89aeb8c6ba3bd5acc67308302eaad2a93cd9fd812979c`. Applying stock `fx3_device_analysis/dtbo/dtbo.0` (`568bfdda1182c544dff3c6b3d5f1aeed0c75210b4c59b5435527c967792c1cf6`) succeeds and yields `1cfd6a2285abca4fab8052c3a6c01710ae35a9d213da2efb42286c0ba9d2b838` with the E5D9 `fdtoverlay`. Raw and effective line numbers in this section can be reproduced by unpacking the v2 boot DTB and using the exact invocation below. `A/payload-readback.txt:1–7`, `fx3_device_analysis/review-e5d9-audio-integration-v5-20261203/pack.py:391–408`, `fx3_device_analysis/dtbo/mkdtimg-dump.log:1–20`.

```bash
A="$ROOT/fx3_device_analysis/review-e5d9-display-apriv-bracket-20261203"
DTTOOLS="$A/work/vendor-out/scripts/dtc"
STOCK="$ROOT/fx3_device_analysis/dtbo/dtbo.0"
python3 - "$A/E5D9-kona-display-apriv-bracket.img" "$WORK/e5d9-base.dtb" <<'PY'
from pathlib import Path
from struct import unpack_from
import sys

blob = Path(sys.argv[1]).read_bytes()
def u32(offset):
    return unpack_from("<I", blob, offset)[0]
assert blob[:8] == b"ANDROID!" and u32(40) == 2
page = u32(36)
def pad(size):
    return (size + page - 1) // page * page
start = page + sum(pad(u32(i)) for i in (8, 16, 24, 1632))
Path(sys.argv[2]).write_bytes(blob[start:start + u32(1648)])
PY
"$DTTOOLS/fdtoverlay" -i "$WORK/e5d9-base.dtb" -o "$WORK/e5d9-effective.dtb" "$STOCK"
for tree in e5d9-base e5d9-effective; do
  "$DTTOOLS/dtc" -q -I dtb -O dts -o "$WORK/$tree.dts" "$WORK/$tree.dtb"
done
sha256sum "$STOCK" "$WORK/e5d9-base.dtb" "$WORK/e5d9-effective.dtb"
```

| Block | Already present and provenance | Stage 1 action |
|---|---|---|
| CRM and SYNC | Raw `/soc/qcom,cam-req-mgr` at `e5d9-base.dts:21493–21496`. No `qcom,cam-sync` in either packed view. 4.19 creates its sync platform device in C. `R/techpack/camera-oppo/drivers/cam_sync/cam_sync.c:1167–1190`. | Keep CRM. Add `qcom,cam-sync { compatible = "qcom,cam-sync"; status = "okay"; };` under `/soc`. `D/kona-camera.dtsi:3–12`, `C/drivers/cam_sync/cam_sync.c:2058–2096`. |
| CCI and six CSIPHY | Raw CCI paths `/soc/qcom,cci@ac4f000` and `@ac50000` at `e5d9-base.dts:21630,21720`; CSIPHY at `ac6a000`, `ac6c000`, `ac6e000`, `ac70000`, `ac72000`, `ac74000` at `21498–21628`. Stock sensor and peripheral fragments target the two CCI parents. `fx3_device_analysis/dtbo/dtbo.0.dts:12316–12750,16893,16912`. | Retain each node, its original named clocks/rails, pinctrl and CCI timing. Keep the CCI compatible exactly `"qcom,cci"` so generic OF population stops at those controllers and leaves the stock sensor/EEPROM/actuator/OIS children uninstantiated. Avoid adding the `"simple-bus"` fallback that appears in the newer generic template. `C/drivers/cam_sensor_module/cam_cci/cam_cci_dev.c:487–544,602–618`, `C/drivers/cam_sensor_module/cam_cci/cam_cci_soc.c:308–375`, `K/drivers/of/platform.c:24–29,390–404,496–506`, `D/kona-camera.dtsi:183–365`. |
| ISP/IFE | Raw ISP manager `qcom,cam-isp` has `arch-compat = "ife"`. Full CSID/IFE pairs are `qcom,csid0@acb5200` + `qcom,ife0@acb4000`, `qcom,csid1@acc4200` + `qcom,ife1@acc3000`. Lite pairs are `qcom,csid-lite0@acd9200` + `qcom,ife-lite0@acd9000`, `qcom,csid-lite1@acdb400` + `qcom,ife-lite1@acdb200`. `e5d9-base.dts:22491–22673`, `D/kona-camera.dtsi:1224–1527`. | Retain matches, indices and resources. ISP manager must acquire `ife` and `cam-secure` and receive the CPAS CDM handle (see next rows). `C/drivers/cam_isp/isp_hw_mgr/isp_hw/ife_csid_hw/cam_ife_csid_mod.c:110–114`, `C/drivers/cam_isp/isp_hw_mgr/isp_hw/vfe_hw/vfe17x/cam_vfe.c:47,83`, `C/drivers/cam_isp/isp_hw_mgr/cam_ife_hw_mgr.c:14814–14891,14945–14974`. |
| JPEG and FD | Raw `qcom,cam-jpeg` plus `qcom,jpegenc@ac53000` and `qcom,jpegdma@ac57000`. Raw `qcom,cam-fd` plus `qcom,fd@ac5f000` (`"qcom,fd600"`). `e5d9-base.dts:22746–22823`, `D/kona-camera.dtsi:1653–1742`. | Retain manager `compat-hw-name` and engine counts, MMIO/IRQ, supplies and CAMCC clocks. Bind against the `jpeg` and `fd` banks. `C/drivers/cam_jpeg/cam_jpeg_dev.c:154–210`, `C/drivers/cam_jpeg/jpeg_hw/cam_jpeg_hw_mgr.c:2267`, `C/drivers/cam_fd/cam_fd_dev.c:115–163`, `C/drivers/cam_fd/fd_hw_mgr/cam_fd_hw_mgr.c:2088`. |
| CPAS and CDM | Raw `qcom,cam-cpas@ac40000` has the legacy `qcom,msm-bus,*` contract. `qcom,cam-cdm-intf` and enabled `qcom,cpas-cdm0@ac4d000` are present. The two IFE-local CDM nodes are already disabled. `e5d9-base.dts:21957–22045,22425–22490`, `D/kona-camera.dtsi:538–623,1125–1221`. | Apply the ICC and GCC property updates below. Keep the CDM interface and update the one enabled CPAS CDM in place as shown below. Leave the two IFE-local CDMs disabled for this probe scope. `C/drivers/cam_cdm/cam_cdm_intf.c:122–165,705–738`, `C/drivers/cam_cdm/cam_cdm_hw_core.c:46–63,2338–2346`. |
| Camera SMMU | Raw `/soc/qcom,cam_smmu` and its IFE, JPEG, CPAS-CDM, secure, FD and ICP contexts already exist. They use old `label` strings and the parent lacks a generic bus compatible. Raw apps SMMU at `/soc/apps-smmu@15000000` has `#iommu-cells = <2>` and camera MNOC TBUs. `e5d9-base.dts:11491–11495,21810–21955,26846–26856`. | Add the camera bus and bank properties below. Keep verified PEDM00 SID/mask tuples, IOVA ranges and the apps SMMU/TBU tree. Require real device domains for active nonsecure banks and a secure handle. `D/kona-camera.dtsi:369–535`, `C/drivers/cam_smmu/cam_smmu_api.c:3812–3885,3914–3927,4007–4077,4248–4283,4674–4691`. |
| Board peripherals and ICP | Stock entry supplies five sensor nodes, OIS, EEPROMs, actuators, four flash endpoints, the fixed rails and `qcom,cam-res-mgr`. Legacy ICP/A5, IPE and BPS came from raw DTB. `fx3_device_analysis/dtbo/dtbo.0.dts:12233–12750`, `e5d9-base.dts:22675–22744`. | Leave stock board fragments intact. Sensors, including any IMX766 in the actual assembly, are unnecessary. Use no sensor DTS import or sensor probe request. Pinned GKI plus flash guards excludes stock flash endpoints from the aggregate. Let the existing resource manager bind without optional shared-GPIO tables. Disable ICP aggregate, legacy A5, IPE, BPS and the ICP SMMU/FW children in the raw candidate. A later ICP gate needs `num-icp`, ICP v1 compatible/version and firmware. `C/drivers/cam_sensor_module/cam_res_mgr/cam_res_mgr.c:891–928`, `C/drivers/cam_req_mgr/cam_req_mgr_dev.c:1092–1133`, `D/kona-camera.dtsi:417–486,1530–1651`. |

### DTS patch text

Add `D/config/kona.mk`, using the architecture-keyed assignment in `D/config/kalama.mk:1` and `D/config/waipio.mk:1–5`:

```make
dtbo-$(CONFIG_ARCH_KONA) := kona-pedm00-camera-stage1.dtbo
DTC_FLAGS_kona-pedm00-camera-stage1 += -@
```

Add `D/kona-pedm00-camera-stage1.dts` starting with the following. This is a build overlay applied by the E5 packer to the hash-pinned **raw** base. The installed PEDM00 DTBO remains the stock entry 0 and the bootloader applies it as usual. No extra bootloader matching metadata is needed for an offline overlay. Use the source includes shown here, following the wrapper syntax at `D/kalama-camera.dts:1–10`. Keep `D/kona-camera.dtsi` as the reference for the new contract. A wholesale include would introduce duplicate hardware nodes at differently named CDM/ICP paths and retain a legacy CPAS bus contract.

```dts
/dts-v1/;
/plugin/;

#include <dt-bindings/clock/qcom,gcc-sm8250.h>
#include <dt-bindings/clock/qcom,camcc-sm8250.h>
#include <dt-bindings/clock/qcom,rpmh.h>
#include <dt-bindings/interconnect/qcom,kona.h>

&{/soc} {
    qcom,cam-sync {
        compatible = "qcom,cam-sync";
        status = "okay";
    };

    qcom,cam_smmu {
        compatible = "qcom,msm-cam-smmu", "simple-bus";
        msm_cam_smmu_ife { cam-smmu-label = "ife"; };
        msm_cam_smmu_jpeg { cam-smmu-label = "jpeg"; };
        msm_cam_smmu_cpas_cdm { cam-smmu-label = "cpas-cdm"; };
        msm_cam_smmu_secure { cam-smmu-label = "cam-secure"; };
        msm_cam_smmu_fd { cam-smmu-label = "fd"; };
        msm_cam_smmu_icp { status = "disabled"; };
        msm_cam_icp_fw { status = "disabled"; };
    };

    qcom,cam-icp { status = "disabled"; };
    qcom,a5@ac00000 { status = "disabled"; };
    qcom,ipe0 { status = "disabled"; };
    qcom,bps { status = "disabled"; };

    qcom,cpas-cdm0@ac4d000 {
        compatible = "qcom,cam-cpas-cdm1_2";
        cdm-client-names = "ife2", "ife3", "ife4", "ife5", "ife6", "dualife";
    };
};

&clock_camcc {
    clock-names = "iface", "bi_tcxo", "bi_tcxo_ao", "sleep_clk";
    clocks = <&clock_gcc GCC_CAMERA_AHB_CLK>,
             <&clock_rpmh RPMH_CXO_CLK>,
             <&clock_rpmh RPMH_CXO_CLK_A>,
             <&sleep_clk>;
};

&titan_top_gdsc { clocks = <&clock_gcc GCC_CAMERA_AHB_CLK>; };
&ife_0_gdsc { clocks = <&clock_gcc GCC_CAMERA_AHB_CLK>; };
&ife_1_gdsc { clocks = <&clock_gcc GCC_CAMERA_AHB_CLK>; };
```

The raw camera clock provider currently has the stock `cfg_ahb_clk` tuple and 4.19 GCC ID. The active 5.15 `clk-qcom.ko` contains the `iface` path. Confirm phandle paths from `e5d9-base.dts:26401–26447`, and confirm the first CPAS clock IDs and three active CAM GDSC AHB IDs. 4.19 AHB/HF/SF IDs are 11/12/13. 5.15 IDs are 10/11/12. Preserve all non-camera consumers. Verify the CAMCC indices on the retained core consumers using both headers and the provider's indexed array before packaging. `e5d9-base.dts:3118–3129,3292–3322,3357–3372,21957–21975`, `R/include/dt-bindings/clock/qcom,gcc-kona.h:23–25`, `K/include/dt-bindings/clock/qcom,gcc-sm8250.h:24–26`, `K/include/dt-bindings/clock/qcom,camcc-sm8250.h:10–120`, `K/drivers/clk/qcom/common.c:489–525`, `K/drivers/clk/qcom/camcc-sm8250.c:2599–2709`.

Add the following CPAS fragment. It translates the raw DTB's AHB client `AMPSS_M0 → CAMERA_CFG` and the three level-3 MNOC paths to the E5 Kona provider IDs. The packed providers have no exported DT symbols. Use their pinned raw phandles `0x66a` (GEM NoC at `9100000`), `0x667` (config NoC at `1500000`), `0x66c` (MMSS NoC at `1740000`) and `0x66b` (memory at `interconnect@2`). Enforce the raw SHA and dereference each handle in packaged readback. Keep all other CPAS graph edges and the eight AB/IB vote value pairs. Use one HLOS path per port. The old `qcom,msm-bus,*` properties can remain in the raw tree because the presence of `interconnects` selects the 5.15 parser. See `C/drivers/cam_cpas/cam_cpas_soc.c:193–270,354–486,994–1104`, `K/include/dt-bindings/interconnect/qcom,kona.h:9–24,68–73`, `K/drivers/interconnect/qcom/kona.c:515–523,753–803,2404,2499,2568,2697–2699`, `R/include/dt-bindings/msm/msm-bus-ids.h:114,251,284–285,390,467`, and `e5d9-base.dts:17190–17248,21957–22042`.

```dts
&{/soc/qcom,cam-cpas@ac40000} {
    interconnect-names = "cam_ahb";
    interconnects = <0x66a MASTER_APPSS_PROC 0x667 SLAVE_CAMERA_CFG>;
    cam-ahb-num-cases = <8>;
    cam-ahb-bw-KBps = <0 0 0 76800 0 76800 0 150000
                      0 150000 0 300000 0 300000 0 300000>;
    clocks = <&clock_gcc GCC_CAMERA_AHB_CLK>,
             <&clock_gcc GCC_CAMERA_HF_AXI_CLK>,
             <&clock_gcc GCC_CAMERA_SF_AXI_CLK>,
             <&clock_camcc CAM_CC_SLOW_AHB_CLK_SRC>,
             <&clock_camcc CAM_CC_CPAS_AHB_CLK>,
             <&clock_camcc CAM_CC_CORE_AHB_CLK>,
             <&clock_camcc CAM_CC_CAMNOC_AXI_CLK_SRC>,
             <&clock_camcc CAM_CC_CAMNOC_AXI_CLK>;
};

&{/soc/qcom,cam-cpas@ac40000/camera-bus-nodes/level3-nodes/level3-rt0-rd-wr-sum/qcom,axi-port-mnoc} {
    interconnect-names = "cam_hf_0_mnoc";
    interconnects = <0x66c MASTER_CAMNOC_HF 0x66b SLAVE_EBI1>;
};

&{/soc/qcom,cam-cpas@ac40000/camera-bus-nodes/level3-nodes/level3-nrt0-rd-wr-sum/qcom,axi-port-mnoc} {
    interconnect-names = "cam_sf_0_mnoc";
    interconnects = <0x66c MASTER_CAMNOC_SF 0x66b SLAVE_EBI1>;
};

&{/soc/qcom,cam-cpas@ac40000/camera-bus-nodes/level3-nodes/level3-nrt1-rd-wr-sum/qcom,axi-port-mnoc} {
    interconnect-names = "cam_sf_icp_mnoc";
    interconnects = <0x66c MASTER_CAMNOC_ICP 0x66b SLAVE_EBI1>;
};
```

The CPAS management tree retains its ICP traffic path declaration even with the ICP devices disabled. The CPAS parser visits all three paths before binding. Retain camera IRQs and memory regions, and keep `qcom,secure-cb` with no `iommus` on the secure bank. This bank is required for the IFE bind even when no secure stream is requested. No changes to the stock overlay, SMMU provider, TBU, DMA window sizes or secure policy are necessary for this proposed initial contract. `C/drivers/cam_cpas/cam_cpas_soc.c:354–487`, `C/drivers/cam_smmu/cam_smmu_api.c:4007–4025,4279–4284`, `C/drivers/cam_isp/isp_hw_mgr/cam_ife_hw_mgr.c:14945–14957`.

### Compile and merge gate

```bash
DT_SRC="$ROOT/oneplus11_a16/vendor/qcom/proprietary/camera-devicetree"
DT="$WORK/camera-devicetree"
mkdir -p "$DT/config"
cp "$DT_SRC"/Kbuild "$DT/"
cp "$DT_SRC"/config/kona.mk "$DT/config/"
cp "$DT_SRC"/kona-pedm00-camera-stage1.dts "$DT/"
make -C "$OUT" M="$DT" dtbs DTC="$DTTOOLS/dtc" KBUILD_EXTMOD_DTS=. \
  CAMERA_DEVICETREE_ROOT="$DT" MSM_ARCH=kona CONFIG_ARCH_KONA=y MODNAME=camera-devicetree
DTBO="$DT/kona-pedm00-camera-stage1.dtbo"
test -s "$DTBO"
"$DTTOOLS/fdtoverlay" -i "$WORK/e5d9-base.dtb" -o "$WORK/stage1-base.dtb" "$DTBO"
"$DTTOOLS/fdtoverlay" -i "$WORK/stage1-base.dtb" -o "$WORK/stage1-effective.dtb" "$STOCK"
"$DTTOOLS/dtc" -q -I dtb -O dts -o "$WORK/stage1-effective.dts" "$WORK/stage1-effective.dtb"
```

Fail if the stock merge fails or if it overwrites a Stage 1 property. Compare structures by absolute node path and dereferenced phandle, avoiding raw phandle renumbering as a false delta. Require both merges to resolve all symbolic fixups and each live clock/supply/ICC/IOMMU reference to name the specified provider and cell count. Specifically check one manager, one SYNC, two CCI controllers with `"qcom,cci"` and unchanged stock children, one clock provider at `ad00000`, one CPAS/CDM registration tree, exactly five enabled camera context-bank children, and the preserved display/USB/audio/storage and reserved-memory properties. The mechanism is `D/Kbuild:1–18`, `D/Makefile:5–14`, `K/Makefile:1293–1310`, `K/scripts/Makefile.lib:222–228,318–321,341–352`. The actual checked overlay and module bytes are implementation outputs.

## 4. Verification on a booted candidate

Run after the coordinator approves the package and one reviewed run under `fx3_device_analysis/DEVICE_AUTHORIZATION.md`. Use the confirmed USB serial, capture boot ID, release, model, build and slot, and preserve the first capture. This is read-only acceptance. The commands assume the established E5 root shell is available via `su -c`. No camera app, manual module load or device reset is needed.

```bash
adb devices -l
# Set SERIAL to the approved PEDM00 USB serial and CAP to a new capture directory.
adb -s "$SERIAL" shell 'uname -r; cat /proc/sys/kernel/random/boot_id; getprop ro.product.model; getprop ro.build.fingerprint; getprop ro.boot.slot_suffix; getprop ro.boot.dtbo_idx; getprop sys.boot_completed' > "$CAP/identity.txt"
adb -s "$SERIAL" shell 'su -c dmesg' > "$CAP/dmesg.txt"
adb -s "$SERIAL" shell 'cat /proc/modules' > "$CAP/modules.txt"
adb -s "$SERIAL" shell '
  for f in /sys/class/video4linux/*/name /sys/class/media/*/model /sys/bus/media/devices/*/model; do
    [ -r "$f" ] || continue
    node=${f%/*}; node=${node##*/}
    [ -c "/dev/$node" ] && kind=char || kind=missing
    printf "%s %s %s\n" "/dev/$node" "$kind" "$(cat "$f")"
  done
' > "$CAP/media.txt"
adb -s "$SERIAL" shell 'su -c "ls -R /sys/kernel/debug/camera; ls /sys/kernel/debug/device_component; cat /sys/kernel/debug/device_component/*cam-req-mgr*; cat /sys/kernel/debug/devices_deferred"' > "$CAP/camera-debug.txt"
adb -s "$SERIAL" shell '
  for node in /sys/bus/platform/devices/*; do
    [ -r "$node/of_node/compatible" ] || continue
    compat=$(tr "\000" " " < "$node/of_node/compatible")
    case "$compat" in
      *cam-*|*cam_smmu*|*cam_jpeg*|*qcom,cci*|*csiphy*|*csid*|*vfe*|*fd600*|*camcc-kona*)
        printf "%s %s %s\n" "${node##*/}" "$compat" "$(readlink "$node/driver")";;
    esac
  done
' > "$CAP/platform.txt"
rg -n '^(camera|camcc_sm8250) ' "$CAP/modules.txt"
rg -n 'Registered CAM CC clocks|Camera-Banner:|bound .*[(]ops |All components bound successfully, Spectra camera driver initialized' "$CAP/dmesg.txt"
rg -ni 'failed to bind|master bind failed|Error in binding all components|Unknown symbol|disagrees about version|Failed in soc_enable_resources|Failed in AHB vote|failed to setup cb|Error: create domain Failed|iommu.*fault|unhandled context fault' "$CAP/dmesg.txt"
```

- The success lines precede a stable listing of both video nodes and both media models in §1. Media sysfs exports `model` on the registered media device. Check `cam-isp`, `cam-jpeg`, `cam-fd`, and six CSIPHY subdevice character nodes. The platform listing and CRM's component table must show both CCI controllers, the CSID/VFE pairs, all active SMMU children, CPAS/CDM, JPEG engines and FD hardware. Inspect the full log around any grep match because other subsystems also use the component framework and SMMU. `K/drivers/media/mc/mc-device.c:559–590`, `K/drivers/base/component.c:88–128,585–609`.
- Expected debugfs entries on the existing debugfs mount are `camera/sync/trigger_cb_without_switch`, `camera/smmu/cb_dump_enable`, `camera/cci/en_dump_cci0`, `camera/cci/en_dump_cci1`, and `camera/{cpas,ife,jpeg}`. CRM's `device_component/<CRM-device>` table should report `bound` for the master and its expected components, and the CRM platform device should have the `debug_node` sysfs attribute. A missing mount or privilege is an evidence collection issue. The module creates the top-level debugfs directory at init, so the directory alone has limited value. `C/drivers/cam_utils/cam_debug_util.c:32–52`, `C/drivers/cam_sync/cam_sync.c:1808–1826`, `C/drivers/cam_smmu/cam_smmu_api.c:4518–4535`, `C/drivers/cam_sensor_module/cam_cci/cam_cci_dev.c:431–455`, `C/drivers/cam_cpas/cam_cpas_hw.c:3393`, `C/drivers/cam_isp/isp_hw_mgr/cam_ife_hw_mgr.c:14536`, `C/drivers/cam_jpeg/jpeg_hw/cam_jpeg_hw_mgr.c:2193`, `C/drivers/cam_req_mgr/cam_req_mgr_dev.c:48–49,1034–1043`.
- Order to verify is base regulators/RPMh, GCC, ICC and apps SMMU ready before camera consumers use them. CAMCC must register before CPAS first uses its clocks. Module registration starts with CRM, followed by SYNC, SMMU, CPAS and CDM drivers. CRM aggregate bind creates its own video/media nodes, then binds SYNC, SMMU, CPAS, CDM, CSID/VFE/ISP, resource manager/CCI/CSIPHY, JPEG and FD according to the driver list. Deferred probes can change registration timestamps. Require final bound state and absence of persistent deferral or camera faults. `C/drivers/camera_main.c:88–130,155–168,191–231`, `C/drivers/camera_main.h:90–152`, `C/drivers/cam_utils/cam_compat.c:323–355`, `C/drivers/cam_req_mgr/cam_req_mgr_dev.c:976–1043`.
- **Cheapest negative check**, on a confirmed responsive candidate after boot settles:

  ```bash
  adb -s "$SERIAL" shell 'grep -l -x cam-req-mgr /sys/class/video4linux/video*/name 2>/dev/null'
  ```

  A successful result returns a sysfs path. Zero matches proves the required CRM video registration is absent from that boot. Check the boot identity and ADB transport separately before interpreting nonzero status. A match is one prerequisite and still requires the positive checks above.

## 5. Risks and dependency order

| Rank | Stage 1 risk and disposition |
|---|---|
| 1 | **Clock and CPAS electrical dependencies.** Confirmed CAMCC OF mismatch, 4.19 GCC clock IDs, duplicated GDSC ownership if both descriptors are activated, and legacy CPAS bus properties. The current 5.15 CPAS bind registers and votes AHB/AXI before a hardware read. Validate the actual ICC endpoint paths and clock/rail ownership on the merged tree and require the provider and bind logs on boot. Any clock fault, real regulator failure or vote failure blocks acceptance. `K/drivers/clk/qcom/camcc-sm8250.c:2541–2597,2738–2794`, `C/drivers/cam_cpas/cam_cpas_hw.c:3634–3688`. |
| 2 | **External-module API and export closure.** Confirmed unguarded TOF and Pinned-GKI flash references, mixed provider set, and the missing camera module invocation. Remaining compile or CRC failures are open until strict MODPOST against the frozen GKI and actual provider ELFs. Main suspects include V4L2 subdev/media registration, protected KMI/GPL exports, SCM and Qualcomm IOMMU utility symbols, and compatible structure layouts across the provider boundary. This tree already includes 5.15 dma-buf vmap and component compatibility code. Prefer specific fixes to those interfaces. A 4.19 techpack import would introduce additional APIs and is outside Stage 1. `C/drivers/cam_utils/cam_compat.c:293–355,385–401,430–475`, `K/drivers/media/v4l2-core/v4l2-device.c:259`, `K/kernel/module.c:2260,3957`, `R/techpack/camera-oppo/Makefile:1–19`. |
| 3 | **IOMMU CB discovery and domains.** Confirmed old CB label and OF bus contract. Runtime viability of the preserved SID/mask tuples, real DMA domains and secure handle remains open. An absent CB can stall the aggregate or leave ISP/JPEG/FD unbound. Preserve the secure CB and native error returns. Record `devices_deferred`, full SMMU logs and the component table at the first failure. Avoid broad SID, IOVA or SMMU-provider changes. `C/drivers/cam_smmu/cam_smmu_api.c:3812–3885,4239–4319`, `C/drivers/cam_isp/isp_hw_mgr/cam_ife_hw_mgr.c:14945–14974`. |
| 4 | **dma-buf versus ION.** Compile-time buffer exports must link. CRM initializes its buffer manager at video open, and camera heap resolution and sensor allocations are later operations. A root sysfs and device-node check exercises the required bind without requiring an ION compatibility path. Record any autonomous userspace opens/faults seen in the boot evidence without exercising allocation or capture as a gate. `C/drivers/cam_req_mgr/cam_req_mgr_dev.c:153–169,976–1036`, `C/drivers/cam_req_mgr/cam_mem_mgr.c:206–250,589–655`, `C/drivers/cam_utils/cam_compat.c:444–466`. |
| 5 | **Firmware/CamX ABI.** A5/ICP firmware boot, Oplus OIS firmware, sensor identification and closed CamX packet/UAPI handshake apply after Stage 1. Kernel and userspace can disagree on structs despite matching legacy opcode values. Capture any provider abort as adjacent evidence. It has no Stage 1 pass condition. `D/kona-camera.dtsi:1530–1583`, `C/include/uapi/camera/media/cam_req_mgr.h:331ff`, `CAMERA-PORT-PLAN.md:269–296`, `CAMERA-TRIAGE.md:7–15,31–38`. |

Order the milestones as strict module builds and DTBO compile/merge in parallel, then packaged ABI/readback, then one authorized run. On a failed authorized run preserve the evidence, classify the **first** failed provider or component, and return it to the owning implementer. Respect the project's STOP disposition before any further run. A green offline build and matching artifact hashes establish readiness for review, while the live component table and nodes establish acceptance.

## 6. Execution split

**Heavy integration engineer.** Own `C/Kbuild`, `C/drivers/camera_main.{c,h}`, `C/drivers/cam_utils/cam_soc_bus.h`, and the staged (or narrowly patched source of) `K/drivers/clk/qcom/camcc-sm8250.c`. Own `fx3_device_analysis/review-camera-20261204/stage1/build-modules.sh` plus the staged CAMCC Kbuild and ABI manifest. First deliver a green `camera.ko` using §2, including strict MODPOST, exact new vermagic, ELF imports/versions and confirmation of the ICC object and absence of optional TOF/flash/Synx imports. Then deliver a green `camcc-sm8250.ko` with the Kona-v2 alias, matching ABI, and reviewed single GDSC owner. Include the provider symvers provenance and dependency map. Do not edit DT sources, the package script, global kernel configs, UAPI, graphics/audio, stock vendor, or the Image. Escalate a genuinely missing required provider export with its symbol and on-image owner.

**Mechanical/file-scoped engineer.** Own `D/config/kona.mk`, `D/kona-pedm00-camera-stage1.dts`, and `fx3_device_analysis/review-camera-20261204/stage1/pack.py` and `verify.py`. First deliver a green `dtbs` build and successful raw plus stock merge using §3. Record path/property/handle diffs including unchanged stock board subtrees and CAM GDSC ownership. This gate uses only the existing baseline while the module build runs. After receipt of the two verified ELFs and provider map, integrate them using §2, and repack with the raw Stage 1 DTB. Re-extract the final image, verify both module hashes, exact new load order, bootconfig/header, original Image SHA and baseline ramdisk members. Re-run §3's stock merge against the DTB extracted from this final image. Run the existing full ABI/closure gate as follows:

```bash
python3 -B "$ROOT/fx3_device_analysis/review-r47-qseecom-module-20261201/tools/offline-gate.py" \
  "$OUT/vmlinux" "$OUT/modules.builtin" "$WORK/boot.img" | tee "$WORK/offline-gate.log"
rg -n 'GATE4 .*crc_mismatch=0 unresolved=0|GATE5 unresolved_undefined=0 provider_not_in_dep_closure=0 load_order_errors=0|^RESULT PASS$' "$WORK/offline-gate.log"
```

Require all three expected lines and the exact final member count (73 when no additional provider is needed). Do not edit driver C, shared generic DTS, existing E5 baselines, stock DTBO, bootloader configuration, or device partitions. Hand the coordinator the image hash, manifest, readback and both green build logs for the single authorized §4 run.
