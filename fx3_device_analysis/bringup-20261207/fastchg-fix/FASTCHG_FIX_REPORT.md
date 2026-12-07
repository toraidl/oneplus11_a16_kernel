# OPPO Find X3 (PEDM00 / 20061) 5.15.197 Fast Charging Fix Report

- **Target**: OPPO Find X3 (`PEDM00` / `OP4E5D`, project `20061`, SM8250 Kona, 2S dual-cell battery `BLP831`)
- **Kernel ABI**: `5.15.197-o-g5f6c469e916c-dirty SMP preempt mod_unload modversions aarch64` (`CONFIG_CFI_CLANG=y`, `CONFIG_LTO_CLANG_THIN=y`, Clang `r450784e`)
- **Active Baseline**: `boot-integrated-28-enforcing.img` + `vendor-5.15-enforcing.img` (SELinux Enforcing)
- **Mode**: Strictly offline build & verification (no `adb`/`fastboot` device access, no files modified outside `fastchg-fix/`).

---

## 1. Hardware Topology (from Find X3 Effective DT)

Both charging I2C buses already have `dmas`/`dma-names` removed in `boot-28`'s DTB and are enabled (`status = "okay"`) by Find X3's stock DTBO overlay — **no DTB edit is required**:

| IC / Function | Bus & Address | DT Compatible | Active `boot-28` State | Role on Find X3 (2S Battery) |
| --- | --- | --- | --- | --- |
| **PM8150B SMB5** | SPMI `c440000` SID 2 | `qcom,qpnp-smb5` | Bound (`qpnp-smb5-main.ko`) | Type-C CC/APSD/VBUS/VCONN, 14-channel PDPHY IIO, `battery`/`usb`/`dc`/`pc_port` supplies |
| **PM8150B PDPHY + USBPD** | SPMI `c440000` SID 2 `@1700` | `qcom,usb-pdphy` | Bound (`qpnp-pdphy.ko` + `usbpd.ko`) | USB-PD CC PHY & Policy Engine |
| **BQ28Z610 2S Gauge** | `i2c@888000` (QUP SE16, `i2c-3`) `0x55` | `oplus,bq27541-battery` | Bound (`fx3-bq28z610-bms.ko`) | Real-time 2S pack telemetry (`voltage_now`, `current_now`, `temp`, `capacity`, `charge_full/now`) |
| **DA9313 Divider** | `i2c@888000` (QUP SE16, `i2c-3`) `0x68` | `oplus,da9313-divider` | **Unbound** -> now `fx3_fastchg.ko` | 2S-to-1S switched-cap divider (`AUTO`/`FIXED` mode + `/proc/da9313/work_mode`) |
| **RK826 SuperVOOC MCU** | `i2c@888000` (QUP SE16, `i2c-3`) `0x0a` | `oplus,rk826-fastcg` | **Unbound** -> now `fx3_fastchg.ko` | Wired SuperVOOC 65W (10V/6.5A) & VOOC 30W (5V/6A) MCU; TLMM GPIOs 82/120 (D+/D- switch), 10 (reset), 121 (clock), 122 (data IRQ), 64 (ASIC ID); `vooc-version=5`, 7-bit reply |
| **MP2650 2S Charger** | `i2c@994000` (QUP SE5) `0x5c` | `oplus,mp2650-charger` | **Unbound** -> now `fx3_fastchg.ko` | Actual 2S buck-boost battery charger IC (5V DCP 1.1A ~10W, 9V PD 2.0A ~18W, 2S float voltage, WDT, OTG GPIO PM8150 GPIO3) |

---

## 2. Root Cause of Missing Fast Charge & `chargerTechnology = 0, chargerWattage = 0`

1. **No MP2650 2S charger driver loaded**: On a 2S Find X3, PM8150B SMB5 cannot directly regulate the 8.87V 2S pack; MP2650 (`994000.i2c/0x5c`) is the actual 2S converter and was left in its default reset state (~300 mA pack current).
2. **No RK826 SuperVOOC MCU driver loaded**: `rk826_fastcg@0a` was unbound, so the D+/D- analog switch (`TLMM 82/120`) never switched to RK826 and no SuperVOOC 65W / VOOC 30W handshake occurred.
3. **No DA9313 divider driver loaded**: `da9313-divider@68` was unbound and `/proc/da9313/work_mode` was absent.
4. **No `/sys/class/oplus_chg/` HAL interface**: ColorOS 17's `vendor.oplus.hardware.charger-V6-service` (`u:r:hal_charger_oplus:s0`) reads `/sys/class/oplus_chg/{battery,usb,ac,common}/*` (`charge_technology`, `fast_charge`, `voocchg_ing`, `fast_chg_type`, `adapter_power`, `device_power`, `ui_power`, `protocol_type`). Because none of those nodes existed, `SystemUi` received `chargerTechnology = 0, chargerWattage = 0`.
5. **USB-PD fixed-PDO current clamping gap**: In donor `usbpd.ko`, `pd_select_pdo()` ignored `ua` for fixed PDOs and requested full source current; `patches/usbpd-9v-bounded-pdo.patch` clamps fixed-PDO RDO operating/max current to `min(source_max_ma, ua/1000)` when `ua > 0`.

---

## 3. Architecture & 2S Battery Safety Guardrails

### Primary Vendor Deliverable: `out/fx3_fastchg.ko`
Staged into `/vendor/lib/modules/5.15/fx3_fastchg.ko` (zero boot-ramdisk changes, zero peer-module dependencies — imports only `vmlinux` symbols, zero OF/power_supply/export collisions with `qpnp-smb5-main.ko` or `fx3-bq28z610-bms.ko`).

- **MP2650 2S JEITA / Thermal / Voltage Guardrails**:
  - **Hard float voltage clamp**: `clamp(vfloat, 3900, 4435)` mV/cell (8870 mV pack max); never allows >4.435 V/cell.
  - **Hard pack OVP cutoff**: Disables charging immediately if `vpack >= 8950 mV` (4475 mV/cell).
  - **Hard thermal cutoffs**: Disables charging & aborts SuperVOOC if `T < -2.0°C` or `T > 53.0°C`.
  - **JEITA profile (Find X3 2S DT)**: Cold (`<0°C`) `3980 mV / 300 mA`; Cool (`0..12°C`) `4435 mV / 1100 mA (5V) or 1450 mA (9V PD)`; Normal (`12..45°C`) `4435 mV / 1100 mA (5V DCP) or 2000 mA (9V PD)`; Warm (`45..53°C`) `4130 mV / 600 mA`.
  - **Stale/implausible telemetry fail-safe**: If `bms` reads fail or fall outside `[5000..9500 mV]` / `[-30..80°C]`, drops immediately to `500 mA ICL / 300 mA FCC` and aborts SuperVOOC.
  - **40s Hardware WDT**: MP2650 hardware watchdog timer is enabled (`40s`) and kicked every `2s` by the monitor workqueue; any kernel hang automatically drops MP2650 to hardware-safe defaults.
  - **PC USB (SDP) protection**: When `pc_port` is online or `usb_type == USB`, ICL stays at `500 mA` and D+/D- is never switched to RK826 (ADB/MTP undisturbed).
- **RK826 SuperVOOC / VOOC Guardrails**:
  - **Firmware flashing strictly disabled**: Uses factory-flashed Find X3 RK826 firmware; zero risk of bricking the MCU.
  - **MP2650 / Direct-Charge mutual exclusion**: On `VOOC_NOTIFY_ALLOW_READING_IIC` (`0x58`) for SuperVOOC (10V direct charge), MP2650 is disabled and suspended (`LEARN_EN=1, CHG_EN=0`); on any exit/fault/watchdog/unplug/shutdown, D+/D- returns to `NORMAL_CHARGER_MODE`, RK826 sleeps, and MP2650 unsuspends cleanly.
  - **25s protocol watchdog + DT thermal/SOC taper**: Enforces `vooc_strategy1_*` temperature thresholds (`40°C/42°C/43°C`), SOC > 75% / > 85% current tapering, `cool_down` throttling, and hard abort on `T < 0°C`, `T >= 50°C`, or `vpack >= 8950 mV`.
  - **Staged live-test module parameters**:
    - `enable_mp2650_ctrl` (default `1`, set `0` for read-only probe)
    - `enable_svooc` (default `1`, set `0` to test MP2650 + HAL only)
    - `svooc_max_lvl` (default `12` = 6.5A; e.g. `5` = 3.0A for conservative first SuperVOOC trial)
- **ColorOS 17 HAL & SELinux Enforcing Compatibility**:
  - Creates `/sys/class/oplus_chg/{battery,usb,ac,common}` (canonical `/sys/devices/virtual/oplus_chg/*`) with `KOBJ_CHANGE` uevents and diagnostic node `/sys/class/oplus_chg/common/fx3_diag`.
  - Stock `vendor_sepolicy.cil` already grants `hal_charger_oplus` full `rw` access to `vendor_sysfs_usb_supply`, and stock `vendor_file_contexts` already maps `/sys/devices/virtual/oplus_chg/{ac,usb,common,battery,wireless}(/.*)?` to `vendor_sysfs_usb_supply`. Staged `vendor-stage/init.fx3-fastchg.rc` adds `restorecon_recursive /sys/devices/virtual/oplus_chg` after modprobe.

### Optional Boot-Ramdisk Deliverable: `out/usbpd.ko`
Built with `patches/usbpd-9v-bounded-pdo.patch` to fix fixed-PDO RDO current clamping while preserving 100% of all 9 `usbpd` export CRCs required by `qpnp-pdphy.ko`.

---

## 4. Offline Build & ABI Verification Table

Verified by `python3 verify.py` against `.kernel-sources/e5d9-v8-kernel-out/Module.symvers` + `all-exports.symvers` (machine record in `validation.json`):

| Module | Placement | Size (stripped) | SHA-256 | Vermagic | `__cfi_check` | Unresolved | Import CRC Mismatches | Export CRC Mismatches | Result |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `out/fx3_fastchg.ko` | `/vendor/lib/modules/5.15/` | `111,152` B | `26734690a2ba485e0dd6e47754e18637d69261494615240401281bec33ceea1b` | Exact match | Present | `0` (`70` undef) | `0` (`71` vers) | `0` | **PASS** |
| `out/usbpd.ko` | Optional boot ramdisk `/lib/modules/5.15/` | `160,232` B | `b95f2a2c03ac576c8c0d27357eb06e2137ecd388ae78f89c77a5122c7ad9949e` | Exact match | Present | `0` (`82` undef) | `0` (`83` vers) | `0` (all 9 exports) | **PASS** |

OF & I2C aliases verified on `out/fx3_fastchg.ko`:
- `of:N*T*Coplus,mp2650-charger` / `i2c:mp2650-charger`
- `of:N*T*Coplus,da9313-divider` / `i2c:da9313-divider`
- `of:N*T*Coplus,rk826-fastcg` / `i2c:rk826-fastcg`

---

## 5. Vendor Integration Recipe (for `vendor.img`)

Follow `MODULE_LAYOUT.md` (do not put `fx3_fastchg.ko` in boot ramdisk):

1. Copy `fastchg-fix/out/fx3_fastchg.ko` to `/home/bruce/coloros_port/build/portrom/images/vendor/lib/modules/5.15/fx3_fastchg.ko` (`root:root`, `0644`, `u:object_r:vendor_file:s0`).
2. Append `fx3_fastchg.ko` to `/vendor/lib/modules/5.15/modules.load` and `fx3_fastchg.ko:` to `/vendor/lib/modules/5.15/modules.dep`.
3. Append `fastchg-fix/vendor-stage/init.fx3-fastchg.rc` into `/vendor/etc/init/init.fx3-5.15.rc` (or import it from `init.qcom.rc`) and optionally append `fastchg-fix/vendor-stage/fx3-fastchg-file_contexts` to `/vendor/etc/selinux/vendor_file_contexts`.
4. Repack `vendor.img`: `cd /home/bruce/coloros_port && bash mk_erofs.sh vendor` and verify EROFS metadata/SELinux readback.
5. Flash only unsuffixed `vendor` in `fastbootd`: `fastboot -s 7f95dee9 flash vendor <vendor.img>` with SHA-256 readback.

---

## 6. Safe Staged Live Test Plan (for `7f95dee9`)

Perform in strict stages with an inline USB power meter and continuous `dmesg` / `fx3_diag` monitoring; abort and unplug immediately if pack voltage approaches `8900 mV`, battery temp exceeds `45°C`, or telemetry goes stale:

1. **Stage 1 — Read-only hardware probe (zero register writes)**:
   ```sh
   su -c "insmod /data/local/tmp/fx3_fastchg.ko enable_mp2650_ctrl=0 enable_svooc=0"
   su -c "cat /sys/class/oplus_chg/common/fx3_diag"
   ```
   Confirm `mp2650: bound=1`, `da9313: bound=1`, `rk826: bound=1`, plausible `vbus`/`vpack`/`temp`/`soc`, and `/sys/class/oplus_chg/battery/charge_technology == 3`.
2. **Stage 2 — MP2650 2S normal charging (5V DCP ~10W, SuperVOOC off)**:
   ```sh
   su -c "rmmod fx3_fastchg"
   su -c "insmod /data/local/tmp/fx3_fastchg.ko enable_mp2650_ctrl=1 enable_svooc=0"
   ```
   Plug a 5V DCP charger and verify `mp2650` `vfloat=4435mV`, `fcc=1100mA`, `icl=2000mA`, pack current increases cleanly (~1.0A), and PC USB (SDP) stays at `500mA` with ADB intact.
3. **Stage 3 — RK826 SuperVOOC staged ramp (3A cap first, then full 65W)**:
   ```sh
   su -c "rmmod fx3_fastchg"
   su -c "insmod /data/local/tmp/fx3_fastchg.ko enable_mp2650_ctrl=1 enable_svooc=1 svooc_max_lvl=5"
   ```
   Plug a genuine OPPO 65W SuperVOOC charger + cable (at SOC < 80%, T < 40°C). Verify `rk826` handshake (`rx=0x52`, `adapter_id=0x14`/`0x28`/`0x35`, `rx=0x58`), MP2650 suspends (`susp=1 en=0`), `fast_charge=1`, `voocchg_ing=1`, `ui_power=65000`, and SystemUI displays SuperVOOC 65W. Verify clean unplug recovery (`sw_mode=0`, MP2650 `susp=0 en=1`). Then raise `svooc_max_lvl=12` for full 65W verification.
4. **Stage 4 — Cold-boot Enforcing verification**:
   Stage into `vendor.img`, flash `vendor` in `fastbootd`, cold-boot, confirm `fx3_fastchg` loaded via `vendor_modprobe`, zero SELinux AVCs for `hal_charger_oplus`, and ColorOS 17 `SystemUi` shows `chargerTechnology = 3` and real wattage.
