# boot53: two-way call audio works (DMIC DAPM supply rewire)

## Root cause

`FX3V220 phase_kona_dapm_route_fix` in `asoc/kona.c` handled only one of the
two adjacent stock DT edges:

```
stock DT:   MIC BIAS1 -> TX DMIC1        (kept)
            Digital Mic1 -> MIC BIAS1   (reversed to MIC BIAS1 -> Digital Mic1)
```

Reversing only the second edge leaves a fork:

```
MIC BIAS1 --+--> TX DMIC1 -> TX DMIC MUX0 -> TX DEC0 -> TX_AIF1_CAP
            +--> Digital Mic1   (dead end, never powered)
```

`TX_AIF1_CAP` powers `MIC BIAS1` and `TX DMIC1`, but `Digital Mic1` (the widget
whose `msm_dmic_event()` claims the LPI DMIC pins and enables the DMIC clock) is
never reached.  The AFE port starts, the DSP streams, but the physical DMIC has
no clock/data: uplink is all zeros and the far end hears nothing.

## Fix

`0002-machine-dmic-supply-rewire.patch` (4 lines in `kona_filter_wsa_routes()`):
when reversing `Digital Micx -> MIC BIASx`, also rewire the preceding
`MIC BIASx -> TX DMICx` edge to start at `Digital Micx`, producing the 5.15
chain `MIC BIASx -> Digital Micx -> TX DMICx`.

## Build and ABI

- `machine_dlkm.ko` built from `/tmp/opencode/audio16-src` with clang-r450784e,
  ThinLTO + CFI, `KBUILD_EXTRA_SYMBOLS=e5-provider.symvers.v2`.
- module sha256 `bca72a1b07e140b7bc9ee0e05f7f5fa74426748388a1cb3f8a86993626acafea`
- ABI vs the running baseline `f1892ae4…`: 102 imports, **0 missing, 0 extra,
  0 CRC mismatches**, no exports; vermagic and `depends` identical.
- boot53 image = boot52 (display 0001-0004) + only `machine_dlkm.ko` replaced:
  `boot-dmic-fix.img`, 90,996,736 B,
  sha256 `ed7275e761a471695f85bf1e1cf3a96ad15cbbed6d4ee6af18b218ee05637d0b`
  (kernel, DTB, `#BOOTCONFIG` footer, cpio member order all unchanged).

## Device run (2026-12-08 22:20-22:30, boot53)

- flashed by dd, readback sha256 `ed7275e7…`; boot_completed, baseband
  `Q_V1_P14,Q_V1_P14`, SIM `LOADED`, satellite module auto-loaded by
  `/data/adb/service.d/fx3-satellite.sh` (`insmod rc=0`).
- DAPM after boot:

      TX DMIC1:     in  "static" "Digital Mic1"
      Digital Mic1: in  "static" "MIC BIAS1"
                    out "static" "TX DMIC1"

- during an active call (`mCallState=2`):

      Digital Mic1: On   in "MIC BIAS1"   out "TX DMIC1"
      TX DMIC1:     On   in "Digital Mic1" out "TX DMIC MUX0"
      LPI pin 6-13: cdc_dmic01/23/45_pinctrl function func1
                    (previously all MUX UNCLAIMED)

- **user confirmed both ends hear each other.**

## Notes

- The 1-channel `tinycap` `ADSP_EFAILED -131` is a bare-tinycap artifact: it
  reuses a cached multi-channel ACDB/topology (0x1000b909 / ACDB 102) with one
  channel.  In the real call the HAL sends ACDB 41 / topology 0x112fb and AFE
  port 0xb037 starts with rc=0.
- The earlier `bolero-cdc ... -5` messages are `tinymix` reads of non-readable
  registers, not a codec power failure.
- Satellite link: boot53 keeps the upstream-ABI `mhi_dev_satellite.ko`
  (sha256 `91ba9fcf…`) loaded by service.d; no mhi_sat probe loop on this boot.
