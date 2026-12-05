# luna2 boot result and ores5 analysis

Date: 2026-12-05 ~09:00 local

## Boot

- Image: `luna2/boot-touch-geni-luna2.img`
  (`6e55b1d6…`, kernel `227abd60…`), structure verified independently.
- `fastboot boot` at **08:56:52 local**: `Sending OKAY`, `Booting OKAY`.
- ~48 s later the phone fell back to **stock 4.19** (`uname 4.19.325-perf+`,
  `boot_completed=1`, stock i2c/touchpanel).
- XBL bootlog `recovery-luna2/ores1.img`:
  `last boot reason : kernel crash Minidump [2026-12-05 08:57:40]`.
  (Earlier records: 06:55:50 and 07:03:12 from the predecessor.)

## ores5 (kernel console ring) — what it actually contains

- The 4.2 MB "5.15" section is **stock 4.19**: `Linux version 4.19.325-perf+`,
  `gcc_kona_init`, `qupv3_geni_se` bind, `a94000.i2c`, `i2c_geni`,
  OPLUS charger init, `phoenix_hlos_watchdog`.
- The tail (66–67 MB) is **older 5.15 FX3** records: `FX3ST4` samples
  ~147–243 s and `FX3SEL E5D9V22 … uptime_s=375 boot_completed=unknown`
  (an earlier candidate boot, not luna2).
- There is **no luna2 5.15 console record and no panic/oops text** anywhere
  in ores5. ores2 is zero at offset 0; ores3 is stock 4.19 Android logcat;
  misc contains `bootonce-bootloader`.

## Diagnosis

The absence of a console record and of any luna2 FX3SEL heartbeat, plus the
bootloader minidump, indicates an **early hard hang** rather than an oops:
the built-in i2c driver touched GENI MMIO while the QUP1 SE5 clock was not
proven on. The 5.15 tree has **no QCOM clock provider**
(`CONFIG_COMMON_CLK_QCOM` not set; no `gcc-kona`/`gcc-sm8250`), so
`devm_clk_get_optional("se-clk")` returns NULL and the driver proceeds.
Stock 4.19 works because its log shows `gcc_kona_init` — the vendor clock
provider the 5.15 tree lacks. The predecessor's raw GCC writes were an
attempt to bypass exactly this, and they crashed too.

## Next

Luna (same T3 thread, ordinal 2) is tasked to provide the QUP1 SE5 clocks
through the clock framework before any GENI MMIO: port the vendor 4.19
`gcc-kona` QUP clocks or a minimal `clk_hw` provider using the vendor
RCG/branch sequence. The coordinator will boot the resulting `luna3` image.
