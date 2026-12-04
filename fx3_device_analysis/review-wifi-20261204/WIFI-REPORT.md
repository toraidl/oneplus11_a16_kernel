# PEDM00 WLAN Bring-up — Blocked

**Status (offline review, 2026-12-05):** chipset identification is complete, but no target-compatible WLAN modules or new `boot.img` could be produced. The pinned kernel output lacks required wireless kernel support and the available WLAN sources do not compile against its APIs. `ko/` is intentionally empty; no placeholder CPIO changes or load-order rows were staged.

## PEDM00 WLAN identification

The WLAN chipset and platform driver are **Qualcomm QCA6390** and **CNSS2**:

- The unpacked PEDM00 base DTB at `fx3_device_analysis/boot-unpack/boot-dtb.dts` has `/soc/qcom,cnss-qca6390@b0000000` with `compatible = "qcom,cnss-qca6390"`, PCIe-related registers, WLAN enable GPIO, MHI channels, and power rails.
- Stock `fx3_device_analysis/dtbo/dtbo.0.dts`, fragment 67, adds `bt_qca6390` with `compatible = "qca,qca6390"`. The DTBO is corroborating Bluetooth/QCA evidence; the WLAN CNSS node is in the base DTB, not that overlay.
- Existing PEDM00 capture `fx3_device_analysis/e4f-e5c-run-20261201T182642Z/post-parse/reserve5-records.jsonl` records init invoking `modprobe ... qca_cld3_qca6390 qca_cld3_qca6490` and writing `fs_ready` to the `b0000000.qcom,cnss-qca6390` node. This confirms the vendor load path probes both available variants while the active DT node identifies QCA6390.
- The available `oneplus11_a16/vendor/qcom/opensource/wlan/qcacld-3.0/configs/qca6390_defconfig` selects `CONFIG_CNSS_QCA6390 := y` and `CONFIG_LITHIUM := y`. That is the QCA6390/Lithium qcacld profile. The requested module output name is `qca_cld3_wlan.ko`; the stock init capture instead names vendor prebuilts `qca_cld3_qca6390` and `qca_cld3_qca6490`.

## Firmware requests

For QCA6390 with device major version 2 or later, `platform/cnss2/pci.c` selects **`amss20.bin`** as the WLAN firmware. The same source requests **`m3.bin`** and **`aux_ucode.elf`** for the M3 and AUX images. The firmware path helper prepends `qca6390/` only when the WLAN DT node has one of `qcom,converged-dt`, `qcom,same-dt-multi-dev`, or `qcom,multi-wlan-exchg`. None of those properties appears on the PEDM00 base node or in the stock DTBO, so the available static DT evidence resolves these requests to the bare names (no `qca6390/` prefix).

CNSS QMI selects board data by hardware/board and regional identifiers. Source names include ELF `bdwlan.elf`, `bdwlan.eNN` or `bdwlan<hi>.e<lo>`, binary `bdwlan.bin`, `bdwlan.bNN` or `bdwlan<hi>.b<lo>`, and `bdwlang*` GF variants; it also requests `regdb.bin` and `hds.bin` for their corresponding BDF types. The exact selected BDF filename cannot be determined from the supplied static files because the relevant modem firmware partition contents and runtime board/regulatory identifiers are not in this offline input set. No firmware was bundled, as required.

The local extracted PEDM00 modem firmware payload was not available for file-by-file confirmation. The source-level basenames above are established; the files' presence on the eventual booted device remains unverified.

## SM8250 native-kernel cross-check

The requested native-kernel comparison supports the same chipset family and explains why that product's WLAN stack is not a direct module recipe for this target:

- `/home/bruce/android_kernel_oneplus_sm8250/arch/arm64/boot/dts/vendor/20061/kona.dtsi` contains a `qcom,cnss-qca6390@b0000000` WLAN node.
- `kona-perf_defconfig` enables `CFG80211`, `MHI_BUS`, `CNSS2`, `CNSS2_QMI`, `CNSS_GENL`, and `QCA_CLD_WLAN`; the WLAN profile is `qca6390`. These entries are built-in (`=y`) in that product configuration.
- This is corroborating SM8250 product evidence, not an ABI source for the pinned 5.15.197 output. It cannot supply modules with the target vermagic or export table.

## Build attempt and hard blockers

Pinned target: `/tmp/e5d9-v8-kernel-out`, release `5.15.197-o-g5f6c469e916c-dirty`, required vermagic `5.15.197-o-g5f6c469e916c-dirty SMP preempt mod_unload modversions aarch64`.

The target was not modified. The `.config` is byte-identical to the Stage6 pinned config, and `verify.sh` checks the release, `vmlinux`, `Module.symvers`, and config pins.

Builds ran only from `work/wlan-src`, a scratch copy of the WLAN source. Initial builds stopped on private vendor headers. Retrying with the kernel vendor include directories got past those missing headers and exposed API incompatibilities:

- **qcacld-3.0:** `cfg80211_ch_switch_notify()` argument count differs; the target `wireless_dev` lacks the source-expected `chandef` member; and qcacld's cfg80211 operation callbacks have incompatible signatures. See `logs/qcacld-build-with-vendor-headers.log`.
- **CNSS2/platform:** target headers do not provide the source-expected Qualcomm PCIe calls/enums, `mhi_controller_config.bhie_offset`, OPlus engineering-version symbols, or `cnss_plat_data.qmp`; the attempted `pci_qcom.c` path also redefines PCIe helper functions. See `logs/platform-build-with-vendor-headers.log`.
- **Pinned kernel configuration:** `CONFIG_CFG80211`, `CONFIG_QRTR`, and `CONFIG_MHI_BUS` are unset. `Module.symvers` has no cfg80211 rows. In particular, the pinned Image has no cfg80211 export set for an external qcacld module to resolve against. Enabling this in a scratch build would not add those symbols to the already-pinned Image and would violate the no-Image-rebuild boundary.
- The Stage6 base CPIO contains 125 modules but no WLAN/QCA/CNSS module. Its `qcom_iommu_util.ko` and `mhi.ko` have the exact target vermagic, while `qrtr.ko`, `qrtr-smd.ko`, and `qmi_helpers.ko` carry `5.15.197-g8b939bbf6d30-dirty`, not the required target release. Details are in `logs/base-readback.txt`.

The available external source tree is not the pinned kernel revision: `oneplus11_a16/kernel_platform/msm-kernel` is at Git revision `8b939bbf6`, while the pinned release identifies `g5f6c469e916c`. The failures above are source/API and kernel-config gaps, not a staging-only problem.

No `.ko` reached a state where `modinfo -F vermagic` or an unresolved-symbol/modpost acceptance check could be reported for the requested target modules. The vendor `qca_cld3_qca6390.ko` in the separate local ColorOS/SM8250 reference image reports `4.19.157-perf+` vermagic and is not usable for this 5.15 target.

## Staging result

- `ko/`: empty; no modules meet the target ABI/build requirements.
- `boot.img`: **not produced**. Packing an image without the complete module set would falsely imply a functional Wi-Fi path.
- `CPIO-DELTA.txt` and `MODULES-LOAD-DELTA.txt`: state that no candidate delta/rows were generated. Therefore there are no staged module hashes, load rows, dependency rows, or candidate-image `--verify` transcript.
- Base Stage6 input remains pinned at SHA-256 `4ca8cc64082d37b366cacbbcc98291de276d29a27ccd534e29484d1bf0156748`. Its kernel SHA is `94c4cc162a5891b9a116fdfd3e1af230874e5a6faccf829ff9a9ba0c6143ef53`, DTB SHA is `8f5378f8da963857d58a7c5ddf65acfb29fcc399015355915b617d354b45dfae`, and 140-byte bootconfig/footer SHA is `87929f6a915f38953e0bccf23099acbce703c95e6d8981e7c6d7d7d2fa02a22c` (`logs/base-readback.txt`).

`verify.sh` is a blocker-evidence verifier, not a candidate boot-image verifier. It checks the input pins, no-WLAN base CPIO state, build failure evidence, and that no module or boot candidate was staged.

## What is required to unblock

The pinned Image must expose cfg80211 and the matching CNSS/QMI/PCIe/MHI interfaces, or a different already-authorized target Image with those interfaces must be selected. The matching source revision and its exported `Module.symvers` are also needed. Under this brief's no-Image-rebuild and exact-vermagic constraints, the present input set cannot produce a loadable WLAN stack; no runtime boot check is appropriate yet.
