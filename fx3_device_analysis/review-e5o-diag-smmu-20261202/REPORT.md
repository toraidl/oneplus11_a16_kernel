# E5o: MDP-only + SMMU child probe breadcrumbs

Image `E5o-diag-smmu.img`
`c31ad1ad1df2fc4e4e43f2a31c49483bd98adfc257421f687bfbc8d1079149d5`
(78,983,168 B).  Two ramdisk members replaced:
`msm_drm.ko` `0e4c7c13aaf75b1ec7852df6ab4585cdec9aa83b3576cd82a18dc7c9880528da`
and `arm_smmu.ko` `bd0bcc506fb3eecda26830e418dd40e782c16db90c89c1a9970f9f0706fd257b`.

## What changed

E5n (MDP-only + the display SMMU child creation patch) hung after
`sde rsc probed`, before any `probing device qcom,smmu_sde_unsec`.
E5o keeps E5n's timing and code path and adds only `dev_info`
breadcrumbs from Codex:

- display side (`0002`): `E5N-SDE populate_enter`, `create_before`,
  `create_after registered=`, `populate_exit`, and
  `E5N-SDE client_probe_enter` in `msm_smmu_probe`;
- vendor arm-smmu side (`0003`): `E5N-SMMU probe_enter`,
  `rpm_get_before enabled=`, `rpm_get_after`, `smes_before`,
  `stream_lock_acquired`, `sme_write_before/after`, `smes_after`,
  `rpm_put_after`, `link_before/after`.

No return, lock, MMIO, or control-flow change beyond the braces needed
for the breadcrumb conditions.  The DSI/WB isolation is unchanged: both
`qcom,dsi-display` connectors and `qcom,wb-display` are skipped, the DSI
ctrl/PHY drivers are not registered, and writeback is not registered.

## What the markers decide

| Last marker | Meaning |
|---|---|
| `populate_enter` only | the DT child iteration/match blocked |
| `create_before`, no `create_after` | blocked inside `of_platform_device_create` / `device_add` |
| `create_after`, `client_probe_enter`, no `probe_enter` | blocked in IOMMU configure/device_add before the client driver |
| `probe_enter`, `rpm_get_before`, no `rpm_get_after` | blocked in arm-smmu runtime resume/reset |
| `smes_before`, no `stream_lock_acquired` or no `sme_write_after` | blocked in SMR allocation or the first S2CR/SMR write |
| `link_before`, no `link_after` | blocked in `device_link_add` |
| `populate_exit`, no `skip connector` | blocked in `msm_drm_device_init` or component master |

## Expected success path

Both SMMU clients should print `client_probe_enter` and their
`E5N-SMMU` sequence, then `populate_exit ret=0`, `skip connector` for
DP/WB/DSI, and finally the MDP/DRM registration markers seen in E5l.
A healthy run keeps ADB usable and creates `/dev/dri/card0` with zero
connectors; the breadcrumbs are diagnostic only.

## Safety

Temporary `fastboot boot` only; no flash, no slot/vbmeta/verity change,
no userdata wipe, no writes outside the collector's last 2 MiB of
`oplusreserve5`.  Stock 4.19 #155 is the recovery path.  One reviewed
boot; the watchdog should return stock if the new path hangs again.
See `TEST-PLAN.md`.
