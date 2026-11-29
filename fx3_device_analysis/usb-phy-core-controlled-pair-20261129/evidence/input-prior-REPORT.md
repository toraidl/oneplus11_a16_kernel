# USB PHY core private build — incremental report

Date: 2026-11-29. Exclusive writable directory:
`/home/bruce/kernel_build/fx3_device_analysis/usb-phy-core-private-build-20261129/`.

## 0. Current status

**Status: implementation/build in progress; no device-ready claim.** No ADB,
fastboot, ARTEMIS, device preparation/boot, SMC, MMIO access, manual module load,
or device-side command has been or will be performed by this worker. No subagent,
Git checkout/worktree/branch, shared-source edit, shared Kbuild-output edit,
`PROGRESS.md` edit, old-image/candidate edit, or cleanup of old artifacts has been
or will be performed. All new outputs are confined to the exclusive directory above.

This report is intentionally written before the bounded builds. Later sections will
be appended with exact command/env/config/source hashes, build logs, host regression
results, Image/vmlinux binding, ABI results, optional package readback, and a final
HOLD/reviewable verdict.

## 1. Inputs accepted

Input review/report/patch/plan copies and hashes are in
`evidence/frozen-input-sha256.txt`. The root-review correction is accepted: when no
charger cable subscriptions exist, `type_nb.notifier_call` must not remain live for
the tail `__usb_phy_get_charger_type()` call, because that would convert missing
charger capability into `USB_CHARGER_ABSENT`, schedule charger work, emit a zero-current
notification, and generate a uevent. The private revision will use deferred callback
installation or an equivalent precise guard so the all-absent-provider case preserves
`usb_charger_init()`'s `UNKNOWN_TYPE`/`USB_CHARGER_DEFAULT` state and emits no charger
notification.

The input draft patch is preserved as `patches/0001-input-draft.patch`; it is not
treated as final.

## 2. Frozen artifact and source lineage inventory

Authoritative frozen hashes verified in the shared tree before copying:

- frozen Image: `0ff4cfba48ec933b9aa5683a3ccd0240e0f1640ea1cd1c544fc261e29448de0d`
- frozen vmlinux: `8d05d7468729dbc47466405bed77e94f088495c974ecfc6a5ef17e21c749dfe0`
- frozen kernel-first Module.symvers: `b728e000817dc26692a2a6f2dd69fbd8104a47e83cbbcd764f29a23dd79ea90f`
- frozen vmlinux build ID: `5831ffa9edc619388c9eb58453ed37039b99b189`
- frozen generated release: `5.15.197-o-g5f6c469e916c-dirty`
- frozen compile metadata: version `#4`, timestamp `Sat Nov 28 11:19:39 CST 2026`,
  user `bruce`, host `bruce-GEM12`, Android clang r450784e/14.0.7 + LLD 14.0.7

Critical artifact copies are under `frozen/critical-artifacts/`; exact `.cmd` evidence
is under `frozen/cmd-evidence/`. Important frozen object hashes recorded there include:

- `drivers/usb/phy/phy.o`: `9e92e313f5bb3c2b43c37c83817047da4e701fe5806107c2022cbad977394ef3`
- `drivers/of/kexec.o`: `17c6a1e3da9e5efbe64dfdb133f629ca40814f71368a2a589e88c44f45194a18`
- `kernel/module.o`: `97b11db8219122f22d6f423399a9ccc4e236a5f17b188628a747a61d67a2fef3`
- `mm/cont_pte_hugepage.o`: `185ae9e38da0395625b9ecef3d830cfe44c0801bd36d944d83a5d66470e91b93`
- `init/version.o`: `2926d97079fb3d25d0d0935fd7cdeec99923d01c82a188002840acbc67f248af`

The three tracked dirty source files required by the frozen Image are present in the
shared source and will be copied, not reset or edited except for the single intended
`drivers/usb/phy/phy.c` difference in the patched tree:

- `drivers/of/kexec.c`: `4a593c79f563de4f0d2e64d0362b5c05485834673ad64beaf98e7277348b01d1`
- `kernel/module.c`: `f3062cd8f9843c139e0bd6cd64f632a5b1ca693d5cad0736855399037b65cd32`
- `mm/cont_pte_hugepage.c`: `e8f28a75e4b7674480cb6a0fdd6dfd05db36d3063dc636ed4ef05906a337f0ea`
- untracked `arch/arm64/configs/consolidate_defconfig`: `4a6ec8c25f0e3937af82c9de02343ec4110fd58ab5e98f72f2c942289926b57f`

`drivers/of/kexec.c` embeds the stock boot FDT with an absolute `.incbin` path:
`/home/bruce/kernel_build/fx3_device_analysis/exp-boot1/out/stock-boot-fdt.dtb`.
The input currently exists and has SHA-256
`82692728441a1a0b0623098960dbb0e0e670b6f588d440feda801b9221651700`.
A byte-identical private evidence copy is `frozen/stock-boot-fdt.dtb` with the same
hash. The baseline source will keep the original absolute path because changing the
source path is not necessary for the private build and would itself be a source delta.

## 3. Configuration authority and pollution boundary

The current shared `common/.config`, `.config.old`, and `include/generated/autoconf.h`
are polluted by a later x86/GCC configuration and are explicitly rejected as build
inputs. The authoritative configuration is the exact IKCONFIG embedded in frozen
vmlinux. Independent re-extraction in this task produced SHA-256
`2fd02f997518680e6bb585bb2f04d22d438e38e14a8dda4abfac7b2225d01a1a`, byte-identical to
`parallel-opencode-glm-dwc3-20261129/evidence/exact-vmlinux-ikconfig.txt`.
The private copy is `frozen/exact-vmlinux-ikconfig.txt`.

No `gki_defconfig` reset will be used. `olddefconfig` will be run only after copying
that exact IKCONFIG to `.config`, and the before/after `.config`, `include/config/auto.conf`,
and `include/generated/autoconf.h` hashes/diffs will be recorded. Any nonzero semantic
config drift will be explained or cause HOLD.

## 4. Toolchain and build-command reconstruction

Available inputs verified without installing anything:

- Android clang r450784e at
  `/home/bruce/kernel_build/oneplus11_a16/kernel_platform/prebuilts/clang/host/linux-x86/clang-r450784e/bin/clang`
- version: Android `(8508608, based on r450784e)` clang 14.0.7, LLD 14.0.7
- Android DTC 1.6.0 at the kernel-platform build-tools path
- host pahole v1.31, matching `CONFIG_PAHOLE_VERSION=131` in exact IKCONFIG
- 16 CPUs, about 22 GiB RAM, about 238 GiB free disk at task start

Frozen `.cmd` evidence shows `drivers/usb/phy/phy.o` was compiled by `clang` with
`--target=aarch64-linux-gnu`, integrated assembler, ThinLTO (`-flto=thin`,
`-fsplit-lto-unit`), CFI, shadow call stack, ARMv8.5-A/pac-ret/bti flags, and `-Werror`.
`.vmlinux.cmd` links with `ld.lld` and Android RELR options. `.Image.cmd` is exactly:
`llvm-objcopy -O binary -R .note -R .note.gnu.build-id -R .comment -S vmlinux arch/arm64/boot/Image`.

The reconstructed bounded build invocation will use the same source-tree/in-tree
mechanism as the frozen build, with the prebuilt clang directory first in `PATH`:
`ARCH=arm64 LLVM=1 LLVM_IAS=1 CROSS_COMPILE=aarch64-linux-gnu- DEPMOD=depmod`
plus the original Android DTC variable. `-j12` is selected from the recorded successful
in-tree rebuild practice and resource constraints; parallelism is not expected to change
output bytes. Build metadata will be pinned to the frozen values using
`KBUILD_BUILD_TIMESTAMP='Sat Nov 28 11:19:39 CST 2026'`, `KBUILD_BUILD_USER=bruce`,
`KBUILD_BUILD_HOST=bruce-GEM12`, and a pre-link `.version` value of 3 so the linker-side
increment produces frozen version 4. This is metadata reproduction, not binary editing.

## 5. Revised patch design to implement

The final private patch will alter only `drivers/usb/phy/phy.c` relative to the
unpatched baseline. Planned behavior:

1. `extcon` absent: unchanged.
2. `vbus_nb.notifier_call` present: unchanged raw `EXTCON_USB` registration and fatal
   error behavior; no charger-cable loop is entered.
3. No `vbus_nb`: query each charger cable with `extcon_get_state()` first. In the valid
   `edev`/`nb` call path, extcon core returns `-EINVAL` when the cable ID is absent from
   the provider's immutable supported-cable table. Such absent cables are skipped before
   registration. Any other negative query result is fatal.
4. A supported cable is registered with `devm_extcon_register_notifier()` in the original
   canonical order SDP, CDP, DCP, ACA. Any registration error, including an unexpected
   `-EINVAL` after the support query, remains fatal; invalid-parameter errors are not
   reclassified or swallowed.
5. `type_nb.notifier_call` is installed only when at least one supported charger cable
   is found. Thus zero subscriptions mean no tail initial charger read, no charger work,
   no zero-current notifier call, no uevent, and preserved `UNKNOWN_TYPE`/`USB_CHARGER_DEFAULT`.
6. Partial and complete cable sets retain the existing initial charger-state evaluation
   and real notifier behavior. `id_nb` handling and separate-ID fallback behavior are unchanged.

Host regression will compile the actual revised `phy.c` in a mocked kernel-header
harness rather than testing copied constants. Planned cases: no extcon, all/subset/none
charger cables, provider lookup error, ENOMEM, unexpected registration `-EINVAL`, real
VBUS branch, real ID branch with shared/separate ID extcon, attached-state type/current
behavior, and no-notification proof for the target none case.

## 6. Bounded build and verification sequence

The execution is bounded to one unpatched baseline build and one patched build in
separate private source trees, plus targeted incremental repair only if a build stops
for a clearly identified environmental/copy fault. It is not an infinite recompilation
loop.

1. Copy tracked source files in their current dirty state using ordinary file copies;
   include untracked `consolidate_defconfig`; recreate private `.git` metadata linkage
   read-only so `setlocalversion` can produce `-o-g5f6c469e916c-dirty` without creating
   a Git checkout/worktree/branch.
2. Baseline tree: install exact IKCONFIG, run `olddefconfig`, audit drift, build
   `Image modules` once with pinned metadata.
3. Compare baseline Image/vmlinux/config/symvers/System.map/phy.o/key experimental object
   hashes to frozen inputs. If Image is not `0ff4...`, identify concrete byte/section/
   metadata/source/config causes. No BTF/note/machine-code manipulation and no false
   equivalence claim.
4. Patched tree: same source plus only the revised `phy.c` patch; same config/env/build.
   Produce a second Image/vmlinux/Module.symvers.
5. Compare all exported symbols/CRCs against frozen `b728...`; record additions,
   removals, and drift. No header/CRC rewriting.
6. Re-audit the existing 32 packaged modules kernel-first against each rebuilt vmlinux
   symvers, then peer fallback. Progress only if module_layout and all imports have zero
   mismatch/untracked entries as required.
7. Only if provenance/config/ABI are reviewable, assemble a provider-only boot-v2
   offline candidate in this private directory, preserving 7216 DT/stock DTBO/cmdline/
   initramfs 32 modules/reader kernel/reader initramfs. Prefer byte-identical CPIO with
   only the Image replaced. Verify readback and the established 13-register/144-pair/
   clock/secondary-disabled/14-IIO/173-read invariants. Do not boot it.

Any unbound provenance, unexplained config drift, ABI drift, or module incompatibility
causes a HOLD verdict rather than a device-ready claim.

## 7. Incremental evidence — revised patch and host regression

The revised private patch is `patches/0002-usb-phy-capability-aware-charger-cables.patch`
(SHA-256 `ded84f323e042a582bfc4f3954132aa7a70594d63a81e9be112c4b402ddde02e`).
It differs from the input draft in two material ways:

1. Cable support is queried with `extcon_get_state()` before registration. In the valid
   `edev`/`nb` call path, extcon core source shows `-EINVAL` arises from absence in the
   provider supported-cable table (`find_cable_index_by_id()`), while `!edev`/`!nb` is
   impossible here because phandle lookup succeeded and `&x->type_nb` is a valid object.
   Registration is attempted only for supported cables; any registration error, including
   an unexpected `-EINVAL` after the support query, remains fatal rather than being swallowed.
2. `type_nb.notifier_call` is installed only when a supported charger cable exists. Thus
   the target all-absent case does not execute the tail initial charger read, does not
   schedule charger work, does not emit a zero-current atomic notifier or uevent, and
   preserves `UNKNOWN_TYPE`/`USB_CHARGER_DEFAULT`.

Host regression uses the actual revised `drivers/usb/phy/phy.c` compiled against a
mocked kernel-header harness in `hosttest/`; it is not a constants-only mirror. Result:
`host regression: PASS (9 behavioral groups)` in `evidence/host-test-results.txt`.
Covered behavior: no extcon; target provider with no charger cables; all-four provider
registration order and initial absent notification; subset SDP+DCP with attached DCP and
real current range; provider lookup error propagation; ENOMEM fatal; unexpected supported-
cable registration `-EINVAL` fatal; real VBUS plus shared/separate ID paths; non-`-EINVAL`
query error fatal. The none case specifically proves zero registrations, zero scheduled
charger work, zero atomic notifier calls, zero uevents, and preserved UNKNOWN/DEFAULT state.

Exact IKCONFIG was installed in both private trees. `olddefconfig` produced zero `.config`
diff lines in each tree (`baseline-config-drift.txt` and `patched-config-drift.txt` both
`config_cmp=identical`). The post-olddefconfig autoconf hashes are recorded in
`evidence/*config-post-olddefconfig.sha256`.

## 8. Bounded kernel build results

Two bounded in-tree builds completed with rc=0 using the reconstructed original arm64/LLVM/ThinLTO environment. Exact wrapper: `scripts/build-kernel.sh`; logs: `logs/baseline-build.log` and `logs/patched-build.log`. Both used exact embedded IKCONFIG (zero olddefconfig drift), Android clang r450784e/14.0.7, LLD 14.0.7, ThinLTO/CFI flags from the frozen `.cmd` evidence, pinned frozen compile metadata, and pre-link `.version=3` producing compile version `#4`.

### 8.1 Unpatched baseline

- Image: `fe33609ed131b037d7f5693f9ca86ce588300217a2de8e541c3d7b79521cbd1f`
- vmlinux: `6b6613091e5714eb91b8eb80629dedd60c771b1687cae15172a727053606e556`
- Module.symvers: `b728e000817dc26692a2a6f2dd69fbd8104a47e83cbbcd764f29a23dd79ea90f` — byte-identical to frozen
- compile metadata and UTS release reproduced exactly
- but frozen Image reproduction failed: frozen is `0ff4cfba48ec933b9aa5683a3ccd0240e0f1640ea1cd1c544fc261e29448de0d`

Concrete mismatch evidence is in `evidence/baseline-image-mismatch-analysis.txt` and `evidence/baseline-artifacts-sha256.txt`. Frozen and rebuilt Image lengths are both 41,875,968 bytes, but content differs from early offsets including 66064, 85616, 86484, 86552, 104628, 105084 and 161432. Frozen vmlinux build ID is `5831ffa9edc619388c9eb58453ed37039b99b189`; baseline is `05cdc72416d43ab81ed9287781d4ac82b29a4f57`. Frozen `phy.o` bitcode embeds `/home/bruce/kernel_build/oneplus11_a16/kernel_platform/common`; baseline embeds the private absolute source path. Frozen/baseline `phy.o`, `kexec.o`, `module.o`, and `cont_pte_hugepage.o` hashes differ. Therefore the mismatch is concretely tied at least to original-absolute-path ThinLTO provenance/object lineage. It is **not** proven to be “only metadata”, and no binary manipulation was performed.

### 8.2 Patched build

- Image: `2552edf298a5ccb36dd31ced979d3cd47ace06129e3a4f5c6fde29e429fc5df6`
- vmlinux: `4ff965d678ee94df06654aa4ac96955da9b04ebb537afbdec00ad9117420c7fe`
- Module.symvers: `b728e000817dc26692a2a6f2dd69fbd8104a47e83cbbcd764f29a23dd79ea90f` — byte-identical to frozen and baseline
- compile metadata and UTS release reproduced exactly
- patched `drivers/usb/phy/phy.o`: `de7a66bec4201fa36aafb05ac3ff4bf29a23c4905a8b06114f022f1547015e3b`

`evidence/baseline-vs-patched-image-diff.json` records the bounded binary delta. The intended semantic source delta is exactly the revised `drivers/usb/phy/phy.c` patch; both trees otherwise originated from the same private dirty-source copy before compilation.

## 9. ABI and packaged-module audit

`patched-vs-frozen-symvers.json` and `patched-vs-baseline-symvers.json` both report an identical symbol/CRC map: zero additions, zero removals, zero CRC drift. In particular the kernel-first table remains hash `b728e000817dc26692a2a6f2dd69fbd8104a47e83cbbcd764f29a23dd79ea90f`; no CRC or module header was edited.

The existing 7216 package's 32 modules were re-audited against the patched kernel using kernel-first order with peer fallback (`evidence/patched-32module-abi-audit.json`):

- 32 modules
- 1,487 imports
- zero CRC mismatches
- zero untracked imports
- `module_layout` present in all 32

This is static ABI compatibility only. It is not device evidence and does not overcome the baseline provenance HOLD.

## 10. Boot-v2 candidate decision

**No next boot-v2 candidate was assembled.** The conditional gate in the task was not satisfied: although config and ABI match, the unpatched baseline did not reproduce frozen Image `0ff4...` and the provenance gap could not be bounded without modifying the forbidden shared tree or manipulating binaries. Assembling a provider-only boot image would risk presenting a non-equivalent core as device-ready. Therefore there is intentionally no candidate readback, no hash-pinned wrapper, and no device command from this worker. This is a HOLD outcome, not a device-ready outcome.

## 11. Final verdict

**HOLD for root review.** The semantically corrected USB PHY core patch is implemented, compiles in both host-mocked behavioral regression and the full frozen-style core build, preserves exported ABI exactly, and passes the strict static 32-module CRC audit. The all-absent provider case no longer emits a false charger-absent notification. However, baseline Image equivalence is not established: the unpatched private baseline differs from frozen Image despite exact config/toolchain/release metadata/symvers. The concrete evidence points to original absolute-path ThinLTO object provenance as at least one unresolved difference; because building at that path would modify the shared tree, this worker did not attempt it. Any use of the patched Image on device requires root review of this provenance gap or an independently authorized exact-path reproducibility strategy.
