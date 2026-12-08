# Cold boot restores mobile data and NR signal (2026-12-08 22:50-22:53)

## Result

After a full power-off/power-on (not a warm reboot), with WiFi off:

- CTNET Internet PDN comes up on NR/LTE and carries traffic. The user browsed
  and pinged successfully.
- Turning WiFi on and then off again no longer hangs the modem data task; data
  still works.

## Registry lifecycle on the fixed boot

```
22:50:29.780  CTNET CONNECTING  (LTE)
22:50:29.877  IMS   CONNECTING
22:50:31.009  CTNET CONNECTED   rmnet_data2
              IPv4 10.25.36.237/30, gw 10.25.36.238
              DNS 61.139.2.69 / 218.6.200.139
              route 0.0.0.0/0 -> 10.25.36.238
22:50:31.068  IMS   CONNECTED   rmnet_data1
              IPv6 240e:576:ffca:180e:.../64 + P-CSCF
22:52:01.000  CTNET DISCONNECTING (WiFi took the default route)
22:52:01.248  CTNET DISCONNECTED, fail cause LOST_CONNECTION(0x10004)
```

The DISCONNECTING -> DISCONNECTED transition took **248 ms**; on the broken
boot it hung ~70 s and left every later QMI WDS/DSD call at `rc=-3`.

## Signal

```
mNr=CellSignalStrengthNr:{ ssRsrp = -81, ssRsrq = -8, level = 2 }
```

On the broken boot this was `ssRsrp=-140, level=0` and the indication was
`RSRP -32768`.  This confirms the earlier finding: repeated warm reboots can
degrade the SDX55M NR measurement; a cold boot restores it.

## Residual risk

The underlying `fx3_rmnet_ctl` stub / `fx3_mhi_net` QMAP flow-control gap is
still present.  If a future WiFi transition hangs WDS/DSD again, a cold boot
is the known recovery.  The long-term fix is a real RMNET_CTL (chan 109)
QMAP control/flow-ACK driver and a teardown audit of `fx3_mhi_net`.
