# boot-kebab-v3 — first-boot failure analysis (2026-12-09)

- Image: `boot-kebab-v3.img` SHA-256 `176cca872aa0f63d40f79dd5d2b3d090460a6e1b4fc1aee16cdf799bcb80332c`
  (86,073,344 B / 82.09 MiB), flashed by `dd` to `boot_a` (slot `_a`), readback-verified PASS.
- Result: device never reached a bootable 5.15 userspace; it dropped back to bootloader.
  User rolled back from Recovery to stock 4.19. **VERIFIED** (device + capture below).

## kernel_log capture (after rollback to 4.19)

- Pulled `/dev/block/by-name/kernel_log` (`/dev/block/sde68`, 33,161,216 B) over wireless ADB.
- Local file: `capture/kernel_log_after_v3.bin` (git-ignored `*.bin`; hash-pinned here)
  SHA-256 `41da669f10c4c9049c594d88889e240d2472ddb918c7549e8e55a993965b6e19` (device-side and host-side identical).

### Findings (all VERIFIED from the capture)

1. **Zero bytes of 5.15 in the partition.** No `Linux version 5.15` banner anywhere;
   every banner is stock `4.19.325-perf+`. Our PHOENIX2.0 header at 4 MiB is all zero
   (`bootcount=0`, magic empty) — `oplus_kmsg_wb.ko` never opened the partition.
2. **Stock 4.19 layout != our FX3 layout.** Stock uses 1 MiB slots starting at offset 0
   (banners at `slot*1MiB + 4096 + 130`, slots 0–6 populated, slot 7 empty):
   slot0 7606 lines (0–181.3 s), slot1 5820 (0–47.3 s), slot2 6533 (0–72.9 s),
   slot3 5745 (0–19.1 s), slot4 7565 (0–181.1 s), slot5 5745 (0–43.7 s), slot6 7707 (0–181.8 s).
   Our driver writes header@4 MiB + 2 MiB slots, which overlaps stock slots 4/6/1/3 —
   harmless for our own writer, but stock rollback boots can overwrite our slot image.
3. **Stock kebab `init` does load `/lib/modules/5.15/modules.load`.**
   Disassembly of the stock `init` (2,259,624 B): `uname()` → `sscanf(release, "%d.%d")`,
   `opendir("/lib/modules")`, keep subdirs whose parsed `major.minor` matches the kernel
   release, then load `<subdir>/modules.load` in order. So the ramdisk layout is correct
   and "wrong modules directory" is **REJECTED** as the cause.
4. Therefore v3 died **before `oplus_kmsg_wb.ko` (load order #35) could open the partition** —
   either inside an earlier early module (`clk-rpmh`/`rpmh-regulator`/`gcc-sm8250`/`arm_smmu`/
   UFS cohort are #14–#34), or the writer thread expired its 5 s partition wait
   (50 × 100 ms) because UFS/GPT appeared too late. The two are indistinguishable
   without a log — which is exactly what v4 fixes.

## Core-node diff vs working Find X3 boot52 DTB (offline, VERIFIED)

- `gcc@100000`: kebab == boot52 except allocated phandles for `sleep_clk`/`usb3 pipe`
  (fine). `clocks`/`clock-names`/`vdd_*-supply` identical.
- `ufshc@1d84000` (merged): complete in both (supplies come from the dtbo fragment);
  kebab adds 5.15 `interconnects` + `qcom,ufs-bus-bw` with newly allocated phandles.
- `apps-smmu@15000000`: both `compatible = "qcom,qsmmu-v500"` (no 5.15 driver in tree
  matches this string in either build — not a differentiator). boot52 additionally has
  `qcom,active-only;` which kebab lacks (only used by the Qualcomm IOMMU util path;
  suspected non-fatal, to confirm with logs).

## v4 diagnostic image (built, not yet flashed)

- `boot-kebab-v4.img` SHA-256 `eb0f2dfaa7c3ce206fd862cce5bf09c2c63aca82b0644233321fabfe110fb317`
  (86,073,344 B), same Image/DTB/cmdline as v3; only the crash-capture path changed:
  - `oplus_kmsg_wb.ko` rebuilt (`439134d9…`): partition wait 5 s → 120 s (1200 × 100 ms),
    `init enter` + periodic `still waiting` progress logs.
  - `pack_boot.py`: `oplus_kmsg_wb.ko` moved to the front of `modules.load`
    (its thread rewinds and dumps the full kmsg ring once UFS/GPT appears).
  - kernel_sm8250_5.15 `db8ae310c`.
- Next boot either succeeds, or fails **with** a complete 5.15 log in `kernel_log`
  (header at 4 MiB + the slot for `bootcount % 8`; note stock 4.19 boots after a
  failed 5.15 attempt may overwrite parts of it — pull the partition promptly).

## Housekeeping note

- `/sdcard/boot_a_419_backup.img` no longer exists on device after the Recovery rollback
  (was `b812b170…`, 100,663,296 B). **Re-create and re-verify the stock `boot_a` backup
  before flashing v4.**
