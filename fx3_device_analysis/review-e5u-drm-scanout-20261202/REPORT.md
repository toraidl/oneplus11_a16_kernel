# E5u: DRM modes/scanout verification

Image `E5u-drm-scanout.img`
`eab923192f685ca81b31b27bd64f33cb04a01d0d436c5599ecdfda8cfa71756b`
(79,876,096 B).  It is E5t byte-for-byte plus one static helper at
`/fx3-drm-test` in the ramdisk (`10260830…`); `msm_drm.ko`
`cda298ee…`, `arm_smmu.ko` `e4d0216d…`, DTB `8a3ff3f6…` unchanged.

## Helper

`fx3-drm-test.c` (Apache-2.0) opens `/dev/dri/card0`, reads
resources/connector/encoder/CRTC, prints the connector type/status and
up to four modes, creates a linear XRGB8888 dumb buffer, fills eight
color bars, `ADDFB2` (fallback legacy `ADDFB`), and issues one legacy
`SETCRTC` to the connected connector's preferred mode.  It keeps the
commit alive for 25 s, prints `FX3SEL E5U ...` markers to stdout and
`/dev/kmsg` when writable, then removes the FB/dumb buffer and drops
master.  It does not touch panel rails, PHY/PLL registers or the SMMU.

## Expected

- `modes` for `card0-DSI-1` are non-empty; the helper prints at least
  one mode and `connector ... status=1`.
- `dumb handle=... pitch=...`, `buffer_filled`, `addfb_ok`,
  `setcrtc_before/ok`, `commit_alive_25s`, `commit_done`.
- Color bars visible on the panel while the helper sleeps; dmesg shows
  SDE commit/flip/TE activity and no `msm_smmu_fault`, GEM WARN,
  component block, Oops or watchdog.
- Clean stock return after the run.

A `setcrtc_failed` with the modes printed is useful negative evidence
(errno/format/plane mismatch), not a pass.  The run is one boot; a
panel commit can hang, so the stock #155 physical recovery path must
remain available.
