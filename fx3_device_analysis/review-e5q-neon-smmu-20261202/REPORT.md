# E5q: SMMU handoff + module-init unsecure clients + safety unwind

Image `E5q-neon-smmu.img`
`368d97b9418d100d873aaf57bc00ed7eb15384d05776a6c075949951393b7996`
(78,987,264 B).  `msm_drm.ko`
`881e058d6c8837dfd45a91ce716e3878a61aaed5793d45ac4a2e62c1bb85755e`,
`arm_smmu.ko` `9a88252d289aa23dceeb66e984af4db1a70b0c0e4d0919931556a357278fa0e6`.

## Patch set (Neon)

- `0001` arm-smmu: for `qcom,skip-init` without `qcom,handoff-smrs`,
  read the existing SMR/S2CR table and pin the active context banks
  (4.19 handoff), printing `FX3SEL handoff-skip-init` records.
- `0002` display: create the **unsecure** SMMU children at
  `msm_drm_register()` before the master driver, skip the secure child
  when `qcom,secure-buffer` is absent, add them to the component match
  and fix the client remove/unwind.
- `0003` display: clear `ERR_PTR` reg-DMA slots and guard `deinit_v1()`
  with `!IS_ERR_OR_NULL()`, so the known E5m error unwind cannot Oops.
- `0005a` / `0005b` diagnostics: `FX3SEL` breadcrumbs with `msleep(80)`
  before the display SME/context-bank writes and child creation, so the
  reserve5 block commits before a potentially blocking register access.

The MDP-only isolation is unchanged.  `0004` (legacy DGM cell-index
fallback for the empty plane format list) is deliberately **not** in
this boot; it is the next image (E5r) under the one-functional-change
rule.

## Expected

- `FX3SEL handoff-skip-init` records from the apps-smmu probe;
- `FX3SEL` `create_before`/`create_after` and `probing device
  qcom,smmu_sde_unsec` / `Created domain`;
- `skip connector` for DP/WB/DSI, `mapped mdp address space`, hardware
  revision `0x60000000`;
- the known plane-format failure (`no valid formats for plane`,
  `modeset init failed: -22`) is expected here, but **no Oops** and the
  kernel/ADB must survive; a card is not expected until E5r.

## Safety

Temporary `fastboot boot` only; no flash/slot/vbmeta/userdata change;
writes only to the collector tail.  Stock 4.19 #155 is the recovery
path.  One reviewed boot.
