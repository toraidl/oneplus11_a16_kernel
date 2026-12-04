# WiFi stage1 report — QCA6390 offline bring-up candidate

## Result

Built and packed an offline test candidate. The kernel release is exactly:

```text
5.15.197-o-g5f6c469e916c-dirty
```

Evidence: `/tmp/e5-wifi-out/include/config/kernel.release` and `include/generated/utsrelease.h`; see `verify-transcript.txt`.

Final candidate:

```text
boot.img bytes:   81383424
boot.img SHA256:  979618d72b91dc33e7bfda79b3a1ae002407591f41cc34feebdb3b0168855403
```

This is below the 96 MiB boot-partition limit (100663296 bytes). No device operation, commit, push, bootloader/vbmeta modification, secret, or paid service was used.

## Kernel configuration rationale

The pinned base config had no cfg80211, MHI, QRTR, or QMI helper support. The final deliberate delta is:

- `CONFIG_CFG80211=m`, `CONFIG_CFG80211_WEXT=y` — cfg80211 API and wireless-extensions compatibility required by qcacld. Modular form is required for the 96 MiB image-size budget.
- `CONFIG_QRTR=m`, `CONFIG_QRTR_MHI=m`; SMD/TUN remain off — QRTR MHI transport for the QMI control path.
- `CONFIG_MHI_BUS=m` — QCA6390/CNSS2 MHI transport; PCI-generic, debug, and MHI net remain off.
- `CONFIG_QCOM_QMI_HELPERS=m` — QMI service encode/decode helpers used by CNSS platform modules; the hidden tristate was given a prompt so it could be selected deliberately.
- `CONFIG_TRIM_UNUSED_KSYMS=y` is preserved. `CONFIG_UNUSED_KSYMS_WHITELIST` now points to `work/wlan-ksyms.whitelist`, generated as the original GKI whitelist plus every symbol referenced by the external WLAN modules' `.usyms` files. This is narrower and more reproducible than disabling trimming.
- `CONFIG_PAHOLE_VERSION` changed 131→123 only because of the host tool environment; it is not a feature change.

`WLAN_VENDOR_QCOM`, `CNSS2`, and `QCA_CLD_WLAN` are not in-tree kernel Kconfig symbols in this common tree. CNSS2 and qcacld are external vendor modules; they were built as modules directly against the new kernel output.

## Source patch inventory

Complete patch: `wifi-stage1-source.patch` (also copied to `wlan-platform.patch`).

Kernel build compatibility:

1. `drivers/of/kexec.c`: only retargets the pre-existing local incbin path to the stage1 copy of the identical stock FDT. It does not change the pre-existing kexec behavior or remove the intentional module.c patch.
2. `drivers/soc/qcom/Kconfig`: gives hidden `QCOM_QMI_HELPERS` a prompt so it can be selected.

WLAN platform compatibility:

3. Removes unconditional OPLUS feature CPPFLAGS from the platform Kbuild. Those make-lines were unconditional because the apparent `#ifdef` lines are make comments. `get_project`, PCB/operator/modem-version providers are not present in the stage6 early ramdisk, so retaining them was impossible offline. Consequence: OPLUS region/project-specific BDF selection is disabled and the generic Qualcomm BDF fallback is used.
4. Replaces MSM PCI backend dependencies with upstream-generic PCI behavior in `pci_platform.h`; implements reserved-memory attach and no-op wake-GPIO hooks locally.
5. Patches downstream MHI expectations in `pci.c`: upstream common MHI has no exported `mhi_get_soc_info` or `mhi_report_error`. The SOC version read is implemented using the same hardware offset (`0x224`) before controller registration. This is why `mhi_get_soc_info` is intentionally absent from the final kernel export proof.
6. Exports no-op `cnss_pci_prevent_l1`/`cnss_pci_allow_l1` because the host driver requires those symbols but the upstream PCIe root complex has no MSM ASPM backend. Runtime power-management risk, documented below.
7. Removes unavailable Oplus engineering-version assertions; both non-debug paths resolve to warning behavior suitable for this user build.

qcacld compatibility:

8. Updates the legacy `cfg80211_ch_switch_notify` wrapper for this kernel's four-argument API.
9. Defines the Android-common feature context at build time (`-D__ANDROID_COMMON_KERNEL__`) because this 5.15 tree contains the ACK MLO cfg80211 structs but does not itself define that macro.
10. Removes global OPLUS feature CPPFLAGS but keeps the self-contained SmartMCC implementation by removing its file-local preprocessor guard; unguarded ioctl references require those functions.
11. Collapses an always-warning `get_eng_version` branch in `qdf_trace.c` to `WARN_ON(1)`.

## Build and module evidence

`verify-transcript.txt` contains the exact proof greps. Examples:

```text
cfg80211_get_bss          net/wireless/cfg80211      EXPORT_SYMBOL
cfg80211_roamed           net/wireless/cfg80211      EXPORT_SYMBOL
cfg80211_ch_switch_notify net/wireless/cfg80211      EXPORT_SYMBOL
mhi_register_controller   drivers/bus/mhi/host/mhi   EXPORT_SYMBOL_GPL
qmi_handle_init           drivers/soc/qcom/qmi_helpers EXPORT_SYMBOL
qrtr_endpoint_register    net/qrtr/qrtr              EXPORT_SYMBOL_GPL
```

The deliverable modules are stripped with `--strip-unneeded --remove-section=.BTF` for size. This preserves the symbol table entries needed for relocation and resolution. Every module has the exact vermagic:

```text
5.15.197-o-g5f6c469e916c-dirty SMP preempt mod_unload modversions aarch64
```

Module SHAs are in `SHA256SUMS`:

- `cfg80211.ko`
- `qrtr-mhi.ko`
- `cnss_prealloc.ko`
- `cnss_utils.ko`
- `cnss_plat_ipc_qmi_svc.ko`
- `wlan_firmware_service.ko`
- `cnss2.ko`
- `cnss_nl.ko`
- `qca_cld3_wlan.ko`

Unresolved-symbol audit result: zero unresolved symbols in every deliverable module after resolution against kernel `Module.symvers`, platform `Module.symvers`, and the extracted stage6 `pinctrl-msm` `msm_gpio_mpm_wake_set` CRC. Counts are in `ko/unresolved-symbols.txt` and `verify-transcript.txt`.

## boot.img packing proof

Input stage6 image SHA256 was the required:

```text
4ca8cc64082d37b366cacbbcc98291de276d29a27ccd534e29484d1bf0156748
```

Verified in `verify-transcript.txt`:

- DTB byte-identical, SHA256 `8f5378f8da963857d58a7c5ddf65acfb29fcc399015355915b617d354b45dfae`.
- bootconfig/footer byte-identical, 140 bytes, SHA256 `87929f6a915f38953e0bccf23099acbce703c95e6d8981e7c6d7d7d2fa02a22c`.
- CPIO additions are exactly the nine module files.
- The only changed existing CPIO entries are `lib/modules/5.15/modules.load` and `lib/modules/5.15/modules.dep`.
- Nothing was removed; `qpnp-smb5-main.ko` remains in place and no battery shim was added.

Load order is: `cfg80211`, `qrtr-mhi`, `cnss_prealloc`, `cnss_utils`, `cnss_plat_ipc_qmi_svc`, `wlan_firmware_service`, `cnss2`, `cnss_nl`, `qca_cld3_wlan`. Existing `qrtr`, `qmi_helpers`, `mhi`, and `pinctrl-msm` remain the stage6 lineage modules. Some inherited modules have a different embedded release string, but the kernel source intentionally bypasses vermagic/CRC checks; they are already part of the tested stage6 lineage and were not replaced, preserving the pure-addition constraint.

## Size and compression decision

A gzip-compressed candidate was valid structurally but was 104378368 bytes, exceeding the 96 MiB partition by 3715072 bytes. The baseline and final kernels both have `CONFIG_RD_ZSTD=y`, so the final initramfs container is zstd-ultra-19 compressed. The CPIO content delta remains exactly as proven above. This is a deliberate size-driven packaging change, not a kernel configuration change.

## Risks and honest offline limitations

Only a real device boot can confirm:

1. PCIe root-complex enumeration of the QCA6390 function, actual bus numbering, link training, MSI/MSI-X allocation, and power-state behavior.
2. MHI register access, channel start, interrupts, and firmware handoff.
3. Firmware discovery and load of `amss20.bin`, `m3.bin`, `aux_ucode.elf`, BDF, regulatory database, and HDS files from the real vendor firmware locations.
4. Whether generic Qualcomm BDF fallback selects a file present and correct for PEDM00. The OPLUS region/project-specific selection was removed because its providers are unavailable in the early ramdisk.
5. Whether the no-op PCIe L1 prevent/allow fallback causes runtime power or link-stability problems.
6. Whether zstd-compressed initramfs is handled correctly in the exact boot path. `CONFIG_RD_ZSTD=y` says the kernel has support, but only a boot proves the end-to-end path.
7. Userspace/wpa_supplicant/hald behavior, netdev creation, scanning, association, regulatory correctness, throughput, and coexistence with Bluetooth.
8. Whether relying on inherited wrong-release-string `qrtr`/`qmi_helpers` under the intentional version-bypass kernel patch is acceptable in practice. They are stage6-tested lineage but not rebuilt replacements.

`FIRST-BOOT-CHECKLIST.md` gives the exact first-boot evidence and rollback procedure.
