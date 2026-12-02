# E5s single reviewed boot

One temporary `fastboot boot` of the Sol replacement image.  This is
the only boot for this composition; no retry on failure.

## Preflight

Stock PEDM00/OP4E5D, kona, 4.19 #155, `boot_completed=1`, root,
bootloader unlocked from `/proc/cmdline`, key `d0b8bb1d…`.  Record the
stock boot ID; clear only the last 2 MiB of `oplusreserve5`; save and
hash the 64 MiB pre-image.  Arm `ALLOW_RUN` with image SHA
`b8ff75f0d6db31934195842761e5dacbfb09628d6c66c6d341383bff32a02b12`.

## Boot

`timeout 60 fastboot boot E5s-sol-splash.img`.  Watch 120 s; if no
5.15 ADB but stock returns with a new boot ID, treat it as watchdog
recovery and capture the post tail automatically.  If neither appears,
stop and recover physically.

## Expected markers

1. `FX3SEL handoff-skip-init` count=5, display SID 0x820/mask 0x402/cb5.
2. Unsecure create/probe/SME/`cb_write`; `qcom,mdp-only-splash-memory`
   recognized.
3. `FX3SEL MDP-only splash identity mapping verified
   0x9c000000–0x9e2fffff`, then `FX3SEL MDP-only S1 enabled`.
4. `skip connector` for DP/WB/DSI; `mapped mdp address space`; SDE rev
   `0x60000000`; plane/modeset object init; `/dev/dri/card0` with zero
   connectors.
5. No `iova=0x9cxxxxxx` SMMU fault, no `msm_gem_free_object` WARN, no
   `component_del` block, no watchdog.

## Pass / stop

Pass requires positive same-boot splash-map and S1 markers, DRM
registration, a quiet unsecure context, no GEM/DRM-MM warning, no
component block, and a confirmed stock #155 return.  A clean
mapping-check or plane-init failure with no Oops is useful negative
evidence.  STOP on identity mismatch, ambiguous transfer, repeated
splash fault, GEM/DRM warning, component block, watchdog, or no
recovery.  Preserve the first raw capture and do not rerun this image.
