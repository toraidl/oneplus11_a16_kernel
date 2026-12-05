# Stock post-mortem (2026-12-06, Find X3 direct wireless adb)

Phone: stock 4.19.325-perf+ #155, boot_id 766e335e, kernel uptime 563 s at
collection, battery 76% (Not charging). Wireless adb shell is root
(`u:r:ksu:s0` domain), so /data FX3 logs, pstore and reserve5 are readable
without the 8T bridge.

## PON / POFF history (/sys/pmic_info)

    pon_reason: 0: POWER ON by KPDPWR_N (power key)
                1: POWER ON by CBLPWR_N (cable)
                2: POWER ON by PON1
                4: POWER ON by PON1
    poff_reason: all entries POWER OFF by RAW_DVDD_RB_OCCURED
    pmic_history_count: 1 (magic OPPOPMIC)

Interpretation: the phone has been power-key/cable powered repeatedly
(manual handling + fastboot boots). No watchdog/panic PON entry is present
in the retained history. `ro.boot.bootreason=bootloader` matches the last
fastboot-boot entry path. Stock cmdline carries `reboot=panic_warm`.

## Abnormal-reboot props (still the HANS event)

    persist.sys.system.abnormalboot = 2026-12-05 23:05:07:zygote reboot by zygote_secondary
    persist.sys.oplus.abnormalreboot_type = dump,
    persist.sys.oplus.total_abnormalreboot_count = total_12_dump_0_pmic_12

No new abnormal record was added by the later boots: their ends were
orderly shutdowns (see reserve5 below), not abnormal deaths.

## pstore: empty, last_kmsg missing

`/sys/fs/pstore/` is empty and `/data/debugging/last_kmsg.txt` does not
exist. Stock init previously logged the post-fs-data copy of
`console-ramoops-0` failing (No such file). This does NOT prove "no
panic": PS_HOLD hard resets lose DDR contents, and several boots have
passed since. Empty pstore is the expected result either way.

## reserve5 last session = wifi-6 boot (dd8101), orderly end

- Image SHA-256 3b9c4d976a83f3608c17da959103f84b354bfa520fce42c159e1af68bd63a628 (local only)
- boot_magic 0x465833454cdd8101, boot_completed at 118.481 s,
  watchdog_config deadline 900 s (default_missing_control).
- At 418.066 s: `Got shutdown_command 'reboot,bootloader'` — the
  coordinator's charging-test reboot. Orderly close/umount/apexd-unmount
  follows until 429.3 s; the ring then ends. **This boot did not die;
  it was rebooted on purpose.**
- No `PM: suspend entry` records in the ring; `system_suspend` appears
  only as SIGTERM during that shutdown.
- fx3log kmsg last-boot segment (163,414 lines): `suspend entry` = 0,
  `suspend exit` = 0, `PM: suspend` = 0; tail is the same orderly shutdown
  at 418.38 s. The wifi-6 boot never entered kernel suspend in 428 s.

## Pattern across boots (boot.txt)

Every 5.15 boot shows same-boot_id capture restarts (HANS zygote soft
reboots): ddaf327b at uptime 755 s, 8cd3cca5 at 935 s, 1257a334 at
680/1055 s, 66b57984 at 400 s. Screen-off episodes during those boots are
framework display timeout (type A) plus soft-reboot blackouts (type D),
not SoC suspend hangs (type B), based on this boot's zero suspend entries.

## Hash-pinned artifacts (local, not committed as binaries)

- fx3log/kmsg.txt       0bd8ad6657f9205616711453bb8bce69f63f3d6333dee6cc43a77d04492831ae
- fx3log/boot.txt       66a497454d95d05b8013568eaaede717c53cb436e3b9a7cf81825b6168743ee4 (copied as boot-5.15.txt)
- fx3log/modload.log    55a1919d6c4c1a1fe78d8aaee186a0229f9e2d775cf6043de5c3611bb5901292
- reserve5 image        3b9c4d976a83f3608c17da959103f84b354bfa520fce42c159e1af68bd63a628
- heartbeat.log         absent (kit not yet deployed)

## Conclusion

Stock-side detection works for classification after the fact:
abnormalboot props identify framework soft reboots, PON history shows
manual/fastboot power-ons with no watchdog entry, and reserve5 separates
orderly shutdowns from abrupt deaths per boot session. For the next sleep
episode, deploy fx3-heartbeat.sh + poller-host.sh on a HANS-fixed boot to
catch the transition live.
