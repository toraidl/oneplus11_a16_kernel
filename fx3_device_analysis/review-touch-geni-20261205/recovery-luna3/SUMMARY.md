# luna3 boot result

Date: 2026-12-05 ~09:55 local

## Image

- `luna3/boot-touch-geni-luna3.img` SHA-256 `21b7d5f9…`, kernel
  `b670835f…`, DTB `208cdd42…` (574,927 B), ramdisk byte-identical to
  stage13, footer `87929f6a…`, total 97,042,432 B.
- New built-in CCF provider `drivers/clk/qcom/fx3-qup1-se5.c` for QUP1
  SE5 SE/M-AHB/S-AHB; vendor RCG/branch sequence; `subsys_initcall` before
  the i2c driver; provider phandle 0x705 on `i2c@a94000`; dmas removed
  from the 20 GENI i2c nodes; `CONFIG_I2C_QCOM_GENI=y`.

## Boot

- `fastboot boot` at **09:53:09 local**: `Sending OKAY`, `Booting OKAY`.
- Phone fell back to stock 4.19 (`uname 4.19.325-perf+`,
  `boot_completed=1`; the stock i2c/touchpanel are not evidence).
- XBL bootlog `recovery-luna3/ores1.img`:
  `last boot reason = kernel crash Minidump [2026-12-05 09:53:58]`
  (~49 s after boot).
- `/data/local/tmp/fx3log/modload.log` still ends at 22:11: the candidate's
  /data loader never ran. No luna3 5.15 console record.

## Assessment

The provider did not fix the crash. Same 48–49 s hard-hang/minidump pattern
as luna2 (08:57:40). Per Luna's own check, an unregistered DT clock provider
returns `-EPROBE_DEFER` and `clk_get_optional` only converts `-ENOENT` to
NULL, so luna2's i2c probe should have deferred before MMIO. The crash may
therefore not be the i2c clock at all.

## Next (bisect, build-only)

- A) known-good kernel `95c83605` + luna2 DTB (dmas removed, no provider) +
  stage13 ramdisk: isolates the DTB/DTBO change.
- B) luna3 kernel `b670835f` + ORIGINAL DTB `8f5378f8` (no dmas removal, no
  provider) + stage13 ramdisk: isolates the built-in i2c driver/provider.
- Boot A then B, one at a time; both boot -> combination; A crashes -> DTB;
  B crashes -> i2c/provider; both crash -> another early fault.

## Risk

The OnePlus 8T (USB/OTG host) is at ~36% and not charging
(`AC powered:false`, `USB powered:false`, status discharging). The phone
draws from it via OTG. The 3-minute screen-wake keep-alive
(`aut_243cca7640019PC3mTpRA3Pasw`) is active but does not solve the power
drain. Charge the 8T (or use a powered OTG hub) before the bisect boots.
