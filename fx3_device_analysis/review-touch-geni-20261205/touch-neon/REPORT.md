# Find X3 GENI I²C / Touch Bring-Up — `touch-neon` (Offline Delivery)

**Build-only offline delivery. No device access, adb/fastboot, boot, or git commit was performed.**

## 1. Root Cause Diagnosis of `luna2` and `luna3` Crash

Both `luna2` and `luna3` reset to stock 4.19 with XBL `kernel crash Minidump` ~48–49 s after `fastboot boot` (with no 5.15 console record in `ores5`), while Bisect A (`95c83605` + `luna2` DTB) booted cleanly.

### False Assumption in Earlier Analysis
Earlier reports saw `# CONFIG_COMMON_CLK_QCOM is not set` in `.config` and concluded that the 5.15 kernel lacked a Qualcomm GCC clock provider. **That was false.** Inspecting the stage13 ramdisk (`lib/modules/5.15/modules.load`) and the 5.15 base DTB (`8f5378f8`) proves:
- `clk-qcom.ko` and `gcc-sm8250.ko` are loaded in first-stage init.
- The 5.15 base DTB sets `qcom,gcc@100000` (`phandle = <0x16>`) to `compatible = "qcom,gcc-sm8250\0syscon"`.
- That is why `run1/EVIDENCE-2211.txt` showed `devices_deferred` waiting only on `gpi-dma`, never on `100000.qcom,gcc`.

### Binary-Verified Root Cause: +1 QUPv3 Clock-ID Shift Between 4.19 DTB and 5.15 `gcc-sm8250.ko`
Decoding the `gcc_sm8250_clocks` relocation table directly inside `/lib/modules/5.15/gcc-sm8250.ko` (and `include/dt-bindings/clock/qcom,gcc-sm8250.h`) proves that **every QUPv3 clock ID in the 4.19-derived base DTB is shifted by +1** relative to 5.15 `gcc-sm8250.ko`:

| Node | 4.19 Base DTB (`clocks`) | Resolved in 5.15 `gcc-sm8250.ko` (BROKEN) | Correct 5.15 `gcc-sm8250.ko` IDs |
|---|---|---|---|
| `i2c@984000` (QUP0 SE1) | `0x5a, 0x84, 0x85` | `WRAP0_S1_CLK_SRC`, `WRAP_0_S_AHB`, `WRAP_1_M_AHB` | `0x59, 0x83, 0x84` |
| `i2c@a94000` (QUP1 SE5, **touch**) | `0x74, 0x86, 0x87` | `WRAP1_S5_CLK_SRC`, `WRAP_1_S_AHB`, `WRAP_2_M_AHB` | `0x73, 0x85, 0x86` |
| `i2c@884000` (QUP2 SE1) | `0x7a, 0x88, 0x89` | `WRAP2_S1_CLK_SRC`, `WRAP_2_S_AHB`, `GCC_SDCC2_AHB_CLK` | `0x79, 0x87, 0x88` |

Consequences:
1. **`se-clk` resolved to `*_CLK_SRC` (RCG)** instead of `*_CLK` (CBCR branch) — the SE branch clock was **never enabled**.
2. **`m-ahb` resolved to `*_S_AHB_CLK`** and `s-ahb` resolved to the **next wrapper's `M_AHB_CLK`** (or `GCC_SDCC2_AHB_CLK`) — the wrapper's own `M_AHB` clock was **never enabled**.
3. In **`luna2`**, removing `dmas`/`dma-names` from all 20 `qcom,i2c-geni` nodes with `CONFIG_I2C_QCOM_GENI=y` caused all 7 enabled `i2c@` nodes (`984000`, `988000`, `994000`, `a8c000`, `a94000`, `884000`, `888000`) to probe immediately once `gcc-sm8250.ko` loaded in first-stage init. `geni_i2c_probe()` executed `geni_se_read_proto()` (`GENI_FW_REVISION_RO`) with both the SE branch and M-AHB clocks OFF → immediate AHB/NoC bus hang → watchdog/TZ reset → XBL `kernel crash Minidump` at ~48 s.
4. In **`luna3`**, only `i2c@a94000` was repointed to the custom `fx3-qup1-se5` provider (`0x705`). The other 6 enabled `i2c@` nodes still had their `dmas` removed and still pointed to the off-by-one `0x16` clock IDs, so the very first of them hung the NoC in the exact same way. Furthermore, `fx3-qup1-se5.c` was redundant and raced with `gcc-sm8250.ko` over GCC registers.
5. **Bisect A** (`95c83605` + `luna2` DTB) booted because `CONFIG_I2C_QCOM_GENI` was unset, so no `i2c@` node probed.

## 2. Changes in `touch-neon`

### Kernel (`kernel-source.patch`, built from `.kernel-sources/e5-src`)
- **Removed `fx3-qup1-se5.c`** (reverted `drivers/clk/Kconfig`, `drivers/clk/Makefile`, `CONFIG_QCOM_FX3_GENI_SE5_CLK`). `gcc-sm8250.ko` already provides `gcc_qupv3_wrap1_s5_clk` (with `CLK_SET_RATE_PARENT` to `gcc_qupv3_wrap1_s5_clk_src` + DFS), `gcc_qupv3_wrap_1_m_ahb_clk`, and `gcc_qupv3_wrap_1_s_ahb_clk`.
- **Kept `CONFIG_I2C_QCOM_GENI=y`** and `qcom-geni-se.c` (`qcom,qupv3-geni-se` compatible, optional wrapper AHB clocks, optional ICC paths).
- **Hardened `drivers/i2c/busses/i2c-qcom-geni.c`**:
  - Kept `geni_i2c_get_wrapper()` (`qcom,wrapper-core` phandle support for flat vendor DT).
  - Changed `devm_clk_get_optional("se-clk")` and `devm_clk_bulk_get_optional(m-ahb, s-ahb)` to strict `devm_clk_get()` / `devm_clk_bulk_get()` so the driver cleanly defers until `gcc-sm8250.ko` is ready and never touches GENI MMIO with NULL clocks.
  - Added a `dev_info()` log on `i2c_add_adapter()` success (`Geni-I2C adapter i2c-%d added (proto=%u tx_depth=%u freq=%u)`).
- **ABI check**: `vmlinux.symvers` preserves **8,638 / 8,638** exported `vmlinux` symbols with `missing: []` and `crc_changed: []`.

### DTB (`dtb-touch-neon.patch`, derived from `8f5378f8`)
- Fixed the +1 GCC clock-ID offset (`-1` on all 3 clock IDs) across all 20 `qcom,i2c-geni` nodes (`i2c@a94000`: `<0x16 0x73 0x16 0x85 0x16 0x86>`).
- Removed `dmas`/`dma-names` **only on `i2c@a94000` (`qupv3_se13_i2c`)**, leaving the other 19 `qcom,i2c-geni` nodes safely deferred on `gpi-dma` so `tfa98xx-v6_dlkm.ko` (on `i2c@884000`) and untested/TZ-owned QUP SEs cannot regress the verified `audio-native` baseline.

### Boot Image (`boot-stage13-touch-neon.img`)
- Packed directly on verified baseline `audio-native/boot-stage13-95c83605-audio-native.img` (`e684d101...`).
- Preserves the **byte-identical `audio-native` stage13 ramdisk** (54,514,540 B, SHA-256 `c7ba4ca3...`) and **140-byte bootconfig footer** (`87929f6a915f38953e0bccf23099acbce703c95e6d8981e7c6d7d7d2fa02a22c`).

## 3. Validation Summary (`validation.json`, `pack-validate.log`, `SHA256SUMS`)

| Artifact | Size (B) | SHA-256 |
|---|---:|---|
| `boot-stage13-touch-neon.img` | 96,976,896 | `a62708cfdf662fb79cc050ddee9121ba156efc91b0763c91905feee515524bef` |
| `Image-touch-neon` | 41,875,968 | `c64f82f99ab3632425696ecd05cb28cbe0e8937e87d3fa947ea2cbc982cca5ce` |
| `dtb-touch-neon.dtb` | 576,210 | `3157c2de649fd5fe1124e6203709c13b57244a2445235947d4e8803ca38160d2` |

All readback checks passed (`ANDROID!`, header v2, page 4096, `kernel_size=41875968`, `ramdisk_size=54514540`, `dtb_size=576210`, FDT magic `0xd00dfeed`, `i2c@a94000` clocks `<0x16 0x73 0x16 0x85 0x16 0x86>` with no `dmas`, other 19 `qcom,i2c-geni` nodes retaining `dmas`, `sha256sum -c SHA256SUMS` OK).

## 4. Coordinator Boot & Verification Commands

Keep `/data/local/tmp/fx3mods/00-i2c-qcom-geni.ko` disabled (driver is built-in), then boot:
```sh
fastboot boot /home/bruce/kernel_build/fx3_device_analysis/review-touch-geni-20261205/touch-neon/boot-stage13-touch-neon.img
```

Verify touch + native audio:
```sh
uname -r
getprop sys.boot_completed
getprop init.svc.bootanim
ls -la /sys/class/i2c-adapter /sys/bus/i2c/devices
cat /proc/bus/input/devices | grep -E 'Name=|Handlers='
dmesg | grep -E 'Geni-I2C|geni_i2c|a94000|synaptics|touchpanel|kona-mtp-snd-card' | head -n 60
cat /proc/asound/cards
```
