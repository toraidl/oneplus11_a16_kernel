# E5v: host-pushed DRM modeset helper

Image `E5v-drm-push.img`
`324bb17dc14abe535ae8e6254db4998b2ec07e1fd1ce17809a6da42507250ded`
(78,991,360 B).  Kernel/modules/DTB are E5t byte-for-byte
(`cda298ee`, `e4d0216d`, `8a3ff3f6`); the ramdisk adds only
`fx3-drm-test.sha256` (`e1058f…`) as provenance.  The static helper is
not executed from the initramfs; the runner pushes it to
`/data/local/tmp/fx3-drm-test` after 5.15 ADB is up.

## Why

E5u's helper was at `/fx3-drm-test` in the initramfs, but the runtime
root after switch_root is the Android system; the path was not visible
(`rc=127`).  E5v keeps the same kernel/display code and carries the
helper over ADB, so the modeset test does not depend on the initramfs
root.

## Expected

- `card0-DSI-1` connected with the 14 modes already seen in E5u
  (`1440x3216x120/90/72/60cmd`, `1080x2412x120/90/72/60cmd`).
- The helper prints resources/connector/modes, dumb buffer, ADDFB,
  `setcrtc_before/ok`, `commit_alive_25s`, `commit_done`.
- Color bars visible for 25 s; dmesg shows SDE commit/flip/TE and no
  `msm_smmu_fault`, GEM WARN, component block, Oops or watchdog.
- Clean stock return.

A clean `setcrtc_failed` with modes is useful negative evidence.  One
boot; a panel commit can hang, so stock #155 physical recovery must
remain available.
