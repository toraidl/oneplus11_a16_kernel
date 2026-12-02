# E5t build: primary DSI on the accepted E5s base

Image `E5t-dsi-primary.img`
`37dcd0fabe9839de99f73e7e3eabcdbdb596bdd4f0f4bb288ae9c35c30d24b9e`
(78,991,360 B).  `msm_drm.ko`
`cda298eef83b537fe06a02d6b10853bd06c7051e08a7830eccdd236850c9ba7c`;
`arm_smmu.ko` and boot DTB are carried byte-for-byte from E5s:
`e4d0216d…`, `8a3ff3f6…`.

## Composition

Display source = accepted E5s source + Sol's E5t patches 0001–0006:

1. enable only the primary DSI display; restore the DSI PHY/controller
   drivers; keep secondary/writeback off;
2. destroy each physical encoder once (the E5l double-destroy fix);
3. borrow the E5s CB5 splash reservation through the first modeset;
4. bind the single-display splash route to slot zero;
5. own the shared DSI TX GEM at display level (bridge alloc precedes
   splash config);
6. durable FX3SEL breadcrumbs at panel votes, the first CTL read, GDSC,
   IRQ, link clocks and brightness handoff.

The E5s ramdisk is the base; only `lib/modules/5.15/msm_drm.ko` is
replaced.  The initramfs differs only in that member.  `arm_smmu.ko`
E5s handoff/splash-reservation behavior and the E5s DTB opt-in are
unchanged.

## Gates

- E5s base and post-apply source hashes match
  `review-e5t-dsi-primary-20261202/patches/APPLY-CHECK.txt`.
- Clean build: no warnings/errors.
- Offline gate PASS: 4773 version entries, 0 CRC mismatch, 0
  unresolved, 0 load-order errors, 0 unknown options.
- Payload readback: kernel/DTB byte-identical to E5s; only the DRM
  ramdisk member differs; `arm_smmu.ko` member is E5s.

**Status: built and gated, NOT run.**  The single reviewed boot is the
next step; a hang is possible and the stock #155 physical recovery path
must remain available.
