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

## Update — 2026-12-05 22:11 UTC boot (kernel 95c83605 / image 3b5a51cf)
Booted the optional-clock image with the fixed /data capture. Raw evidence:
`run1/EVIDENCE-2211.txt`.

- The loader finally ran (22:11:16Z): 12/12 modules `insmod rc=0`.
  Why it had been silent: the ramdisk helper checks
  `/data/local/tmp/fx3log/pid` against `/proc` BEFORE starting capture.sh.
  A stale pid file (the old cleanup `rm` had run on the 8T, not the phone)
  pointed at a reused pid, so the helper printed `persist=running` and never
  started the script. `fx3-persist.sh` no longer writes a pid file; the
  script itself guards on `boot_id`.
- QUP wrappers are now bound: `8c0000` / `9c0000` / `ac0000` under
  `geni_se_qup`. The AHB-clock + compatible patches work.
- i2c is still absent. `/sys/kernel/debug/devices_deferred` gives the
  reason: every i2c device waits on a GPI DMA supplier
  (`a94000.i2c ... supplier a00000.qcom,gpi-dma not ready`).
- Remaining vendor-DT vs mainline mismatches (all verified in source/DT):
  1. fw_devlink defers i2c on gpi-dma; the i2c driver is FIFO-only and does
     not use DMA. 2. The vendor i2c nodes are siblings of the wrapper, so
     `dev_get_drvdata(dev->parent)` is NULL; the DT provides
     `qcom,wrapper-core` phandles instead. 3. Clock names are
     `se-clk`/`m-ahb`/`s-ahb` on the SE node, not `se` on the wrapper.
     4. The i2c node has no `interconnects`, which `geni_icc_get()` treats
     as fatal. 5. `CONFIG_I2C_QCOM_GENI` is not set; the driver is the
     out-of-tree /data module.

Fix delegated to an opencode-go/deepseek-v4.1-flash worker on 2026-12-05;
coordinator verifies the patches, rebuild, boot and input devices before
committing the result.


## Source-tree durability (2026-12-05 06:30 local)
The two kernel trees were moved out of `/tmp` into
`.kernel-sources/{e5d9-v8-kernel-out,e5-src}` (same-filesystem rename,
symlinked back). Full map, hashes, why /tmp was unsafe and which tree is
correct: `SOURCES.md`. The subagent was already using `e5-src` (correct);
the `94c4cc16` kernel it extracted from the base boot image is only the
structural reference, not the build source.
