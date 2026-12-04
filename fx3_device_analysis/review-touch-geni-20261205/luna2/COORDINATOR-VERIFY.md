# Coordinator verification — luna2 build-only delivery

Date: 2026-12-05 ~07:25 local

## Independent image verification (host, not trusting the worker JSON)

Base image: `review-battery-20261204/slice-battery-stage13/boot.img`
(`6abbb606…`). Candidate:
`review-touch-geni-20261205/luna2/boot-touch-geni-luna2.img`
(`6e55b1d66e23b2e77a27619c9dc5f876ecba8963fc9211396a321c45741dd5ed`).

Parsed with the stage13/base packer (`BUILD.unpack` + `split_footer`):

| Section | Size | SHA-256 (first 24) | Check |
|---|---|---|---|
| kernel | 41,875,968 | `227abd60c3a0d6e12a4e120c` | matches Luna's Image |
| ramdisk | 54,581,076 | `253af816c12c740e3a99e8f0` | byte-identical to stage13 base |
| DTB | 574,690 | `df2c98dcd87251cdfe5e31b6` | matches `geni.dtb` |
| bootconfig footer | 140 | `87929f6a915f38953e0bccf2` | same as base |
| total image | 97,042,432 | `6e55b1d66e23b2e77a27619c` | same size as base |

Kernel strings: `5.15.197-o-g5f6c469e916c-dirty`; `qcom,qupv3-geni-se`
appears 7 times (wrapper compatible present).

## Patch review (source-minimal.patch)

- `geni_i2c_get_wrapper()`: keeps the child-parent path first, then
  `qcom,wrapper-core` + `of_find_device_by_node` + `platform_get_drvdata`;
  returns `-EPROBE_DEFER` until the wrapper is ready. Correct for the flat
  vendor DT.
- Clocks: `devm_clk_get_optional(dev, "se-clk")`; `m-ahb`/`s-ahb` via
  `devm_clk_bulk_get_optional` + `clk_bulk_prepare_enable`, with a devm
  action to disable. No direct GCC register access remains.
- ICC: `geni_icc_get()` treats `-ENODATA`/`-ENOENT` as "not described" and
  sets the path NULL; `set_bw`/`set_tag`/`enable`/`disable` skip NULL.
- `CONFIG_I2C_QCOM_GENI=y` (built-in). The external
  `/data/local/tmp/fx3mods/00-i2c-qcom-geni.ko` is disabled
  (`…ko.disabled`, verified on the phone).
- DTB: `dmas`/`dma-names` removed from all 20 `qcom,i2c-geni` nodes
  (`dtb-geni-i2c-dma.patch`); SPI DMA left alone. This resolves the
  fw_devlink deferral on the GPI DMA supplier.

No `0x52008` / `0x18600` / `0x18604` / `regmap` writes remain in the i2c
driver. The predecessor's unsafe GCC programming is gone.

## Device preparation (phone, stock 4.19, KSU root)

- `192.168.144.247:5555` reachable over WiFi; `uid=0`, `uname 4.19.325-perf+`,
  `ro.bootmode=normal`, `sys.boot_completed=1`.
- `/data/local/tmp/fx3mods/` still has `00-i2c-qcom-geni.ko.disabled`,
  plus `05-pinctrl-msm.ko`, `06-pinctrl-kona.ko`, and modules 10..20. The
  loader is non-fatal; the built-in i2c driver must not be shadowed.

## Blocker

The OnePlus 8T (`192.168.144.228:5555`, the USB/OTG host required for
`fastboot boot`) is offline: ping 100% loss, TCP 5555 closed, no 22d9 on
host USB. The phone is alive on WiFi but fastboot cannot reach it without
the 8T USB host. No boot has been attempted; no partition was written.

As soon as the 8T is back: push `luna2/boot-touch-geni-luna2.img` to
`/data/local/tmp/luna2.img` on the 8T, ensure `lsusb` shows 22d9:,
`adb -s 7f95dee9 reboot bootloader`, then `fastboot boot` (never flash).

## Latest reserve evidence (old worker incident)

`recovery-latest/ores1.img` bootlog adds
`kernel crash Minidump [2026-12-05 07:03:12]` after the earlier
`06:55:50` record. `recovery-latest/misc.img` contains
`bootonce-bootloader` (the worker ran `adb reboot bootloader`, not a
recovery command). The old worker's `touch-geni.img` is the crashing
image; it is not reused.

## Delegation record

Codex GPT-6 Luna, reasoningEffort=max, build-only T3 task:
`[Find X3 GENI i2c/touch: build-only fix (Luna Max)](t3-thread://v2/5345ece3-e892-4acd-ba14-3da70988e589/thread:delegated-task:command%3Amcp%3A9794299a-0fa8-4505-bb5a-495accb78c8d%3Adelegate-task%3A21857269-dcc6-4f55-82b5-08b00017360d)`
(task `node:…21857269…`). The worker did not touch the device.
