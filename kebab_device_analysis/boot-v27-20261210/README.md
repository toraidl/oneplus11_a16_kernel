# boot-kebab-v27 — `/soc/dma_dev` fastmap/SMMU fix + base camera DT alignment

> **On-device result (2026-12-10)**: the SMMU fix is VERIFIED on hardware — see
> `ONDEVICE-20261210.md`. USB and display turned out to be independent defects
> (no `msm-dwc3`/PHY probe; composer/SF zombies), not SMMU symptoms.

## Evidence Chain from `v26-pure` Live Runs (`bootcount=5, 6`)

- **Run 1 (`v26_pure_timeline.txt`, `0.000s..48.491s`)**:
  - `FX3VINTF: DSDS manifest symlinks created` (`0.005s`) → `servicemanager: Successfully processed VINTF information` (`4.844s`).
  - `keystore2` registered (`5.145s`), `keymaster@4.1` completed listener response SCM (`5.198s`, zero `SIGABRT`), `/data` FBE decrypted and mounted (`5.621s`), APEX + `art_boot` + `odsign` + `ksud post-fs-data` passed (`29.97s..31.00s`).
  - `init` spent `24.3s` × 2 verifying 3.16 GB `/data/reserve/reserve.img` via `sha1-generic` (`init.target.rc:128, 157`).
- **Run 2 (`v26_pure_run2_timeline.txt`, `263.614s..319.911s`)**:
  - Past `post-fs-data`, Android core services started, but three failures fired simultaneously:
    1. `vendor.qti.hardware.display.composer` SIGSEGV loop → `init` killed/restarted `surfaceflinger` + `zygote` 24 times;
    2. `adbd` + `functionfs` came up, but writing `a600000.dwc3` to `/config/usb_gadget/g1/UDC` failed 53 times with `UDC core: couldn't find an available UDC or it's busy: -19`;
    3. `adsprpcd` flooded 3,650× `session_alloc ... cb=0 enabled=0`.
- **Single Root Cause (VERIFIED in `arm-smmu.c:4086` + full-tree DTB diff)**:
  - `15000000.apps-smmu` and `3da0000.kgsl-smmu` deferred permanently (`probe_exit_fastmap_defer ret=-517`) because `qcom_dma_iommu_is_ready()` stayed false.
  - `dt_migrate.py` R08 created `/soc/dma_dev` with `compatible = "qcom,msm-dma-dev"` and no `memory-region`, whereas 5.15 `qcom-dma-iommu-generic.c:791` matches `"qcom,iommu-dma"` with `memory-region = <&linux_cma>`.

## Full-Tree `compatible` Diff Audit & Changes (`kernel_sm8250_5.15@a18b904b8`)

| Node | Audit Verdict | Action in `dt_migrate.py` |
|---|---|---|
| `/soc/dma_dev` | **P0 Blocker** (`qcom-dma-iommu-generic.c` requires `"qcom,iommu-dma"` + `linux,cma`) | Set `compatible = "qcom,iommu-dma"`, `memory-region = <0x624>` (`/reserved-memory/linux,cma`) + build gate |
| `/soc/qcom,cam_smmu` | **Safe 5.15 camera contract** (needed for child CB enumeration) | Set `compatible = "qcom,msm-cam-smmu\0simple-bus"` + build gate |
| `/soc/qcom,a5@ac00000` | **Safe 5.15 camera contract** (`cam_icp_v1_dev.c:252`) | Set `compatible = "qcom,cam-icp_v1"`, `reg-names`, `interrupt-names`, `icp-version = <0x100>`, `qos-val = <0xa0a>` + build gate |
| `/soc/qcom,cpu-*-bwmon@*` | **Do NOT flip compatible alone** (`bwmon.c:1898-1915` requires `qcom,target-dev` -> `qcom,dcvs-hw` with `qcom,dcvs-hw-type` & `qcom,bus-width`; 8T still points to 4.19 `qcom,devbw`) | Intentionally preserved until full `qcom,dcvs` + freq-table migration |
| `/soc/qcom,qupv3_*_geni_se` | **Keep `"qcom,geni-se-qup"`** (matches 5.15 `qcom-geni-se.c:909`) | Preserved |

## Built Artifact (Not Yet Flashed)

- Image: `/home/bruce/kernel_sm8250_5.15/out/kebab/boot-kebab-v27-pure.img`
- SHA-256: `398132f32e6eeb1efcf4978977213b20d504e636aa338a176342aa8ed2df3ec2`
- Size: `86,073,344` B (`14.59 MB` headroom under 96 MiB cap)
- Mode / Init: `Enforcing` (`fx3sel.permissive=0`), pure stock `/init` (`2,259,624` B), `fx3.odm_manifest_dsds=1`
- Embedded DTB: `kona-5.15-kebab.dtb` SHA-256 `444b969a609d8e9118a70b8ced7f5d5ca449e5377f5e4362a0e66905f7b3c6c2` (`527,848` B; `fdtoverlay` PASS `823,263` B; Find X3 regression `fdtoverlay` PASS `1,144,929` B; embedded DTB re-checked through `gate_migrated_dt()` PASS)

## Independent Offline Re-Verification (2026-12-10 12:52 CST)

Re-run in a fresh session, without trusting the build-time report:

| Check | Command | Result |
|---|---|---|
| 8T DTB reproducibility | `OPLUS_TARGET=kebab ./build.sh dt-migrate` | PASS — `444b969a…` (`527,848` B) unchanged, `fdtoverlay` PASS, merged `823,263` B |
| Find X3 regression DTB | `dt_migrate.py --in-dtb fx3 boot-dtb-split/dtb.0 --stock-dtbo dtbo.0` | PASS — `bdaeac6f…` (`536,413` B), merged `1,144,929` B = `13fd9a5f…`, identical to the build-time artifact |
| Packed DTB vs source DTB | unpack Boot v2 `dtb` section | `444b969a…` (`527,848` B) — same bytes as `out/kebab/dtb/kona-5.15-kebab.dtb` |
| `/soc/dma_dev` in the packed DTB | `dtc -I dtb -O dts` of the image's DTB | `compatible = "qcom,iommu-dma";` + `memory-region = <0x624>;` |
| `/reserved-memory/linux,cma` | same | `phandle = <0x624>;` `size = <0x00 0x2000000>` (32 MiB), `linux,cma-default;` |
| Camera base nodes | same | `/soc/qcom,cam_smmu` = `"qcom,msm-cam-smmu", "simple-bus"`; `/soc/qcom,a5@ac00000` = `"qcom,cam-icp_v1"` + `icp_qcom`/`icp_sierra`/`icp_csr` reg-names |
| `/init` integrity | ramdisk cpio vs `stock/kebab/ramdisk.stock` | byte-identical, SHA-256 `2f4405f0d58d730622d18c431b924bb487f5978d6e597725ab5edad8bf374ff9` (`2,259,624` B) |
| Module graph | cpio `lib/modules/5.15/{modules.load,modules.dep}` vs `.ko` entries | 137 `.ko`; `modules.load` 136 entries, `modules.dep` 136 targets, 223 dep refs — 0 missing; every loaded module's dependencies are also in `modules.load` |
| Overridden module | cpio `lib/modules/5.15/oplus_kmsg_wb.ko` | SHA-256 `439134d90c3be2128d790cf06b9b66499d773aa3da880665a9093fc5f364dc06` |
| Image hash | `sha256sum out/kebab/boot-kebab-v27-pure.img` | `398132f32e6eeb1efcf4978977213b20d504e636aa338a176342aa8ed2df3ec2`, `86,073,344` B — matches `boot-kebab-v27-pure.validation.json` |

## On-Device Acceptance Gates (v27)

1. `apps-smmu` binds: `dmesg` shows no `SMMU-PROBE-BREADCRUMB ... probe_exit_fastmap_defer ret=-517`; expect `15000000.apps-smmu` + `3da0000.kgsl-smmu` probe success and `qcom_dma_iommu` bound on `/soc/dma_dev`.
2. USB: `/config/usb_gadget/g1/UDC` write of `a600000.dwc3` succeeds (no `-19 -ENODEV`), host `adb devices` shows `device`, `adb shell uname -r` = `5.15.197-…`.
3. Display: `vendor.qti.hardware.display.composer` stops the SIGSEGV/restart loop; `surfaceflinger`/`zygote` stay up and the launcher draws.
4. ADSP: `adsprpcd` stops the `session_alloc … cb=0 enabled=0` storm (FastRPC gets a real SMMU context bank).
5. GPU: `kgsl-3d0` probes without SMMU deferral (KGSL SMMU attached).
