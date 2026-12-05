# WiFi-8 integrated runtime checklist

This checklist is for the coordinator's single reviewed boot of the integrated
package. The standalone WiFi-8 image is not the final device-test image.
Preserve first-run captures and STOP on the first failed gate.

## Before boot

- Verify the exact combined image hash, recovery path, package manifest, and
  final merged raw/effective DT before authorizing the temporary boot.
- Identify USB/wireless transport, serial, PEDM00 model, SM8250 SoC, active
  slot, build fingerprint, boot ID, and the exact KSU+KGSL/charging/audio/
  vibration/HANS/WiFi-8/volume-key image.
- Save pristine same-boot kmsg, initial device state, and host-side timestamps.
  Do not use the standalone WiFi-8 image as this integrated run.

## PCI host probe

- Load `00-pci-msm-drv.ko` once and require `rc=0`.
- Require module init logs `wifi8-pci-msm-r1`, successful PCI and platform
  registration, and status records for both root devices.
- Require `driver` symlinks for `1c00000.qcom,pcie` and
  `1c10000.qcom,pcie` to resolve to `pci-msm`.
- Require callback entry and a `ready` record for both RC0 and RC2. Save the
  first probe errno/stage if either callback or ready gate fails.
- Read the effective live DT and verify both clock cell vectors match
  `dt/validation.json`, clock names and `max-clock-frequency-hz` remain
  unchanged, and `qcom,wlan` is present on the QCA6390 CNSS node.

## RC0 enumeration and endpoint

- Load the unchanged providers and rebuilt WiFi-8b CNSS2 in the recorded order.
  When the QCA6390 RC0 bus is absent, require CNSS2's before/after handoff logs
  around `msm_pcie_enumerate(0)`. The bus-present path must continue to rescan
  the existing bus; CNSS2 must not rescan a bus created by the host handoff.
- Require the host handoff return code to be 0. On any error, including
  `-EPROBE_DEFER`, preserve first-run logs and stop at that gate.
- Require RC0 bind, host scan, MSI domain, and the QCA endpoint `17cb:1101` on
  the RC0 path. Record exact BDF, vendor/device, PCI class, driver symlink,
  link width/speed, IOMMU group, and MSI IRQ/counts.
- Require all helper insertions and `90-qca_cld3_wlan.ko` to return `rc=0`;
  record any PLD registration failure and preserve the first-run logs.

## Firmware and WLAN

- Keep firmware separate from PCI enumeration. Capture exact requests and
  return codes for MHI/M3, AMSS, selected BDF, and `aux_ucode.elf`.
- `m3.bin` was previously reported present (266,684 bytes). `aux_ucode.elf`
  was not present in the two previously searched locations; its actual request
  and errno are still required before treating it as a blocker.
- Require `wlan0`, a fresh scan on a known AP, association, DHCP address,
  WLAN route, and a short local connectivity check. Save `cmd wifi status`,
  scan results, `ip addr show dev wlan0`, and route/lease evidence.

## Integrated regression

- In the same authorized scenario, check KSU root, KGSL/display, touch,
  charging, audio, vibration, HANS, and volume-key behavior. A module hash or
  static DT check is not runtime acceptance.
- Do not retry or reboot on a failed gate without reviewing the exact evidence
  and the next authorized step.
