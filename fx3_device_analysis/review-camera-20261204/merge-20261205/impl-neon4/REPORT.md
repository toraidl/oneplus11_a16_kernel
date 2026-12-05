# camera-neon4 implementation report

## Result

`camera-neon4` is the reviewed single camera candidate produced offline in
`impl-neon4`.  It keeps the verified KSU v3.2.2 + KGSL ABI-fix boot baseline
and the camera-neon3 payload, but corrects the CPAS clock consumer list that
caused the neon3 `graph_timeout` boot failure.

- Candidate: `impl-neon4/boot-stage13-camera-neon4.img`
- Size: **98,844,672 bytes** (cap 100,663,296)
- SHA-256: **c9a9bc65de11d57ba6c210a65f77b07ebc3a300da5a4c40e7eb398eecbfd500a**
- Independent readback validation: **PASS** (`validation.json`)
- Device access: **none** — no adb, no fastboot, no flash/write, no service action

## Root-cause fix selected

The neon3 same-boot kmsg showed CPAS failing while requesting `gcc_ahb_clk`:

```text
CAM_ERR: CAM-UTIL: cam_soc_util_request_platform_resource: 3048: get failed for gcc_ahb_clk
cam_cpas_soc_init_resources ... failed in request_platform_resource, rc=-2
cam_req_mgr ... master bind failed: -2
```

The failing DT consumer is the first CPAS clock specifier `<0x16 0x0a>`:
phandle `0x16` is `qcom,gcc@100000`, and clock ID `0x0a` is
`GCC_CAMERA_AHB_CLK` (`10`).  In the 5.15 `gcc-sm8250.c` clock table,
`GCC_CAMERA_HF_AXI_CLK` (`11`), `GCC_CAMERA_SF_AXI_CLK` (`12`) and
`GCC_CAMERA_XO_CLK` (`13`) are registered, but there is no
`[GCC_CAMERA_AHB_CLK]` registration.  The same driver instead keeps the
hardware clock always on in `gcc_sm8250_probe()` with:

```c
regmap_update_bits(regmap, 0x0b008, BIT(0), BIT(0));
```

Therefore the minimal correct fix is the preferred DTB correction: do not ask
the kernel clock framework for a clock object that cannot exist.  No
`camera.ko` error handling was weakened, neither camera module was rebuilt,
and the kernel image was not rebuilt.

### Why `clock-rates` is part of the same clock entry

`cam_soc_util_get_dt_clk_info()` requires:

1. `len(clock-rates) % len(clock-names) == 0`, and
2. the resulting row count to equal the number of `clock-cntl-level` strings.

Removing only `clock-names`/`clocks` would leave 64 rate cells against 7
clocks (`64 % 7 != 0`) and create a new DT parse failure before the original
`clk_get()` failure was even reached.  The correct atomic removal therefore
removes the first clock's column from `clock-rates` as well.  That removed
column is **eight zero cells**; zero is converted to `NO_SET_RATE`, so this is
array realignment only and causes no clock-rate behavior change.

## Surgical DTB change

The patcher is `patch-cpas-clocks.py`.  It is a byte-stream flattened-device-
tree patcher, not a decompile/recompile round trip.  It edits only three direct
properties of `/soc/qcom,cam-cpas@ac40000`:

| property | before | after | meaning |
|---|---:|---:|---|
| `clock-names` | 124 B / 8 names | 112 B / 7 names | removed first string `gcc_ahb_clk` |
| `clocks` | 64 B / 16 cells | 56 B / 14 cells | removed first specifier `<0x16 0x0a>` |
| `clock-rates` | 256 B / 64 cells | 224 B / 56 cells | removed the first all-zero column across 8 levels |

The resulting CPAS clock list is:

```text
gcc_axi_hf_clk gcc_axi_sf_clk slow_ahb_clk_src cpas_ahb_clk
cpas_core_ahb_clk camnoc_axi_clk_src camnoc_axi_clk
```

| DTB item | value |
|---|---|
| input camera DTB (neon3) | `56179574c6f6e4049dcd732fc8894529ef4e76495c3ca5f6a5571826ed6c6a69`, 576,911 B |
| patched camera DTB (neon4) | `3ee7493d51914bbe5583f605e0ba457458da105742ac378ebd4eea49df788782`, 576,859 B |
| structure shrink | 52 B |
| strings block | byte-identical |
| memory reserve map | byte-identical |
| unrelated structure bytes | byte-identical in all four segments outside the edited records |
| semantic FDT property count | 17,314 before and after; exactly `clock-names`, `clocks`, `clock-rates` differ |
| decompiled dtc diff | `dtb-cpas-clock-patch.diff`, one hunk, exactly three property replacements |

## Baseline and carried payload

| component | evidence |
|---|---|
| base image | `boot-stage13-touch-neon4-ksu-v3.2.2-kgsl-abi-fix.img` `31bff422c55f3921ff2448d2560fef0159e3ad678aadc776780f53584d0318e2` |
| neon3 source image | `boot-stage13-camera-neon3.img` `b08af11b37b3613d43ed86b4baedd42b4d120a7617bb412c5e244c2f87bea01b` |
| kernel Image (original upstream KernelSU v3.2.2) | `6f1c834c48037d43175b3632437ddc2bf80ec042d2c0438ba2fa2c5cad2247f5`; byte-identical to base and neon3 |
| `msm_kgsl.ko` in ramdisk | `a688a05500fd431da5f3591917ac2cdc2e6fcbb6166a3d37f716e1afc476bf1b`; byte-identical to base |
| `fx3-persist.sh` camera loader | `d1ac4ddcd90e2902cdd51baf73e39e1a94d1b5133d1dbe31ac1646fc986f4037`, copied exactly from neon3 |
| `camcc-sm8250.ko` | `11151a1849c561a0ed4fa1469b950999e0f617dcb004af4faff1da34d410b93f`, 509,584 B |
| `camera.ko` | `c7fe85a0fdaf22d04e6ff7cd69673e1be8ede5355a038ab6ee59ddd869988c25`, 46,413,152 B |

The loader still contains the camera Stage-1 launcher and watchdog cancel logic.
It contains **zero** `camera-provider` service references, zero `ctl.stop`
references, and no `stop vendor.camera*` command; the camera service is never
stopped by this loader.

## Independent validation summary

`validate-camera-neon4.py` rereads the base, neon3 and neon4 images from disk
and passes all checks:

- Android boot header: version **2**, page size **4096**, header size **1660**.
- Final image size **98,844,672 B**, below the **100,663,296 B** cap.
- Kernel Image bytes are unchanged and still contain `KernelSU`/`kernelsu`
  markers.
- `msm_kgsl.ko` bytes are unchanged.
- Ramdisk bootconfig/footer is byte-identical:
  `87929f6a915f38953e0bccf23099acbce703c95e6d8981e7c6d7d7d2fa02a22c`.
- CPIO: **157 members**, exact order preserved; the only data delta versus the
  base is `fx3-persist.sh`; raw records of all unchanged members are identical.
- DTB: byte-preservation and semantic checks pass; the delivered decompiled
  `dtc` diff exactly matches a fresh readback diff.
- `Module.symvers` is the KSU kernel symvers
  `b728e000817dc26692a2a6f2dd69fbd8104a47e83cbbcd764f29a23dd79ea90f`.
- `camcc-sm8250.ko`: 29 `__versions` entries, **0 CRC mismatches**.
- `camera.ko`: 351 `__versions` entries, **0 CRC mismatches**.
- Both modules have vermagic
  `5.15.197-o-g5f6c469e916c-dirty SMP preempt mod_unload modversions aarch64`.
- The remaining symbols absent from the kernel symvers are the same
  module-provider dependencies already documented for neon3 (clk-qcom exports
  for CAMCC; qcom_scm/mem_buf/clock exports for camera), not CRC conflicts.

## Exact runtime expectation

On the next temporary boot, this candidate is expected to pass the point where
neon3 failed:

1. `cam_cpas` resource acquisition and probe complete successfully; there is no
   `get failed for gcc_ahb_clk` and no `cam_cpas_hw_probe` failure.
2. `cam_req_mgr` successfully binds `ac40000.qcom,cam-cpas` and completes the
   camera master/component bind.
3. Camera core device nodes appear: `/dev/cam_req_mgr` and `/dev/cam_sync`.
4. Media/V4L topology appears: `/dev/media*`, `/dev/video*`, and the camera
   `/dev/v4l-subdev*` nodes.
5. The loader graph line is therefore expected to move from neon3's
   `graph crm=missing sync=missing media=none subdevs=none video=none missing=crm_sync_media`
   to present CRM/sync/media/video nodes rather than ending in
   `end result=error reason=graph_timeout`.

## Deliverables

- `boot-stage13-camera-neon4.img` — reviewed candidate image
- `boot-stage13-camera-neon4.img.sha256` — image hash sidecar
- `REPORT.md` — this report
- `validation.json` — independent readback validation result
- `SHA256SUMS` — hash manifest for the candidate, reports, scripts, DTB evidence and modules
- `pack-manifest.json` — pack inputs, hashes, module ABI and DTB metadata
- `pack-camera-neon4.py` — deterministic packer
- `validate-camera-neon4.py` — independent validator
- `patch-cpas-clocks.py` — surgical FDT patcher
- `dtb-cpas-clock-patch.diff` — decompiled before/after `dtc` diff
- `work/dtb-patch-metadata.json` — exact offsets, lengths and transformation metadata
- `camera-stage1-20261205/` — byte-exact camera module staging payload
