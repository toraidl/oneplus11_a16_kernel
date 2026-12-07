# Find X3 (PEDM00 / SM8250 / kona) Auto-Brightness Audit — Offline Source & DT Review

Scope: everything in the auto-brightness chain **other than** SLPI PAS boot +
`sensors_ssc.ko` (owned by the SLPI worker). Read-only audit; no device touched.

Audited inputs:

- Effective DT: `fx3_device_analysis/review-integrated-20261206/impl-wifi18/work/final-effective.dts` (42,331 lines)
- Running kernel config: `fx3_device_analysis/review-ksu-20261205/build-v3.2.2/out-ksu/.config`
- Kernel source: `.kernel-sources/e5-src` (5.15.197)
- Display driver tree actually used: `fx3_device_analysis/review-e5t-dsi-build-20261202/src/display-drivers/` (builds `msm_drm.ko`)
- 4.19 reference: `android_kernel_oneplus_sm8250` (Find X3 = project 20061)
- 5.15 OPLUS reference: `oneplus11_a16/vendor/oplus/sensor/kernel/` + `kernel_platform/qcom/proprietary/devicetree/qcom/kona.dtsi`

---

## 1. DT inventory (what is already present)

### 1.1 OPLUS sensor devinfo — PRESENT

`final-effective.dts:9757` `oplus_sensor` node, `compatible = "oplus,sensor-devinfo"`,
`als-row-coe = <0x6e>` (110). Children:

| Node | Lines | Meaning for auto-brightness |
|---|---|---|
| `lsensor@0` | 9812–9822 | **The ALS.** `sensor-type = <0x03>` (OPLUS_LIGHT), `als-type = <0x01>` (**normal, NOT under-display**), `als-factor = <0x6e>`, `als_buffer_length = <0x0a>`, `is-als-dri = <0x00>` (polling), `sensor-name = <0x00>` = TCS3408 per stock `kona-mtp.dtsi:293-303` (`als-type` comment: `<1-normal;2-under screen;3-normal needed compensation>`). |
| `lux_aod` | 9824–9830 | Virtual AOD lux sensor (`sensor-type = <0x01>` = OPLUS_LUX_AOD), `als-type = <0x00>`, `thrd-high = <0x32>`, `thrd-low = <0x0c>` — consumed by SSC firmware/HAL for AOD brightness, not by the devinfo driver math. |
| `fp_display` | 9786–9790 | Virtual sensor (`sensor-type = <0x03>` = OPLUS_FP_DISPLAY, `prox-type = <0x00>`) — fingerprint/display coordination for optical FOD, not ALS. |
| `psensor@0` | 9857–9866 | Proximity on SSC bus 5 (`bus-number = <0x05>`, `irq-number = <0x81>`, `sensor-reg = <0x01 0x31 0xdb 0x00>`) — prox/pickup only. |
| `gsensor`, `msensor`, `cctrsensor`, `cctsensor`, `pickup_detect`, `free_fall` | 9761–9855 | IMU/mag/CCT/pickup — irrelevant to lux but all declared to the HAL via devinfo. |

Cross-check vs stock 4.19 `kona-mtp.dtsi:256-363`: effective DT matches (TCS3408,
`als-factor = 110`, `als-type = 1`). **No `rear_als`/`lrsensor`/`pad_light` node exists —
Find X3 has a single normal ALS.**

### 1.2 SSC/SLPI plumbing — PRESENT (with one DT gap, §3)

- `final-effective.dts:32384` `qcom,msm-ssc-sensors`: `compatible`, `qcom,firmware-name = "slpi"`, `status = "ok"`, `vdd-supply`, `vddio-supply`. **Missing `qcom,rproc-handle`** (see §3).
- `final-effective.dts:36210` `qcom,ssc@5c00000`: SLPI PIL, `compatible = "qcom,pil-tz-generic"`, `qcom,pas-id = <0x0c>`, `qcom,firmware-name = "slpi"`, `status = "ok"`. Currently the 4.19-style PIL binding; the SLPI worker owns converting this to a `remoteproc` (5.15 reference: `qcom,kona-slpi-pas`, `oneplus11_a16/.../kona.dtsi:2763`).

### 1.3 Display/backlight — PRESENT

- Active panel: `qcom,mdss_dsi_oplus20061_samsung_1440_3216_dsc_cmd` (`final-effective.dts:20792`), Samsung S6E3HC3 1440×3216 DSC cmd-mode, `qcom,mdss-dsi-panel-name = "samsung S6E3HC3 dsc cmd mode panel"` (20834).
- Backlight: `qcom,mdss-dsi-bl-pmic-control-type = "bl_ctrl_dcs"` (20815), `bl-min = 1`, `bl-max = 0xfff`, `bl-normal-max = 0x7ff`, `mdss-brightness-default = 0x190` (20808–20814). OPLUS tables present: `oplus,dsi-dc-brightness`, `oplus,dsi-fod-brightness`, `oplus,apollo_backlight_enable`, `oplus,color_srgb_status`, `oplus,color_vivid_status` (20793–20797); per-timing `oplus,fod-on-vblank`/`fod-off-vblank` (20871–20872) for the optical-FOD region.
- The running display stack is the **out-of-tree vendor `msm_drm.ko`** built from `review-e5t-dsi-build-20261202/src/display-drivers/` (`msm/dsi/dsi_panel.c`, `msm/dsi/dsi_display.c`, `msm/sde/*`, plus `oplus/` overlay dir). It parses `bl_ctrl_dcs` (`dsi_panel.c:3262-3273`), `qcom,mdss-dsi-bl-{min,max,normal-max}-level` (`dsi_panel.c:3300-3330`), and the full `oplus,*` panel properties via `../oplus/oplus_display_*.h` includes (`dsi_panel.c:22-43`).
- **Brightness→sensor notification already wired in the display driver**: `display-drivers/oplus/oplus_display_interface.c:655-663` emits `DRM_PANEL_EVENT_DC_MODE` and `DRM_PANEL_EVENT_BACKLIGHT` through `panel_event_notifier` (`#include <linux/soc/qcom/panel_event_notifier.h>` at `oplus_display_interface.h:14`). This is exactly the event `oplus_ssc_interact` consumes (§2.3) — no display-side work needed.
- e5-src in-tree `drivers/gpu/drm/msm/` is the stock QCOM DSI/MDP driver and contains **zero** oplus/apollo/fod code — do not confuse it with the module actually loaded.

### 1.4 NOT present in effective DT (verified by grep)

- No node named `sensor_dev`, no `use_lb_algo`, no `oplus,dsi-display-dev`, no `ssc_interactive` node, no `pad_light` child, no `br_level` children, no `oplus,display_panel` property anywhere in `final-effective.dts` / `final-raw.dts`.
- Stock 4.19 20061 DT agrees: `grep` over `android_kernel_oneplus_sm8250/arch/arm64/boot/dts/vendor/20061/` finds only `lux_aod`/`fp_display` in `kona-mtp.dtsi:356-363` — **Find X3 never used the low-brightness (under-display ALS) compensation path.** Consistent with `als-type = 1`.

---

## 2. Kernel-side dependencies for auto-brightness

### 2.1 `sensors_ssc.ko` (being built — `bringup-20261207/sensors/sensors_ssc.c`)

QCOM SSC loader + char device. Creates `/dev/sensors` (class `"ssc"`, `DRV_NAME "sensors"`, `sensors_ssc.c:374-388`) used by the SSC/sensors HAL for SSC QMI and `DSPS_IOCTL_READ_SLOW_TIMER`. Probe requirements:

- `qcom,msm-ssc-sensors` compatible ✓ (matches `sensors_ssc.c:440-444`)
- `qcom,firmware-name` ✓ = `"slpi"` (read at `sensors_ssc.c:67-72`)
- **`qcom,rproc-handle` phandle — MISSING in DT** → `sensors_ssc_probe` returns `-ENOPARAM` at `sensors_ssc.c:354-359`. Must be added pointing at the remoteproc that boots SLPI (the `qcom_q6v5_pas` node from the SLPI worker; 5.15 reference `kona.dtsi:2237` uses `qcom,rproc-handle = <&slpi_pas>`).
- Side effect: creates `/sys/kernel/boot_slpi/{boot,ssr}` (`sensors_ssc.c:228,191-195`). Userspace writes `1` to `boot` to `rproc_boot()` the SLPI image (`slpi_load_fw`, `sensors_ssc.c:38-117`). **Interplay warning for the SLPI worker**: if `qcom_q6v5_pas` auto-boots SLPI, the `boot_slpi` write is redundant but must not double-boot; coordinate who owns the initial `rproc_boot`.

### 2.2 `oplus_sensor.ko` — OPLUS sensor devinfo (NOT in e5-src)

e5-src `drivers/soc/oplus/` contains only `storage/` — **no sensor drivers exist in-tree**.
The drivers live in the 4.19 tree (`android_kernel_oneplus_sm8250/drivers/soc/oplus/sensor/`,
Makefile → module `oplus_sensor.ko` = `oplus_sensor_devinfo.o + oplus_press_cali_info.o +
oplus_pad_als_info.o`) and in 5.15 form under
`oneplus11_a16/vendor/oplus/sensor/kernel/qcom/sensor/` (built as
`oplus_sensor_deviceinfo` per `oplus_local_modules.bzl:29-32`).

What `oplus_sensor_devinfo` does (4.19 `oplus_sensor_devinfo.c`; 5.15 version is a superset):

- Parses the `oplus_sensor`/`oplus,sensor-devinfo` DT node into `struct sensor_info`
  and publishes it via **SMEM item `SMEM_SENSOR = 130`** (`oplus_sensor_devinfo.h:24`,
  alloc at `oplus_sensor_devinfo.c:1508-1527`; 5.15 same scheme). This is the contract
  the OPLUS sensors HAL / SSC stack reads to learn the physical+virtual sensor inventory,
  bus numbers, calibration and feature flags.
- Creates procfs **`/proc/sensor/`** (`proc_mkdir("sensor")`, 4.19 line ~1560 / 5.15 line 1519)
  with **`/proc/sensor/als_cali/`** nodes: `red_max_lux`, `green_max_lux`, `blue_max_lux`,
  `white_max_lux`, `cali_coe`, `row_coe`, `als_type` (4.19 also `dev_coef`;
  `oplus_sensor_devinfo.c:1376-1448`, 5.15 `:1352-1418`). Factory/QA ALS calibration
  is written here by userspace; the values feed the HAL's lux conversion.
- `oplus_pad_als_info.c` adds pad-region ALS cali proc nodes under the same
  `/proc/sensor/` dir (`struct oplus_pad_als_data`, `proc_pad_als`) — for the
  fingerprint-pad light sensor used during FOD, not for screen lux.
- `oplus_press_cali_info.c` — touch-pressure cali (unrelated to brightness).
- 5.15 additions: module params `dsi_display0`/`dsi_display1`
  (`oplus_sensor_deviceinfo.dsi_display0=<panel name>`, `oplus_sensor_devinfo.c:1590-1602`)
  used to match `first-source`/`second-source`/`pad_light` DT strings against the active
  panel — only relevant to dual-panel/under-display ALS devices, **not Find X3**.

Impact assessment: this module does **not** carry lux data — it carries *sensor
metadata + calibration*. AOSP-style auto-brightness only needs `TYPE_LIGHT` events from
the SSC stack, so lux reporting can work without it. But ColorOS's sensor HAL and
factory-calibration flows expect `/proc/sensor/*` and SMEM_SENSOR; missing it risks
"sensor not found"/wrong-brightness-curve behavior in the stock HAL. Treat as
**recommended Phase-2**, verify empirically after SLPI boot whether auto-brightness
already works.

### 2.3 `oplus_ssc_interact.ko` — display→SSC brightness/DC-mode feedback

- 4.19: `drivers/soc/oplus/sensor/oplus_ssc_interact/` (config `SSC_INTERACTIVE`,
  "send lcd info to slpi"). Creates **`/dev/ssc_interactive`** misc device + kfifo of
  `struct fifo_frame {type, data}` (`LCM_BRIGHTNESS_TYPE`, `LCM_DC_MODE_TYPE`,
  `LCM_BRIGHTNESS_TYPE_SEC`, `LCM_POWER_MODE`, `LCM_HBM_*`, `LCM_SCREENSHOT_INFO_TYPE`).
  A userspace consumer (OPLUS sensor HAL) drains the fifo and forwards values to SLPI so
  an **under-display ALS can subtract OLED emission**.
- Activation gate (4.19 `oplus_ssc_interact.c:488-506`): only registers the display
  notifier if a DT node named **`sensor_dev`** has **`use_lb_algo = <1>`**; then finds
  the panel via `oplus,display_panel` phandles and hooks
  `register_lcdinfo_notifier` (or `panel_event_notifier` under `CONFIG_DRM_PANEL_NOTIFY`).
- 5.15 version (`oneplus11_a16/.../oplus_ssc_interact.c`) keeps `/dev/ssc_interactive`
  but changes the DT contract: probes node **`ssc_interactive`** (`of_find_node_by_name`,
  line 815) with `need_lb_algo`, `sup-hbm-mode`, `receive_screenshot_info` props and
  `br_level` children; also looks up **`oplus,dsi-display-dev`** (line 626) /
  `of_drm_find_panel` (lines 643, 680) for panel events.
- **Find X3 does not need this for auto-brightness**: `als-type = 1` (normal ALS), and
  neither DT variant's required nodes exist in stock or effective DT. It only becomes
  relevant if an under-display-ALS compensation feature is ever enabled.

### 2.4 `sensor_feedback.ko` — telemetry only, NOT needed

`oplus_sensor_feedback/sensor_feedback.c` (config `OPLUS_SENSOR_FB_QC`, module
`sensor_feedback`): reads SMEM item `SMEM_SENSOR_FEEDBACK = 128` for sensor fault/
power-monitor events and forwards them to `oplus_kevent_fb` (kernel-event feedback to
userspace QA/crash reporting). Registers a `msm_drm` blank notifier for ADSP/CDSP/SLPI
sleep-ratio stats. Sysfs `adsp_notify`, `adsp_recv`, `hal_info`, `test_id`,
`sensor_list` + `/proc/sns_debug/sensor_list`. **Zero role in lux/brightness data
path** — skip for auto-brightness; only port if full ColorOS parity/QA telemetry wanted.

### 2.5 Backlight/brightness path — already functional

Chain: Android `DisplayManager`/sensors HAL → vendor `msm_drm.ko` brightness ioctl →
`dsi_panel`/`oplus_display_interface` → DCS `bl_ctrl_dcs` commands on S6E3HC3 →
`DRM_PANEL_EVENT_BACKLIGHT` notification emitted (`oplus_display_interface.c:663`).
This path is independent of SLPI and already works on boot-18 (screen brightness is
user-controllable). Auto-brightness = ALS lux in (SSC) × brightness curve out (this
path) — the two halves meet in the Android framework, not in kernel.

---

## 3. Actionable gap list

### Phase 1 — required for auto-brightness once SLPI boots (boot-19)

| # | Item | Owner | Evidence |
|---|------|-------|----------|
| P1 | Add `qcom,rproc-handle = <&slpi_pas-equivalent>` to `qcom,msm-ssc-sensors` node in effective DT, pointing at the remoteproc registered by the SLPI PAS conversion. Without it `sensors_ssc_probe` fails `-ENOPARAM`. | SLPI worker (DT) | `sensors_ssc.c:354-365`; reference `oneplus11_a16/.../kona.dtsi:2233-2238` |
| P2 | SLPI node must register as `struct rproc` (q6v5_pas compatible, e.g. `qcom,kona-slpi-pas`-style) so `rproc_get_by_phandle` + `rproc_boot` work; current `qcom,pil-tz-generic` does not expose an rproc handle. | SLPI worker | `sensors_ssc.c:361`; `oneplus11_a16/.../kona.dtsi:2763-2790` |
| P3 | Load `sensors_ssc.ko` before/with the SSC HAL; write `1` to `/sys/kernel/boot_slpi/boot` if PAS doesn't auto-boot. | integration | `sensors_ssc.c:38-117,228` |
| P4 | Verify `/dev/sensors` exists and SSC HAL binds; ALS = TCS3408 on SLPI bus → lux events → auto-brightness. | on-device check post-boot | DT `lsensor@0` (dts:9812); `als-type=1` needs no compensation |

### Phase 2 — OPLUS parity items (NOT blockers for basic auto-brightness)

| # | Item | Why | Evidence |
|---|------|-----|----------|
| Q1 | Build/port `oplus_sensor.ko` (devinfo+press_cali+pad_als) from `oneplus11_a16/vendor/oplus/sensor/kernel/qcom/sensor/` (5.15 sources, NOT the 4.19 files verbatim) | Publishes SMEM_SENSOR(130) `struct sensor_info` + `/proc/sensor/als_cali/*`; ColorOS HAL expects sensor inventory & ALS cali nodes. May be needed for correct lux curve/factory cali. | `oplus_sensor_devinfo.h:24,147-157`; `oplus_sensor_devinfo.c` (5.15) :1352-1418,1519,1590-1602 |
| Q2 | `sensor_feedback.ko` | SMEM_SENSOR_FEEDBACK(128) telemetry → `oplus_kevent_fb`; QA/crash reporting only. Optional. | `sensor_feedback.c:199-210,542-567,683-728` |
| Q3 | `oplus_ssc_interact.ko` + DT (`ssc_interactive` node w/ `need_lb_algo`, or legacy `sensor_dev`+`use_lb_algo`+`oplus,display_panel`) | Only for under-display-ALS screen-light subtraction. **Not applicable to Find X3** (`als-type=1`, stock DT has none of these nodes). Skip unless a pad/FOD ALS compensation path is later found necessary. | `oplus_ssc_interact.c` (5.15) :626,643,680,716,815,864-878; (4.19) :488-506 |
| Q4 | Confirm whether stock ColorOS sensors HAL hard-requires `dsi_display0` module param or `oplus,dsi-display-dev` node on this device | 5.15 devinfo/ssc_interact use panel-name matching; Find X3 single normal panel → likely optional, but verify HAL logs after SLPI boot. | `oplus_sensor_devinfo.c` (5.15) :1590-1602; `oplus_ssc_interact.c` (5.15) :626 |

### Explicitly NOT needed

- Any I2C/SPI AP-side ALS driver: none exists in DT; ALS is SLPI-internal (TCS3408,
  `lsensor@0` has no `bus-number` → SSC bus).
- `rear_als`/`lrsensor`: absent on Find X3.
- Display-side changes: brightness DCS path + `DRM_PANEL_EVENT_BACKLIGHT` emission
  already present in the loaded `msm_drm.ko` build.
- `CONFIG_DRM_MSM`/`CONFIG_SENSORS_*` in the boot .config: irrelevant — display and
  sensors run as vendor modules, not in the boot image.

---

## 4. Risks / open questions

1. **`qcom,rproc-handle` is the single hard DT blocker** for `sensors_ssc.ko`; it is in
   the SLPI worker's scope but this audit flags it because auto-brightness cannot
   proceed without it.
2. **Module param/init ordering**: 5.15 `oplus_sensor_deviceinfo` may need
   `dsi_display0=<panel-name>` on cmdline or the `ssc_interactive`/`oplus,dsi-display-dev`
   DT nodes before probe completes cleanly — check probe logs on first boot with the
   module loaded.
3. **SMEM ids**: `SMEM_SENSOR=130`, `SMEM_SENSOR_FEEDBACK=128` must not collide with
   other 5.15 users; both drivers `qcom_smem_alloc(..., QCOM_SMEM_HOST_ANY, ...)` —
   host ANY is fine but verify no other module claims id 128/130 in the 5.15 build.
4. **`lux_aod`/`fp_display` virtual sensors** are declared in DT and handled by SSC
   firmware + HAL; no extra kernel driver needed, but AOD auto-brightness additionally
   needs the AOD/display path working (out of scope here).
5. If after SLPI boot auto-brightness lux values are wrong/absent while
   `/dev/sensors` + SSC events work, the next suspect is `oplus_sensor.ko` (Q1) —
   port it before debugging the HAL.
