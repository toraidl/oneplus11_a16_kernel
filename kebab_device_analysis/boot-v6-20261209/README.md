# boot-kebab-v6 — wrapper-init diagnostic image (built, not yet flashed)

- Image: `boot-kebab-v6.img` SHA-256 `6cd765fd544608ad446c2c82cd5c826d59de278fafdb362c684eb11cf23a19f2`
  (86,986,752 B / 82.94 MiB, 13.0 MiB headroom under the 96 MiB cap). Same shared
  5.15.197 Image (`6f1c834c…`), migrated DTB (`d1be83b1…`) and cmdline as v3–v5.
- Approach change (per Find X3 record review): v1–v4 used pure stock `init`, which
  left no trace when the boot died at/before UFS probe. Find X3's working boot52
  instead uses a small custom PID1 wrapper (E4f/r46 lineage) that sets up
  `/dev/kmsg`, forks a kmsg logger and an early-adb helper, then `execve`s the
  stock init (`init.stock`) which loads `modules.load` itself. Its early
  experiments (exp-boot1/E2c) also proved manual staged loading with waits
  (PDC child + settle, ICC/SMMU link polling) is needed to localise order races.
- v6 therefore packs:
  - `/init` = generic wrapper (`tools/sm8250/wrapper_init.c`, 9,984 B static,
    SHA-256 `6fd71abe…`): mknod dev nodes, mounts proc/sysfs, forks logger
    child streaming the kmsg ring to `kernel_log` offset 20 MiB (raw text,
    distinct from the PHOENIX slots at 4–20 MiB), sets `panic_on_oops=0`,
    then staged manual loads with a `KEBABWRAP:` checkpoint + rc per module:
    spmi/rpmh/clk/gcc segment → `qcom-pdc.ko` in a child + 6 s settle →
    UFS cohort → poll `1d84000.ufshc` driver (20 s) → ICC/NoC cohort → poll
    apps-SMMU link → `pinctrl-msm.ko`. Then forks the early-adb helper
    (r46 fd17/fd18 protocol; binary borrowed from FX3 boot52 ramdisk,
    SHA-256 `f8506cdb…`, diagnostic only), rewrites `modules.load` without
    the manually loaded modules, and `execve("/init.stock")`.
  - `/init.stock` = untouched stock kebab init; full donor `modules.load`
    (136 entries, `oplus_kmsg_wb.ko` first) is kept in the image — the
    wrapper filters it at runtime, so stock init loads only the remainder.
- Reading the result after rollback:
  - `kernel_log` @20 MiB raw stream (or PHOENIX slot if the kernel writer also
    opened the partition) shows the last `KEBABWRAP:` checkpoint = death point;
  - if USB is attached and early-adb comes up, `adb shell` during first stage.
- v5 (truncated-after-`ufs_qcom.ko`, `ef2482e0…`) was built but superseded by
  this wrapper approach per operator decision ("whichever locates fastest");
  it remains available as a fallback bisect image.
- Flash prerequisite unchanged: stock backup at
  `/data/local/tmp/boot_a_419_backup.img` (`b812b170…`) is still on device.
