# SPMI apid=31 spurious IRQ audit (offline)

Audit date: 2026-11-29.  Scope: read-only/offline analysis under `fx3_device_analysis/exp-boot1/device-logs` plus source/DT evidence under `/home/bruce/kernel_build`.  No device, adb/fastboot/ARTEMIS, kernel build, objcopy/strip, git checkout, or subagent was used.  The stray literal directory `{raw-evidence,scratch,scripts}` in this audit directory was pre-existing, empty when inspected, and was left untouched.

Evidence files produced here are in `raw-evidence/`; machine summaries are in `scratch/`; hashes are in `SHA256SUMS.txt`.  Byte offsets below are absolute file offsets unless a line number in a text source/DT file is explicitly stated.

## 1. Boot chronology and which kernel printed the WARN

### Validity of reused prior extraction

The interrupted prior agent's reader-kernel extraction was re-verified by hashing and scanning the copied artifacts, not merely trusted:

- `raw-evidence/armb-rkernel`: 71,204,880 bytes, SHA-256 `f069eb0bdc19c5a74f0d87fbe01fa8d35746e7b08fc12101c2e1abf1b7d969dd`.
- Its embedded version string begins at byte offset `0x1d80018` and is exactly `Linux version 4.19.325-perf+ ... #155 SMP PREEMPT Tue Nov 10 11:31:45 CST 2026`; the release string is at `0x1d80026` and `#155` at `0x1d800dc`.  See `raw-evidence/reader-identity-extract.txt` and `scratch/evidence-summary.json`.
- Thus the reader kernel is intentionally the stock 4.19.325-perf+ `#155` kernel image, so the version string alone cannot distinguish reader-boot logs from ordinary stock-boot logs.  Command line and initramfs behavior can.

### Cross-run bootcount sequence

The reserve5 post-image hash chain is contiguous:

1. SCM r1 post SHA-256 `5eb71443648fc05cdb90b0f990ed6cbd1cfc58c4111b9623a4c1cec0710ce588` equals Arm A pre hash.
2. Arm A post SHA-256 `b17b1e398bf08434fea88b5cb96cd9c09dfbd7b4f7d05792c84f9c544f3520ce` equals Arm B pre hash.
3. Arm B post SHA-256 is `fc83f2d58d0885ddd3c9802cc3b77e07ee10ceb030f2517945ae06e42421951d`.

The reviewed `reserve5-analysis/report.md` files validate the 8-slot geometry and report two changed slots per experiment.  Combining those tables with the key-line extraction in `raw-evidence/reserve5-key-lines.txt`:

| run | runner evidence | reader boot | following stock boot |
|---|---|---:|---:|
| SCM r1 | start 16:47:50 CST; FFS reader 16:48:52 | bootcount 1515, slot 3 | bootcount 1516, slot 4 |
| Arm A | start 17:08:31 CST; FFS reader 17:09:46 | bootcount 1517, slot 5 | bootcount 1518, slot 6 |
| Arm B | start 17:15:54 CST; FFS reader 17:16:57 | bootcount 1519, slot 7 | bootcount 1520, slot 0 |

PROVEN classification evidence for each first/second boot pair:

- The first boot has the custom command line containing duplicate `cgroup_disable=pressure` plus `panic=5`, no `androidboot.startupmode`, `KernelSU: /init argc: 1`, early FunctionFS lines (`file system registered`, `read descriptors`, `read strings`), and `fx3roops`.
- The second boot has the normal Android command line with `androidboot.startupmode=hard_reset` and related stock properties, `KernelSU: /init argc: 3` (SCM's stock boot shows argc 4), `init: init first stage started!`, and no `fx3roops` match.
- Example Arm B reader lines: command line at `0x1202f91`, bootcount line at `0x123c659` (`Now kernel boot count 1519 ... log number:[7 / 8]`), `/init argc: 1` at `0x123dc92`, `fx3roops` at `0x123de98` and capture at `0x123e019`.  Example Arm B stock lines: command line at `0x402f4e`, bootcount 1520 at `0x43d4e8`, `/init argc: 3` at `0x4429a1`, Android first-stage init at `0x442a69`.

### Exact kernel instance that printed the WARN

PROVEN: the WARN belongs to Arm B bootcount 1519, slot 7 — the kexec'd 4.19 reader kernel, not the outer 5.15 kernel and not stock bootcount 1520.

- `raw-evidence/armb-slot7-spurious-context.txt`: immediately before the warning, the reader log has regulator-supply messages at `0.254877` through `0.259462`; then at `0x1206c2e` it logs `[0.260203] spurious spmi irq received for apid=31`, and at `0x1206c7c` `[0.260253] WARNING: CPU: 0 PID: 8 ... 4.19.325-perf+ #155`.
- `raw-evidence/armb-slot7-warning-calltrace.txt`: the exception is nested in `qpnpint_irq_domain_dt_translate` → `irq_create_*` → `of_device_alloc` → `of_platform_bus_create` → `devm_of_platform_populate` → `pmic_spmi_probe` (`0x1207631` through `0x120791f`).  This is not an SSPHY or USB PHY probe frame.
- What ran immediately before the reader kernel: the outer 5.15 kernel completed `kexec_file_load` and entered kexec.  In Arm B FFS capture, `FX3ISO: kexec_file_load_inputs`/`before` are at `0x1a12cb`/`0x1a1339`, `kexec_file_load_rc=0` at `0x1a14d4`, and `kexec_core: Starting new kernel` at `0x1a1508` (outer time 31.79 s).  The same ordering exists in Arm A at `0x1a1b79`..`0x1a1c7b` (outer time 44.34 s) and SCM r1 at `0x1a11da`..`0x1a1675` (outer time 31.91 s).

## 2. apid=31 mapping

PROVEN mapping from runtime log evidence:

- In Arm B slot 7, `cleanup_irq apid=31 sid=0x2 per=0x11 irq=5` appears at `0x1209439` (0.345458 s), and `cleanup_irq apid=31 sid=0x2 per=0x11 irq=4` appears at `0x122e0c5` (1.445190 s).  Older stock slots in the same images repeat the same SID/peripheral mapping, so this is not a one-off decode artifact.
- Therefore apid 31 corresponds to PPID `(sid << 8) | periph = 0x0211`: PMIC SID 2 (pm8150b), peripheral page `0x11`, register window base `0x1100`.

PROVEN peripheral identity from effective DT (`raw-evidence/dt-pm8150b-dcdc-pdphy-excerpt.txt`, lines 4921-4925 of `final-effective-pass1.dts`):

- `qcom,dcdc@1100`, `reg = <0x1100 0x100>`, child of the pm8150b SMB5 charger node.
- Its interrupt specifiers use SID `0x02`, peripheral `0x11`, IRQ bits 0..6.  Names in order are: `otg-fail`, `otg-oc-disable-sw`, `otg-oc-hiccup`, `high-duty-cycle`, `input-current-limiting`, `concurrent-mode-disable`.
- Hence the two observed pending bits are: irq 5 = `concurrent-mode-disable`; irq 4 = `input-current-limiting`.

Cross-check of the hwirq encoding:

- `spmi-pmic-arb.c` lines 113-122 encode hwirq as SID bits 31..28, peripheral bits 27..20, IRQ-bit bits 18..16, APID bits 9..0.
- The 5.15 PDPHY `/proc/interrupts` rows captured through FX3DIAG have decimal hwirq `560988197` = `0x21700025`, decoding to SID 2, peripheral `0x17`, irq 0, apid 37.  That matches DT `qcom,usb-pdphy@1700` and validates the decode method.  In contrast, apid31/peripheral `0x11` is the charger DCDC block, not PDPHY.

No candidate list is needed: the apid→PPID mapping is directly proven by the cleanup lines.  What is not proven is which single DCDC irq bit caused the first nested warning, because `spurious spmi irq received for apid=31` reports only the APID.  Both irq5 and irq4 are later proven pending/cleaned.

## 3. 5.15 IRQ ownership, arming, shutdown masking, and Arm A/B difference

### Ownership and requested state

Source facts (`raw-evidence/qpnp-smb5-source-excerpts.txt`):

- The DCDC IRQs belong to the `qcom,qpnp-smb5` driver, not to `qpnp-pdphy` or `msm-usb-ssphy-qmp` (`qpnp-smb5.c` lines 2408-2437).
- `smb5_probe` calls `smb5_request_interrupts` before `smb5_post_init` (lines 3169-3185).  `smb5_request_interrupt()` uses `of_irq_get_byname()` and `devm_request_threaded_irq()` when the table entry has a handler (lines 2658-2696).
- Of the two observed bits, `input-current-limiting` has handler `smb5_default_irq_handler`; `concurrent-mode-disable` has no handler and therefore is not requested at all (lines 2427-2433 and 2670-2671).  `high-duty-cycle` and `input-current-limiting` are additionally subject to disable votes after the request loop (lines 2717-2718).

Runtime facts (`raw-evidence/ffs-pmic-irq-kexec-lines.txt`):

- In both Arm A and Arm B the 5.15 `qcom,qpnp-smb5` device probed/bound: `SMB5-WAIT result=BOUND` at `0x19b2a2` (A) and `0x19b2cf` (B); final `SMB5 BOUND` at `0x1a0218` (A) and `0x19f897` (B).  Since a failure of `smb5_request_interrupts` would abort probe, the successful bind is strong runtime evidence that all handler-bearing IRQs, including `input-current-limiting`, were requested.  This is PROVEN as bind plus source-control-flow inference; the capture does not include a full `/proc/interrupts` row for those names, so their individual runtime virq numbers are not directly proven.
- Both arms also had PD activity before kexec (`usbpd usbpd0: Type-C Source ... connected` lines; SCM additionally shows both medium and high transitions).  The captured PDPHY IRQ rows are peripheral `0x17`/apid37, not the apid31 peripheral.

### Kexec shutdown masking/teardown

PROVEN source path (`raw-evidence/kexec-shutdown-source-excerpts.txt`):

- `kernel_kexec()` calls `kernel_restart_prepare("kexec reboot")` before `machine_shutdown()` and `machine_kexec()` (`kexec_core.c` lines 1170-1187).
- `kernel_restart_prepare()` calls `device_shutdown()` (`reboot.c` lines 77-83).  Arm64 `machine_shutdown()` only shuts down non-boot CPUs (`process.c` lines 88-91).

PROVEN driver behavior:

- `smb5_shutdown()` calls `smb5_disable_interrupts()` (`qpnp-smb5.c` lines 3234-3240), which calls `disable_irq()` for every `smb5_irqs[i].irq > 0` (lines 2734-2741).  Thus requested DCDC IRQs such as `input-current-limiting` are Linux-masked during the 5.15 kexec shutdown.
- However `concurrent-mode-disable` is never requested because it has no handler, so there is no SMB5 Linux IRQ object for shutdown to mask.
- The SPMI PMIC arbiter platform driver has a `.remove` that removes the chained handler/domain, but no `.shutdown` callback in the driver structure (`spmi-pmic-arb.c` lines 1895-1918).  `.remove` is not the kexec shutdown path.  Even perfect Linux masking would not necessarily clear already-latched PMIC peripheral status bits; `qpnpint_irq_mask` writes the peripheral enable-clear register, while latched status clearing is part of ack/unmask logic, not a device-shutdown wipe.

### Why Arm B but not Arm A?

PROVEN differences:

- Arm A 5.15 SSPHY probe fails: `register extcon USB SDP failed.` at `0x19d7fe`, `probe ... error -22` at `0x19d856`, and `SSPHY-WAIT result=NOT-BOUND` at `0x19e35a`.
- Arm B 5.15 SSPHY binds: it logs `No separate ID extcon device` at `0x19d7d6`, then `extcon device ... usb-pdphy@1700 supports no USB charger cables; charger type tracking disabled` at `0x19d82b`, `SSPHY-WAIT result=BOUND` at `0x19da36`.
- Both arms expose the same PDPHY extcon objects (`extcon0` parent SMB5, `extcon1` parent usb-pdphy), and both have Type-C source PD events before kexec.

Assessment:

- There is no evidence that SSPHY or PDPHY owns, requests, or masks the SID2/periph `0x11` DCDC IRQs.  The peripheral and interrupt names belong to SMB5 charger/DCDC.
- The exact warning is a race/temporal artifact in the reader kernel: a pending apid31 event reaches the arbiter while the reader is still translating/creating SPMI children and before apid31 is inside the reader's `[min_apid,max_apid]` bound.  The reader then proves pending irq5 and irq4 with cleanup messages.
- HYPOTHESIS: Arm B's bound SSPHY/extcon path may perturb USB/OTG/power state enough to make a DCDC event more likely during the kexec window.  This is plausible but not proven; the Arm B log says charger type tracking is disabled rather than showing a write to DCDC/OTG state.
- HYPOTHESIS, better supported by the evidence: this is a charger/cable/PD state and shutdown-latch race.  Type-C source events occur in both arms; pending `input-current-limiting`/`concurrent-mode-disable` bits can survive as hardware/latch state even when Linux IRQs are disabled.  The one-run binary difference is therefore consistent with coincidence/timing rather than a necessary SSPHY-patch regression.  A repeated controlled A/B series would be required to assign probability.

## 4. Global search for `spurious spmi irq`

A chunked byte-exact scan of every regular file under `exp-boot1/device-logs` found exactly one occurrence in exactly one file (`raw-evidence/spurious-scan.tsv`; JSON in `scratch/spurious-scan.json`):

| file | count | first offset |
|---|---:|---:|
| `usbfix-phy-core-arm-b-patched-reviewed-20261129/oplusreserve5-post.raw` | 1 | `0x1206c55` |

No other reserve5 raw, FFS capture, `/proc/boot_dmesg` sidecar, `test.log`, or other file under `device-logs` contains the exact string.  Note that `cleanup_irq apid=31` is much more common and appears in multiple stock slots; those lines are evidence of the same peripheral/pending IRQ family but are not the exact `spurious spmi irq` warning.

## Bottom line / recommendation

PROVEN:

1. Arm B bootcount 1519 is the kexec'd 4.19 reader kernel; bootcount 1520 is the following stock Android boot.  The warning is in 1519.
2. apid31 = SID 2 / peripheral `0x11` = pm8150b `qcom,dcdc@1100`; observed pending bits are irq5 `concurrent-mode-disable` and irq4 `input-current-limiting`.
3. The 5.15 owner is `qcom,qpnp-smb5` for handler-bearing DCDC IRQs; `concurrent-mode-disable` is not requested because the driver gives it no handler.  `smb5_shutdown` disables requested IRQs during kexec, but the PMIC arbiter has no `.shutdown` teardown and no evidence shows latched peripheral status being cleared.
4. The exact warning is unique across all captured runs.

HYPOTHESIS: the event is a handoff/latch race involving charger DCDC state, not direct SSPHY IRQ ownership.  Arm B's SSPHY extcon binding may be incidental or may indirectly affect timing/state; present evidence does not establish causality.

Recommendation: treat this as a real PMIC IRQ handoff hygiene defect/race, but do not treat the single Arm B occurrence as proof that the SSPHY patch caused it.  A next stage that *requires* clean PMIC IRQ handoff should be considered blocked until the handoff explicitly quiesces/clears SPMI peripheral latched state (especially pm8150b DCDC irq4/irq5) or demonstrates repeated clean controlled boots.  If the next stage only observes USB/SSPHY and does not depend on warning-free PMIC IRQ inheritance, this can be logged as a non-fatal known race while collecting repetitions.
