# boot-kebab-v4 — failure analysis (2026-12-09)

- Image: `boot-kebab-v4.img` SHA-256 `eb0f2dfaa7c3ce206fd862cce5bf09c2c63aca82b0644233321fabfe110fb317`
  (86,073,344 B). Flashed by `dd` to `boot_a` (after re-creating the stock backup at
  `/data/local/tmp/boot_a_419_backup.img` = `b812b170…`; `/sdcard` FUSE was not mounted in
  the KSU root namespace, so `/data/local/tmp/` was used). Readback PASS, rebooted.
- Result: same symptom as v1–v3 — device dropped off wireless ADB within ~90 s and
  never came back; user rolled back from Recovery to stock 4.19. **VERIFIED**.

## kernel_log capture (after rollback)

- `/dev/block/by-name/kernel_log` (33,161,216 B) → `capture/kernel_log_after_v4.bin`
  SHA-256 `4c98a50e570016701aa85f4206a5e5f0c89993ac6d8189126426bac8edd11a4e` (git-ignored `*.bin`).
- **Still zero 5.15 bytes**: no `Linux version 5.15` banner anywhere; PHOENIX2.0 header
  at 4 MiB still all zero (`bootcount=0`). Streaming this time was not the problem:
  v4 loads `oplus_kmsg_wb.ko` **first** with a 120 s partition wait.

## Capture diff vs v3 (VERIFIED, rules out "stock overwrote our log")

Byte-diff of the v3 and v4 `kernel_log` captures, per 1 MiB:

- MiB4, MiB6, MiB7 (our header + our slot1 region): **byte-identical** to the v3 capture.
- MiB0: only 22 header-counter bytes differ (same old stock boot log).
- MiB5: rewritten — the single new stock boot log from the v4 rollback
  (`androidboot.startupmode=hard_reset`, 5,745 lines).

So between the two captures exactly one stock boot happened (the rollback), and it
touched only MiB5 (+MiB0 header counters). **Our driver definitively never wrote
its header**: the 5.15 boot died before `oplus_kmsg_wb` could open the UFS partition,
despite being loaded first with a 120 s wait. That narrows the death to:

1. before ramdisk `init` runs at all (built-in kernel path), or
2. inside the early module segment at/before UFS probe completion
   (`spmi-pmic-arb` … `clk-rpmh`/`rpmh-regulator`/`gcc-sm8250`/`arm_smmu`/UFS cohort),
   i.e. before GPT partition scan could finish — later-module deaths (display etc.)
   would have let the writer open the partition and leave the header behind.

`/sys/fs/pstore` on the rolled-back stock system is empty even though both DTs carry
`ramoops@0xB0000000` (4 MiB: record 256 KiB, console 256 KiB, pmsg 2 MiB) and the
5.15 config has `CONFIG_PSTORE_RAM=y` + `CONFIG_PSTORE_CONSOLE=y`: the region does
not survive the bootloader/Recovery round-trip (or the deflate-compressed console
stream is unreadable by stock 4.19 pstore). Pstore is therefore not a usable
post-mortem channel here; the UFS crash partition remains the channel.

## Offline spot-checks (VERIFIED)

- `ramoops@0xB0000000`, `qcom,scm`, `qcom,kona-pdc`, `rsc/drv@2/clock-controller`
  (`qcom,sm8250-rpmh-clk`, phandle 0x15), `usb3-phy-wrapper-gcc-usb30-pipe-clk`
  fixed clock (0x61b), and `qcom,cmd-db` are all present in the migrated kebab DT.
  No smoking gun found by inspection; bisection is faster than more staring.

## v5 bisect image (built, not yet flashed)

- `boot-kebab-v5.img` SHA-256 `ef2482e0f6d0865d814d6cb1cb70da5ff20b05c28efcf91a8a1d1da5d015419e`
  (86,069,248 B); identical Image/DTB/cmdline to v3/v4, but `modules.load` truncated
  after `ufs_qcom.ko` (35 modules: `oplus_kmsg_wb` first … UFS last) via new
  `pack_boot.py --truncate-after` (kernel_sm8250_5.15 `0c382df0e`).
- Reading the result after rollback:
  - header present + 5.15 log captured ⇒ early segment incl. UFS probe is healthy;
    the panic is in a later cohort → bisect upward (icc/pinctrl, then display…).
  - header still absent ⇒ death is at/before UFS probe completion (or pre-init) →
    bisect inside the segment (e.g. truncate after `gcc-sm8250.ko`, then spmi/rpmh).
