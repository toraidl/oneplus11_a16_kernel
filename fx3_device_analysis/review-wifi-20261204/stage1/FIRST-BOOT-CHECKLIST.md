# First-boot checklist — WLAN stage1 candidate

Scope: temporary boot only (`fastboot boot`); do not flash. Keep the stage6 image available as the known-good rollback input.

## 1. Identity and module presence

Expected kernel identity:

```sh
uname -a
# must include: 5.15.197-o-g5f6c469e916c-dirty
```

Expected modules in `lsmod` (names may use underscores even though filenames use hyphens):

- `qrtr_mhi`
- `cfg80211`
- `cnss_prealloc`
- `cnss_utils`
- `cnss_plat_ipc_qmi_svc`
- `wlan_firmware_service`
- `cnss2`
- `cnss_nl`
- `qca_cld3_wlan`

Useful direct checks:

```sh
lsmod | grep -E 'cfg80211|qrtr_mhi|cnss|wlan_firmware|qca_cld3'
cat /sys/module/cnss2/parameters/* 2>/dev/null
ls -l /sys/bus/pci/devices/*/net 2>/dev/null
ip link
```

Expected network-facing result after firmware and userspace are both ready: a `wlan0` (or vendor-renamed wlan) entry in `ip link`, initially down is acceptable.

## 2. dmesg evidence to capture immediately

```sh
dmesg | grep -Ei 'cnss|qca|wlan|mhi|qrtr|pcie|firmware|cfg80211'
```

Positive signs (exact wording depends on driver log level):

- PCIe enumeration/probe reaches the CNSS QCA6390 node rather than stopping at `-EPROBE_DEFER`.
- MHI channels/power-up progress without repeated link-down recovery.
- CNSS firmware handoff progresses through power-up, M3/aux/firmware download, and firmware-ready/UTF-or-operational state.
- qcacld registers a hardware device/wiphy and creates the netdev.

## 3. Distinguish missing firmware/BDF from a driver bug

Likely firmware or board-data problem:

- `Direct firmware load for ... failed` / `-ENOENT` for `amss20.bin`, `m3.bin`, `aux_ucode.elf`, `bdwlan*`, `regdb.bin`, or `hds.bin`.
- CNSS asks for a BDF name that is not present under `/vendor/firmware` or `/vendor/firmware_mnt/image/qca6390`.
- Driver modules remain loaded, PCI/MHI probe started, but progress stops specifically at firmware download or BDF selection.

Likely driver/integration bug:

- `insmod`/`modprobe` reports `unknown symbol`, bad CRC, or module layout failure before probe starts.
- `cnss2` cannot enumerate the PCI function at all (`qcom,wlan-rc-num` mismatch, root complex absent, or repeated `-EPROBE_DEFER`).
- NULL dereference, WARN/BUG, qmi timeout before any firmware request, MHI register-access fault, or PCI config/MMU fault.
- qcacld loads but never registers a netdev even though CNSS reports firmware ready.

Important limitation of this offline candidate: OPLUS project/region-specific BDF selection was removed because the project-info provider symbols are not present in the early ramdisk. The driver falls back to the generic Qualcomm BDF naming. If a device boot shows a missing `bdwlan*` file, first compare the requested name with the stock files before treating it as a PCI/driver failure.

## 4. Quick triage commands

```sh
ls /vendor/firmware_mnt/image/qca6390 2>/dev/null
ls /vendor/firmware/wlan 2>/dev/null
for f in /sys/bus/pci/devices/*/{vendor,device,modalias}; do echo "$f: $(cat $f 2>/dev/null)"; done
ls /sys/bus/mhi/devices 2>/dev/null
ls /sys/class/net
```

## 5. Revert / abort path

This candidate is designed for a temporary RAM boot. To revert:

1. Reset or reboot normally.
2. Boot the pinned stage6 image instead:
   `/home/bruce/kernel_build/fx3_device_analysis/review-battery-20261204/slice-battery-stage6/boot.img`
   SHA256 `4ca8cc64082d37b366cacbbcc98291de276d29a27ccd534e29484d1bf0156748`.
3. Do not flash either image during the first test.

If boot fails before userspace, capture bootloader/ramdump evidence if already available through the established harness; do not alter vbmeta, bootloader state, or partitions.
