# BakaSU GKI 5.15 Image Build

## Verdict

The requested Image build completed, and its release is exactly
`5.15.197-o-g5f6c469e916c-dirty`. CRC comparison passed for all 1,854 imported
symbols found in the kernel export tables. The deliverable is **blocked for
acceptance as a 126-module set**: the available set has two vermagic values,
and 77 of its 126 modules do not match this kernel release.

## Source and integration

- GKI source HEAD: `5f6c469e916c0443b3336eb8108554c2414e9a31`.
- The original working tree had pre-existing edits in `drivers/of/kexec.c`,
  `kernel/module.c`, and `mm/cont_pte_hugepage.c`, plus untracked
  `arch/arm64/configs/consolidate_defconfig`. They were preserved in the
  isolated source copy; the checkout at `oneplus11_a16` was not modified.
- BakaSU was fetched from `https://github.com/Baka-SU/BakaSU` at
  `1bb23a222b05ee052276c93af33c7fcc4df5e119` (`v4.2.0-rc3`). Its `kernel/`
  and `uapi/` directories are copied into `common/KernelSU/`; the deliverable
  retains the pinned BakaSU Git checkout.
- Integration adds `drivers/kernelsu` as a link to `KernelSU/kernel`, adds
  the KSU Kconfig source and Makefile entry, and builds KSU into the kernel.
  The isolated tree also carries two vendor-source symlink relocations needed
  because the GKI copy is shallower than the original manifest checkout.
- The inherited `kexec.c` patch embeds a stock FDT using an absolute path that
  no longer exists. The copied source path was redirected to the included
  `stock-boot-fdt.dtb`. Its SHA-256 is
  `82692728441a1a0b0623098960dbb0e0e670b6f588d440feda801b9221651700`, equal
  to the frozen evidence copy of that input.
- Full source patch: `ksu-tree.patch`. It contains the BakaSU kernel sources,
  integration edits, and the isolated-copy path adjustments. The `.git` pointer
  used by BakaSU's Kbuild version logic is generated in the working tree and is
  not part of the patch. Source status and full diffstat are in
  `source-status.txt` and `source-diff-stat.txt`.

## Configuration

The new output started from an exact copy of the control `.config`
(`baseline.config`). `olddefconfig` added only KSU settings; see `config.diff`.
The effective settings are:

```text
CONFIG_KSU=y
CONFIG_KSU_MULTI_MANAGER_SUPPORT=y
CONFIG_KSU_TRACEPOINT_HOOK=y
# CONFIG_KSU_DEBUG is not set
# CONFIG_KSU_TOOLKIT_SUPPORT is not set
# CONFIG_KSU_DISABLE_MANAGER is not set
# CONFIG_KSU_DISABLE_POLICY is not set
# CONFIG_KSU_MANUAL_HOOK is not set
# CONFIG_KSU_SUSFS is not set
```

Other KSU defaults retained by Kconfig include
`CONFIG_KSU_FULL_NAME_FORMAT="%TAG_NAME%-%COMMIT_SHA%"`. No non-KSU config
change appears in the diff.

## Build and release proof

`build-ksu.sh` reproduces the build with Android clang r450784e, `ARCH=arm64`,
`LLVM=1`, `LLVM_IAS=1`, `CROSS_COMPILE=aarch64-linux-gnu-`, and `-j12`.
It invokes `olddefconfig` and builds `Image` only; it does not build modules.

```text
include/config/kernel.release: 5.15.197-o-g5f6c469e916c-dirty
Image-ksu SHA-256:              882e50e5873932b4f6a5416ef3d7060dfc25282595a1666c1e8a3399c7a538b4
Image size:                     41 MiB
```

The control output remained unchanged: its Image hash is still
`94c4cc162a5891b9a116fdfd3e1af230874e5a6faccf829ff9a9ba0c6143ef53`, its
`vmlinux` hash is still
`e301aa127094b0c4226fb79b5f3b4f2b0b53b0bcda638233e6c4f88a5c48bb92`, and its
`Module.symvers` hash is still
`b728e000817dc26692a2a6f2dd69fbd8104a47e83cbbcd764f29a23dd79ea90f`.

The successful build log is `build.log`. The first link attempt is retained in
`build-first-link-attempt.log`; it stopped on the inherited absolute FDT path,
which was then redirected to the byte-identical included input. The successful
link emitted nonfatal `resolve_btfids` unresolved-symbol warnings; `make Image`
returned success.

## Export CRC verification

The Image-only build generated `vmlinux.symvers`, not a fresh `Module.symvers`.
The script `verify-abi.py` compares the control `Module.symvers` with the new
built-in export table and records all module undefined symbols. Its results:

- 1,854 imports are present in the GKI kernel export table; all 1,854 CRCs are
  unchanged and none are missing from the new built-in table.
- 683 other undefined imports are absent from both GKI tables, so they have no
  GKI `Module.symvers` CRC to compare here. Their provider was not established
  by this check.
- The direct raw comparison has 8,638 shared entries, all unchanged. Ten
  baseline entries are absent from `vmlinux.symvers`: the `zs_*` exports from
  the `zsmalloc` module. None of the 126 modules imports those ten symbols.
  `derived-Module.symvers` combines the new built-in table with those unchanged
  baseline module-only rows; it is labelled derived and is not represented as
  a file emitted by the Image-only build.

Machine-readable evidence is in `symbol-crc-comparison.tsv`,
`symvers-raw-diff.tsv`, `derived-Module.symvers`, and `abi-summary.json`.
`verify-abi.py` reproduces these comparisons without building modules.

## Module vermagic gate — blocker

The available 126-module bundle is
`../review-battery-20261204/slice-battery-stage3/work/packed-modules/lib/modules/5.15`.
Its actual `modinfo -F vermagic` distribution is:

| Vermagic | Modules |
| --- | ---: |
| `5.15.197-o-g5f6c469e916c-dirty SMP preempt mod_unload modversions aarch64` | 49 |
| `5.15.197-g8b939bbf6d30-dirty SMP preempt mod_unload modversions aarch64` | 77 |

`adsp_loader_dlkm.ko` is an existing module with the expected full vermagic,
byte-for-byte equal to the candidate release plus its enabled module flags.
The 77 modules with the `g8b939bbf6d30` release do not match. This contradicts
the brief's stated module-set vermagic and prevents claiming that the entire
126-module bundle is compatible. `module-vermagic.tsv` lists each module and
`module-vermagic-counts.tsv` summarizes the values.

## Hooks and remaining validation

With `CONFIG_KSU_TRACEPOINT_HOOK=y`, BakaSU registers the `sys_enter`
tracepoint at priority `INT_MIN` and dispatches hooks for `setresuid`,
`execve`, `execveat`, `newfstatat`, and `faccessat`, with the corresponding
compat syscall hooks enabled for arm64. Its built-in ksud integration also
patches `read` and `fstat` syscall entries (and compat equivalents) and
registers the `input_event` kprobe. No SUSFS hooks are enabled.

This is static and build evidence only. A device boot is still needed to prove
the tracepoint registrations and syscall dispatch at runtime, KSU manager
communication, SELinux behavior, root policy operations, and successful loading
of the target vendor modules. No device operation was performed.
