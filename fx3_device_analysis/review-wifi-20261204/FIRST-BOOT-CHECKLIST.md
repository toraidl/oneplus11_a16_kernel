# WLAN First-Boot Checklist — Blocked

**Do not use this checklist on the current Stage6 image.** No WLAN module set or Wi-Fi candidate `boot.img` was produced. These are the expected checks after the kernel/API blocker is resolved and a separately verified candidate exists. No device action was taken for this offline task.

## Expected state

1. Confirm the CNSS2 platform module and QCA6390 CLD module are loaded. The planned CLD output name is `qca_cld3_wlan`; include any CNSS/QMI helpers actually staged by the eventual verified build. `cfg80211` may be built into a compatible kernel and therefore need not appear in `lsmod`.

   ```sh
   adb shell su -c 'lsmod | grep -E "^(cnss2|qca_cld3_wlan|cnss_utils|cnss_genl|wlan_firmware_service|cnss_plat_ipc_qmi_svc|mhi) "'
   ```

2. Confirm the kernel registered a WLAN netdev:

   ```sh
   adb shell su -c 'ip -br link'
   ```

   Expected: a `wlan0` interface is present. Its presence alone does not prove firmware download or userspace Wi-Fi service readiness.

3. Capture WLAN/CNSS/firmware messages from the same boot:

   ```sh
   adb shell su -c 'dmesg | grep -iE "wlan|cnss|qca|firmware|bdwlan|regdb"'
   ```

## Interpreting firmware failures

The source prints filename-specific errors when firmware requests fail. Examples include `Failed to load M3 image: m3.bin`, `Failed to load AUX image: aux_ucode.elf`, and `Failed to load <BDF type>: <selected bdwlan... filename>, ret: <errno>`. Treat those as a firmware lookup/availability/path issue first; they do not by themselves establish a qcacld code defect. The exact BDF filename depends on device identifiers and is not confirmed by the offline payload set.

If a module did not load, inspect `dmesg` for module-format, unknown-symbol, or symbol-version errors before diagnosing firmware. A missing `wlan0` with CNSS/qcacld absent is a module/kernel integration failure; a registered interface with a filename-specific request failure points to firmware delivery/path. Save the full logs before making a change.

## Current gate

The current target has `CONFIG_CFG80211` unset and the available source does not compile against target cfg80211/CNSS APIs. Do not expect the checks above to pass until the kernel compatibility blocker is resolved and the candidate is rebuilt and statically verified.
