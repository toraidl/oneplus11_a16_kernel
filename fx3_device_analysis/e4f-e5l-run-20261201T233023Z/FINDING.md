# E5l primary-only: the first DRM bind/display init hangs the X3

Image `E5l-display.img`
`12d59d98ba47e2fe356097ec1845418fda86691613e42d001236c1f764a9be96`
(78,974,976 B).  The msm_drm.ko (`ac1714f3…`) reverts all E5f–E5k
secondary panel sharing and instead:
- returns -ENODEV from `dsi_display_dev_probe` for the secondary
  display before any panel/ctrl parse;
- skips the `qcom,dsi-display-secondary` connector in the msm_drm
  component match.

## Result

`fastboot boot`ed at 23:30:57 local.  No 5.15 ADB within 120 s.  The
8T USB log shows the X3 enumerate as `18d1:d00d` (Android, adb
interface) at 8T uptime 354 s, then disconnect at 363 s; after that no
X3 USB device at all.  The X3 is hung again; no post tail.

## Interpretation

Skipping the secondary did not avoid the hazard.  The difference from
the safe E5d state (MDP + primary bound, no DRM master because it
waited for the secondary) is that E5l lets the DRM master bind and run
the **first real display init** with the primary DSI/panel.  That init
is where the X3 hangs (DSI/PHY/PLL/panel power-up or a display SMMU/
interconnect access), not the secondary reset sharing.

## Recovery

- Temporary `fastboot boot` only; stock 4.19 #155 partitions, slot,
  vbmeta/verity and userdata untouched.  Physical power-cycle needed.
- STOP set (`e5l-primary-only-hang`), ALLOW_RUN removed.  No further
  device run until the X3 is back on stock and a safer isolation plan
  is reviewed.
- E5l is rejected for runtime.

## Next safe isolation

Do not let `msm_drm` run the panel/DSI init yet.  The next step should
prove the DRM card can be created with the **MDP only**: skip both DSI
connectors and the panel/DSI components in the master match, so
`/dev/dri/card0` (or the master bind failure) is observed without any
DSI PHY/PLL/panel register access.  Then add the primary DSI without
panel power-on, one register block at a time.  E5d (MDP + primary
platform bind, no master) remains the last safe runtime state.

## Evidence

- `console.log`, `prestate.txt`, `post-run-usb.txt`,
  `8t/run/run.log`, `8t/run/fastboot-boot.txt`,
  `8t/run/identity-pre.txt`, `8t/run/pre.sha256`
- Pre-image `0db9a02e…`; STOP markers archived in this directory.
