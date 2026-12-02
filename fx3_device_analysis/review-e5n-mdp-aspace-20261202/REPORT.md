# E5n: MDP-only + display SMMU child fix

Image `E5n-mdp-aspace.img`
`413c88af6323d838ccf4be5071dc8e183fcbf6e11b875f9594378aa3955fae23`
(78,974,976 B).  `msm_drm.ko` `d8e0a238ab3d29214a6b5ab92b98946f0362abc46ceaea9c955d050d3f443429`.

## What changed

E5m kept the MDP-only isolation: both `qcom,dsi-display` and
`qcom,wb-display` connectors are skipped before probe, the DSI
ctrl/PHY platform drivers are not registered, and writeback is not
registered.  E5l added the primary DSI as the only connector and the
first real SDE hw init failed on a missing display SMMU address space
(`failed to get aspace -22`), then hit `kernel BUG at mm/slub.c:369`
in the DSI error path (double physical-encoder destroy).

E5n adds only Codex patch 1
(`0001-drm-msm-populate-sde-smmu-children.patch`): it creates the
`qcom,smmu_sde_unsec`/`_sec` child platform devices under
`qcom,sde-kms`, adds them to the DRM component match, and unwinds them
with per-child devres.  This is the mechanism the 4.19 stock display
stack uses in `msm_smmu_device_create()`.

Codex patch 2 (single physical-encoder destroy) is deliberately **not**
included.  E5n creates no encoders (both DSI displays and WB are
disabled), so patch 2 is unreachable here; it stays for the later DSI
image.

## Expected result

The 5.15 builder should show:

- `probing device qcom,smmu_sde_unsec`, `Created domain mdp_ns,
  secure=0`, and the secure counterpart before KMS init;
- `mapped mdp address space` and `sde hardware revision:0x60000000`;
- `cont_splash feature not enabled` and `Initialized msm_drm ...
  for ae00000.qcom,mdss_mdp on minor 0`;
- `/dev/dri/card0` with zero connectors;
- no `failed to get aspace`, no `iommu get domain for dev failed`,
  no SMMU fault and no SLUB BUG.

A hard failure would be a hang on context-bank S1 enable, on the first
powered MDP access, or a repeat SLUB BUG (which would then have a
different free site because the DSI/WB encoder paths are absent).

## Safety boundary

Temporary `fastboot boot` only.  No flash, no slot change, no
vbmeta/verity change, no bootloader change, no userdata wipe, no write
outside the collector's last 2 MiB of `oplusreserve5`.  Stock 4.19
#155 remains the recovery path.  One reviewed boot; on hang, physical
power-cycle returns stock.  See `TEST-PLAN.md`.
