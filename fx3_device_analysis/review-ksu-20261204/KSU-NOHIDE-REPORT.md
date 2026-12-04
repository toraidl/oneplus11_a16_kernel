# KSU no-selinux-hide Image

## Verdict

Built successfully with the selinux_hide feature compiled out. Its boot-time
LSM-slot patch path is gone from the binary, the manual-hook checklist still
passes, the release is unchanged, and the export-CRC gate is PASS. Offline
build evidence only; no device operation was performed.

## Corrected failure attribution

The manual-hook device log patches 8 bytes at `t=0.583 s`, immediately after
`feature: registered handler for selinux_hide (id=4)`. That patch is:

`ksu_selinux_hide_init()` (`selinux_hide.c:171`) ->
`ksu_selinux_hide_prepare()` (`selinux_hide_auto.c:899`) ->
`hook_selinux_status_open()` (`selinux_hide_auto.c:622`) ->
`ksu_patch_text(sel_open_handle_status_slot, ..., sizeof(fn))`
(`selinux_hide_auto.c:632`, 8-byte pointer).

It is selinux_hide's status-open hook, not a syscall hook. This build removes
that entire feature.

## Files touched

All edits are in the build's KSU copy (`common/KernelSU/kernel`); the pinned
BakaSU clone was not modified. File:line anchors are post-edit.

| File | Edit |
| --- | --- |
| `common/KernelSU/kernel/Kbuild:9` | removed `kernelsu-objs += feature/selinux_hide/selinux_hide.o` (line 9 now `feature/shell_su_adb_only.o`) |
| `common/KernelSU/kernel/Kbuild:124-128` | removed the four `kernelsu-objs += hook/<arch>/patch_memory.o` additions; arch if/else kept for the unsupported-arch guard |
| `common/KernelSU/kernel/Kbuild:137` | removed `ifeq ($(KERNEL_TYPE), GKI 2.0)` block that added `hook/lsm_hook_magic.o` |
| `common/KernelSU/kernel/policy/feature.c:22` | removed `[KSU_FEATURE_SELINUX_HIDE] = "selinux_hide",` (line 22 now `shell_su_adb_only`) |
| `common/KernelSU/kernel/core/init.c:37` | removed `#include "feature/selinux_hide/selinux_hide.h"` |
| `common/KernelSU/kernel/core/init.c:101-116` | removed the `hook/lsm_hook_magic.h` include and `ksu_lsm_hook_magic_init()` / `ksu_lsm_hook_magic_exit()` calls; `ksu_lsm_hook_built_in_init()` remains |
| `common/KernelSU/kernel/core/init.c:237-238` | removed `ksu_selinux_hide_init()` (now `ksu_adb_root_init(); ksu_shell_su_adb_only_init();`) |
| `common/KernelSU/kernel/core/init.c:324` | removed `ksu_selinux_hide_exit()` |
| `common/KernelSU/kernel/runtime/boot_event.c:1` | removed the selinux_hide include |
| `common/KernelSU/kernel/runtime/boot_event.c:31-34` | removed `ksu_selinux_hide_handle_post_fs_data()` |
| `common/KernelSU/kernel/runtime/boot_event.c:87` | removed `ksu_selinux_hide_drop_backup_if_unused()` |
| `common/KernelSU/kernel/runtime/ksud_integration.c:1` | removed the selinux_hide include |
| `common/KernelSU/kernel/runtime/ksud_integration.c:258-263` | removed `ksu_selinux_hide_handle_second_stage()` and its backup-timing comment |
| `common/KernelSU/kernel/runtime/ksud_integration.c:277-280` | removed `ksu_selinux_hide_handle_second_stage()` |
| `common/KernelSU/kernel/runtime/ksud_integration.c:310-313` | removed `ksu_selinux_hide_handle_second_stage()` |

`adb_root` was left untouched: `feature/adb_root.c` contains no
`ksu_patch_text` or `ksu_patch_memory` reference. `hook/lsm_hooks.o` is kept
for AUTO setuid/initrc/post-exec LSM hooks. The four manual kernel hooks are
unchanged from `Image-ksu-manual`: `fs/exec.c:1912`, `fs/open.c:411`,
`fs/stat.c:220`, `:441`, `:571`, `:583`, `kernel/reboot.c:329`.

The intentional `same_magic()` patch is untouched
(`kernel/module.c:1323-1324`), and preinit remains disabled
(`common/KernelSU/kernel/preinit/preinit.c:27`).

## Configuration

Identical to the manual build (seeded from `/tmp/e5d9-v8-kernel-out/.config`,
47-line KSU-only delta):

```text
CONFIG_KSU=y
CONFIG_KSU_MULTI_MANAGER_SUPPORT=y
# CONFIG_KSU_TRACEPOINT_HOOK is not set
CONFIG_KSU_MANUAL_HOOK=y
CONFIG_KSU_MANUAL_HOOK_AUTO_SETUID_HOOK=y
CONFIG_KSU_MANUAL_HOOK_AUTO_INITRC_HOOK=y
CONFIG_KSU_MANUAL_HOOK_AUTO_INPUT_HOOK=y
# CONFIG_KSU_SUSFS is not set
```

## Build and release

New output `/tmp/e5-ksu-nohide-out`; the manual output directory was not
reused or modified.

```text
include/config/kernel.release: 5.15.197-o-g5f6c469e916c-dirty
Image-ksu-nohide SHA-256:      c6a983fe9acfcb7113ef70508c8544f0719184eb6d7cf55e8c514ae5ea9ac2f4
Image size:                    42,007,040 bytes
```

The build emitted the same nonfatal `resolve_btfids` warnings as the prior
KSU images and exited 0.

## Static proof

From `Image` and `vmlinux`:

```text
strings "selinux_hide"    : 0 occurrences (both files)
strings "patch dst="      : 0 occurrences (both files)
KernelSU banner           : present ("Initialized with driver version ... Work mode: Built-in")
KernelSU preinit          : present ("KernelSU: preinit: disabled")
```

Symbols (`nm`, exact names): 0 matches for `ksu_patch_text`, `ksu_lsm_hook`,
`ksu_lsm_hook_magic_init/exit`, and every `ksu_selinux_hide_*`. The only
remaining `ksu_lsm_hook*` symbol is `ksu_lsm_hook_built_in_init`, the LSM
registration for AUTO setuid/initrc/post-exec, which does not patch memory.

Compiled KSU objects contain `hook/lsm_hooks.o` but no
`feature/selinux_hide/selinux_hide.o`, no `hook/lsm_hook_magic.o`, and no
`hook/arm64/patch_memory.o`. No feature handler registers id=4, and the
`selinux_hide` name mapping is removed, so the device's
`feature: registered handler for selinux_hide (id=4)` line cannot recur; a
userspace enable request for feature id 4 now returns unsupported.

Manual hooks remain direct calls:

```text
do_execveat_common     bl ksu_handle_execveat
do_faccessat           bl ksu_handle_faccessat
vfs_statx              bl ksu_handle_stat
__arm64_sys_reboot     bl ksu_handle_sys_reboot
__arm64_sys_newfstat   bl ksu_handle_newfstat_ret
__arm64_sys_fstat64    bl ksu_handle_fstat64_ret
```

Checklist output (build log lines 4715-4728):

```text
-- BakaSU: using Manual Hook
-- BakaSU/manual_hook: You are using LSM hooks for setuid hooks.
-- BakaSU/manual_hook: You are using LSM hooks for init rc hooks.
-- BakaSU/manual_hook: You are using input_handler for input hooks.
-- BakaSU/manual_hook: ksu_handle_execveat found
-- BakaSU/manual_hook: ksu_handle_faccessat found
-- BakaSU/manual_hook: ksu_handle_stat found
-- BakaSU/manual_hook: ksu_handle_newfstat_ret found
-- BakaSU/manual_hook: ksu_handle_fstat64_ret found
-- BakaSU/manual_hook: ksu_handle_sys_reboot found
```

No `You lost ... hook`, no incompatible-hook error.

## Export CRC verdict

**PASS.** `vmlinux.symvers` is byte-identical to `/tmp/e5-ksu-out`
(SHA-256 `88cb4810380895c5a796989f415fb3b92b47ffbbcd042e1326de07ea73d351c3`,
`diff` empty). Detailed comparator against
`/tmp/e5d9-v8-kernel-out/Module.symvers`: `crc_gate: PASS`, 1,854 imported
kernel symbols unchanged, 0 changed, 0 missing.

The pre-existing 126-module vermagic gate still reports FAIL (49 vs 77
modules); modules were not rebuilt and this is unchanged by this cut.

## Risks and limits

- Offline build only: no boot, no KSU manager, no SELinux runtime check.
- Feature id 4 (`selinux_hide`) is now permanently unsupported by this kernel;
  a userspace request to enable it will fail instead of patching LSM slots.
- This isolated source copy is now manual-hook-only: removing
  `patch_memory.o` means it will not link a tracepoint Syscall Redirect build.
- `kernelsu.preinit=1` on the cmdline re-enables the preinit runner; default
  remains disabled.
- The 77/126 module vermagic mismatch remains a module-bundle blocker.
