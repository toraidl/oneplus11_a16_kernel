# Main review — spmi-apid31-spurious-audit-20261129 (2026-11-29)

SHA256SUMS: all entries OK when checked from inside the delivery directory.

## Accepted

- Bootcount 1519 is the kexec'd 4.19 reader kernel of the Arm B run.
- apid31 maps to SID2 (pm8150b) peripheral 0x11, `qcom,dcdc@1100` under SMB5. Root confirmed this from the `cleanup_irq apid=31 sid=0x2 per=0x11 irq=4/5` lines and the effective DT `interrupt-names`: irq4 is input-current-limiting and irq5 is concurrent-mode-disable.
- SSPHY and PDPHY do not own this IRQ.

## Root's additional finding

`cleanup_irq apid=31` appears in the post reserve5 of every run under `exp-boot1/device-logs`:

| run | `cleanup_irq apid=31` count |
|---|---|
| Arm A | 8 |
| Arm B | 8 |
| SCM r1 | 8 |
| ssphy-reg | 6 |
| ssphy-clock | 4 |
| usbpd-pdphy-iio | 2 |

The pending DCDC latch at the reader handoff is therefore routine, and it was present in Arm A as well. The single Arm B WARN is the reader's pmic_arb seeing the interrupt fire before its cleanup pass completed, which is a timing race.

## Verdict

- This is not a regression caused by the phy.c patch or by SSPHY binding.
- It is a pre-existing pm8150b DCDC irq4/irq5 latch-across-kexec hygiene issue. It is nonfatal and the boot completed.
- It does not block USB-side stages.
- Any future stage that claims clean PMIC IRQ handoff must clear or quiesce this latch first.


## ERRATUM_IRQ_NAME_MAPPING_20261129

This review corrects the interrupt-name mapping stated in the first paragraph above. The vendor DT tuple order in qcom/proprietary/devicetree/qcom/pm8150b.dtsi:124-141 is irq0=otg-fail, irq1=otg-oc-disable-sw, irq2=otg-oc-hiccup, irq4=high-duty-cycle, irq5=input-current-limiting, irq6=concurrent-mode-disable, irq7=switcher-power-ok. Therefore the observed cleanup bits irq4/irq5 are high-duty-cycle and input-current-limiting, NOT input-current-limiting and concurrent-mode-disable. The hardware-bit facts (apid31, per 0x11, bits 4 and 5) are unchanged; only the names were off by one. Any cleanup mask must be chosen from the observed bits (0x30 for bits 4 and 5), not from the earlier shorthand. Source: apid31-latch-cleanup-design-20261129/design.md section 0, re-checked directly by root against the vendor dtsi.
