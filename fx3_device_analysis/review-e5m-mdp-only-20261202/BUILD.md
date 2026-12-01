# Reproduce E5m

The private build source is Stage B's Kona/GKI-adjusted display tree
plus the archived E5c compatibility patch 0002 and the E5m patch 0003.
E5f–E5k patch 0004 and E5l patches are absent. Writeback is disabled to
make zero connectors observable. The original vendor tree lacked the
Kona build configuration and its first build stopped at modpost.
The Stage B base supplies that configuration and the Kona splash
fallback. Clang/LLD 14.0.7, ThinLTO, CFI and the E5c vendor output
configuration are reused. The output tree is private to E5m.

From this directory, with the prepared `src/display-drivers` and
`work/vendor-out`:

```sh
VENDOR_KBUILD=1 ./build-drm.sh drm > work/build.log 2>&1
scripts/package.sh > verification.txt 2>&1
```

Packaging pins the E5d DTB, E5c 69-module ramdisk, r47m kernel and
r38 cmdline. Only the `msm_drm.ko` ramdisk member is replaced.
See payload-readback.txt for header and byte identity, and
offline-gate.txt for ABI/CRC/symbol/load-order checks.
