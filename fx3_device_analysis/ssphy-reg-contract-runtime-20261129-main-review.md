# Main review: SS PHY register-contract runtime

2026-11-29. Main thread reviewed host artifacts only; no device commands.

The one authorized execution completed and restored stock. All 44 entries in the runtime SHA inventory match. The actual capture is 4,194,304 bytes, SHA256 `3be04cb2f01bb6a2e42a773058945e2b040ab823f02131d5cb63371cff6965f4`. Wrapper/runner records pin image `7216c140777dc936578ae273212bfad5446f17611a01990081eeaf2134084db9`; runner rc is zero. Saved post identity is USB serial 7f95dee9, PEDM00/OP4E5D/kona, stock 4.19.325-perf+ #155, boot complete 1, battery 100, boot ID d0330d9d-ae81-470e-9dd4-7e9b343ba567. Root STOP was absent when reviewed. This is saved post-run evidence, not a fresh device interrogation by the main thread.

Actual raw capture confirms primary clock gate PASS and register gate PASS: reg_len 52, reg_code 0, 144 init pairs, init_firstdiff -1, override absent. At 15.623979 seconds it reports `register extcon USB SDP failed.`, followed by the primary PHY probe failing with error -22. Thus the former table-length rejection was passed; actual SS PHY binding still failed. The runtime analysis preserves the earlier baseline gates, including GPIO173 real-read coverage and the 14 IIO associations.

Main-thread source checks identify a matching software-contract failure path:

1. Unchanged SS PHY probe calls `usb_add_phy_dev()` without installing a VBUS notifier.
2. Frozen common usb/phy/phy.c `usb_add_extcon()` follows its no-VBUS-callback branch and subscribes to SDP/CDP/DCP/ACA charger cable IDs on extcon phandle index zero.
3. The live primary property points to USBPD/PDPHY. Its policy_engine supported-cable list contains USB, USB_HOST and DISP_DP, without SDP.
4. `extcon_register_notifier()` propagates `find_cable_index_by_id()`'s -EINVAL for an unsupported cable, matching the exact first fatal message and errno.

This supports a concrete notifier/provider compatibility diagnosis, not a hardware PHY-init failure. Missing separate ID-extcon information and the dummy optional GDSC message precede it but are not established fatal causes. No new regulator address or supply should be guessed from those messages.

A fresh Devin task is authorized for offline contract repair/design and, only if a semantically valid module-scoped fix exists, private module/candidate construction. It must preserve role/orientation handling, avoid fake charging events, dummy VBUS callbacks, hidden OF nodes or unreviewed core binary changes. If the proper repair requires a frozen-core source change, it must report that requirement rather than pretend the old Image is repaired. No second boot is authorized by this review. PHY init, link, DWC3, UDC, data transfer and full PD negotiation remain unverified.
