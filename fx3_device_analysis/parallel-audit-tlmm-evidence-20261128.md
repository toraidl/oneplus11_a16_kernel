# v30b/c/d TLMM evidence audit (2026-11-28)

Read-only audit. No device, ADB, fastboot, ARTEMIS, or USB action was performed. No candidate, runner, progress file, or existing log was changed. This report is the only new file.

## Executive findings

1. **The v30b/c/d test arms are cleanly paired at the artifact level.** I parsed the actual packed newc CPIOs, not just build manifests. Every paired CPIO has 34 entries and differs only in `init`; the kernel image, DTB, cmdline, PDC helper, diagnostic pinctrl modules, remaining modules, and capture reader are byte-identical inside each pair. The `init` delta supplies the arm's `finit_module()` parameters. There is no hidden per-arm kernel/module/reader/format change in the bisection pairs.
2. **The tested variable is a compound “read plus returned direction” operation.** The skip path avoids `msm_readl_ctl()` but returns `GPIO_LINE_DIRECTION_IN`; gpiolib immediately uses that return to initialize `FLAG_IS_OUT`. Thus v30c/v30d localize the divergent outcome to real direction reads *or* the direction values cached from those reads, not to MMIO access alone. The absence of FFS is not itself a captured fault or exact failing instruction.
3. **The data support an interval correlation, not a pin-level root cause.** v30c read 91..180 and completed probe/kexec; v30d read 46..90 and completed; the corresponding 0..90 and 0..45 arms did not produce captures. v30c's successful capture confirms GPIO180 was truly read (`ctl=0x0000000b`, `oe_bit=31`, input). No result implicates GPIO180 specifically.
4. **The CRC audit is meaningful static import-ABI evidence, despite the deliberate runtime loader bypass.** It extracts `__versions` from the packed modules and compares all 1,057 imports against content-hash-pinned kernel/peer `Module.symvers` files, with no mismatch or untracked imports and `module_layout` present in all 24 modules. The kernel's `check_version()` and `same_magic()` are visibly bypassed, so `finit_module()` success is not ABI evidence. I found no concrete sign that the symvers were rewritten to manufacture a pass; the audited files match the hard-coded prior hashes. CRC agreement still does not prove private structure layout or runtime correctness.
5. **Do not add a new persistence mechanism while the bisection is still discriminating.** The sole established safe address is the existing reserved ramoops region at `0xB0000000..0xB03fffff`. Its 5.15-to-4.19 reset retention and cache visibility are not established. `pmsg` is explicitly initialized with `PRZ_FLAG_ZAP_OLD`; `ftrace` uses a kernel-version signature and will reject a 5.15 record under 4.19. The existing console area is the least-bad later candidate, but only after a benign retention/readback test. Current empty Recovery pstore is a hard limit, not evidence that the failing 5.15 boot produced no log.

## Arm and source audit

### What the callback actually does

The generator inserts the range/skip controls in [`build_tlmm_window_diagnostic.py`](</home/bruce/kernel_build/fx3_device_analysis/exp-boot1/build_tlmm_window_diagnostic.py:73>). In the generated callback at lines 152–189, it obtains `groups[offset]`, then returns assumed input for a skip or out-of-window offset; only the non-skipped path executes `msm_readl_ctl()` and decodes `BIT(g->oe_bit)`. The per-controller flag is set immediately before `gpiochip_add_data()` and cleared immediately after it returns (generator lines 210–231). Consequently the module parameters affect `get_direction()` callbacks made during that synchronous registration window; later callbacks use the real hardware path.

The target core loop is [`gpiolib.c`](</home/bruce/kernel_build/oneplus11_a16/kernel_platform/common/drivers/gpio/gpiolib.c:755>): it iterates every valid line and assigns `FLAG_IS_OUT = !get_direction(...)` (lines 758–764). This is the cache confound: skipped offsets are not left uninitialized; they are deliberately cached as inputs. It is a direction-cache change, not a pin direction write. The callback's get-direction implementation is in [`pinctrl-msm.c`](</home/bruce/kernel_build/oneplus11_a16/kernel_platform/msm-kernel/drivers/pinctrl/qcom/pinctrl-msm.c:652>).

The scan occurs after `of_gpiochip_add()` and valid-mask initialization, as the progress/source audit records. The successful v30b skip-all capture reports no GPIO hog, no `qcom,gpios-reserved`, no `gpio-reserved-ranges`, no `gpio-ranges`, and `has_valid_mask=0`; therefore all 181 offsets 0..180 were visited. GPIO hog direction writes are not controlled by the skip parameter, but the observed live node had none. The test still cannot rule out every built-in consumer outside the omitted module chain; it does establish that the packed chain has no SMB5/USB-PD/PDPHY/PHY/UDC module and `CONFIG_REGULATOR_GPIO=n`.

### Artifact and run evidence

I independently parsed the packed newc archives. Each has 34 records. Within v30c, lower-vs-upper changes only `init`; within v30d, 0..45-vs-46..90 changes only `init`. The `arm-cpio-comparison.txt` in the v30d 0..45 log independently reports the same `only_init_diff=True`. Relative to the v21 frozen baseline, diagnostic module payloads also change as expected; the modules are identical between arms within each pair.

| Pair | Real-read window | Paired image SHA-256 | Result/evidence |
|---|---:|---|---|
| v30b full-scan | 0..180 | `d68a843e25d9477004abf9708e44959c3f2c1569fc18410f02e08023e0ebc9c4` | No FFS/capture; stock returned. |
| v30b skip-all | none; all 181 return input | `d340062e8916c3fa70cef1ad35fbcffdc81a65c2e1a6db1228f0248820d8f567` | 4 MiB raw DBGC capture `0cc41d64075a47135326789273bad5a04e740227a4d887ca08ef4c3b5e1f88d8`; probe and kexec return 0. |
| v30c lower | 0..90 | `34c367aab0e4337e72394efe3c53f13a8f009599740fbbd7ec3b56c4c35a99ce` | No FFS/capture; Recovery then stock. |
| v30c upper | 91..180 | `15e859cb47f4dcaf29337753ad62baa93fd740f3f4ce0e656d1b81248f0dd420` | 4 MiB capture SHA-256 `1542f48b1fbdc044af43984c2a12a4a2eb8e4f7139e9b5d68a444fc3e34544aa`; 90 real reads and 91 input skips. Probe/kexec completed. |
| v30d 0..45 | 0..45 | `a26ed155e5a346aea962f9402e9723fe3fb0d91410f01ba8ba67426a6f93760a` | No FFS/capture; stock returned. |
| v30d 46..90 | 46..90 | `6346f03f5977448db97faf7602a7e2a5afbc6a6bdbf75c0aee654e4621c08b53` | 4 MiB capture SHA-256 `641d4aea53c4ae00465f8e5d1edad45ecd33cab4d19e3adc3c6600dda3b4d16c`; 45 real reads and 136 input skips; probe/kexec completed. |

The v30c upper summary (`device-logs/usbfix-tlmm-v30c-upper/tlmm-window-summary.json`) counts 181 `get_direction_before`, 90 `get_direction_after`, 91 `get_direction_skipped`, read offsets exactly 91..180, and `gpiochip_add_return rc=0`, `probe_return rc=0`. Its readback lists GPIO180 as input with `ctl=0x0000000b`; the source declares the 5-bit unsigned `oe_bit`, so the value 31 is expected. The v30d 46..90 summary independently counts exactly 45 reads (46..90), 136 skips, and return rc=0 at gpiochip/probe. These prove the range controls reached the callback in the captured arms.

The no-capture arms did **not** record the last executed 5.15 stage. They show only the test harness's failure to observe the one-shot FFS reader followed by safe stock recovery. The v30c lower arm's Recovery `/sys/fs/pstore` was empty. A no-capture result remains consistent with a fault, hang/reset, early kexec failure, or another pre-reader failure; the complementary successful arms make the direction-scan interval the leading correlation, not a PC-level diagnosis.

The v30c/d commands use the same frozen v21 base hashes: kernel `0ff4cfba48ec933b9aa5683a3ccd0240e0f1640ea1cd1c544fc261e29448de0d`, DTB `7a91c9a188d7b48650a00ca44aa5a1b51b41ad0728053a9ccd57de15e391ed55`, cmdline `91fce6a370f0f8d4cba3a7685c3db05a90fae7554498a9d4e19c3024914b1e27`, helper PDC `a0db04dbdb3a1d894b721f1a156489e08c209908abe971ba648f073ad4e12159`. The arm deltas pass these parameters through `loadrep_params()` to `SYS_finit_module`; v30c upper sets first/last 91/180 and v30d 0..45 sets 0/45. The generator's ARMS table and the actual init source agree. v30c/d capture sizes are 4,194,304 bytes and pass the raw DBGC validator, so their pass/fail split is not a raw-vs-envelope length-format artifact.

### Specific alternatives reviewed

- **Different kernel/module:** excluded within each paired window comparison by CPIO record equality; both pairs have identical diagnostic modules within the pair. The kernel/DTB/PDC are pinned to v21.
- **FFS validation/reader change:** no evidence of different reader payload within a pair. Successful paired captures are exact-size 4 MiB DBGC raw streams accepted by the current validator. A failed arm has no stream to format-check. The runner was corrected before v30c to continue waiting for normal stock boot after a successful capture; it is shared across v30c/d arms.
- **Only MMIO suppression vs caching:** not isolated. Skip returns input, and gpiolib caches that answer. This is the material confound.
- **Hogs/valid-mask/OF properties:** v30b skip-all capture establishes no hog or reserved/ranges properties and no valid mask, so all 181 lines are scanned. Hogs could set output before the loop in general, but none were present in that capture.
- **Other callbacks:** the boolean gates every callback while `gpiochip_add_data()` is active, not a callback ID. Source and runtime evidence show the normal valid-line loop covers all 181 lines; no observed hog/range hook adds other direction reads. The skip does not bypass earlier Kona/MSM probe, pinctrl registration, GPIO initialization entry, or late stages.
- **Window bounds:** generator comparison uses `< first` / `> last`, so both endpoints are inclusive. Captured offset sets prove 91..180 and 46..90 exactly. No boundary error is evident in the captured arms.
- **Known non-hypotheses:** `.oe_bit` is `unsigned:5`; `-1` becomes 31. GPIO180 read succeeded. The v21/v30 chain has `CONFIG_REGULATOR_GPIO=n` and omits SMB5; no GPIO-regulator explanation is supported. The original PDC helper passed the no-Kona baseline and need not be replaced by NOP/direct-store for this question. 4.19 reader success is only capture transport/probe reachability, not 5.15 UDC success.

## CRC and loader ABI assessment

[`audit_module_abi.py`](</home/bruce/kernel_build/fx3_device_analysis/exp-boot1/audit_module_abi.py:38>) pins the exact kernel Image SHA plus kernel and peer symvers SHA values (lines 16–18, checked at 48–53), extracts every `.ko` from the packed archive, reads each module's recorded import versions using `modprobe --show-modversions`, and rejects mismatches/untracked symbols/missing `module_layout` (lines 63–116). For the v30c/d archive the report says 24 modules, 1,057 imports, 1,004 kernel imports, 53 peer imports, zero mismatches, zero untracked imports, and module_layout in all 24. Current symvers files match their pinned SHA values: kernel `b728e000817dc26692a2a6f2dd69fbd8104a47e83cbbcd764f29a23dd79ea90f`; peer `925ddca2c4bde9d8c9b1e902e74e3119194cc33036a1dfe2164204394b1512ae`.

This supports **recorded imported-symbol CRC compatibility** of these exact packed modules against those exact symvers. There is a real runtime bypass: [`module.c`](</home/bruce/kernel_build/oneplus11_a16/kernel_platform/common/kernel/module.c:1246>) returns success at lines 1256–1257 before checking symbol CRCs; `same_magic()` returns success at lines 1320–1325 before comparing vermagic. The audit explicitly compensates for that bypass, so load rc=0 is not the basis for the CRC conclusion.

I found no concrete evidence of false-pass symvers editing: audit code hashes the files before parsing, the current files match the pinned hashes, the exact Image is also pinned, the packed module imports are extracted from the actual archive, and all modules contain the expected `module_layout` record. The necessary limit is narrower: CRCs do not validate private data-structure layout or device/runtime semantics. The diagnostic adds private state to the MSM module and compiles the matching diagnostic Kona/MSM sources together; this does not turn import CRC equality into full semantic ABI proof.

## Smallest next experiment to separate MMIO read from cached direction

First finish the already-running offset bisection and use a singleton offset only if a failing interval is still found. Keep the same helper-PDC base, all modules, `init`, runner and log settings fixed. Add an independent callback mode bit that controls **whether to read** and **which direction to return**:

| Arm | MMIO | returned value for target offset | Purpose |
|---|---|---|---|
| A | skip | input | current benign baseline; caches input |
| B | perform one real `readl` | force input, discard read value | differs from A only by MMIO access; cache remains identical |
| C | skip | output for only the target offset | differs from A only in the cached `FLAG_IS_OUT` result; does not program the pin |

All other offsets return input and perform no read in these three arms; no downstream SMB5/USB chain is added. If B fails where A passes, the bus/MMIO read path is implicated independently of returned cache value. If B matches A while C changes the result, cached-direction semantics are implicated. If both B and C change the result, both may contribute. This is a three-arm causal split; an additional real-read/real-return arm is only needed if no single-offset failure has yet reproduced.

`C` changes only gpiolib's descriptor cache; it does not call GPIO direction-setting APIs. Still, use it only for one identified line, keep the test chain without consumers, and treat it as diagnostic. A failure may still be cumulative/order-dependent, and a successful singleton may not reproduce a range-level interaction. Keep the pre-read marker before the MMIO instruction and post-read marker immediately after it, but do not interpret missing FFS as a recorded PC.

## Persistent stage if a later bisect still lacks a PC

There is one already-reserved/proven-to-be-used RAM area: ramoops at physical `0xB0000000`, size 4 MiB in the packed DTB. The configured subzones include 256 KiB console, 256 KiB ftrace and 2 MiB pmsg, with 256 KiB record size. The captured 5.15-to-4.19 **kexec** handoff proves the area can be read without a hardware reset; it does not prove retention across the reset path seen in failed runs.

Do not use pmsg as the stage: `ramoops_init_prz("pmsg",...)` passes `PRZ_FLAG_ZAP_OLD` (`ram.c:805–806`, helper at 587–590), and `persistent_ram_post_init()` zaps when that flag is set (`ram_core.c:510,543–545`). Do not use ftrace as a cross-kernel log: it salts the zone with `LINUX_VERSION_CODE` (`ram.c:797–801`), so a 5.15-created ftrace zone does not have the 4.19 signature and a mismatched signature is reinitialized/zapped (`ram_core.c:536–545`).

If the current interval bisect still cannot identify a line, the minimum later persistence candidate is a **small stage marker through the already-configured ramoops console path**, which has no `PRZ_FLAG_ZAP_OLD` in its initializer (`ram.c:789–790`) and is already in the reserved region. It should record a sequence number plus `before-read` / `after-read` for each attempted offset, then be extracted by the already-built 4.19 reader before any normal stock/Recovery boot can write more console data. The console zone is still only a candidate: `persistent_ram_post_init()` preserves old content only with a valid header/signature; recovery pstore was observed empty. Its contents must not be assumed durable.

Before relying on it, prove in a benign marker-only run that (1) the target reset is warm enough to retain the reserved DRAM, (2) the boot chain does not scrub `0xB0000000..0xB03fffff`, (3) the next reader uses the same region and console geometry/signature, and (4) the marker is visible after a write barrier/readback. The ramoops DT has no explicit `mem-type`; the parsed default is 0/write-combine, and the core uses `memcpy_toio()` for data but has no explicit dcache flush in the examined write path (`ram_core.c:274–280,327–340`). Do not add raw `/dev/mem` stores or touch any other DDR/partition. If this retention/readback preflight cannot be demonstrated, defer persistent staging and finish the current split; pmsg/ftrace are specifically poor substitutes here.

## Evidence pointers

- Progress/test hashes and run classifications: [`PROGRESS.md`](</home/bruce/kernel_build/fx3_device_analysis/PROGRESS.md:4650>) lines 4650–4664.
- Source generator and actual candidate params: [`build_tlmm_window_diagnostic.py`](</home/bruce/kernel_build/fx3_device_analysis/exp-boot1/build_tlmm_window_diagnostic.py:150>) and [`build_tlmm_window_lowerhalf_diagnostic.py`](</home/bruce/kernel_build/fx3_device_analysis/exp-boot1/build_tlmm_window_lowerhalf_diagnostic.py:44>).
- Captured exact offsets/counts and GPIO180 readback: `device-logs/usbfix-tlmm-v30c-upper/tlmm-window-summary.json`, `tlmm-direction-readbacks.txt`.
- Captured 46..90 result and arm CPIO comparison: `device-logs/usbfix-tlmm-v30d-46-90/tlmm-window-summary.json`, `arm-cpio-comparison.txt` in v30d 0..45 directory.
- CRC details: `candidates/usb-cascade-repair-20261128-v30c-tlmm-selective-direction-windows/scan-upper-91-180/module-abi-audit.json` and equivalent v30d report.
