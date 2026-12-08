# Evidence package: satellite driver load hang (2026-12-08 20:11-20:17)

## What was run

Clean boot of boot50c (no satellite module).  Device uptime was 128 s when the
following was issued (adb over WiFi):

    dmesg -c >/dev/null
    insmod /data/local/tmp/mhi_sat_upstream.ko
    echo insmod_rc=$?
    sleep 5
    dmesg | grep -E 'mhi_sat|sat_rpmsg|Satellite'
    ... binding checks ...

Result delivered to the host before the connection died:

    insmod_rc=0

The adb shell then stopped responding; the device dropped off WiFi
(`No route to host`, ping 100% loss).  It stayed offline until a manual
volume-up + power reset ~15 minutes later.  The current boot (20:30) is
healthy: baseband `Q_V1_P14`, SIM `LOADED`, no `mhi_dev_satellite` loaded,
`soc:adsp.mhi_sat.-1.-1` present without a driver.

## Reserve-slot reconstruction

The boot snapshot helper captured the wrong slot at 20:30 (it saved slot 4;
the boot-count arithmetic in `/data/adb/service.d/fx3-boot-snapshot.sh` needs
checking).  A raw scan of `/dev/block/sdf17` for the module's log prefix
found `mhi_sat:` only in slot 3, which is the **previous** boot (19:47-20:11,
the msm-ABI test and the `rmmod`/`-EBUSY` retry), not the hang boot.

The hang boot itself is slot 4 (offset 10 MiB).  Its live log runs from
uptime 10 s to **241.254 s** and then stops; everything after that in the
slot is stale data from an older occupant (uptimes 6355..11929 s).

Key facts in the live tail (`boot-hang-live.txt`):

- 10 s..133 s: normal boot, `boot_completed`, display, WLAN, baseband.
- 133 s: last ordinary activity for 107 s (no log lines).
- 240.764 s: `vendor.ss_ramdump` service starts (pid 16011) and exits 255.
- 240.775 s: `vendor.dataadpl` / `vl53l1_daemon_main` also exit 255.
- 241.254 s: last line (`qsee_ion_allocate ... size=94208 heap=qsecom_ta`).
- **No `mhi_sat`/`mhi_satellite` lines were flushed to the reserve at all.**

The `vendor.ss_ramdump` start at 240.7 s is the strongest clue: something
triggered the subsystem-ramdump path (modem/ADSP crash collector) right
around the module load, and the device then stopped logging.

## Module under test

`mhi_dev_satellite.ko` built from `mhi_satellite_upstream.c` (see
`../EXPERIMENT.md`), sha256
`c1b7416e6f1a0b0be25249fb4ba11ef37b0835081a33a19d1a96bfd0cb446be7`,
vermagic 5.15.197-o-g5f6c469e916c, imports only
`__mhi_driver_register`, `mhi_driver_unregister`,
`mhi_prepare_for_transfer`, `mhi_unprepare_from_transfer`.

The version that produced the hang was the same source without the extra
`HELLO base=` / `rx msg_id=` / `START prepare` prints; those prints are in
the rebuilt `c1b7416e` and are safe to test next.

## Previous boot (slot 3) reference

`msm-probe-excerpt.txt` shows the msm-ABI driver's rpmsg probes succeeding
for both `lpass` and `slpi` after the alias fix, followed by the stale
`Driver 'mhi_satellite' is already registered` error when a second module
was loaded without a reboot.  That residue is why the first upstream-ABI
load attempt on that boot returned `-EBUSY`, and why the device was rebooted
before the hang test.

## Open questions

1. Is the HELLO payload (base = PCI BAR0, er_base = 4, num_er = 1) valid at
   this point of the boot for the SDX55M ADSP satellite firmware?
2. Does the upstream MHI host tolerate `mhi_prepare_for_transfer()` on an
   offload ADSP channel whose context was only just written by the ADSP
   (CTXT UPDATE) rather than by the host?
3. Did the hang come from the modem/ADSP crashing (ramdump service) or from
   the AP touching the satellite event ring before the hardware aperture was
   set up?
