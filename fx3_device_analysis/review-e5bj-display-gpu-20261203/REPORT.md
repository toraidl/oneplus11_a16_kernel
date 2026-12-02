# E5BJ Display + GPU-Probe DTB Candidate

Built offline from `E5BH-display-diag-dbv.img` (`761c90b34437a744ca99e7b59d78e1aeb552dcfa36b9459a850e415b8732bd36`).
Kernel `Image`, full 71-module ramdisk (including `msm_drm.ko` with `fx3_disp_state`/`fx3_disp_trace` and S6E3HC3 big-endian DBV fix, and `msm_kgsl.ko`), both cmdline fields, and boot-v2 header (except `dtb_size`) are **byte-identical** to E5BH. Only the packed DTB changes, and only in the GPU nodes.

**Not booted on device** — offline build and verification only.

---

## Artifacts & Hashes

- Image: `E5BJ-display-gpu.img` — `80,576,512` bytes, SHA-256 `45224ce886b6ea4f9270ae5f8e935fa2a3d53d2c5573012b1491b0ffafaa6edd`
- Packed DTB: `work/e5bj.dtb` — `575,725` bytes, SHA-256 `b38ae4b57d184269f534869e50bdaf482fc7ee335c252c2710eed1f111d94f49` (vs E5BH base DTB `8a3ff3f664879d1ae295af34782131ef33ad005ff90dc8b1d9e934ea19728d66`, `574,955` bytes)
- Unchanged payloads (byte-identical to E5BH):
  - `Image`: `94c4cc162a5891b9a116fdfd3e1af230874e5a6faccf829ff9a9ba0c6143ef53` (`41,875,968` bytes)
  - `ramdisk`: `b356e63345d0de5a3e2601df755f314753c19150afd8c1d344d89d3f08fcd365` (`38,116,098` bytes)
  - `msm_drm.ko`: `116b63682192c019939c38f3cf9ce619b96a88854cce6e9bdad4a1c2ba27f685` (`40,025,632` bytes)
  - `msm_kgsl.ko`: `5360ccd692282b48f2bc8150b2f4e659ae4313841387b48fabe59c5856bbb1f8` (`39,969,944` bytes)
- Scripts & evidence: `pack.py`, `scripts/make-dtb-e5bj.py`, `scripts/verify-dtb-e5bj.py`, `patches/0001-e5bj-gpu-dtb.dts.diff`, `payload-readback.txt`, `verification.txt`, `offline-gate.txt`, `SHA256SUMS`, `ALLOW_RUN`.

---

## DTB Delta (GPU Nodes Only — Parity with `dtb-e5e-gpu.dtb`)

E5BH's display DTB already carried E5c's `gpucc` clocks and GCC kona→sm8250 clock-index remaps, but still had the stock 4.19 GPU bindings on `kgsl-3d0`, `gmu`, `kgsl-smmu` TBUs, and `kgsl-iommu`. `scripts/make-dtb-e5bj.py` applies the complete E5e (`make-dtb-e5e.py`) GPU-node delta onto `e5bh-base.dtb` so every GPU node matches `review-e5e-gpu-20261202/dtb-e5e-gpu.dtb`, while leaving all non-GPU nodes untouched (verified by `scripts/verify-dtb-e5bj.py` in `verification.txt`).

### Decompiled Before/After Snippets (`patches/0001-e5bj-gpu-dtb.dts.diff`)

1. **`kgsl-smmu@3da0000` TBUs (`gfx_0_tbu@3dc5000`, `gfx_1_tbu@3dc9000`):**
```diff
 			gfx_0_tbu@3dc5000 {
 				reg = <0x3dc5000 0x1000 0x3dc2200 0x08>;
 				reg-names = "base\0status-reg";
 				qcom,stream-id-range = <0x00 0x400>;
+				qcom,iova-width = <0x31>;
 				phandle = <0x3e8>;
 			};
 
 			gfx_1_tbu@3dc9000 {
 				reg = <0x3dc9000 0x1000 0x3dc2208 0x08>;
 				reg-names = "base\0status-reg";
 				qcom,stream-id-range = <0x400 0x400>;
+				qcom,iova-width = <0x31>;
 				phandle = <0x3e9>;
 			};
```

2. **`qcom,kgsl-3d0@3d00000` (drop `l3_vote`, drop `nvmem-cells`, add 5.15 bus tables / `gpu_icc_path` / `zap-shader` / 5.15 pwrlevels):**
```diff
-			clocks = <0x6d 0x09 0x16 0x15 0x16 0x25 0x6d 0x03 0x6d 0x00 0x1ad 0x03>;
-			clock-names = "rbbmtimer_clk\0mem_clk\0mem_iface_clk\0gmu_clk\0gpu_cc_ahb\0l3_vote";
+			clocks = <0x6d 0x09 0x16 0x15 0x16 0x25 0x6d 0x03 0x6d 0x00>;
+			clock-names = "rbbmtimer_clk\0mem_clk\0mem_iface_clk\0gmu_clk\0gpu_cc_ahb";
...
-			nvmem-cells = <0x338 0x339>;
-			nvmem-cell-names = "isense_slope\0speed_bin";
 			qcom,bus-accesses-ddr7 = <0x3ca>;
 			qcom,bus-accesses-ddr8 = <0x48a>;
 			phandle = <0x1c>;
+			qcom,bus-table-ddr7 = <0x00 0xbebc2 0x11e1a3 0x1ae1b6 0x209a8e 0x28973c 0x2dc6c0 0x3c9e30 0x50a524 0x5caf6a 0x6b86db 0x7cb163>;
+			qcom,bus-table-ddr8 = <0x00 0xbebc2 0x11e1a3 0x1ae1b6 0x209a8e 0x28973c 0x2dc6c0 0x3c9e30 0x5caf6a 0x6b86db 0x7cb163 0xa3140c>;
+			qcom,bus-table-ddr = <0x00 0xbebc2 0x11e1a3 0x1ae1b6 0x209a8e 0x28973c 0x2dc6c0 0x3c9e30 0x5caf6a 0x6b86db 0x7cb163 0xa3140c>;
+			qcom,bus-table-cnoc = <0x00 0x64>;
+			interconnect-names = "gpu_icc_path";
+			interconnects = <0x66a 0x14 0x66b 0x200>;
...
+			zap-shader {
+				memory-region = <0x637>;
+			};
```
(All four `qcom,gpu-pwrlevels-{0..3}` bins are converted identically to E5e: 683 MHz dropped, `qcom,throttle-pwrlevel` and `qcom,acd-level` dropped, `qcom,level` and generic `qcom,bus-freq`/`min`/`max` added, `qcom,initial-pwrlevel` `6 -> 5`.)

3. **`qcom,kgsl-iommu@3da0000` and `qcom,gmu@3d6a000`:**
```diff
 		qcom,kgsl-iommu@3da0000 {
 			compatible = "qcom,kgsl-smmu-v2";
 			reg = <0x3da0000 0x10000>;
+			vddcx-supply = <0x17b>;
```
```diff
 			interrupts = <0x00 0x130 0x04 0x00 0x131 0x04>;
 			interrupt-names = "kgsl_hfi_irq\0kgsl_gmu_irq";
+			iommus = <0x180 0x05 0x400>;
+			qcom,iommu-dma = "disabled";
...
 			clocks = <0x6d 0x03 0x6d 0x09 0x16 0x15 0x16 0x25 0x6d 0x00>;
 			clock-names = "gmu_clk\0cxo_clk\0axi_clk\0memnoc_clk\0gpu_cc_ahb";
-			mboxes = <0x02 0x00>;
-			mbox-names = "aop";
 			phandle = <0x627>;
```

---

## Offline Verification & Module Gate

- **`verification.txt`:** `PASS` — kernel, ramdisk, cmdline, and boot-v2 header (except `dtb_size`) are byte-identical to E5BH; all 42 changed DTB nodes are GPU-only; all GPU nodes (`gpucc`, `kgsl-3d0`, `zap-shader`, `pwrlevels`, `gmu`, `kgsl-smmu` TBUs, `kgsl-iommu`) match `dtb-e5e-gpu.dtb`.
- **`offline-gate.txt`:** `RESULT PASS` — 71 modules (`modules.load` = 71), `GATE1–6` all 0 errors (`__versions` = 4,926, `crc_mismatch=0`, `unresolved=0`, `load_order_errors=0`, `unknown module options=0`). `msm_kgsl.ko` is present (line 71 of `modules.load`) and passes all ABI/closure checks.

---

## Critical Sufficiency Assessment: Is DTB-Only Sufficient on E5BH's Ramdisk?

**No — while `msm_kgsl.ko` does NOT need any E5e clock-table/GMU source hunks, E5BH's unmodified `msm_kgsl.ko` and ramdisk have TWO remaining blockers that will prevent full Adreno rendering unless addressed before or after this probe:**

1. **No E5e clock-table / GMU source hunks are needed:**
   - `E5e` made zero source changes to `msm_kgsl.ko` over `E5b`. In 5.15 `graphics-kernel`, `kgsl_pwrctrl.c` already omits `l3_vote`, and `adreno_a6xx_gmu.c` already treats `mbox_request_channel("aop")` as optional.
2. **BLOCKER A (Probe-time `-EPROBE_DEFER` in E5BH's `msm_kgsl.ko`):**
   - E5BH's `msm_kgsl.ko` (`5360ccd692282b48`, 39,969,944 B) was built with `CONFIG_QCOM_LLCC=y` (undefined symbol `llcc_slice_getd`).
   - `llcc-qcom.ko` is loaded in E5BH, but `e5bh.dts` has `cache-controller@9200000 { compatible = "qcom,llcc-v2"; }`, whereas 5.15 `llcc-qcom.ko` only matches `"qcom,kona-llcc"` (not `"qcom,llcc-v2"`).
   - Because `llcc-qcom` never binds, `drv_data` in `drivers/soc/qcom/llcc-qcom.c:578` remains `(void *) -EPROBE_DEFER`.
   - `adreno_probe_llcc()` (`vendor/qcom/opensource/graphics-kernel/adreno.c:1089-1095`) calls `llcc_slice_getd(LLCC_GPU)` and propagates `-EPROBE_DEFER`, so **`kgsl-3d0` will stay deferred and `/dev/kgsl-3d0` will NOT appear** even after `kgsl-smmu`, `gfx_0_tbu`/`gfx_1_tbu`, and `kgsl-iommu` bind cleanly!
   - **Exact fix (not applied here per DTB-only rule):** Rebuild `msm_kgsl.ko` with `review-e5b-20261202/patches/0003-kgsl-e5b-provider-stubs.patch` (`#undef CONFIG_QCOM_LLCC` / `CONFIG_QCOM_LLCC_MODULE`, or reuse E5e's already-built `msm_kgsl.ko` `f227fedf4d750e67` if its `__versions` CRCs match the E5BH `vmlinux` — note E5BH uses `r47m` `Image` `94c4cc16`, whereas E5e used `e1b813fd`, so a fresh rebuild against E5BH's `vmlinux` is safer and tiny: 1-line `Kbuild` `-include` + 18-line header + 4-line `kgsl.c` guard).
3. **BLOCKER B (First-open firmware loading in E5BH's ramdisk):**
   - Unlike E5b/E5e (`review-e5b-20261202/patches/0001-early-adb-null-display-prop.patch`), E5BH's `fx3-early-adb` / `fx3-drm-test` does **not** write `/vendor/firmware,/vendor/firmware_mnt/image` to `/sys/module/firmware_class/parameters/path`.
   - Because `CONFIG_FW_LOADER_USER_HELPER_FALLBACK` is unset in this 5.15 kernel, once `/dev/kgsl-3d0` probes, the first open by SurfaceFlinger will fail `request_firmware()` for `a650_sqe.fw`, `a650_gmu.bin`, and `a650_zap.mdt` unless `firmware_class.path=/vendor/firmware,/vendor/firmware_mnt/image` is set (either in `fx3-drm-test` or via kernel cmdline/sysfs before SurfaceFlinger opens `/dev/kgsl-3d0`).

### Recommendation to Coordinator
- **Do not spend a device run on `E5BJ-display-gpu.img` expecting `/dev/kgsl-3d0` yet**: with the DTB-only change, `3da0000.kgsl-smmu` + `gfx_{0,1}_tbu` + `gfx3d_user`/`gfx3d_secure` will bind, **but `kgsl-3d0` will remain deferred on `llcc_slice_getd` (`-EPROBE_DEFER`)**.
- **Approve a single follow-up ramdisk update (`E5BK`)** that replaces only `lib/modules/5.15/msm_kgsl.ko` (rebuilt with `CONFIG_QCOM_LLCC` disabled via `0003-kgsl-e5b-provider-stubs.patch` against E5BH's `vmlinux`) and adds the 1-line `/sys/module/firmware_class/parameters/path` write to `fx3-drm-test` — keeping the exact E5BJ DTB, E5BH kernel `Image`, `msm_drm.ko`, and cmdline. That gives a clean single-boot test of `/dev/kgsl-3d0`, real Adreno 650 GLES rendering, and optical BootAnimation visibility.
