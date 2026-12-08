# Stage A result — 0x55 passive read, 20261208T0717Z

Executed read-only in a coordinated window (the baseband agent had confirmed the
boot-time kprobe/tracing residue was off). Boot ID at run: `30c73d19-4ce2-4632-a797-7e7fb71b2dd0`.
Verdict: **PASS_STAGE_A** — ownership and live telemetry captured, chip identity
**not** proven, exactly as the design states.

## Identity facts

| Fact | Value | What it proves |
| --- | --- | --- |
| client | `3-0055`, name `bq27541-battery` | instantiation, not silicon |
| owner | `fx3-bq28z610-bms` | ownership at sample time |
| OF node | `/soc/i2c@888000/bq27541-battery@55` | DT linkage |
| `qcom,batt_bq28z610` | present | configuration intent |
| device type | **not read** (needs Stage B) | — |

## Live telemetry (fresh: 44 ms bound, `read_result=ok_value`)

| Attribute | bms (owner) | battery (SMB5 consumer) |
| --- | --- | --- |
| capacity | 87 % | 87 % |
| voltage_now | 8,668,000 µV | 8,669,000 µV |
| current_now | **−287,000 µA** | **+287,000 µA** |
| temp | 376 (37.6 °C) | 376 |
| status | (not exposed) | Discharging |
| charge_counter | 1,400,000 µAh | — |
| charge_full | 1,614,000 µAh | — |
| cycle_count | 1,847 | — |
| present | 1 (synthesized) | — |

## Finding 1 — the two supplies disagree on current sign

`fx3-bq28z610-bms.c:260` maps the gauge as
`current_ua = -(s16)ma * 1000` with the comment "Donor OPLUS convention: expose
discharge-positive microamps." The power_supply ABI convention is the opposite
(positive = charging). The SMB5 consumer supply reports the same magnitude with
the opposite sign and `status=Discharging`.

So one of the two is inverted, and the value cannot be interpreted without
knowing which. This is exactly the sign ambiguity the typed API exists to
prevent, and it is a real defect candidate in the stopgap rather than a
cosmetic one: any consumer that trusts `bms.current_now` reads charging as
discharging. **SOURCE_VERIFIED** for the mapping; **UNVERIFIED** which side is
physically correct because no same-instant independent current measurement
exists.

## Finding 2 — learned capacity is far below the pack

`charge_full` 1,614,000 µAh with `charge_counter` 1,400,000 µAh at 87 % is
internally consistent (1400/0.87 ≈ 1609), so the scale is coherent; but a
4,500 mAh 2S pack would read ~4.5 Ah. Either the pack is heavily aged, the value
is per-cell or otherwise scaled, or the register is misread. Design capacity
cannot be read without a CONTROL write (zero-write policy), so this stays
**UNVERIFIED** and must not be used to size any charging limit.

## Script defects found by running it (fixed here)

The probe had never touched hardware. Three preconditions were wrong and each
produced a false STOP that would have burned the window:

1. resolved client path compared against a 4-level `../../../../devices/...`
   literal while the real `readlink` yields 3 levels — now `readlink -f` plus a
   suffix match;
2. runtime PM required `active`, but an idle GENI controller legitimately
   reports `suspended` and the read resumes it — now accepts either and only
   stops on a broken state;
3. (earlier, from the shared capture script) trace residue blocked a pure
   sysfs read; that STOP is kept deliberately, and the window protocol cleared
   it rather than waiving it.

## What Stage B would add, and what it cannot

Stage B (owner-mediated, zero new write) re-reads the sticky CONTROL result and
expects `0xffa5` = `BQ_DEVICE_TYPE_BQ28Z610`. That is the engineering-grade
identity claim. Firmware version, chemistry, design capacity, serial and fresh
HMAC remain unavailable under a zero-write policy and are reported as such, not
as zero.
