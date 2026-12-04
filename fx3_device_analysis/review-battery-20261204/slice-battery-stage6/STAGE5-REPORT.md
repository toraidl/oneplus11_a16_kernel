# Stage 5 — battery capacity guard (stops the BatteryService shutdown)

**Offline verified. First boot pending.**

| Artifact | SHA-256 |
|---|---|
| Base (stage 1) | `2cd5d845c04c2f745e58acf642b8a2824445ef185b27541f8148ef8ac6663032` |
| Stage 5 boot.img, 96,907,264 B | `bb50cf623a542bc78514aa51c47ed205cd784fd12f4d891c971d16473ceb5493` |
| Image | `94c4cc162a5891b9a116fdfd3e1af230874e5a6faccf829ff9a9ba0c6143ef53` |
| DTB | `8f5378f8da963857d58a7c5ddf65acfb29fcc399015355915b617d354b45dfae` |
| Bootconfig | `87929f6a915f38953e0bccf23099acbce703c95e6d8981e7c6d7d7d2fa02a22c` |

## Why

Stage 4 proved the observation channel works (probe fields live: UDC, usb_config,
adbd, system_server pid/ticks) but the device was powered off **102 s** after boot:
`BatteryService.startShutdownActivity` (shutdown checkpoint 1796397295909,
23:14:50). The `battery` power_supply is owned by smb5, which has no fuel gauge
behind it on this board, so capacity reads as unavailable and Android treats the
pack as empty.

Removing smb5 fixes the battery reading but kills USB (three runs). Reordering does
not help: `smb5_init_batt_psy()` failure makes the whole smb5 probe fail
(`qpnp-smb5.c:3157-3161`).

## What

smb5 accepts a write to `POWER_SUPPLY_PROP_CAPACITY`
(`qpnp-smb5.c` `smb5_batt_prop_is_writeable` returns 1; the setter stores
`chg->fake_capacity`), and `smblib_get_prop_batt_capacity()` returns
`fake_capacity` **before** consulting the bms channel (`smb5-lib.c:2035`).
So a userspace write is enough — no module rebuild, no DTB change, no name
collision, USB untouched.

`/init` (PID 1, still root before the handoff) now calls `capacity_guard()` on every
logger tick: it opens `/sys/class/power_supply/battery/capacity` `O_WRONLY`, writes
`80\n`, records one durable `CAP_WRITE_OK` event, then refreshes every 30 s.
Early attempts fail with ENOENT until smb5 probes; they retry quietly and one
`CAP_OPEN`/`CAP_WRITE` error is recorded after 30 attempts. No failure path can
block boot.

## Ramdisk delta vs stage 4

`init` only (recompiled). CPIO members, module records, Image, DTB and bootconfig
are otherwise identical; the verifier confirms all 125 module records are
byte-identical to stage 1 and smb5 stays at line 44.

## Residual risks

- If a future smb5 revision reads the gauge before `fake_capacity`, the write is
  ignored; the durable `CAP_WRITE_OK` event plus the state probe distinguish that.
- `dumpsys battery` may still show synthetic voltage/temperature; only capacity is
  faked. Charging behaviour is unchanged and still governed by the real charger.
- Not a real gauge port. A BQ27541 driver (and the OPLUS stack) remains the
  long-term fix for daily use.
