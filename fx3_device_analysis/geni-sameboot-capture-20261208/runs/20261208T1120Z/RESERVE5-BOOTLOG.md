# reserve5 ring log as a boot-start source — measured, and what it actually holds

**DEVICE_VERIFIED** — Read-only pull of `opporeserve5` (`/dev/block/sdf17`,
67,108,864 B) on 20261208 at 11:15, same boot as the GENI capture
(`3238efde-3f2f-4ad1-9b94-38e40b3e8e54`). Partition SHA-256
`da76f66b4317024eaf20da8bc94df4d2fee19c05060aa44bef659f9edbf993aa`
(not committed; 64 MiB binary).

Header at 4 MiB: `bootcount=2110`, magic `PHOENIX2.0`. Slot = `2110 % 8 = 6`.
A second targeted read of the 16 MiB slot area 8 s later showed slot 6 as the
only growing slot, confirming it is the live one.

## Result: the ring does not currently retain boot-start logs

| Slot | Rendered lines | Uptime span (s) | Lines under 60 s |
| --- | ---: | --- | ---: |
| 1 | 18,215 | 156.9 – 1729.8 | 0 |
| 3 | 16,149 | 351.7 – 2172.8 | 0 |
| 6 (current) | 18,408 | 1533.5 – 2683.5 | 0 |
| 7 | 13,116 | 539.8 – 2118.5 | 0 |

No slot contains `Linux version`, and no slot contains a single line below
101 s. Each slot is a 2 MiB ring written continuously at this kernel's log
volume; it holds roughly the **last 1,500–2,700 s** of that boot, not the
beginning. At ~18k retained lines per slot the earliest lines are overwritten
long before the first screenshot.

**Consequence for the GENI gate** — the "kernel boot start missing from dmesg
ring" gap cannot be closed from reserve5 either, for this or any boot left
running more than ~25 minutes. Early boot evidence needs one of:

1. a snapshot taken inside the first minutes of a boot (the design's L3
   collector exists as `fx3-boot-snapshot.sh`, but it snapshots at the *next*
   boot, i.e. after the ring has already wrapped — it does not solve this);
2. a boot with reduced early verbosity (log level / pr_debug off) so the ring
   survives longer;
3. a targeted probe of the two controllers immediately after boot, which is
   what the capture already does at ~800 s and is sufficient for binding
   state, though not for probe ordering.

Attribution limit: slot content mixes the current boot with residue from the
boot that previously owned that slot (slot 6 shows lines up to 2683 s while
the current boot is at ~1700 s), so a rendered timeline must not be treated as
one contiguous boot.

## Incidental finding: GENI SE-resource EACCES burst in an earlier boot

**DEVICE_VERIFIED (content), UNVERIFIED (attribution)** — Slot 3 contains 92
occurrences of

```
geni_i2c 888000.i2c: error turning SE resources:-13
```

at uptime ≈ 1409 s, i.e. `-EACCES` from the GENI SE clock/resource enable path
on the **gauge bus**, in bursts, while the boot was suspending and `init`
started `vendor.ss_ramdump`. `888000.i2c` is the bus hosting the BQ gauge
(`3-0055`) that the current capture shows bound and actively transferring
(IRQ 116 growth). The current boot's live dmesg has **0** occurrences, and the
current boot's slot has **0**.

Why this matters and why it is not yet a conclusion:

* If this recurs, every gauge transaction fails with `-EACCES` — a mechanism
  that would produce dead battery telemetry while the bus looks "bound". That
  is a better candidate than "driver missing" for the historical
  capacity `ENODATA` / 0 % observations.
* It coincides with a suspend/ramdump sequence, which is also the shape of the
  reported hangs, so it intersects the freeze work rather than the charging
  port alone.
* The slot does not identify which boot produced it or which image that boot
  ran, and the residue mixing above prevents attributing it to a specific
  boot ID. Treat it as a lead requiring its own capture, not as evidence
  against the current image.

**Next step for this lead (needs a device run):** a bounded read-only capture
that watches `dmesg` for `error turning SE resources` across one
suspend/resume cycle on `888000`, recorded with boot ID and the console log
level in force, so the error can be tied to a PM transition rather than to a
boot.
