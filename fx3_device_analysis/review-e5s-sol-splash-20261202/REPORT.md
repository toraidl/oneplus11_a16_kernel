# E5s: Sol replacement - unwind + MDP-only splash identity map

Image `E5s-sol-splash.img`
`b8ff75f0d6db31934195842761e5dacbfb09628d6c66c6d341383bff32a02b12`
(78,987,264 B).  `msm_drm.ko`
`2b340cbff1151f6501130cbed479e479a1b137accabe944f7cf17f2eebba127b`,
`arm_smmu.ko` `e4d0216d596864ae5231bea7b269d904e99b6548719f4e8fa5900aeff572bd56`,
boot DTB `8a3ff3f664879d1ae295af34782131ef33ad005ff90dc8b1d9e934ea19728d66`
(574,955 B).

## Composition

Display (clean E5m base):
`0002` module-init unsecure client + secure gate, `0003` ERR_PTR
reg-DMA cleanup, `0004` legacy DGM/plane formats, `0006` reg-dMA GEM
ownership balance, `0007` SMMU wrapper release without component
unregister, `0008` address-space cleanup dispatch, `0009b` MDP-only
splash identity check before S1.

Vendor arm-smmu (base `4d2862af`):
`0001` skip-init handoff, `0009a` reserve the
`qcom,mdp-only-splash-memory` range as `IOMMU_RESV_DIRECT`.

Boot DTB: E5d DTB plus `0009c`, adding
`qcom,mdp-only-splash-memory = <0x638>` to
`qcom,smmu_sde_unsec_cb`; `0x638` resolves to
`cont_splash_region@9c000000` (35 MiB) both before and after the stock
DTBO overlay.  The effective DT delta is exactly that one property.

## Why

E5q proved the handoff and unsecure client fix the 2.6 s hang, then
failed in the failed-init teardown: unbalanced reg-DMA GEM map pins,
recursive `component_mutex` on the borrowed SMMU child, and an
unmapped cont-splash IOVA (0x9c4c6e00/0x9c5fxxxx) after S1 enable.
E5s addresses each with a minimal fix and the plane catalog fix, so
the same boot can reach DRM registration without the teardown.

## Expected

`FX3SEL handoff-skip-init` count=5 (SID 0x820/mask 0x402/cb5);
unsecure child probe/SME/cb; `FX3SEL MDP-only splash identity mapping
verified 0x9c000000-0x9e2fffff`; `FX3SEL MDP-only S1 enabled`; then
`skip connector`, `sde hardware revision:0x60000000`, modeset object
init and `/dev/dri/card0` with zero connectors.  A clean failure before
S1 (mapping check) or at plane init without WARN/Oops/watchdog is useful
negative evidence.
