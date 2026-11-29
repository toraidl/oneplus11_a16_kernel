# Device operation authorization

## Standing authorization (2026-11-29)

User granted standing approval for device operations on the Find X3
(`7f95dee9`, PEDM00 / OP4E5D / kona / SM8250):

> "后续可以直接推进项目，不用再向我询问手机操作授权，我允许你和子代理操作"
> "包括刷写"

### Covered
- adb read-only inspection and evidence capture
- `adb reboot bootloader` / `fastboot reboot`
- `fastboot boot <image>` temporary boots (no partition write)
- kexec-based second-kernel experiments and their capture/recovery loop
- the strict runner's STOP_ALL_TESTS lifecycle, including clearing it after a
  root cause is established and recorded
- `fastboot flash` of experimental images and partition writes, as explicitly
  extended by "包括刷写"

### Still requires explicit approval
- unlocking/relocking the bootloader or wiping userdata
- changing slot metadata or vbmeta/verity state
- any operation with no tested recovery path back to stock #155

### Rules that remain in force
- one reviewed run per image; no unbounded retries
- preserve first-run evidence; never overwrite a capture
- record root cause before clearing STOP_ALL_TESTS
- no secrets in delegated task text
- prefer `fastboot boot` (temporary) over `fastboot flash` unless persistence is
  actually required by the experiment, and state why when flashing
