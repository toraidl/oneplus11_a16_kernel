# boot-kebab-v20 — RPMh channel@0 fix (built, awaiting one flash test)

External review (Devin `claude-opus-5-5-medium`, delegated task
`node:delegated-task:command%3Amcp%3A6578d48f-1c44-46e6-84c1-b4a92d52cf1b%3Adelegate-task%3Af0093365-fa8e-4084-9763-5c70c8dc2aa1`)
found, and we independently re-verified offline:

1. **Root cause (H1, VERIFIED):** `dt_migrate.py` R00 created `rsc/drv@2`
   without `channel@0`. The 5.15 `rpmh-rsc` driver derives channels/TCSes
   only from `drv@N/channel@*` with a 10-cell `qcom,tcs-config`; the flat
   4.19 property on the rsc node is ignored. Result: `num_channels=0`,
   every ACTIVE_ONLY RPMh vote fails (`-EBUSY`) — rpmh clocks/regulators
   and ICC BCM keepalive votes fail, UFS can never bind, first-stage init
   falls back to bootloader, `kernel_log` stays unwritten. boot52 has
   `channel@0 <2 2 0 3 1 3 3 0 4 0>`; FX3 fixed the same gap by hand in
   dtb-v3 (PROGRESS.md:3195,3220). Kebab merged DT had zero `channel@0`.
2. **Bisect reinterpretation (H2, VERIFIED):** the v6–v19 wrapper manual
   list omitted `socinfo.ko`; `icc-rpmh.ko` needs `socinfo_get_part_info`
   (verified in the .ko), so `icc-rpmh`/`qnoc-kona` never loaded in the
   wrapper builds. Screen-rhythm readings for the ICC segment (v18/v19)
   are therefore unreliable and superseded by H1.
3. **disp_rsc (H3, VERIFIED):** drv@0 tcs-offset was `0xd00` (boot52:
   `0x1c00`), no channel@0, `sde_rsc_rpmh` outside drv@0. Fixed together.

Fix (public repo `kernel_sm8250_5.15` @ `d67c7a6a1`):
- `dt_migrate.py`: add `drv@2/channel@0 <2 2 0 3 1 3 3 0 4 0>`; disp_rsc
  drv@0 tcs-offset `0x1c00` + `channel@0 <2 0 0 1 1 1 3 0 4 0>` +
  `sde_rsc_rpmh` nested (with `__symbols__` fix); build gate fails if any
  `drv@N` lacks a 10-cell channel@0.
- Regenerated kebab DTB: 527,681 B (sha256 `46274368…`), fdtoverlay PASS
  (merged 823,096 B). Verified both channel nodes in output DTS.

v20 image: `boot-kebab-v20.img` SHA-256 `8989652864eefbc5409e7c93bd6cc7f10a95e144ff0a1c2cd823167e869e289f`
(86,073,344 B), stock init (no wrapper), full modules.load with
`oplus_kmsg_wb.ko` first, fixed DTB, enforcing yes. Rollback stock copies:
device `/data/local/tmp/boot_a_419_backup.img` (`b812b170…`, when /data is
decrypted in REC), 183 `/data/local/tmp/boot_stock_ksu.img` (`d7f31ee8…`),
host `/home/bruce/coloros_port/devices/OnePlus8T/boot_ksu.img`.

Test criterion (no screen watching needed): flash once from REC, wait,
re-enter REC, pull `kernel_log` — success = PHOENIX header written and
5.15 log present (UFS bound), ideally full boot to userspace.
