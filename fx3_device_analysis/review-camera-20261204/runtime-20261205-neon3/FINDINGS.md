# camera-neon3 runtime, 2026-12-05 22:32 CST (PEDM00 5.15)

Boot: temporary `fastboot boot` of camera-neon3 (SHA b08af11b), kernel
5.15.197-o-g5f6c469e916c-dirty, boot_id ddaf327b-f790-40fa-9829-5b44a0d2f904.
KSU is active (`/system/bin/su -c id` -> uid=0 context=u:r:ksu:s0) and the
KGSL fix is loaded.

## Loader

The 5.15 init runs the data-side `/data/local/tmp/fx3log/capture.sh` override.
The camera loader was deployed there (SHA d1ac4ddc) and ran:

- 18.20 s camera_stage2 begin, deadline uptime 168
- 19.29 s dt_check rc=0 (camcc clocks, cpas icc, smmu present)
- 47.28 s supplier_wait ready=1, missing_modules=none unbound=none
- 47.45 s camcc verify rc=0; 49.03 s camcc insmod rc=0
- 72.09 s camcc bound to /soc/qcom,camcc@ad00000 (cam_cc-sm8250)
- 73.34 s camera insmod rc=0 (46,413,152 B, c7fe85a0...)
- 125.53 s graph crm=missing sync=missing media=none subdevs=none video=none
- 125.60 s end result=error reason=graph_timeout elapsed_ms=53460

No /dev/video*, /dev/media* or /dev/v4l-subdev* appeared; the camera provider
kept aborting because the graph is absent.

## Root cause

The camera platform devices and most drivers bind (cam-cpas, camcc, cam-isp,
cam-jpeg, cam-req-mgr, cam-sync, cam_smmu, cam_vfe, csiphy, cci), but CAM-CPAS
probe fails at the first clock:

    [72.368119] CAM_ERR: CAM-UTIL: cam_soc_util_request_platform_resource: 3048: get failed for gcc_ahb_clk
    cam_cpas_soc_init_resources ... rc=-2
    cam_cpas_hw_probe ... failed in hw probe
    cam_cpas_dev_component_bind ... CPAS component bind failed
    cam_req_mgr ... failed to bind ac40000.qcom,cam-cpas ... -2
    CAM_ERR: CAM-CRM: cam_req_mgr_component_master_bind: 1030: Error in binding all components rc: -2, Camera initialization failed!
    cam_req_mgr ... master bind failed: -2

Live DT `/soc/qcom,cam-cpas@ac40000` requests `gcc_ahb_clk` first. The 5.15
gcc-sm8250 driver does not register GCC_CAMERA_AHB_CLK; it keeps
GCC_VIDEO_AHB_CLK / GCC_CAMERA_AHB_CLK / GCC_DISP_AHB_CLK always-on by setting
BIT(0) at register 0x0b008 in gcc_sm8250_probe(). The camera DT still carries
the 4.19 per-clock request, so devm_clk_get() returns -ENOENT and CPAS/CRM
initialization stops.

## Next

camera-neon4: remove the `gcc_ahb_clk` entry from the cpas clocks/clock-names
(the 5.15 GCC keeps it always-on), or register the clock in gcc-sm8250 if a
consumer really needs to vote. Repack on the KSU+KGSL base and re-test:
expect CPAS probe success, CRM master bind, /dev/cam_req_mgr + /dev/cam_sync +
/dev/media* + /dev/video*.
