# v30n GPIO28 causal-pair offline review

## Scope

Reviewed the requested v25–v30n records, the prefix-boundary report, both actual v30n packages, the v30h diagnostic module source and packed ELF, the strict runner logs, and the 4.19 reader source. This was an offline review only: no device commands, tests, builds, shared-source edits, or candidate edits were made.

The complete checksums, package comparisons, branch map, timing data, and line references are in [evidence.json](evidence.json). The extracted packed init files and exact `pinctrl-msm.ko` plus its function disassembly are under [evidence/](evidence/).

## Findings

### The shipped A/B packages match their intended single difference

I parsed both v30n `newc` CPIOs. They contain the same 34 names, and the only differing payload is `init`. Each packed `init` is byte-identical to its accompanying AArch64 static ELF and matches the manifest SHA. The packed `pinctrl-msm.ko` hash is `a0b157d5…fe7f20`, matching the frozen v30h manifest; `pinctrl-kona.ko` also matches its pinned hash. Both module ABI reports list 24 modules and 1,057 imports with zero CRC mismatches and zero untracked imports. Both init ELFs are AArch64 `ET_EXEC`, statically linked, with no dynamic interpreter.

The init source passes the following module parameters through `finit_module()`:

| Arm | Actual ctl reads requested | Skipped callbacks | Forced return |
|---|---|---|---|
| A | GPIO 0–22 and 28 | 23–27 and 29–180 | input for 23–180 |
| B | GPIO 0–27 and 29–34 | 28 and 35–180 | input for 23–180 |

The compiled module has all eight expected parameter names and the `module_param_named` entries. Its `msm_gpio_get_direction` disassembly confirms the source control flow: the skip predicate returns input before `readl`; the non-skip path reads the control register, tests `BIT(oe_bit)`, then applies `force_input` only to the returned direction. The scan flag is enabled around `gpiochip_add_data()` only. See the candidate init at lines 239–240, the module source at lines 100–124, 738–788 and 1801–1815, and the saved disassembly.

### Diagnostic behavior is not a perfectly neutral intervention

The shared `force_input=23..180` setting changes GPIO core's cached direction semantics even though no hardware write is made. This treatment is the same in A and B, so it is not a simple A/B difference, but interactions with scan registration remain possible.

The two arms also differ in ten callbacks that take the actual-read path versus the skip path. Each callback emits a `dev_info` record before branching, then either an after-read record or a skipped record. Actual reads also pass through the compiled `readl` wrapper. The frozen build enables `CONFIG_TRACE_MMIO_ACCESS`; the wrapper calls pre/post MMIO tracepoints. `CONFIG_QCOM_RTB` is disabled in the frozen `.config`, so the in-tree RTB subscriber is absent. Other runtime tracepoint subscribers are unknown. These are proven extra diagnostic work and log-path differences, but there is no evidence that they caused either no-capture result.

I found no demonstrated bad format width, buffer overrun, invalid group index, or unsafe shift in the direction-scan path. The callback indexes the 184-entry group table for offsets 0–180, and the relevant `oe_bit` values fit the 32-bit `BIT()` operand; the prior UFS_RESET negative-shift concern was already corrected in the progress record. The trace strings and 32-byte DT-property hex buffer are bounded in source. The new arms have no readback with which to validate the per-boot parameter parse or the selected callback.

GPIO28’s table mapping is tile 0, `ctl_reg=0x91c000`, physical `0xf91c000`, `oe_bit=9`. Successful controls show only the pre-read and skip records for GPIO28; no supplied capture contains its after-read value. Successful controls validate the same implementation through GPIO27: the 0–22 arm returned 181 callbacks and read offsets 0–22; later prefix captures show GPIO23–27 actual reads with ctl values `0x1`, `0x3`, `0x1`, `0x1`, `0x1`, all returning input under `force_input`. Kona probe returned 0 on those captures. No GPIO28 read value exists in the supplied successful captures.

### The paired no-capture outcomes remain unlocalized

A's no-capture result is compatible with an added GPIO28 read-path correlation, but it does not establish that GPIO28 was reached or that one read is sufficient to cause the result. B shows only that excluding GPIO28 did not restore capture while also reading 0–27 and 29–34. It does not show GPIO28 is unnecessary and does not rule out several affected GPIOs, order effects, or interactions.

Neither v30n arm has an FFS capture, TLMM trace, or fault PC. Therefore the packed arguments do not establish that `finit_module`, the Kona probe, `gpiochip_add_data`, or the target callback ran. The stock `t=59/60` outcomes only establish that stock ADB and boot completion returned by those runner samples.

### The 59/60 second observation does not identify kexec failure

The runner sets its elapsed-time origin after `fastboot boot` returns. Fastboot itself reported 2.192 seconds for A and 2.173 seconds for B; that transfer/boot command duration is outside the runner's `t=` counter, although the kernel may begin during its final handoff. The runner then sampled normal ADB at t=47/48 and `boot_completed=1` at t=59/60.

The init source contains nominal waits of 8 + 6 + 15 + 1 = 30 seconds before or around the final reader staging path. After that, a negative `kexec_file_load` result waits `40 + min(errno,45)` seconds (41–85 seconds); absent `/rkernel` or `/rinitrd` selects 90 seconds; a returned `reboot(KEXEC)` selects 100 seconds. Thus a completed normal errno-fallback path is nominally at least 71 seconds after init starts, before kernel and stock-boot overhead. The missing-file and returned-kexec branches are nominally at least 120 and 130 seconds. Both v30n CPIOs contain `rkernel` and `rinitrd`, so the 90-second branch would require an `openat` failure despite those entries being packed. These ordinary timed branches do not fit the observed t=59/60 if the waits ran to completion.

`nsleep()` ignores the syscall result and remaining time, so a caught signal could shorten one of the one-second calls. The parent creates a SIGCHLD child for the PDC load, but the source installs no handler and the records do not show an interrupted sleep; whether an interruption happened is unknown. The exact init start relative to the host's integer-second timer is also not recorded. Consequently, t=59/60 is not evidence that `kexec_file_load` failed; under nominal waits it instead argues against reaching the configured errno/missing-file fallback. It still does not name the earlier path that returned the device to stock.

The init watchdog's 170-second sleep and the 4.19 FunctionFS reader's 150-second watchdog are both too long to explain a normal stock completion around t=60 through their ordinary timeout paths. If the 4.19 reader had started normally, the runner should have had a substantially longer reader window. Again, no v30n stage marker confirms whether either process started.

## Prior experiments and next step

The v25–v28 fork, pre-stage, late-stage, and panic-policy variants did not preserve a 5.15 probe marker; the existing progress log already rates repeats of those patterns low-information. I recommend no repetition of them and no further GPIO range scan.

**No independent observation method is presently evidenced as ready in this package, so there is no next device experiment to recommend.** The current image lacks the reserve5 writer, and its UFS host/PHY are disabled; the 4.19 reader can only harvest after a successful handoff. A new plan would need a genuinely different, validated observation channel before another run is useful. No tool patch is proposed because this review found no small, proven tooling defect.

## Key line references

- v30n package / ABI cross-check: candidate `pair-manifest.json:1-8, 95-123`; per-arm `module-abi-audit.json:1-10`. GPIO28 skip evidence: v30h `tlmm-direction-readbacks.txt:77-78` and v30m `tlmm-summary/tlmm-direction-readbacks.txt:77-78`.
- v30n init / fixed waits / load and kexec error timing: `fx3_device_analysis/exp-boot1/candidates/usb-cascade-repair-20261129-v30n-gpio28-causal-pair/arm-a-single-gpio28/init_kexecfull.c:28-29, 188-193, 215-224, 239-267` and Arm B `:239-267`.
- Module parameters and diagnostic branch: v30h frozen source `.../module-build/module-source/drivers/pinctrl/qcom/pinctrl-msm.c:100-124, 738-788, 1801-1815`.
- MMIO tracepoint hooks: `oneplus11_a16/kernel_platform/msm-kernel/include/asm-generic/io.h:64-92, 205-217`; hook bodies `.../lib/trace_readwrite.c:15-46`; in-tree RTB subscriber `.../kernel/trace/msm_rtb.c:94-98, 204-218, 328-340`; frozen config `.config:818, 7420, 7764`.
- Runner anchor and samples: `fx3_device_analysis/exp-boot1/run-safe-ffs-test.sh:88-105`; A log `.../device-logs/usbfix-tlmm-v30n-gpio28-only/test.log:16-55`; B log `.../device-logs/usbfix-tlmm-v30n-skip-gpio28/test.log:16-55`.
- Reader watchdog and restart: `fx3_device_analysis/exp-boot1/init_ffsexfil.c:29-30, 93-127`.
- Successful prefix readbacks and limits: `fx3_device_analysis/usbfix-tlmm-prefix-boundary-20261129.md:13-25, 50-61`.
- v25–v28 record and review boundary: `fx3_device_analysis/PROGRESS.md:4584-4622, 4761-4779`; reserve5 writer/UFS state `:4769-4773`.
