# KSU manual-hook Image

## Verdict

The manual-hook image built successfully. `manual_hook_check.mk` reported every
required hook found, the release is exactly
`5.15.197-o-g5f6c469e916c-dirty`, and the export-CRC gate passes with zero
changed, added or missing kernel imports. This is offline build evidence only;
no device operation was performed.

## Source identity

- Source tree used for the build: isolated copy at
  `review-ksu-20261204/common`, GKI HEAD
  `5f6c469e916c0443b3336eb8108554c2414e9a31`, with the pinned BakaSU
  `1bb23a222b05ee052276c93af33c7fcc4df5e119` under `common/KernelSU`.
- The real `oneplus11_a16/kernel_platform/common` checkout was not modified.
- The intentional local `same_magic()` patch is untouched:
  `common/kernel/module.c:1323` `/* fx3: accept any vermagic */` and
  `:1324` `return 1;`.

## Configuration

The new output `/tmp/e5-ksu-manual-out` was seeded from
`/tmp/e5d9-v8-kernel-out/.config`, then `olddefconfig` ran. The only delta is
the KernelSU block (47 added lines, all KSU settings/menu comments):

```text
CONFIG_KSU=y
# CONFIG_KSU_DEBUG is not set
# CONFIG_KSU_TOOLKIT_SUPPORT is not set
CONFIG_KSU_FULL_NAME_FORMAT="%TAG_NAME%-%COMMIT_SHA%"
# CONFIG_KSU_DISABLE_MANAGER is not set
# CONFIG_KSU_DISABLE_POLICY is not set
CONFIG_KSU_MULTI_MANAGER_SUPPORT=y
# CONFIG_KSU_TRACEPOINT_HOOK is not set
CONFIG_KSU_MANUAL_HOOK=y
# CONFIG_KSU_SUSFS is not set
CONFIG_KSU_MANUAL_HOOK_AUTO_SETUID_HOOK=y
CONFIG_KSU_MANUAL_HOOK_AUTO_INITRC_HOOK=y
CONFIG_KSU_MANUAL_HOOK_AUTO_INPUT_HOOK=y
```

There is no `CONFIG_KSU_MANUAL_HOOK_AUTO_KPROBES_HOOK` in this BakaSU revision.
Preinit is disabled by default in the already-integrated source,
`common/KernelSU/kernel/preinit/preinit.c:27`
(`static bool ksu_preinit_enabled = false;`); that file was not changed by this
build, and the `module_param_named(preinit, ...)` override remains.

## Manual hooks

Calls added (file:line; extern declarations immediately above each call):

| Hook | Location | Mode |
| --- | --- | --- |
| `ksu_handle_execveat` | `fs/exec.c:1912` (extern `:1896`) | direct call in `do_execveat_common` |
| `ksu_handle_faccessat` | `fs/open.c:411` (extern `:398`) | direct call in `do_faccessat` |
| `ksu_handle_stat` | `fs/stat.c:220` (extern `:203`) | direct call in `vfs_statx` |
| `ksu_handle_newfstat_ret` | `fs/stat.c:441` (extern `:204`) | direct call in `__arm64_sys_newfstat` |
| `ksu_handle_fstat64_ret` | `fs/stat.c:571` (extern `:207`) | direct call in `__arm64_sys_fstat64` |
| `ksu_handle_stat` (32-bit) | `fs/stat.c:583` | direct call in `fstatat64` |
| `ksu_handle_sys_reboot` | `kernel/reboot.c:329` (extern `:317`) | direct call in `__arm64_sys_reboot` |
| setuid | LSM `task_fix_setuid` | `common/KernelSU/kernel/hook/lsm_hooks.c` (`ksu_task_fix_setuid`) |
| init rc | LSM `file_permission` | `common/KernelSU/kernel/hook/lsm_hooks.c` (`ksu_file_permission`) |
| post-exec | LSM `bprm_committed_creds` | `common/KernelSU/kernel/hook/lsm_hooks.c`; `KSU_COMPAT_NO_POST_EXECVE_HOOK` is set because `fs/exec.c` carries no `ksu_handle_post_execve` string |
| input | `input_handler` | `CONFIG_KSU_MANUAL_HOOK_AUTO_INPUT_HOOK=y`; no `drivers/input/input.c` edit |

Incompatible-hook guards are clean: `fs/read_write.c` has no
`ksu_vfs_read_hook`, `security/selinux/hooks.c` has no `is_ksu_transition`,
and `security/security.c` has no `ksu_handle_rename`.

## Checklist output

From the build log (`/tmp/e5-ksu-manual-build.log`, lines 4732-4741):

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

No `You lost ... hook` line and no incompatible-hook error appears.

## Build and release

Build command (Android clang r450784e, `-j12`, `Image` only):

```sh
make -C common O=/tmp/e5-ksu-manual-out ARCH=arm64 LLVM=1 LLVM_IAS=1 \
    CROSS_COMPILE=aarch64-linux-gnu- -j12 Image
```

The link emitted the same nonfatal `resolve_btfids` unresolved-symbol warnings
as the prior KSU images. `make` exited 0.

```text
include/config/kernel.release: 5.15.197-o-g5f6c469e916c-dirty
Image-ksu-manual SHA-256:      e95a74dd2bfa7b37c5f8d071ee6d65ac0ecc077438069e0ac76630a78bee2200
Image size:                    42,007,040 bytes
```

## Binary evidence

Present in both `Image` and `vmlinux`:

```text
KernelSU: Initialized with driver version: %u, full_version: %s, ABI: %s, Work mode: Built-in, ksu_uapi_version: %d
KernelSU: preinit: disabled
```

Syscall hooks are direct calls (LLVM objdump of `vmlinux`):

```text
do_execveat_common     bl ksu_handle_execveat
do_faccessat           bl ksu_handle_faccessat
vfs_statx              bl ksu_handle_stat
__arm64_sys_reboot     bl ksu_handle_sys_reboot
__arm64_sys_newfstat   bl ksu_handle_newfstat_ret
__arm64_sys_fstat64    bl ksu_handle_fstat64_ret
```

No tracepoint syscall machinery is present: `nm` finds zero of
`ksu_syscall_hook_init`, `syscall_hook_manager`, `tp_marker`,
`register_trace_sys_enter`, and the object list contains no
`hook/arm64/syscall_hook.o`, `hook/syscall_hook_manager.o`,
`hook/syscall_event_bridge.o` or `hook/tp_marker.o`.

`ksu_patch_text` is still linked, but in this configuration all its call sites
are SELinux-hide/LSM plumbing: the `write_op` table patches in
`selinux_hide_auto.c:798` and `:808`, and the LSM hook slot patch in
`ksu_lsm_hook()` (`kernel/hook/lsm_hook_magic.c:69`, 8-byte writes). The
syscall-table patching path (`ksu_patch_text` on `ksu_syscall_table[nr]` in
`hook/arm64/syscall_hook.c`) is not built. Thus the manual image no longer
relies on text patching for the syscall hooks; the hooks are direct `bl` call
sites in the four edited files.

## Export CRC verdict

**PASS.** The new Image-only build produced 8,638-row `vmlinux.symvers` with
SHA-256 `88cb4810380895c5a796989f415fb3b92b47ffbbcd042e1326de07ea73d351c3`,
byte-identical to `/tmp/e5-ksu-out/vmlinux.symvers` (`diff` empty). The
detailed comparator (`verify-abi.py`, run from `/tmp/ksu-abi-check` against
`/tmp/e5d9-v8-kernel-out/Module.symvers`) reports `crc_gate: PASS`:

- 1,854 imported kernel symbols: all unchanged, 0 changed, 0 missing.
- 683 imports absent from both GKI tables (outside-kernel providers).
- 10 module-only exports preserved from the unchanged control table.

The separate 126-module vermagic gate still reports `FAIL` (49 modules with
`5.15.197-o-g5f6c469e916c-dirty`, 77 with
`5.15.197-g8b939bbf6d30-dirty`). That is the pre-existing module-bundle
condition recorded in `KSU-REPORT.md`, unchanged by this build; modules were
not rebuilt. It does not affect the export-CRC verdict, but it still blocks
claiming the full 126-module set matches this kernel.

## Risks and limits

- Offline build only: no boot, no KSU manager communication, no SELinux
  runtime, no module-load test.
- The manual image removes the syscall-entry text patch path, but SELinux hide
  still uses `ksu_patch_text` with 8-byte slot writes when that feature is
  enabled. If the observed `patch dst=... len=8` log came from SELinux hide
  rather than the syscall table, that patch can recur when the feature is
  enabled.
- `kernelsu.preinit=1` on the cmdline re-enables the suspect preinit runner;
  default remains disabled.
- The 77/126 vermagic mismatch above remains a module-bundle blocker.

## Files

- `Image-ksu-manual` (42007040 bytes)
- `ksu-manual.patch` (complete diff of `fs/exec.c`, `fs/open.c`, `fs/stat.c`,
  `kernel/reboot.c`; 50 insertions; verified with `patch --dry-run` against a
  pristine copy of the four files)
- `SHA256SUMS` entries for both artifacts
