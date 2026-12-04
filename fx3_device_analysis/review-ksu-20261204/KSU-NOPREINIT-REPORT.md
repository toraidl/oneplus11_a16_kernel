# KSU preinit-off Image

## Change and build

Changed only `common/KernelSU/kernel/preinit/preinit.c`:

```diff
-static bool ksu_preinit_enabled = true;
+static bool ksu_preinit_enabled = false;
```

The `module_param_named(preinit, ksu_preinit_enabled, bool, 0)` remains, so
`kernelsu.preinit=1` can explicitly re-enable preinit. No kernel config changed;
the new output `.config` is byte-identical to the prior KSU build. The build
used the same Android clang r450784e Image command and a fresh output directory
at `/tmp/e5-ksu-nopreinit-out`.

- Release: `5.15.197-o-g5f6c469e916c-dirty`
- Artifact: `Image-ksu-nopreinit`
- SHA-256: `a875ad481869c8b6edf8bdcfed5ba7c30d9446f8413621d8892273f01a13dc98`

## ABI verdict

**PASS.** The new Image-only build's `vmlinux.symvers` has 8,638 rows, exactly
matching the previous KSU build's table: identical SHA-256
`88cb4810380895c5a796989f415fb3b92b47ffbbcd042e1326de07ea73d351c3`, with zero
added, removed, or CRC-changed exports. The repeated comparison of the original
control `Module.symvers` against the new `vmlinux.symvers` also found zero CRC
changes and zero missing imported kernel symbols (1,854 imported kernel symbols
checked).

The wider 126-module validator still reports its pre-existing vermagic gate
failure: 49 modules match this release and 77 carry
`5.15.197-g8b939bbf6d30-dirty`. The CRC verdict is independent of that module
compatibility issue; modules were not rebuilt.

## Binary evidence

- `vmlinux` and the delivered `Image` contain `KernelSU: preinit: disabled`,
  `KernelSU: preinit: exec runner via %s`, and the built-in driver banner
  `KernelSU: Initialized with driver version: ... Work mode: Built-in ...`.
- `ksu_preinit_init` disassembly loads the `ksu_preinit_enabled` byte and uses
  `cbnz` to enter runner staging only when enabled. With its default in BSS
  (zero), execution falls through to the `preinit: disabled` printk and
  returns. The `__param_preinit` and `__param_str_preinit` symbols remain in
  `vmlinux`.
- The banner and retained KSU syscall/module code confirm the built-in KSU
  driver remains present. This change disables only the default preinit path;
  post-fs-data/service handling remains in the integration.

## Risk and exact device check

This was an offline build; it does not prove the device boot or runtime KSU
behavior. An explicit `kernelsu.preinit=1` boot argument restores the suspect
runner path and its hang risk. The separate mixed-vermagic module issue above
also remains unresolved.

After an authorized boot, `dmesg` must show `preinit: disabled` and must have no
`exec runner via` line. Check with:

```sh
dmesg | grep -F 'KernelSU: preinit: disabled'
! dmesg | grep -F 'KernelSU: preinit: exec runner via'
```
