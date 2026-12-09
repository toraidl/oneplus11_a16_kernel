# OnePlus 8T (KB2000 / 19805) Live 4.19 Hardware Audit (2026-12-09)

Read-only probe on live device (`KB2000_17.0.2.301(CN01)`, `4.19.325-perf+ #170`, SELinux `Enforcing`, slot `_a`, KSU root).

## 1. Boot & Crash Partition (`VERIFIED`)
- **Crash partition**: `/dev/block/by-name/kernel_log -> /dev/block/sde68`, size = **`33,161,216` B (31.6 MiB)** — exceeds `oplus_kmsg_wb` `MIN_PART_BYTES` (20.004 MiB), ready for PHOENIX2.0 8×2 MiB ring buffer.
- **ABL-injected cmdline**:
  - `androidboot.prjname=19805`, `androidboot.slot_suffix=_a`, `androidboot.dtb_idx=9`, `androidboot.dtbo_idx=3`
  - `androidboot.boot_devices=soc/1d84000.ufshc`, `androidboot.baseband=mdm`
  - `msm_drm.dsi_display0=qcom,mdss_dsi_oplus20828samsung_amb655x_1080_2400_cmd:`
- **Stock first-stage `init`**: natively supports `/lib/modules` + `modules.load` (`first_stage` verified in `ramdisk.stock`).

## 2. Active Display (`VERIFIED`)
- **Panel**: Samsung `AMB655X` (`samsung1024`, panel ID `a5 05 01`)
- **DSI node**: `qcom,mdss_dsi_oplus20828samsung_amb655x_1080_2400_cmd`
- **Modes**: `1080x2400x60x183357x0cmd`, `1080x2400x120x183357x0cmd`

## 3. Live I²C Bus Inventory (`VERIFIED`)

| Bus | Addr | Driver / IC | Notes |
|---|---|---|---|
| `i2c-2` | `0x25` | `hl6111r` | Boost/display power |
| `i2c-2` | `0x34`, `0x35` | `tfa98xx` | Dual NXP TFA9874 SmartPA (same as Find X3) |
| `i2c-2` | `0x42` | `fsa4480-i2c` | Type-C analog audio switch (same as Find X3) |
| `i2c-3` | `0x0c`, `0x0d` | `hall-mxm1120,{down,up}` | Alert Slider dual Hall (8T-specific) |
| `i2c-3` | `0x18`, `0x19` | `hall-ist8801,{down,up}` | Alert Slider dual Hall (8T-specific) |
| `i2c-3` | `0x28` | `nq-nci` | NXP SN100T NFC (same as Find X3) |
| `i2c-6` | `0x5a` | `aw8697_haptic` | Linear haptics (same as Find X3) |
| `i2c-7` | `0x08`, `0x09` | `i2c-pmic` | PM8008 camera PMIC (DLKMs already built in Find X3) |
| `i2c-8` | `0x5c` | `mp2650-charger` | 2S 65W charger (same as Find X3) |
| `i2c-9` | `0x4b` | `synaptics-s3908` | Touch IC (same as Find X3) |
| `i2c-10` | `0x0a` | `rk826-fastcg` | 65W Warp/SuperVOOC MCU (same as Find X3) |
| `i2c-10` | `0x55` | `bq27541-battery` | 2S fuel gauge (same as Find X3) |
| `i2c-10` | `0x68` | `da9313-divider` | 2S divider (same as Find X3) |

## 4. Peripherals & HAL Nodes (`VERIFIED`)
- **Fingerprint**: `/proc/fp_id = G_OPTICAL_19805_G6_7`, `/dev/goodix_fp` (`system:system 0600`)
- **Alert Slider**: `/proc/tristatekey/tri_state = 2`
- **Wi-Fi**: `/vendor/firmware/wlan/qca_cld/WCNSS_qcom_cfg.ini -> /mnt/vendor/persist/wlan/qca_cld/WCNSS_qcom_cfg.ini`, `/dev/wlan` (`wifi:wifi 0660`)
- **Bluetooth**: `/dev/ttyHS0` (`bluetooth:net_bt 0660`)
- **Power Supply**: `ac`, `battery`, `main`, `pc_port`, `usb` under `pm8150b@2:qcom,qpnp-smb5`
- **Loaded 4.19 modules (`lsmod`)**: `0` (monolithic 4.19 kernel; `/vendor/lib/modules/` 45 `.ko` unused on 4.19)
