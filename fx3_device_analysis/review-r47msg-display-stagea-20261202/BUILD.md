# Stage A build record

The target is the r47m-sg arm64 Image, SHA-256
`e1b813fd902f1cde815ce3f2371e150c5e46968bb15d09c3718194d7764dec56`.
The matching r38-based vmlinux and symvers are under
`../review-r47-qseecom-module-20261201/kernel`. The binary provider inventory
was extracted from the archived r47m-sg initramfs. The SCM, QSEECOM and SG hashes
are recorded independently from both paths.

## Reproduction

Run these from the delivery directory after restoring the inputs at the paths
in [build.sh](build.sh). The two existing prepared Kbuild trees were copied
locally using `cp -a --reflink=auto`. The second copy is the vendor
`work/scm-kbuild-out` used for the deployed SCM and SG builds. The command uses
the vendor source read-only with `O=work/vendor-out`. Use the shared r38
`Module.symvers` in that output, and pass the recorded peer-only table with
the rebuilt SCM and QSEECOM symvers. QSEECOM has an empty symvers and SG has no
exports. The peer-only table includes donor modules outside the initramfs,
which is why a successful link still needs the ELF gate.

```bash
# Sources and Kbuild edits are in src/. Regenerate clock C sources and ID table.
python3 remap-clocks.py > clock-map.tsv

# Strict direct-r38 probes against the private copy of the Image build tree.
./build.sh drm > logs/drm.log 2>&1
./build.sh kgsl > logs/kgsl.log 2>&1
./build.sh pll > logs/pll.log 2>&1

# Vendor-header builds using the exact target symvers and peer declarations.
VENDOR_KBUILD=1 ./build.sh clocks > logs/clocks.final.log 2>&1
VENDOR_KBUILD=1 ./build.sh kgsl > logs/kgsl.vendor.log 2>&1
VENDOR_KBUILD=1 ./build.sh drm > logs/drm.dsi-guard.log 2>&1
```

The direct DRM log predates the final Oplus-off guards. The commands echoed in
each log are the exact invocation at that revision. Intermediate DRM attempts
are preserved as `drm.vendor`, `drm.no-oplus`, `drm.no-oplus-local`,
`drm.final`, `drm.guards` and `drm.panel`, with compiler diagnostics and
return codes. `KCFLAGS=-UOPLUS_FEATURE_DISPLAY` and a local compiler flag
were superseded by the forced Kona config header because vendor Kbuild also
defines the macro later in the compiler command.

Build environment is Clang/LLD 14.0.7 (`clang-r450784e`), arm64,
`LLVM=1 LLVM_IAS=1 CROSS_COMPILE=aarch64-linux-gnu-`, ThinLTO and
cross-DSO Clang CFI. No configuration changes were made to either prepared
Kbuild tree's .config. The module-only DRM flags enable SDE, DSI, DSC
support through the DSI/SDE compilation units, DSI parser, WB and RSC. DP,
HDCP, MMRM, SDE VM, Iris, Oplus display, rotator and Qualcomm hardware-fence
provider config are off. Software sync files remain enabled. KGSL uses
`config/gki_kona.conf`, which selects KGSL configuration for the driver
containing the A650 core list. The vendor Kbuild also emits its companion
`oplus_sync_fence.ko` in the private source directory. It is outside the
requested artifact list and is absent from the KGSL dependency list.

`V=1` compiler commands and all warnings/errors are in [logs](logs);
the `.rc` files record individual build status. The delivered binaries
are the unstripped Kbuild output. Run `./verify.sh > verification.txt` for
binary ELF, vermagic, symbol, provider CRC, and dependency checks. Its
return code reflects the baseline gate. The optional donor closure is
reported independently in the same file.

Private work trees, source copies, objects and ELF files are retained
for reproduction. No commit, push, device access, DT or Image changes
were made.
