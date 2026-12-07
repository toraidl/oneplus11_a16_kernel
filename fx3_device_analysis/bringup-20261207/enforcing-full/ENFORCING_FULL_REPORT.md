# Find X3 5.15 Enforcing vendor integration

The target was PEDM00 / OP4E5D / kona, USB serial `7f95dee9`. The selected delivery is a vendor image for boot-27. The boot-27 image is 90,791,936 bytes with 9,871,360 bytes of headroom. Its SHA-256 is `5068085ca161e21550077a8543cfab6aca0424485df492491b868ba6680f984e`.

## Diagnosis

- The old loader ran from the ramdisk in `u:r:kernel:s0` and returned `EACCES` for the late userspace module path under Enforcing. Boot-27 registered only GPIO volume keys and the ALSA jack input devices. The late touchscreen, radio, fingerprint and sensor modules were absent.
- The previous Enforcing audit recorded `hal_health_default` read denials against generic `sysfs` on power-supply `type` and `online`, followed by “No battery devices found”. The stock vendor policy names `spmi-0/spmi0-02`, and the 5.15 canonical charger path uses `spmi-0/0-02`. The 5.15 gauge is at `888000.i2c/i2c-3/3-0055`. Boot-27 exposed valid battery data under these paths while Android reported 0%, absent and unknown.
- The archived `oplus_project` imported `qcom_smem_get` with CRC `0xeeffa750`. The loaded boot-27 `smem.ko` exports CRC `0x5899664c`. Rebuilding the tracked source with the module-form SMEM configuration and the actual provider's CRC restored the single import. All other import and export CRCs matched the pulled module.
- In the first two vendor images the battery fix worked, but the module actions did not run. Android enables `ro.actionable_compatible_property.enabled`, and `ro.kernel.version` is a `default_prop` with no vendor-init read grant. Init rejects unexported property triggers in vendor actions. The third and fourth images move the exact release check to the loader, which has permission to read `/proc/version`.

## Implementation and package verification

- The staged 5.15 files are under `/vendor/lib/modules/5.15/`. Existing 4.19 module contents matched the rollback image. The load cohort is 25 modules. It includes the Synaptics touch chain, both Goodix pieces, the PON and UART drivers, the Bluetooth power driver, sensor module, and PCI, CNSS and WLAN dependencies.
- The stripped modules occupy 21,879,848 bytes. The sum of individual gzip-9 sizes is 5,421,018 bytes. WLAN itself is 16,388,800 bytes before and after stripping and 4,097,748 bytes with standalone gzip-9 compression. Each stripped ELF has an exact vermagic, retained CFI and version records, and matching import CRCs against the active boot-27 provider set or preceding vendor module. The complete per-file table is in `validation.json`.
- Stock `init.qcom.rc` imports the new service definitions. They invoke the toolbox modprobe from `u:r:vendor_modprobe:s0`. The release check uses `/proc/version` and the stock `vendor_modinstall-sh_exec` entrypoint type. The loader uses the staged modules and does not require a writable data-side module directory or a KernelSU command.
- Narrow vendor file contexts map the 5.15 canonical power-supply directories and attributes to the stock vendor battery and USB supply types. Coldboot relabeling applies them. The SELinux policy binary and the ODM partition were outside the vendor change.
- `mk_erofs.sh vendor` produced a 382,607,360-byte image, 8,273,920 bytes above the 374,333,440-byte rollback image. Readback checked the allowed file-content delta, all 25 module digests and `root:root 0644 vendor_file` labels, and the loader's `root:shell 0750 vendor_modinstall-sh_exec` metadata. The rollback image hash `86c38b44609939ceaaad6ab44e0ee44521003213929bd3dc0355fdefd801b5e1` matched the full live vendor partition before the first flash.

## Volume-key evidence

The user physically held volume up and volume down on the third vendor build. PM8150 GPIO6 and GPIO7 each switched low during the respective hold and returned high on release. IRQ 402 and 403 remained at zero throughout. The separate PON power IRQ and `KEY_POWER` down/up events advanced. This isolates the volume failure between the sampled PMIC GPIO inputs and Linux IRQ delivery. The boot-27 first-stage `pinctrl_spmi_gpio` and `spmi_pmic_arb` providers are already live, and the userspace keymap sits downstream of the missing events. A specific fault in parent IRQ allocation, unmasking or delivery remains unproven. See `live/vendor-v3-volume-press-samples.txt` and `live/vendor-v3-physical-all-events.txt`.

## WiFi delta

The third vendor build registered PCI endpoint `0000:01:00.0` with `cnss_pci`. CNSS reported PCI probe done, driver registered and FS ready, with no `wlan0`. The previously validated WiFi layout also supplied `qca6390/regdb.bin` and `wlan/qca_cld/qca_cld3_wlan/WCNSS_qcom_cfg.ini`. The fourth vendor image puts those two inputs in the existing vendor firmware search path as `0644 vendor_firmware_file`. The modem firmware partition continues to supply the QCA6390 main and board firmware.

## Android WiFi compatibility

The fourth image brought CNSS to `FW_READY` and `DRIVER_PROBED` and created `wlan0`. Android still rejected the WiFi toggle. The stock HAL logged `Failed to access driver state control param` with `ENOENT`, and the stock WiFi HAL libraries refer to `/dev/wlan`. The 5.15 driver is already loaded by vendor init and exposes the real netdev without that legacy control node.

A same-boot test supplied `/dev/wlan -> /dev/null`. Under Enforcing the normal Android toggle then enabled WiFi, connected to a saved network, and brought the actual `wlan0` link to `UP,LOWER_UP`. A property-only trial had failed. The final vendor image makes this compatibility link through an init property action. A bounded readiness service sets the property only when both the 5.15 module and the real netdev exist and the control path is absent. The link absorbs the old HAL's load and unload writes, while the WLAN driver and packet path remain native. It does not require a KernelSU action at startup.

## Final cold-boot verification

Final image SHA-256 `b0fd5a8b5e0655ea6f489295e73bf2ca9913ca9fa594ff1fdcc80f6080f71792`. Fastbootd wrote only the unsuffixed logical vendor partition. The full Android vendor device returned that digest, and the boot partition prefix returned the original boot-27 digest. Final boot ID was `298dd60d-0411-42ee-8fc5-43d96ea2c85e`.

| Check | Result |
|---|---|
| Android | Enforcing, boot completed, user 0 RUNNING_UNLOCKED |
| Vendor modules | All 25 loaded and mounted `root:root 0644 vendor_file` |
| Touch and power | Registered on the final boot. Physical down/up and visible behavior confirmed by the user on the fourth image, the last input acceptance run. |
| Battery | 86%, Charging, 8341 mV and 39.1°C in BatteryService. Adjacent sysfs reads were 86%, Charging, 8359 mV and 39.2°C. |
| WiFi | Cold-boot native compatibility link created as `vendor_wlan_device`. Android enabled and connected WiFi. `wlan0` was UP/LOWER_UP, and Android validated the network. |
| Bluetooth | `/dev/ttyHS0` 0660 bluetooth:net_bt and Bluetooth HAL running |
| Fingerprint | `/dev/goodix_fp` present. The fingerprint HAL was restarting in the final sample, so unlock is unverified. |
| Boot-27 regressions | ADSP, SLPI and CDSP running, `kona-mtp-snd-card`, Display Rev 3 brightness 536, secure CDSP heap and `fx3_reboot_mode` present |
| Volume | User observed no effect. Both physical GPIO edges were sampled and no volume IRQ advanced. |

The live proof is in `live/vendor-final-state.txt`, `live/vendor-final-root.txt`, `live/vendor-final-radio.txt`, `live/vendor-v4-physical-events.txt` and `live/vendor-v3-volume-press-samples.txt`. The exact boot-27 vendor rollback is `rollback/vendor-boot27.img`.
