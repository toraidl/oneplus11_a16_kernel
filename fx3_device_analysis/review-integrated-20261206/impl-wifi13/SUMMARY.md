# 13-mhi: Route-B mhi.ko swap — WiFi stack reaches cnss2

## What this image is

`boot-integrated-13-mhi.img` = `boot-integrated-12-wifi.img` with exactly one CPIO
member replaced: `lib/modules/5.15/mhi.ko` (`0500e2fe…`, 271,608 B) -> Route-B
`mhi.ko` (`0312ece3…`, 135,256 B, from `review-wifi-20261205/wifi-8/work/wifi4-replacements/`).

- SHA-256 `41702368a88ae6d58b9006825da9e3147fa52369a315bd69297a75a0bdbfcfd5`
- 99,774,464 B; kernel `6f1c834c…` and the DTB byte-identical to 12-wifi;
  164 CPIO records, order unchanged, only `mhi.ko` differs.

Built with `/tmp/opencode/swap_member.py`. An earlier build (`b32dac36…`) was
discarded before booting: the tool wrote the new member data without updating the
CPIO header `filesize` (it only mattered when the replacement changed size), which
corrupted the record. The tool now sets `f[6] = len(src)`.

## Runtime result (uptime ~31 s)

Loaded and bound: `pci_msm_drv`, `mhi` (90,112 B), `qrtr_mhi` rc=0, `cnss2` rc=0
(532,480 B), `cfg80211`, `cnss_prealloc`, `cnss_utils`,
`cnss_plat_ipc_qmi_svc`, `wlan_firmware_service`, `cnss_nl`.

Two blockers remain:

1. **PCIe RC probe fails** —
   `msm_pcie_get_reg: PCIe: RC0: no mhi/tcsr/rumi resource found` then
   `msm_pcie_probe: PCIe: RC0: Driver probe failed. ret: -22` (RC2 identical).
   No `17cb:1101` on the PCI bus, so no `wlan0`.
2. **`90-qca_cld3_wlan.ko` rc=1 (EINVAL)** with 20+ `Unknown symbol cnss_*`
   (`cnss_wlan_register_driver`, `cnss_qmi_send`, `cnss_get_fw_files_for_target`,
   …). `cnss2` loads and its export table was validated offline against WiFi-7, so
   the leading hypothesis is an `EXPORT_SYMBOL_GPL` rebuild: the proprietary
   `qca_cld3_wlan` cannot bind GPL-only symbols.

Expected side effect: the new `mhi` no longer matches `q6_dlkm`'s four `mhi_*`
CRCs, so audio may be incomplete on this image. Do not read that as a regression.

Evidence: `run-20261206/boot13.txt`, `run-20261206/boot13-gates.txt`,
`run-20261206/boot13-dmesg.txt`.
