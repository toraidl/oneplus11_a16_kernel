# Main review — usb-phy-core-controlled-pair-20261129 (2026-11-29)

## Evidence-integrity incident (caused by root's parallel dispatch)

Root dispatched a resume delegate (opencode DeepSeek V4.1 Flash) into this directory at about 16:44. Root believed the task was orphaned, but its original owner was still active, so two agents worked in the directory at the same time. Root cancelled the resume delegate after the owner reported completion.

During its work the delegate ran `llvm-objcopy --dump-section ... builds/{baseline,patched}-artifacts/vmlinux` at 16:55. That command rewrites its input in place. Both captured vmlinux copies were modified:

| file | recorded (capture summaries / REPORT) | now on disk |
|---|---|---|
| `builds/baseline-artifacts/vmlinux` | `a54850b8…` (516,020,992 B) | `0b1c3cda…` (515,545,640 B) |
| `builds/patched-artifacts/vmlinux` | `cd94c7d7…` | `13444be5…` (515,546,704 B) |

- The original patched vmlinux still exists at `builds/src-controlled/vmlinux` (`cd94c7d7…`, matches the record).
- The original baseline vmlinux bytes are lost. Its earlier-recorded derived evidence is not affected: Image `40cf3d9b…`, symvers, and the IR/ABI audits done before 16:55.
- The final `SHA256SUMS.txt` (17:03) pins the modified hashes. `sha256sum -c` therefore does not detect this, and REPORT.md still cites the original hashes.
- The corrupted files are preserved as incident evidence. No cleanup or rollback was done.
- REPORT.md was edited by both agents and is accepted only where root re-verified it below.

## Independently re-verified by root

Boot-v2 readback of both packages against the tested 7216 image `7216c140…`:

- Arm A `4e508787…`: the kernel equals `builds/baseline-artifacts/arch_arm64_boot_Image` `40cf3d9b…`. Ramdisk, DTB and cmdline are byte-identical, and there is zero header difference.
- Arm B `6cc52466…`: the kernel equals the patched Image `5e97d120…`. Ramdisk, DTB and cmdline are byte-identical, and there is zero header difference.
- The wrapper differs from the reviewed SCM r1 wrapper only in its docstring, its ARMS table (arm name, tag, hash, relative image path) and its identity source string.

## Verdict

- The vmlinux files are excluded as evidence. The boot images are unaffected because they contain only the Image.
- Arm A (new unpatched baseline kernel) is accepted for exactly one execution-agent boot.
- Arm B needs a separate root review of the Arm A results first.

## Addendum — Arm A runtime accepted; Arm B authorized (2026-11-29)

Root checked the Arm A raw capture `a321b209…` directly. It contains:

- the 5.15 `#4` banner, matching frozen;
- `register extcon USB SDP failed`, then `probe of 88e8000.ssphy failed with error -22`;
- `SSPHY-WAIT result=NOT-BOUND`;
- `kexec_file_load_rc=0`.

Runner rc is 0 and STOP is absent. The executor's ordered 556-line diagnostic comparison against the 7216 run shows zero differences.

Conclusion: the new unpatched baseline reproduces the 7216 behaviour, so it is a valid control for the patched arm.

Root reviewed patch 0002. It subscribes only to charger cables for which `extcon_get_state` does not return -EINVAL. When no cable is supported it leaves `type_nb` unset and logs at info level. It injects no fake event.

Arm B `6cc52466…` is authorized for exactly one boot.

## Addendum — Arm B runtime review (2026-11-29)

Root checked the Arm B raw capture `a010fb41…` directly. It contains:

- `supports no USB charger cables; charger type tracking disabled`;
- no `register extcon USB * failed` line and no 88e8000 probe failure;
- `SSPHY-WAIT result=BOUND`;
- `kexec_file_load_rc=0` and `Bye!`.

Runner rc is 0, the phone returned to stock #155 with boot_completed=1, and STOP is absent. Against Arm A, the executor found only these diagnostic differences: the extcon line replacing the SDP failure, the probe now binding, and the ADC5 IIO index moving from device1 to device2 (an enumeration-order change).

**Accepted (A/B causal):** the phy.c capability-aware charger subscription alone turns the SS PHY probe from -22 into a successful bind. Nothing else differed between the arms except the kernel.

**Not established:** PHY init, link, UDC or data path. `usb_phy_init=0` was logged, and no DWC3 was loaded.

**New observation, open:** in reserve5 slot 7 (bootcount 1519, stock `4.19.325-perf+ #155`) at 0.260 s there is:

```
spurious spmi irq received for apid=31
WARNING: ... drivers/spmi/spmi-pmic-arb.c:546 pmic_arb_chained_irq+0x158/0x21c
```

The stack runs through `qpnpint_irq_domain_dt_translate`. None of the other reserve5 raws under `exp-boot1/device-logs` contain this. It is nonfatal and the boot completed. Whether it comes from PMIC IRQ state left by the Arm B 5.15 kernel at kexec, or is coincidental, is unknown. The slot is not uniquely same-boot bound. The apid=31 peripheral identity must be mapped offline before any next stage that relies on clean PMIC IRQ handoff.
