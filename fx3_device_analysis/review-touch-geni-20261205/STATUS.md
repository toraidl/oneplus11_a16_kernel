# Touch / GENI bring-up status (05 Dec, ~03:45)

## What is proven
1. The kernel that boots this board is built from the FULL SOURCE TREE at
   `/tmp/e5d9-v8-kernel-out` (4.7 GB, built in-tree), not from
   `oneplus11_a16/kernel_platform/common`. The common checkout lacks the FX3
   board patches (`FX3SEL` appears 52x in the working Image, 0x in a rebuild
   from common), and every rebuild from it freezes at ~4.5 s.
2. Rebuilding from a copy of that tree (`/tmp/e5-src`) produces a kernel that
   boots normally: `d35fedd7…` (5.15.197-o-g5f6c469e916c-dirty, 41,875,968 B).
3. With the GENI compatible added, the QUP wrapper driver finally PROBES:
   `geni_se_qup 9c0000...: Failed to get clk 'm-ahb': -2`.
4. Fix applied: `devm_clk_bulk_get` -> `devm_clk_bulk_get_optional` in
   drivers/soc/qcom/qcom-geni-se.c. Image `95c83605…` built (RC=0), packed as
   `boot-geni-clkoptional.img` (3b5a51cf…). NOT YET BOOT-TESTED: the 8T went
   offline before the boot completed.
5. The /data module pipeline works: 12/12 touch modules `insmod rc=0`, and
   `/data/local/tmp/fx3log/{logcat,kmsg,state}.txt` keep being written.

## Next actions (in order)
1. Power the 8T, `adb connect 192.168.144.228:5555`, check the phone.
2. Boot `boot-geni-clkoptional.img` (`fastboot boot`, never flash).
3. Verify in this order, ALWAYS checking `uname -r` first:
   - `ls /sys/class/i2c-adapter` -> expect i2c-N entries;
   - `ls /sys/bus/i2c/devices` -> expect the touch client (…-004b);
   - `cat /proc/bus/input/devices` -> expect a `touchpanel` entry;
   - `getprop sys.boot_completed` -> 1.
4. If the wrapper still fails, read `/data/local/tmp/fx3log/kmsg.txt` for the
   new `geni_se_qup` error and patch accordingly (the file is the full kmsg).
5. Power key: `qpnp_pon` input device already exists; confirm `KEY_POWER`
   arrives with `getevent -l /dev/input/event*` while pressing it.

## Files
- `qcom-geni-se.c.patched`, `i2c-qcom-geni.c.patched` — the two source edits.
- `boot-geni-compat.img` (`ec7ee4b2…`) — compatible only (probe reached the
  AHB clock error).
- `boot-geni-clkoptional.img` (`3b5a51cf…`) — compatible + optional clocks
  (next to test).
- Ramdisk in both: stage13 (stage6 base + persistent /data capture + /data
  module loader + i2c module file). modules.load is untouched, so stock init
  never aborts on a module.
