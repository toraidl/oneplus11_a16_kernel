# Review before any device run

This directory contains one offline diagnostic candidate only. It has not been run on a device. The runtime baseline is the accepted HS-PHY then SMB5 capture at `../hsphy-dpdm-smb5-runtime-20261129.md`, raw capture SHA-256 `242a1590950f1b4d361cc32769fa48bc865601dc13d7708a09c9e090229a93bc`, and candidate image SHA-256 `cbc34c9402d48676eeaf933ce65290caf3d6c9599c533b8b605d1a60c3042451`.

## Candidate delta

The package is based directly on that actual tested 29-module arm. Relative to its CPIO, only `init` and `modules/modules.dep` change; only `modules/usbpd.ko` and `modules/qpnp-pdphy.ko` are added. Module count is 31. The exact tested Image, DTB, cmdline, reader, PDC, GPIO mask diagnostics, ADCv3/RTC/alarmtimer baseline, HS PHY module, SMB5 patched module, and other 29 module payloads are retained byte-for-byte. See `candidate/cpio-entry-diff.json`, `candidate/module-abi-audit.json`, and `candidate/bootv2-readback.json`.

Module order retains the proven HS PHY → bounded HS-PHY bind wait → SMB5 → bounded SMB5 actual-device-bind wait, then loads `usbpd.ko` followed by `qpnp-pdphy.ko`. The wrapper uses a unique tag, checks the image digest, captures automatic pre/post reserve5 and `/proc/boot_dmesg` snapshots with live stock identity and same-boot checks, parses both phases, and delegates to the unchanged strict one-shot FFS runner. It preserves `STOP_ALL_TESTS` and refuses an existing execution marker or test log. Do not execute it until root review authorizes a separate runtime task.

## Required capture review

1. Reconfirm the 29-module baseline gates: exact 173 TLMM callbacks and mask, zero skip/force-input callbacks, PDC/SPMI/core PMIC GPIO, RTC/alarmtimer/IIO, target `88e3000` HS PHY and DPDM regulator link, SMB5 successful probe/bind, and empty deferred list.
2. Review module load return codes separately from module driver registration and device binding. Require the PDPHY DT and platform-device metadata, USBPD class core and `usbpdN` parent association, extcon parent association if registered, regulator `pm8150_l2`/`smb5-vbus`/`smb5-vconn` class names and OF/parent links, and deferred list status.
3. `qpnp-pdphy.c:pdphy_request_irq()` logs failed `of_irq_get_byname()` / `devm_request_threaded_irq()` calls but returns 0. Therefore driver binding is not IRQ success. Require all seven exact `/proc/interrupts` action tokens (`sig-tx`, `sig-rx`, `msg-tx`, `msg-rx`, `msg-tx-failed`, `msg-tx-discarded`, `msg-rx-discarded`) with action lines retaining IRQ number/controller/count and no corresponding `Unable to get ... irq` or `Unable to request ... irq` errors. The static eighth `fr-swap` name is not a requested action. Do not manually enable or request IRQs.
4. Inspect the first kernel probe errors in the captured raw log, especially SMB5 supplier wait, `usbpd_create`, `usbpd` IIO channel lookup, PDPHY IRQ lookup/request, regulator lookup, deferred state, and PDPHY probe. The CPIO observer itself does not drain `/dev/kmsg`; raw capture/kernel log remains the evidence source for first-probe messages.
5. Keep any failure within the single candidate's scope. Do not add optional IIO consumers, UDC/SSPHY/EUD/generic PHY/redriver/DWC3, UFS/writer modules, or change kernel/DTB/fw_devlink/charging/JEITA/VOOC/GPIO-mask state.

Even PDPHY binding plus seven IRQ actions and a USBPD class instance do not prove USB-PD protocol negotiation, UDC registration, or a USB data path. The potential source-level USBPD IIO lookup is explicitly unresolved: `policy_engine.c` requests 14 named channels from the PDPHY parent, while this effective DT excerpt has no `io-channel-names` there. Capture first-probe errors and report this as an unresolved runtime gate; do not hide it by adding a module in this stage.

## Current scope boundary

No ADB, fastboot, device selection, device preparation, boot, or flash command was executed while creating this candidate. The wrapper was copied and adapted but must only be run after a separate root review and runtime authorization. The command below is review text only.
