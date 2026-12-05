# Charging-neon1 runtime, 2026-12-05 16:33-16:35 (PEDM00, 5.15.197)

Image 8c0a074e. Boot reached the capture script at uptime 18.5 s (boot_id
36c35ed6), the script restarted at 114 s. The phone fell back to stock 4.19 at
~16:35:30 (the 5.15 boot lived ~2 min; the UI/boot stall seen on WiFi-2 too,
likely the KGSL ABI issue).

## Blocker: the gauge never registers, SMB5 defers forever

- pm8150b_charger repeatedly logs
  "smblib_get_prop_batt_capacity: Couldn't get capacity prop rc=-517"
  (-EPROBE_DEFER) and "smblib_get_batt_current_now: ... rc=-517" from ~29 s to
  ~114 s; earlier entries show rc=-19 (-ENODEV) at ~47-52 s.
- No bq28z610 / bq27541 / gauge probe lines; no i2c@888000 or GENI probe lines
  in the captured kmsg; no bms power_supply appears.
- The /data loader also loaded the leftover WiFi modules (20-50 ENODEV,
  60/90 ENOENT); that is unrelated noise for this test and should be removed
  from /data for the next charging run.

## Interpretation

The external gauge on i2c@888000 (bq27541-battery@55 in the stock DT) did not
probe, so its read-only bms supply never registered and the rebuilt SMB5's
fallback stayed in -EPROBE_DEFER. Prime suspect: the i2c@888000 GENI bus
(dmas/clock-IDs), analogous to the touch a94000 bus which needed the 4.19 +1
clock-ID fix and dmas removal. The gauge module itself (fx3-bq28z610-bms.ko)
also produced no probe log, so module load/DT match needs verification.

Files: charging-kmsg-grep.txt (SMB5/gauge/i2c grep), modload.log (that boot).
