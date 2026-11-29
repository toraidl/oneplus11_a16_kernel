# TLMM standard reserved-ranges runtime validation — 2026-11-29

## Scope and exact run

Executed the single authorized temporary boot of the reviewed candidate. No partition flash, userdata write, DDR marker, ADB-server restart, alternate device, ADC/SMB5 module, or second boot was used.

- Command: `timeout 330s bash /home/bruce/kernel_build/fx3_device_analysis/exp-boot1/run-safe-ffs-test.sh /home/bruce/kernel_build/fx3_device_analysis/tlmm-reserved-ranges-20261129/candidate/arm-a-tlmm-reserved-ranges/usb-cascade-repair.img usbfix-tlmm-reserved-ranges-20261129 300`
- Candidate SHA-256: `1252592f80763139669056d49983f2a8fd28df03b27fcd96743b5baeac76af74`
- Target: sole ADB device `7f95dee9`, USB `5-1`, PEDM00 / OP4E5D, SM8250 (`ro.board.platform=kona`), build `PEDM00_17.0.1.203(CN01)`, stock kernel `4.19.325-perf+ #155`.
- Immediate preflight: `boot_completed=1`, battery 100%, unique ADB device, root `STOP_ALL_TESTS` absent, 247 GiB host free, reserve5 pre-snapshot is a valid 67,108,864-byte image.
- `fastboot boot` returned 0. Runner result: exit 0; stock `4.19.325-perf+ #155` and `boot_completed=1` restored at t=183 s. Root STOP marker remains absent.

The first pre-snapshot read attempt used an invalid `/dev/sdf17` path and shell-level `/proc/boot_dmesg` access; its empty/permission-denied outputs are preserved as `oplusreserve5-pre.initial-read-failed.raw` and `proc-boot_dmesg-pre.initial-read-failed.txt`. Corrected read-only root reads used `/dev/block/sdf17` and `su -c cat /proc/boot_dmesg` before the boot. No device state was changed by the failed reads.

## Capture and direction audit

FunctionFS reader `22d9:2767` appeared at t=43 s. The runner made one sequential read: 4,194,304 bytes, valid raw `DBGC`/ramoops format. Validator result is `capture_valid=true`, `diagnostic_chain_verified=true`. Capture SHA-256: `a7319232403181feba4e16f09c84707fb3d8d1c9782e6aa8fa5bf5c0d5f48efc`.

An independent parse of the preserved capture verifies:

- `get_direction_before`: 173 records, exact set `0–27, 32–39, 44–180`.
- `get_direction_after`: 173 records, exactly the same set; no duplicates.
- No callback record for reserved offsets 28–31 or 40–43.
- All 173 `get_direction_after` records have `force_input=0`; there are zero `force_input=1` records and zero skipped-direction records.
- Every returned direction equals the observed hardware direction: 165 inputs and 8 outputs. Output offsets: `8, 46, 60, 61, 63, 72, 75, 139`. GPIO 8 was reported as output and its output direction was preserved.

The live trace directly reports `gpiochip_add_return rc=0 has_valid_mask=1 gpio180_valid=1`, `gpio_init_return rc=0`, `msm_gpio_init_return rc=0`, `probe_return rc=0`, and `kona_probe_return rc=0`. The `ffs-validation.json` separately reports 24/24 module load calls with rc 0, PDC bound, and 10/10 SPMI peripherals bound. These probe/binding facts are distinct from module-load return codes. TLMM is live-bound. SMB5, PDPHY, UDC and the USB supplier chain remain unbound/incomplete, outside this candidate's acceptance criterion.

The capture does not print the `gpio-reserved-ranges` property values directly. Static merged-DT evidence at `tlmm-reserved-ranges-20261129/candidate/arm-a-tlmm-reserved-ranges/dtbo-merge-evidence.json` confirms the stock DTBO preserves `[28, 4, 40, 4]`. Runtime evidence is reported separately: the valid-mask flag and exact callback set above. The combined result supports that the standard mask restored this initialization path; it does not establish secure/firmware ownership, unrestricted access to all GPIOs, or USB/UDC operation.

## reserve5 attribution

Pre/post reserve5 snapshots are each 67,108,864 bytes and passed the reserve5 geometry checks. SHA-256 values:

- Pre reserve5: `5639e5002c0654742baff7135200e487e40e238eacda7ce9f77caa21770d3bc4`
- Pre `/proc/boot_dmesg`: `2fdc6b473efd9e32bb4acbd9f54f1bd02f363c34b4070c23574f9de828029cf3`
- Post reserve5: `21f6a4e1678a4d99c177ee58a3f1f9fcb3f68ffe392dd652e05fc14fe580f215`
- Post `/proc/boot_dmesg`: `6aff4703852f7d95f1cfde51275f742f73364392062fa1164dad9864b3828959`

The parser finds changed slots 1 and 2. Post slot 2 / bootcount 1498 is the active same-boot record, kernel `4.19.325-perf+`, writer extent `[0x891000, 0x892000)`. Slot 1 / bootcount 1497 is also stock 4.19. There is no 5.15 reserve5 record in this comparison. This attributes the post reserve5 writer to the restored stock boot; it does not identify a 5.15 fault or ownership.

## Evidence directory

All run logs and raw files are under `exp-boot1/device-logs/usbfix-tlmm-reserved-ranges-20261129/`, including `test.log`, `preflight.txt`, `fastboot.txt`, the original `ffs-capture.bin`, validator report, `direction-audit.json`, pre/post reserve5 and `/proc/boot_dmesg` snapshots, identity sidecars, and reserve5 analysis.
