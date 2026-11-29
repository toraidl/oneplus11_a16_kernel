# Controlled USB PHY core A/B experiment — offline build and audit report

Generated: 2026-11-29 (offline host work only)
Root: `/home/bruce/kernel_build/fx3_device_analysis/usb-phy-core-controlled-pair-20261129/`

## 1. Verdict

**Root-reviewable controlled A/B experiment package — NOT equivalent to the frozen build and NOT device-ready.**

Every kernel-side audit passes: the same-path patched build differs from the same-path unpatched baseline
in exactly one input (`drivers/usb/phy/phy.c`), `Module.symvers` is bit-identical (frozen, baseline and
patched), all 32 packaged modules pass the import-CRC audit against both kernels, the three dirty critical
objects are IR-identical to frozen after narrow normalization, all frozen kbuild `.cmd` records are
byte-identical, both boot images preserve the tested DT/cmdline/CPIO bytes exactly and differ only in the
kernel, and the shared tree is byte-unchanged (345/345 snapshot records).

One **scoped HOLD item** remains (see §9): the recorded baseline `zram.ko` / `zsmalloc.ko` container
hashes/sizes are 40 bytes smaller than the value reproduced from the preserved baseline inputs, and the
baseline `.ko` bytes were not preserved. Those two modules are **not part of either boot package** and their
code, data, `__versions`, modinfo, BTF type signatures and imported CRCs are verified unchanged. They must
not be cited as byte-reproducible evidence, and no claim is made that they are.

Nothing was flashed, prepared, booted, loaded, or otherwise touched on a device.

## 2. Boundaries actually honored

- No ADB / fastboot / ARTEMIS / device / prepare / boot / SMC / MMIO / module load.
- No subagent, no git checkout/worktree/branch.
- No kernel rebuild in this resume; the already-finished patched build
  (`logs/patched-build.log`, `build_end_utc=2026-11-29T08:42:07Z rc=0`) was only inspected.
- No modification of shared trees, other `fx3_device_analysis/*` directories, `PROGRESS.md`, prior
  deliverables or prior images. Frozen evidence was read-only.
- All writes are inside this task directory (plus `/tmp/opencode` scratch).

## 3. Controlled-pair setup

- Fixed single private source path for both arms: `builds/src-controlled` (same absolute path both builds).
- Source inputs: 74,228 original input entries, 281 private vendor source copies, 35 generated vendor files
  excluded, escaping symlinks replaced by real private copies, zero hardlinks, zero `.git` metadata
  (`evidence/isolation-audit.json`, `escape_pass=true`).
- Exact IKCONFIG `.config` `2fd02f997518680e6bb585bb2f04d22d438e38e14a8dda4abfac7b2225d01a1a`;
  `olddefconfig` rc0, “No change to .config”; pre/post config hashes identical (`evidence/config-drift.txt`).
- Toolchain/metadata pin: Android clang r450784e 14.0.7 + LLD 14.0.7, Android DTC 1.6.0,
  `ARCH=arm64 LLVM=1 LLVM_IAS=1 CROSS_COMPILE=aarch64-linux-gnu- DEPMOD=depmod`,
  `KBUILD_BUILD_TIMESTAMP='Sat Nov 28 11:19:39 CST 2026'`, user/host pinned, pre-link `.version=3`
  so both links emit compile version `#4`, `.scmversion=-o-g5f6c469e916c-dirty`
  (UTS `5.15.197-o-g5f6c469e916c-dirty`).

## 4. Builds

| phase | log end | rc | result |
|---|---|---|---|
| baseline (unpatched) | 2026-11-29T08:39:39Z | 0 | `logs/baseline-build.log` |
| patched (incremental, only phy.c) | 2026-11-29T08:42:07Z | 0 | `logs/patched-build.log` |

Captures: `scripts/capture_build_state.py baseline|patched` — 29 critical artifacts each, 15,226 extra
outputs each, 0 modified/missing original inputs in baseline, exactly 1 modified input in patched.
`.vmlinux.d` is absent in both captures (noncritical, listed in `critical_missing`).

### Artifact hashes (baseline vs patched)

| artifact | baseline | patched | frozen reference |
|---|---|---|---|
| `arch/arm64/boot/Image` | `40cf3d9bd14657530ad3dfe55bbb368ef56208908f79e32cc589f555ecd0c171` | `5e97d120678e6f38fb65c334d1e3a7866d92d9263ad7c48401ad4b8c763aebf4` | `0ff4cfba48ec933b9aa5683a3ccd0240e0f1640ea1cd1c544fc261e29448de0d` |
| `vmlinux` | `a54850b8be02316d9dfe2db70aa5b878943494d79d6ad9d181e0e7c9231655f6` | `cd94c7d794d75712ef706fa9c57342b4ab0860479421f6866acf811edec2a7dc` | `8d05d7468729dbc47466405bed77e94f088495c974ecfc6a5ef17e21c749dfe0` |
| `vmlinux.o` | `bcac5d8ce2c308c12905c8fec4b9fba28e5b23cd1e5078e407601f997b26cda0` | `e9e3a4c00e49b294f65290812f10abece4e7d27b3a3a71403d92647f46806a70` | — |
| `Module.symvers` | `b728e000817dc26692a2a6f2dd69fbd8104a47e83cbbcd764f29a23dd79ea90f` | `b728e000817dc26692a2a6f2dd69fbd8104a47e83cbbcd764f29a23dd79ea90f` | same `b728e000…` |
| `System.map` | `2ac3656303ebe2a472abf5c901cb508c234e53f08208a7c04d75ad8a258fc149` | `cbfbf10926d07eedb5ac774ca4ab5ccee2f23b21640ceaa6a34f6919a85828bd` | — |
| `drivers/usb/phy/phy.o` | `ef0c4207629b0310f3522770b1fd912ca87487293443233a3a8e41ad2d4faf2d` | `eb92e12992b14939db4519e65ddaff425633ad2b656ae68dbda4ad78b3e6eeec` | frozen `9e92e313f5bb3c2b43c37c83817047da4e701fe5806107c2022cbad977394ef3` (unpatched) |
| `drivers/of/kexec.o` | `d778473ed5b732146797e24dc5bdca334e96d341a2282d5d5f2a57aa318ff594` | identical | — |
| `kernel/module.o` | `8a9b2d34d5d3b32f3b1a063ec8aa5974de0fd2ffbf1aaaa81bc2d7d506266842` | identical | — |
| `mm/cont_pte_hugepage.o` | `5a66c51a1d0cbf486a65700e5a34f9a21578f6009aad080cb1113721f450fb43` | identical | — |

Controlled metadata identical in both arms: `.config`, `include/generated/compile.h`
`2a20feda5858cfb90e334dc21bfb2cc60f42ad0b99b60a1985b1ef9a97947a58` (version `#4`), `kernel.release`
`9116555098e84eabcd3d962741712b3592b6f54ace72d81ac0724937d8d137e9`, `init/version.o`
`d507a1b9a315c713b60b9bad16a1e1df76f5b7bf746733d3dfe1fcf89ce1cb00`,
`kernel/kheaders_data.tar.xz`, `modules-only.symvers`, `.version`, `init/.version.o.cmd`.

Known pre-existing difference (documented in the resume note, not introduced here): the controlled
`autoconf.h` is `eb0d323a1f297e750cfe748c0bd6af10386e561f7d28de632e1ab75bee756f0e` for both arms, but the
frozen build's was `e12be962572b5aff557020fde3915329e216c29939d6d328ecc9703ab5bcb6a3` despite the exact same
`.config`. This is why the new baseline Image is not the frozen Image; the package is a **new-baseline A/B**,
not a reproduction of the frozen image.

## 5. Single-variable source audit

`evidence/patched-input-diff.json`:

- `modified_input_paths`: **exactly one** — `drivers/usb/phy/phy.c`,
  `ec12426ededa8aa729deb845eec962faa2502beab195e97f38f5cc985e88dcd7` → `c5a0cd48aa69acc40eefe70cd4b504ce22894cce2d40f9bbf205a634cc112c8e`.
- `missing_input_paths`: none; `type_changed_input_paths`: none.
- Patch applied in the same path: `patches/0002-usb-phy-capability-aware-charger-cables.patch`
  `ded84f323e042a582bfc4f3954132aa7a70594d63a81e9be112c4b402ddde02e`; no `.orig`/`.rej`.
- Host regression on the actual patched controlled `phy.c`: PASS (9 behavioral groups)
  (`evidence/host-test-results.txt`, `hosttest/out`, `hosttest-sha256.txt`).
- `patched_input_logic_delta_is_only_phy_c=true` in `evidence/baseline-vs-patched-controlled-diff.json`.

## 6. `Module.symvers` comparison

`scripts/compare_symvers.py` (fixed, see §13), 8,648 symbols on every side:

| comparison | symbols | added | removed | CRC changed | identical map |
|---|---|---|---|---|---|
| frozen vs baseline | 8648 / 8648 | 0 | 0 | 0 | true |
| frozen vs patched | 8648 / 8648 | 0 | 0 | 0 | true |
| baseline vs patched | 8648 / 8648 | 0 | 0 | 0 | true |

Evidence: `evidence/frozen-vs-baseline-symvers.json`, `evidence/frozen-vs-patched-symvers.json`,
`evidence/baseline-vs-patched-symvers.json`. **No added, removed or changed CRCs to list.**

## 7. 32-module import-CRC ABI audit

Same 32 payload modules (`ssphy-reg-contract-repair-20261129/candidate/initramfs-kcap.cpio.gz`), audited
against each arm's `Module.symvers` plus the peer symvers
`925ddca2c4bde9d8c9b1e902e74e3119194cc33036a1dfe2164204394b1512ae`:

| arm | kernel Image | modules | imports | kernel / peer | `module_layout` CRC | present in | mismatches | untracked |
|---|---|---|---|---|---|---|---|---|
| baseline | `40cf3d9b…` | 32 | 1487 | 1424 / 63 | `0x0222dd63` | 32/32 | 0 | 0 |
| patched | `5e97d120…` | 32 | 1487 | 1424 / 63 | `0x0222dd63` | 32/32 | 0 | 0 |

The patched audit was independently re-run during this resume and reproduced
`evidence/patched-32module-abi-audit.json` field-for-field (only the recorded symvers path string differed
because it was re-invoked with a relative path). Evidence: `evidence/*-32module-abi-audit.json`,
`logs/baseline-abi-audit.stdout`, `logs/patched-abi-audit.stdout`.

## 8. Output-diff classification (step 3)

19 changed outputs, 0 added, 0 missing, 15,207 unchanged. Full machine-readable list:
`evidence/output-diff-classification.json` (generated by `scripts/classify_output_diff.py`).

| # | output | class | size baseline → patched | why it changed |
|---|---|---|---|---|
| 1 | `drivers/usb/phy/phy.o` | intended | 205,028 → 207,280 | the reviewed `phy.c` change (`usb_add_extcon` +260 B, new 64 B const table) |
| 2-4 | `drivers/usb/phy/built-in.a`, `drivers/usb/built-in.a`, `drivers/built-in.a` | aggregate archive | 202→202 / 7,904→7,904 / 77,302→77,302 | archives contain the changed `phy.o`; sizes unchanged, member bytes changed |
| 5 | `vmlinux.o` | final link object | 1,265,047,656 → 1,265,050,192 | see section-level table below |
| 6 | `vmlinux` | final link | 516,020,992 → 516,022,056 | `.BTF` +72, DWARF +, `.symtab` −48, `.strtab` −40; no code-section size delta |
| 7 | `arch/arm64/boot/Image` | final link product | 41,875,968 → 41,875,968 | objcopy of the changed vmlinux; same size |
| 8-9 | `System.map`, `.tmp_System.map` | final link output | 9,962,828 → 9,962,769 (identical to each other) | symbol addresses shifted; one added real symbol; thunk renames |
| 10 | `.btf.vmlinux.bin.o` | generated BTF output | 37,108,616 → 37,108,688 (+72) | 3 added anonymous BTF types (below) |
| 11-17 | `.tmp_vmlinux.btf`, `.tmp_vmlinux.kallsyms{1,2}`, `.S`, `.o` | generated link intermediates | kallsyms `.S`/`.o` −41/−40 etc. | regenerated from the changed vmlinux; kallsyms name table −40 B |
| 18 | `drivers/block/zram/zram.ko` | module container metadata | 665,896 → 665,936 | **§9** |
| 19 | `mm/zsmalloc.ko` | module container metadata | 707,912 → 707,952 | **§9** |

### Section-level evidence

`vmlinux` (`llvm-readelf -S`, only differing sections): `.BTF` 4,340,402 → 4,340,474 (**+72**),
`.debug_info` +185, `.debug_line` +123, `.debug_loc` +818, `.debug_str` +27, `.strtab` −40, `.symtab` −48.
No other section size changed.

`vmlinux.o`: `.text.usb_add_extcon` 500 → 760 (**+260**), `.text.__cfi_check` 398,820 → 398,804 (**−16**),
new `.rodata.usb_add_extcon.charger_cables` (+ its `.rela`), `.rodata.str1.1` +18 `.llvm_addrsig` +1,
`.rela.text.usb_add_extcon` +264, `.rela.debug_info` +336, `.rela.debug_loc` +48, `.shstrtab` +81,
`.strtab` +30, `.symtab` +72, plus DWARF growth. Nothing else in the LTO object changed.

`bloat-o-meter` baseline→patched vmlinux: `add/remove: 3/5 grow/shrink: 3/4 up/down: 484/-332 (152)`;
rows are `usb_add_extcon +260`, `usb_add_extcon.charger_cables +64`, `__start_BTF`/`__end_rodata +72`,
`kallsyms_names −40`, `__cfi_check −16`, `$d` −16, and the address-named `__CortexA53843419_*` thunk
pseudo-symbols (LLD A53-erratum thunks whose names embed their address, hence "removed/added" when text
moves).

`System.map` unique-name delta: **+`usb_add_extcon.charger_cables`** (the patch's static const table) and the
same LLD thunk rename effect (4 old address-named thunks → 3 new ones). Every other common symbol kept its
name; 120,272 symbols shifted address, consistent with the text delta.

vmlinux BTF: **91,522 → 91,525 types**; signature-normalized raw diff has **0 removals and exactly 3
additions**: an anonymous `STRUCT size=16 vlen=2` inserted at type id 29999, an anonymous `ARRAY
nr_elems=4`, and an anonymous `CONST` — the BTF for the patch's new `static const char *const` table (and
adjacent anonymous type). The `format c` type dump is byte-identical between arms. All later type ids shift
by +3, which is exactly the shift observed in the module BTF (§9).

## 9. Module containers `zram.ko` / `zsmalloc.ko` — scoped HOLD item

What is verified:

- `zram.o`, `zram.lto.o`, `zsmalloc.o`, `zsmalloc.lto.o` hashes are **identical** baseline vs patched
  (the patch does not recompile or change these modules).
- `.text`, `.rodata`, `.modinfo`, `__versions` sections are **byte-identical** to the frozen reference
  `zram.ko`/`zsmalloc.ko` (frozen↔patched).
- Module BTF: 53 (zram) / 58 (zsmalloc) types, every raw signature identical, every type id shifted by
  **exactly +3** (the 3 added base-BTF types). `.BTF` section size is unchanged (2,205 / 2,409 bytes).
- `.symtab` differs only in `$d.N` debug-section symbol file offsets.
- Imported CRCs: zram 94/94 and zsmalloc 57/57 match the patched `Module.symvers`, `module_layout`
  present, 0 mismatches, 0 untracked (`evidence/zram-zsmalloc-module-abi-audit.json`).
- Neither module is inside either boot package, nor referenced by the initramfs.

What is **not** explained:

- Recorded baseline containers are 40 bytes smaller than patched:
  zram `665,896 / 8e33c6228e3053fd25dfacef9df6b3edf9f4fd931163f2f499b14eab505b3ad5` →
  `665,936 / c54ed65d98074095a9e0de73ccaaa0349d9ddee262bb60959af0f0ebb3ec9021`;
  zsmalloc `707,912 / 1961853e2a3fc4748cc7c5097da30ecd641edd05e9dbf749940d45d42a7d8dd8` →
  `707,952 / a32de4b010766fbfed24afa0406b2d534d851c661d0f6e4eaffde131e8d9736f`.
- Reconstruction test: the patched build did not relink these modules (log shows only `BTF [M]`). Taking the
  current `.ko`, removing `.BTF`, and re-running the exact kbuild invocation
  (`pahole 1.31 -J --btf_gen_floats --skip_encoding_btf_enum64 --skip_encoding_btf_inconsistent_proto
  --btf_gen_optimized --btf_base <vmlinux>`, `LLVM_OBJCOPY` from clang-r450784e)
  - reproduces the **frozen** reference `zram.ko` byte-for-byte (`a24fa98c…`, 665,872) — control ok,
  - reproduces the **patched** `zram.ko` byte-for-byte (`c54ed65d…`, 665,936) — control ok,
  - but against the captured **baseline** vmlinux produces `665,936 / 10686b8d…`, i.e. 40 bytes larger than
    the recorded baseline value.
- Baseline `.ko` bytes were not preserved (the capture keeps 29 critical artifacts; module `.ko` are not
  among them), and rebuilding is prohibited, so the 40 bytes cannot be section-attributed. Because
  `.debug_str` is path-locked to the same tree and the module objects are unchanged, the reproducible
  layout is fully determined; the recorded baseline value is therefore treated as an unexplained anomaly
  in two **non-shipped** artifacts, not as kernel/symvers/ABI drift. No rebuild was attempted.

Verdict impact: the kernel Image, vmlinux, `Module.symvers`, all 32 shipped modules, DT/cmdline/CPIO and the
boot packages are unaffected. The HOLD item is scoped to reproducibility claims about these two module
containers only.

## 10. Frozen kbuild `.cmd` comparison (step 5, correct artifact names)

`scripts/compare_frozen_cmds.py`, frozen source
`usb-phy-core-private-build-20261129/frozen/cmd-evidence/`:

| captured artifact | baseline = frozen | patched = frozen |
|---|---|---|
| `arch_arm64_boot_.Image.cmd` | yes | yes |
| `drivers_of_.kexec.o.cmd` | yes | yes |
| `drivers_usb_phy_.phy.o.cmd` | yes | yes |
| `init_.version.o.cmd` | yes | yes |
| `kernel_.module.o.cmd` | yes | yes |
| `mm_.cont_pte_hugepage.o.cmd` | yes | yes |

All six are byte-identical (`evidence/frozen-cmd-comparison.json`, `.txt`). Note that the expected names are
`drivers_of_.kexec.o.cmd` etc.; the earlier “missing” result came from using the wrong names.

## 11. Critical IR comparison (already completed, cited)

`evidence/critical-ir-comparison.json`: `all_three_objects_normalized_identical=true` for
`drivers_of_kexec.o`, `kernel_module.o`, `mm_cont_pte_hugepage.o` (two IR parts each, normalized only for
compile-directory strings, `ModuleID` lines and module-summary path/hash records). Scope note in the JSON:
bounded IR comparison of the three named objects, not a whole-vmlinux/DWARF proof.

## 12. Offline boot packages (Arm A / Arm B)

`scripts/build_controlled_boot_packages.py` repacked the tested 7216 provider-only base with only the kernel
payload replaced. No wrapper/prepare/boot was executed; only `py_compile` (and `--help`) of the generated
wrapper were used.

| arm | image | SHA256 | kernel payload | ramdisk (gzip) | DTB | cmdline |
|---|---|---|---|---|---|---|
| A unpatched | `packages/arm-a-unpatched/usb-phy-core-arm-a-unpatched.img` | `4e5087874fe18b8e731f15222276832ee75f565fa2eb669a4b32dbd111dcd572` | `40cf3d9b…` | `0e373442…` | `2800295f…` | `91fce6a3…` |
| B patched | `packages/arm-b-patched/usb-phy-core-arm-b-patched.img` | `6cc524666d854359427c93290a09586338dfa5f3afbd2ab66a19f0e242cad2cb` | `5e97d120…` | `0e373442…` | `2800295f…` | `91fce6a3…` |
| base 7216 (read-only input) | `ssphy-reg-contract-repair-20261129/candidate/usb-cascade-repair.img` | `7216c140777dc936578ae273212bfad5446f17611a01990081eeaf2134084db9` (unchanged) | frozen `0ff4cfba…` | same | same | same |

Independent re-read during this resume (`evidence/packaging-independent-verify.json`): both images are
75,534,336 bytes; both ramdisks are byte-identical to the 7216 package and to each other; both DTBs are
byte-identical to 7216 and each other; only the kernel payload differs and it matches the respective Arm
Image; the 1,395-byte page tail is zero in all three images. The packaging audit’s `readback_pass=true`,
`payloads_preserved=true`, and `preservation` block agree (`evidence/boot-package-pair-audit.json`).

Reviewed commands: `builder/reviewed_runcommands.txt` (sha256 `ffca1bb8…`) contains Arm A only, then a
separate root review, then Arm B — never an automatic consecutive pair. Wrapper
`builder/reviewed_run.py` sha256 `633b707d315f2d0a0f6ca81a5fce8136a8e4088cac8da9398b96835fa0076143`,
pins both image digests, requires explicit `--boot`, and no execution directory was created
(`exp-boot1/device-logs/usb-phy-core-*` does not exist).

Scope preserved: DT, cmdline, CPIO/gzip, `modules.dep`, reader binary/source and all 32 module payloads are
byte-identical to the tested 7216 package; no SCM/IOMMU/EUD/DWC3/redriver/UFS/PHY init was added.

## 13. Shared-snapshot pre/post (step 7)

`scripts/snapshot_shared.py`: 345 records (shared vendor files + key shared Image sources/outputs), scanned
before and after. `evidence/shared-pre-post-compare.json`: added 0, missing 0, changed 0,
`unchanged_count=345`, `pass_no_difference=true`, comparing type/mode/size/mtime/inode/nlink/sha256/target/
realpath. The two JSONL files differ only in their `created_utc` header line; the 345 record lines are
byte-identical (verified with `diff` on the bodies). Nothing was cleaned or rolled back.

## 14. Scripts used and every edit

Executed scripts: `prepare_controlled_source.py`, `snapshot_shared.py`, `run-olddefconfig.sh`,
`build-kernel-controlled.sh`, `capture_build_state.py`, `compare_controlled_builds.py`,
`compare_critical_ir.py`, `audit_module_abi.py`, `compare_symvers.py`, `build_controlled_boot_packages.py`.

Edits/additions made during this resume (all inside this directory):

1. **Added `scripts/compare_frozen_cmds.py`** — reproducible step-5 comparison against the frozen
   `cmd-evidence` directory using the correct captured names; writes
   `evidence/frozen-cmd-comparison.{json,txt}`. Reason: step 5 had no script and its earlier manual
   comparison used wrong names.
2. **Added `scripts/classify_output_diff.py`** — produces `evidence/output-diff-classification.json`
   (classification of all 19 changed outputs). Reason: step 3/8 requires an explicit classification artifact.
3. **Fixed `scripts/compare_symvers.py`** — `crc_drift` was built as a `set` of dicts (unhashable; would
   raise `TypeError` as soon as any CRC drift existed). Changed to a sorted list keyed by symbol. All three
   symvers comparisons were re-run with the fixed script; results are unchanged (empty drift, 8,648
   symbols).
4. **Extended `reproduce-controlled-pair.sh`** — appended documentation-only audit block 7a-7d (symvers,
   32-module ABI, frozen `.cmd`, output classification) and corrected the redirections; the driver remains
   documentation of the offline sequence and was not run as a whole. New script hash
   `6913eb7265929fda4fe2e7ec7324092dd5ddaccadf56b0d0d984965f5094a0b1`.
5. Added verification evidence: `evidence/packaging-independent-verify.json`,
   `evidence/zram-zsmalloc-module-abi-audit.json`; refreshed `evidence/frozen-vs-*-symvers.json`,
   `evidence/frozen-cmd-comparison.*`, `evidence/reproduce-script-sha256.txt`.

No build-affecting script was changed, and no script edit changed any already-produced artifact.

## 15. Limitations / not completed

1. **Baseline `zram.ko` / `zsmalloc.ko` containers are not byte-reproducible** from the preserved baseline
   inputs (40 bytes / one hash), and their bytes were never captured. Scoped HOLD item (§9). Not rebuilt.
2. **No device execution** — no prepare/boot/ADB/fastboot. Arm A and Arm B expectations in the commands file
   are predictions only; Arm A must be separately authorized and reviewed before Arm B.
3. **Not equivalent to the frozen build** — the controlled baseline Image is `40cf3d9b…`, not frozen
   `0ff4cfba…`; the controlled `autoconf.h` differs from frozen although `.config` is exact (pre-existing,
   documented). This package is a new-baseline same-path A/B, not a frozen-bytes reproduction.
4. IR equivalence is bounded to the three named critical objects (normalized); it is not a whole-vmlinux or
   DWARF-wide proof. Other unchanged objects are covered by content hashes only.
5. `.vmlinux.d` is absent in both captures (noncritical; it is a dependency file), listed in
   `critical_missing`.
6. Whole-tree `builds/src-controlled` is deliberately excluded from `SHA256SUMS.txt` (4.7 GB of intermediate
   objects); its complete state is captured in `evidence/{baseline,patched}-current-tree-manifest.jsonl`
   (89,454 entries each) and the 15,226-output manifests.

## 16. Evidence index

- Source/isolation: `isolation-audit.json`, `input-tree-manifest.jsonl`, `vendor-*.jsonl`,
  `symlink-realpaths.json`, `config-drift.txt`, `config-*-olddefconfig.sha256`.
- Builds: `logs/{baseline,patched}-build.log`, `{baseline,patched}-capture-summary.json`,
  `{baseline,patched}-input-diff.json`, `{baseline,patched}-artifacts-sha256.txt`,
  `{baseline,patched}-{output,current-tree}-manifest.jsonl`.
- A/B diff & classification: `baseline-vs-patched-controlled-diff.json`,
  `output-diff-classification.json`.
- ABI/symvers: `*-32module-abi-audit.json`, `*symvers.json`, `zram-zsmalloc-module-abi-audit.json`.
- IR/host: `critical-ir-comparison.json`, `ir/`, `host-test-results.txt`, `hosttest-sha256.txt`.
- Frozen cross-checks: `frozen-cmd-comparison.{json,txt}`, frozen `critical-artifacts/`, `cmd-evidence/`.
- Packaging: `boot-package-pair-audit.json`, `packaging-independent-verify.json`, `packages/`, `builder/`.
- Isolation check: `shared-pre-snapshot.jsonl`, `shared-post-snapshot.jsonl`, `shared-pre-post-compare.json`.
- Final checksums: `SHA256SUMS.txt`.
