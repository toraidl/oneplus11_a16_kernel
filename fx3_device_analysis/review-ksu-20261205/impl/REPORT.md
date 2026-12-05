# Upstream KernelSU v3.2.2 offline implementation report

Date: 2026-12-05  
Scope: offline integration, build, ABI validation, and boot-image packing for the Find X3 5.15.197 port. **No device was accessed, no adb/fastboot command was run, no partition was written, no service was changed, and no git commit was made.**

## 1. Result

The requested upstream KernelSU boot candidate was produced:

- Boot candidate: `/home/bruce/kernel_build/fx3_device_analysis/review-ksu-20261205/impl/boot-stage13-touch-neon4-ksu-v3.2.2.img`
- SHA-256: `71340eb8bffc56eb0682dd0f94b85294967391ea100938846abd0252972bd33b`
- Size: `98,840,576` bytes, below the `100,663,296` byte cap by `1,822,720` bytes
- Embedded KSU kernel Image: `Image-ksu-v3.2.2`
- KSU Image SHA-256: `6f1c834c48037d43175b3632437ddc2bf80ec042d2c0438ba2fa2c5cad2247f5`
- KSU Image size: `42,023,424` bytes
- Kernel release in both control and KSU outputs: exactly `5.15.197-o-g5f6c469e916c-dirty`
- KernelSU driver version compiled into the build: `32425` (`30000 + 2425` commits), not fallback version `16`

Validation result in `validation.json`:

```text
PASS_WITH_INHERITED_MODULE_LOADER_EXCEPTIONS_REQUIRED
```

This means the fresh ABI evidence is clean for the boot-relevant cohort, but a diagnostic boot requires explicit coordinator review of inherited module-loader exceptions. This is **not** an unconditional boot approval.

## 2. Exact provenance

### Kernel source

- Base tree: `/home/bruce/kernel_build/.kernel-sources/e5-src`
- Private copy used: `/home/bruce/kernel_build/fx3_device_analysis/review-ksu-20261205/build-v3.2.2/e5-src`
- The original `.kernel-sources/e5-src` tree was not edited.
- `oneplus11_a16/kernel_platform/common` was not used as the build source.
- Base Image input SHA-256: `c64f82f99ab3632425696ecd05cb28cbe0e8937e87d3fa947ea2cbc982cca5ce`
- Base `.config` SHA-256: `ca6e9ec878b736d0933127b86116f2dc804c1e3235f0980a613d2b48c23c8d70`
- Baseline `vmlinux.symvers` SHA-256: `88cb4810380895c5a796989f415fb3b92b47ffbbcd042e1326de07ea73d351c3`
- `.scmversion` content preserved after `mrproper`: `-o-g5f6c469e916c-dirty`

### KernelSU upstream pin

- Repository: `https://github.com/tiann/KernelSU.git`
- Tag: `v3.2.2`
- Commit: `45910a5dff1ecf275d7f1f3d5bf774af073d915b`
- `git describe`: `v3.2.2`
- `git rev-list --count HEAD`: `2425`
- Computed driver version: `32425`
- Clone is full/non-shallow and was clean at the pin.
- No BakaSU fork, manual-hook option, preinit runner, or SELinux-hide feature was imported. Static search evidence is in `ksu-static-evidence.txt`. The single `preinit` string in either Image is the unrelated upstream kernel parameter `rcutree.gp_preinit_delay`, present in both control and KSU Images.

### Integration delta

The upstream checkout is unmodified. Integration consists only of:

1. `drivers/kernelsu -> ../KernelSU/kernel` relative symlink;
2. one `source "drivers/kernelsu/Kconfig"` line before the Device Drivers `endmenu`;
3. one `obj-$(CONFIG_KSU) += kernelsu/` line in `drivers/Makefile`.

See `integration-two-file.diff`.

One build-system issue was found and resolved without editing upstream: upstream v3.2.2 uses `-I$(src)/include`, but in this out-of-tree kernel build `$(src)` is output-relative for the symlinked driver directory, so `klog.h` and `uapi/app_profile.h` were not found. The minimal correction was a make-command include path:

```sh
KCFLAGS="-I/home/bruce/kernel_build/fx3_device_analysis/review-ksu-20261205/build-v3.2.2/e5-src/drivers/kernelsu/include"
```

Evidence: `BUILD-ISSUE-KCFLAGS.txt`, `verbose-ksu-object.log`, `ksu-object-test.log`. This affected include lookup only. It did not patch KernelSU source, change hook mode, change version logic, or alter exported ABI.

### Toolchain and build settings

- Android clang `r450784e`, clang `14.0.7`
- LLD `14.0.7`
- `ARCH=arm64 LLVM=1 LLVM_IAS=1 CROSS_COMPILE=aarch64-linux-gnu-`
- ThinLTO and CFI retained: `CONFIG_LTO_CLANG_THIN=y`, `CONFIG_CFI_CLANG=y`, `CONFIG_CFI_CLANG_SHADOW=y`
- `CONFIG_MODVERSIONS=y`; `CONFIG_MODULE_FORCE_LOAD` remains unset
- `CONFIG_KPROBES=y`, `CONFIG_KRETPROBES=y`, `CONFIG_HAVE_SYSCALL_TRACEPOINTS=y`, `CONFIG_TRACEPOINTS=y`, `CONFIG_EXT4_FS=y`, `CONFIG_KALLSYMS_ALL=y`
- `CONFIG_FTRACE_SYSCALLS` remains unset; upstream uses the arm64 syscall-table dispatcher reached through the `sys_enter` tracepoint, not ftrace syscall events
- Build metadata pinned to the baseline: user `bruce`, host `bruce-GEM12`, version `#18`, timestamp `Sat Dec 5 11:53:06 CST 2026`
- Full compile identity is byte-identical in `compile.h-control` and `compile.h-ksu`

### Config delta

- Baseline -> control: only explicit `CONFIG_KSU=n` (`# CONFIG_KSU is not set` in the embedded config)
- Control -> KSU: `CONFIG_KSU=y`; `CONFIG_KSU_DEBUG`, `CONFIG_KSU_DISABLE_MANAGER`, and `CONFIG_KSU_DISABLE_POLICY` explicitly disabled
- Evidence: `config-base-to-control.diff`, `config-control-to-ksu.diff`, `config-review.txt`
- Config hashes:
  - control `aebc6069f5dacbab8f473b9e377f8345440e7a739dbed1f623c9102037a364bf`
  - KSU `b845bd3f76719b789027cbc75c4044914adc1ed0c684841c66c52982823f6d01`

## 3. Control and KSU build evidence

Control no-KSU build:

- Image SHA-256: `5c1e7667fa15ee20151af43fc2c6b9974c25a00685ed9f21acdef8bda9f8e141`
- Image size: `41,875,968` bytes
- `vmlinux` SHA-256: `be7930c464f64c17a215f7670035f52d8c99a33d956cc7637e1e85a03df4b28e`
- `vmlinux.symvers` SHA-256: `88cb4810380895c5a796989f415fb3b92b47ffbbcd042e1326de07ea73d351c3`
- Zero `KernelSU`/`kernelsu` strings in Image and zero KSU symbols in System.map
- `FX3SEL` count `52`; `Geni-I2C` count `2`

KSU build:

- Image SHA-256: `6f1c834c48037d43175b3632437ddc2bf80ec042d2c0438ba2fa2c5cad2247f5`
- Image size: `42,023,424` bytes
- `vmlinux` SHA-256: `440658f23f146633d53fd9878fcc046573667bef30ffe8ec6048adc90691f08d`
- `vmlinux.symvers` SHA-256: `88cb4810380895c5a796989f415fb3b92b47ffbbcd042e1326de07ea73d351c3`
- System.map contains 263 KSU-related symbol lines; control contains zero
- `hook_manager: sys_enter tracepoint registered` string is present once
- `FX3SEL` count remains `52`; `Geni-I2C` count remains `2`
- No `selinux_hide` strings

The control Image is not byte-identical to baseline `c64f82f9`. This is expected and accounted for: the control must explicitly embed the new KernelSU menu block with `# CONFIG_KSU is not set`, and the private-copy out-of-tree build also carries different debug-path metadata in the large `vmlinux`. The decisive ABI evidence is stronger than a release banner: both fresh control and KSU `vmlinux.symvers` files are byte-identical to the working 8,638-row baseline, with zero missing rows, zero changed rows, and zero additions. Release, compile identity, required config, and FX3/GENI markers are also preserved.

## 4. Module cohort and ABI gate

Machine-readable evidence is in:

- `validation.json`
- `work/module-imports.tsv` (all versioned import rows)
- `validate-run.log`

### Fresh kernel export table

For both control and KSU builds, compared against the working 8,638-row baseline by symbol, CRC, owner, export kind, and namespace:

- missing rows: `0`
- changed rows: `0`
- additions: `0`
- control-vs-KSU difference: `0`
- actual fresh KSU `vmlinux` exports/CRCs match its emitted `vmlinux.symvers`

### Boot-relevant cohort

The boot-relevant set is the 125 active `modules.load` ramdisk ELFs plus the two camera late-load ELFs (`camcc-sm8250.ko`, `camera.ko`): 127 ELFs total.

Across 8,678 `__versions` records in that set:

- CRC mismatches: `0`
- unresolved version records: `0`
- unresolved strong undefined symbols: `0`
- provider not in dependency closure: `0`
- load-order errors: `0`
- vmlinux/module export collisions: `0`
- module/module duplicate export collisions: `0`
- provider swaps versus baseline: `0`
- new unresolved imports versus baseline: `0`
- new CRC mismatches versus baseline: `0`
- CRC owner-value changes versus baseline: `0`

All 128 packed ramdisk ELFs, and all 139 scanned ELFs including the external camera/Wi-Fi diagnostic files, carry `module_layout` CRC `0x0222dd63`.

### Vermagic cohort

The exact touch-neon4 ramdisk still contains 128 ELFs:

- 51 with the exact current vermagic `5.15.197-o-g5f6c469e916c-dirty SMP preempt mod_unload modversions aarch64`
- 77 with the inherited older vermagic `5.15.197-g8b939bbf6d30-dirty SMP preempt mod_unload modversions aarch64`
- zero unexpected third vermagic values
- zero new vermagic mismatches introduced by this build

The strict vermagic gate therefore remains false, exactly as inherited. The 77-module list is embedded in `validation.json` under `module_cohort.vermagic.ramdisk_inherited_mismatch_modules`.

### Inactive and non-candidate diagnostics

Three packed ramdisk ELFs are not in `modules.load`: inactive `i2c-qcom-geni.ko` and the two nested `fx3_override` touch loader ELFs. The two nested override ELFs carry six unresolved versioned/strong symbols (`get_project`, `verified_bootstate`, `request_firmware_select`, `opticalfp_irq_handler`, `panel_event_notifier_register`, `panel_event_notifier_unregister`). These are pre-existing, inactive-in-this-image data-loader artifacts; the active 125-module closure is clean.

The nine external Wi-Fi ELFs were scanned only as diagnostics; they are **not** packed in this boot candidate. Against the unchanged baseline provider cohort they retain the known Route-A mismatch state:

- 19 peer-provider CRC mismatches against old ramdisk `qrtr`/`qmi_helpers`/`mhi` providers
- 2 additional `wireless_send_event` CRC mismatches against the kernel export, total 21
- 18 unresolved MHI-controller imports
- zero new mismatches or unresolved imports caused by the KSU kernel

This does not qualify the external Wi-Fi cohort for use with this candidate. Wi-Fi remains a separate review line.

### Module-loader policy finding — explicit review required

`kernel/module.c` in the private copy is byte-identical to the working baseline (`a56a6420477f9cc55df3342d0fabbba770c7b396491a80b6363b1e592555bca4`). That baseline already contains two unconditional loader bypasses:

1. `same_magic()` has `/* fx3: accept any vermagic */ return 1;`
2. `check_version()` has `/* fx3: bypass all module version/crc checks for cross-tree vendor modules */ return 1;` before the real CRC comparison, making the CRC logic textually present but unreachable

These bypasses were **not introduced** by the KernelSU integration and were not used as ABI evidence here. The offline ELF/CRC/dependency analysis above is therefore the meaningful gate. Nevertheless, the candidate inherits a kernel that would accept vermagic and CRC mismatches at runtime. A diagnostic boot requires explicit coordinator acceptance of this inherited policy. Full ABI acceptance requires a strictly matching rebuilt module cohort and a separate reviewed decision on whether to remove or retain those baseline loader bypasses; removing them was outside this task because it would change the known-working kernel beyond the requested KSU integration.

## 5. Boot-image packing evidence

Base image:

- `/home/bruce/kernel_build/fx3_device_analysis/review-touch-geni-20261205/touch-neon4/boot-stage13-touch-neon4.img`
- SHA-256 `775f4250d68dc3707e9a390bf19d4a8a21b001e078e2bcae113217b17bee2209`
- size `98,693,120` bytes

Only the kernel payload was replaced. Readback validation passed:

- kernel readback exact: `6f1c834c48037d43175b3632437ddc2bf80ec042d2c0438ba2fa2c5cad2247f5`
- ramdisk exact: `4934fc3d80d72d77a680d983d1b431aefdd54d1720d87b59349a498d6869c1ce`
- DTB exact: `3157c2de649fd5fe1124e6203709c13b57244a2445235947d4e8803ca38160d2`
- 140-byte bootconfig footer exact: `87929f6a915f38953e0bccf23099acbce703c95e6d8981e7c6d7d7d2fa02a22c`
- bootconfig payload exact
- CPIO member order exact
- second and recovery_dtbo remain empty
- only header offsets `[9, 10]` differ, inside the kernel-size field; the kernel grew by `147,456` bytes and the image grew by the same amount
- image size `98,840,576` bytes is below cap

See `pack-validation.json` and `pack-validate.log`.

## 6. Exact boot command for the coordinator

Do **not** flash. First verify that exactly one intended device is present in fastboot mode and record its serial as `$verified_fastboot_serial`. Then run exactly one reviewed boot:

```sh
fastboot -s "$verified_fastboot_serial" boot /home/bruce/kernel_build/fx3_device_analysis/review-ksu-20261205/impl/boot-stage13-touch-neon4-ksu-v3.2.2.img
```

Never use `fastboot flash` for this candidate.

## 7. Manager, ksud, and UAPI assessment

This cannot be fully verified offline because device access was forbidden. The accurate status is **unverified, with a concrete compatibility risk**.

Local pre-existing evidence shows the stock baseline kernel was already running a newer downstream KernelSU implementation:

- `stock-noise-baseline-20261203/dmesg-stock.txt` records driver version `35259`
- full version `v4.2.0-rc3-548d1dda-dirty`
- `ksu_uapi_version: 6`
- feature lines including `selinux_hide`

This candidate is original upstream `v3.2.2`, driver version `32425`. Its UAPI header exposes IOCTLs `'K',1` through `'K',19`; `GET_INFO` returns version/flags/features, but there is no explicit UAPI-version negotiation and no downstream `GET_FULL_VERSION`/UAPI-v6 interface. Therefore:

- the existing `/data/adb/ksud` is likely newer/different and may issue ioctls or expect behavior not present in upstream v3.2.2;
- the installed manager may recognize the package/signature but cannot be assumed fully compatible;
- root escalation may still work at the kernel hook level even if manager/ksud feature negotiation is incomplete, but that must not be claimed before runtime evidence;
- do not overwrite or downgrade user-installed manager/ksud state without explicit review.

Static v3.2.2 manager pin compiled into the kernel:

- package namespace: `me.weishu.kernelsu`
- expected v2 signing-certificate size: `0x033b`
- expected v2 signing-certificate SHA-256: `c371061b19d8c7d7d6133c6a9bafe198fa944e50c1b31c9d8daa8d7f1fc2d2d6`

Coordinator preflight/runtime verification steps:

1. Before boot, inventory but do not modify `/data/adb/ksud`, `/data/adb/ksu`, and the installed `me.weishu.kernelsu` package/version/signature.
2. After boot, capture kernel `GET_INFO` evidence indirectly through the manager/ksud state and directly through any available reviewed diagnostic wrapper if one exists.
3. Confirm whether the manager shows the driver as active and reports version `32425`/`v3.2.2`.
4. Confirm `su` reaches uid/gid 0 and the manager sees the same allowlist state.
5. If the installed manager is absent or cannot talk to the driver, use only a reviewed official upstream v3.2.2 manager build. Do not modify `/system` or `/vendor`. If Android blocks a downgrade or signer mismatch, stop and review rather than forcing replacement.
6. Preserve the exact package version, signature digest, `/data/adb/ksud` hash, and manager screen/CLI output as first-run evidence.

## 8. Coordinator runtime checklist

Preserve first-run evidence before any retry. Suggested checks:

1. Identity and boot progress
   - `uname -r` is exactly `5.15.197-o-g5f6c469e916c-dirty`
   - `getprop sys.boot_completed` becomes `1`
   - boot progresses beyond the historical 4.1–4.5 s halt window; no stop at approximately 4.079/4.18/4.23/4.57 s
   - SELinux remains `Enforcing` unless the baseline already documents otherwise

2. KSU initialization
   - `hook_manager: ksu_hook_manager_init called`
   - `hook_manager: sys_enter tracepoint registered`
   - no `failed to register sys_enter tracepoint`
   - `/system/bin/init second_stage executed`
   - `exec zygote, /data prepared, second_stage: 1` or equivalent post-fs-data progression
   - no preinit-runner lines and no `selinux_hide` feature lines (these belong to the rejected downstream/failure branches)

3. Root and manager
   - `su`/`uid=0` result recorded
   - manager active/inactive state and reported driver version recorded
   - installed package version/signature and `/data/adb/ksud` inventory/hash recorded
   - any ioctl/UAPI failure text preserved exactly

4. Module loading
   - every `insmod` return code in the runtime loader log
   - `/proc/modules` inventory
   - zero new `Unknown symbol`, `disagrees about version`, or module-layout failures beyond the documented inactive/external diagnostic sets
   - remember that runtime insmod success is not ABI proof because the inherited kernel bypasses vermagic/CRC enforcement

5. Hardware regression checks
   - touch client `3-004b` or the documented actual bus/address appears
   - touch input device/event stream present
   - `kona-mtp-snd-card` and playback path remain present
   - display composition, brightness, and panel input path have no regression

6. Watchdog/camera hygiene
   - `watchdog_cancel rc=0` recorded
   - `/dev/fx3-e5bq-watchdog.cancel` exists only after boot completion
   - same boot survives beyond 1000 s if charge permits
   - camera service is not stopped

7. Return path
   - preserve logs/captures and boot back to the reviewed stock `#155` path after the single run

## 9. Camera/watchdog ramdisk nuance

The touch-neon4 ramdisk was deliberately kept byte-identical. Its embedded `fx3-persist.sh` still contains a now-inert camera-provider stop block. Runtime stage13 init actually execs `/data/local/tmp/fx3log/capture.sh`, not the ramdisk script. The live replacement script documented in `PROGRESS.md` (`sha 7416594e`) cancels the watchdog after boot completion and intentionally leaves the camera service running. Because this task was forbidden to touch the device or alter the ramdisk, no attempt was made to “fix” that divergence here. The coordinator must verify the live `/data/local/tmp/fx3log/capture.sh` hash/state before boot rather than relying on the ramdisk copy.

## 10. Risks and open items

1. The candidate has not been booted; the 4.1–4.5 s halt question remains open until exactly one reviewed runtime boot.
2. Inherited unconditional vermagic and CRC bypasses mean runtime `insmod rc=0` is weak evidence. The offline static gate is clean for the boot-relevant cohort, but the loader policy itself requires explicit review.
3. Strict vermagic validation still fails for the inherited 77-ELF cohort. This is pre-existing, not new, but must not be silently accepted as full ABI compliance.
4. Existing stock `ksud`/manager belongs to a newer downstream KernelSU/UAPI line; compatibility with upstream v3.2.2 is unverified and potentially incomplete.
5. The external Wi-Fi module set is not qualified for this candidate and was not included.
6. The two inactive nested touch override ELFs retain pre-existing unresolved imports; they are not part of `modules.load` in this image.
7. The upstream v3.2.2 out-of-tree include-path defect required the documented `KCFLAGS` build correction. This is a build-command correction, not a source patch, but it is part of exact reproduction provenance.
8. This delivery intentionally did not alter the ramdisk, camera scripts, Wi-Fi/camera/charging review artifacts, or any source tree in place.

## 11. Deliverable index

Primary deliverables in `/home/bruce/kernel_build/fx3_device_analysis/review-ksu-20261205/impl/`:

- `boot-stage13-touch-neon4-ksu-v3.2.2.img` — boot candidate
- `Image-ksu-v3.2.2` — KSU kernel Image
- `Image-control-noksu-v3.2.2` — rebuilt no-KSU control Image
- `validation.json` — module cohort/CRC/vermagic/provider evidence
- `work/module-imports.tsv` — all scanned import rows
- `pack-validation.json` — boot-image readback evidence
- `SHA256SUMS` — artifact hashes
- `REPORT.md` — this report
- `build-ksu-v322.sh` — reproducible integration/build recipe
- `pack-ksu-v322.py` — boot packer/readback validator
- `validate-ksu-v322.py` — ABI/module cohort validator
- `config-ksu-v3.2.2`, `config-control-noksu`, config diffs and `config-review.txt`
- `vmlinux-ksu-v3.2.2`, `vmlinux-control-noksu`, System.map and symvers artifacts
- build logs, pin evidence, integration diff, Kbuild issue evidence, and final binary evidence
