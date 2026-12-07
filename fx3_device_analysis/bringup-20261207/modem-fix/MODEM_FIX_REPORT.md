# SDX55M modem bring-up on Find X3 (PEDM00) — gap analysis and offline fix package

Target: OPPO Find X3 PEDM00 / OP4E5D (project 20061), SM8250 "kona", external
Qualcomm **SDX55M** 5G modem on **PCIe RC2 `1c10000.qcom,pcie`**, MHI over PCIe,
ESOC control link, QRTR/Sysmon, Android user space.
Kernel: `5.15.197-o-g5f6c469e916c-dirty`, aarch64, CFI_CLANG, ThinLTO,
`CONFIG_MODVERSIONS=y`, `CONFIG_TRIM_UNUSED_KSYMS=y`, SELinux Enforcing.
Vermagic for every module here:
`5.15.197-o-g5f6c469e916c-dirty SMP preempt mod_unload modversions aarch64`.

Scope of this work: **offline only**. No `adb`, no `fastboot`, no device access,
no flashing, no git commit. Everything below was produced from the live captures
in `../diag-20261207-1407/`, `../enforcing-full/live/`, the boot-27 image, the
pinned kernel output tree, and the 5.15 reference sources.

Result in one line: the kernel side of "baseband unknown" is a **missing
driver/module stack, not a PCIe or DT fault**. Four modules are built and
offline-validated here (`qcom_esoc`, `fx3_esoc_subsys_shim`,
`mhi_pci_generic` for `17cb:0306`, `mhi_dev_uci`), with **no change to
`Image`, no DTB change, and no rebuild of the working WiFi/audio cohort**.

---

## 1. What the live device actually shows

`../diag-20261207-1407/modem_detail.txt` and `modem_baseband.txt` (boot
`vendor-5.15-enforcing`, boot-27 kernel):

| Observation | Evidence |
|---|---|
| `ro.baseband=mdm`, `ro.boot.baseband=mdm` | `modem_baseband.txt:78-79` |
| Only PCI domain 0 exists: RC0 `1c00000.qcom,pcie` → `0000:01:00.0 [17cb:1101] driver=cnss_pci` (QCA6390 WiFi) | `modem_detail.txt:1-8` |
| The `mhi0`/`mhi0_DIAG`/`mhi0_IPCR`/`mhi0_LOOPBACK` devices hang **under RC0**, so they belong to the **WiFi** MHI instance, not the modem | `modem_detail.txt:229-232` |
| No `0002:` PCI domain, i.e. **RC2 has no endpoint** | `modem_detail.txt:2-8` |
| `lsmod` has `mhi`, `qrtr`, `qrtr_mhi`, `cnss2`, `pci_msm_drv`, `qcom_sysmon`, `qmi_helpers`, `qcom_ipc_logging` — and **no** `esoc`, no MHI PCI controller, no MHI UCI | `modem_detail.txt:9-177` |
| User space: `qcrild`, `qrtr-ns`, `pd-mapper`, `tftp_server`, `netmgrd`, `ipacm`, `imsqmidaemon`, `qti-modem-daemon-0/1` all running and idle | `modem_baseband.txt:86-105` |
| **`vendor.per_mgr` (`pm-service`) is absent** | not in `modem_baseband.txt` property/ps dumps; the boot-21 kmsg shows it exiting 255 in a restart loop |
| `libmdmdetect: Failed to open SSR root dir: No such file or directory` | `modem_detail.txt:287,292,298,305,329` |
| `error opening socinfo file:/sys/bus/esoc/devices/esoc0/esoc_name` | `modem_detail.txt:291,300,304,308` |
| No `/dev/esoc-0`, no `/dev/subsys_*`, no `/dev/mhi_0306_*`, no `/sys/bus/esoc` | `modem_detail.txt:314-317` is the capture command; the paths do not exist |

User space is therefore **healthy and waiting**: everything that could
translate "modem is up" into "SIM/data/voice" is running. What is missing is
the kernel object that powers the SDX55M and speaks MHI to it.

### 1.1 The kernel Image is identical from boot-21 through boot-28

All of `boot21`, `boot24`, `boot25`, `boot26`, `boot27`, `boot28` carry the same
42,023,424-byte kernel payload (SHA-256 prefix `6f1c834c…`). Earlier boot logs
are therefore valid evidence for boot-27 behaviour. In
`review-integrated-20261206/impl-cnss2fix2/run-20261206/boot21-5.15.kmsg`:

```
pci-msm 1c10000.qcom,pcie: RC2 ready driver=pci-msm boot_option=0x1 deferred=1
pci-msm 1c10000.qcom,pcie: RC2 has no ICC path; continuing with legacy MSM-bus-only contract
pci-msm 1c10000.qcom,pcie: RC2 using validated 12-cell legacy clock vector for 11 clocks
```

So **the PCIe root complex for the modem is probed, clocked and healthy**; it
is in deferred-enumeration mode and waits for the endpoint to assert WAKE#
(TLMM GPIO 87). The endpoint never appears because nothing powers the modem.

### 1.2 Stock 4.19 ground truth (same device, same hardware)

`stock-noise-baseline-20261203/dmesg-stock-150s.txt`:

```
[27.068] subsys-restart: __subsystem_get(): Changing subsys fw_name to esoc0
[27.164] pci_bus 0002:00: root bus resource [bus 00-ff]
[27.196] pci 0002:01:00.0: [17cb:0306] type 00 class 0xff0000
[27.197] pci 0002:01:00.0: 15.752 Gb/s available PCIe bandwidth (8 GT/s x2)
```

The chain is: `pm-service` opens `/dev/subsys_esoc0` → `subsystem_get()` →
ESOC powers the modem → SDX55 asserts WAKE# → `pci-msm` enumerates RC2 →
`17cb:0306` appears → MHI loads `sdx55m/sbl1.mbn` over BHI → SBL exposes SAHARA
→ `mdm_helper`/`ks` push EFS images → modem enters mission mode → QRTR/Sysmon
SSCTL → RIL.

Every link in that chain after "PCIe RC2" is missing on 5.15.

---

## 2. Gap analysis, layer by layer

### 2.1 ESOC (the control link that powers the modem) — **was missing, fixed here**

| | |
|---|---|
| 4.19 / stock | `CONFIG_ESOC=y`, `CONFIG_ESOC_MDM_4X=y`; `/dev/esoc-0`, `/sys/bus/esoc`, `/sys/bus/msm_subsys`, `/dev/subsys_esoc0` |
| 5.15 Image | `CONFIG_QCOM_ESOC` unset; no `drivers/esoc` in the GKI tree |
| DT | present and correct: `/soc/qcom,mdm0` with `compatible = "qcom,ext-sdx55m"`, AP2MDM status/errfatal on TLMM 56/57, MDM2AP status/errfatal on TLMM 1/3, `qcom,mdm-link-info = "0306_02.01.00"`, PMX55 warm-reset PON node |

`qcom_esoc.ko` (built here) binds that DT node, registers `remoteproc esoc0`
(`auto_boot=false`) and exposes the **4.19-identical ioctl ABI**
(`include/uapi/linux/esoc_ctrl.h` is byte-identical to 4.19 apart from SPDX
comments). `fx3_esoc_subsys_shim.ko` adds the 4.19 SSR ABI that stock
`libmdmdetect.so` and `pm-service` require:

* bus `msm_subsys` with `subsys0/name = "esoc0"`, parented to
  `soc:qcom,mdm0` so the existing `vendor_sysfs_ssr` genfscon matches
  (`vendor_file_contexts.boot27:1346`),
* `class subsys` + `/dev/subsys_esoc0` (`vendor_ssr_device`,
  `vendor_file_contexts.boot27:895`),
* `open()` = `rproc_boot(esoc0)`, `release()` = `rproc_shutdown()`.

The two safety patches from the A1 audit are included and are **mandatory**
(`patches/0001-fx3-a1-qcom_esoc-safety.patch`): the 5.15 msm ESOC calls
`panic()` on any MDM err-fatal (`esoc_bus.c`, `recovery_disabled = true`) and
`BOOT_FAIL_ACTION_DEF` is `PANIC`. On a bring-up device where the modem will
fail its first boots by design, both are now `NOP` unless `allow_panic=Y`.
The module also unregisters its GPIO IRQs on `rmmod` so an SDX edge cannot jump
into freed text (`PANIC_ON_OOPS=y`).

### 2.2 PCIe RC2 — **not a gap**

RC2 (`1c10000.qcom,pcie`) probes with the 5.15 `pci_msm_drv.ko`, its 11 clocks
and 2 resets are already remapped to `qcom,gcc-sm8250` IDs, the MSI parent is
`qcom,pcie2_msi@17a10040`, and I/O is constrained to SID base `0x1d00`. The
only reason no endpoint exists is §2.1. **No change required.**

Contrast with the msm-kernel MHI controller (§2.3): that one needs
`interconnects`/`qcom,mhi-bus-bw-cfg` on `qcom,mhi@0` and fails `-ENOENT`
without a DTB overlay. The chosen design (upstream MHI PCI controller) does
**not** parse interconnect votes, so **the DTB is unchanged**.

### 2.3 MHI — the real architectural problem, and the decision taken

The deployed `mhi.ko` is the **upstream/GKI** MHI host (31 exports; e.g.
`mhi_prepare_for_transfer` CRC `0x3c7578dd`) built from
`.kernel-sources/e5-src`. The 5.15 Qualcomm MHI stack
(`oneplus11_a16/.../msm-kernel/drivers/bus/mhi`) is a **different ABI**: it
adds `mhi_misc` (BHIE, BW-scale, timesync, SFR), changes
`mhi_prepare_for_transfer()` to `(dev, flags)`, and shifts
`struct mhi_controller`, `struct mhi_device` and `struct mhi_link_info`.

I built the msm MHI host out of tree to measure the delta
(`work/mhi-cohort/`, log-free but reproducible): **all 31 exported symbols get
a new CRC** and **29 symbols are added**:

```
mhi_prepare_for_transfer   new=0xeedd0bb6  deployed=0x3c7578dd
mhi_queue_skb              new=0x18d7f4a1  deployed=0xb1722e90
mhi_register_controller    new=0xeafc5869  deployed=0x86412e7d
...
31/31 changed; +mhi_controller_set_privdata, +mhi_bdf_to_controller, ...
```

The deployed cohort is **not uniform**. `cnss2.ko` and `qrtr_mhi.ko` are
upstream-ABI — verified from their own import CRCs: `cnss2` imports
`mhi_register_controller 0x86412e7d`, `mhi_prepare_for_power_up 0x0eb9997f`;
`qrtr_mhi` imports `mhi_prepare_for_transfer 0x3c7578dd` (the 1-argument
prototype). But `q6_dlkm.ko` was built against an **msm** `mhi.h` and is
already running mismatched:

| symbol | deployed `mhi.ko` export | `q6_dlkm.ko` import |
|---|---|---|
| `__mhi_driver_register` | `0x818a869f` | `0xdf676903` |
| `mhi_driver_unregister` | `0x818b67a4` | `0x96500622` |
| `mhi_device_get_sync` | `0xb9016cf7` | `0x7639d9fe` |
| `mhi_device_put` | `0xdcb032e7` | `0x3374a94a` |

It survives only because its voice-MHI code passes the `struct mhi_device *`
through and never dereferences it. That is luck, not ABI compatibility.

Replacing `mhi.ko` with the msm host would therefore require rebuilding
`cnss2`, `qca_cld3_wlan`, `qrtr_mhi` **and `q6_dlkm`** (audio), i.e.
re-validating the two subsystems that currently work.

**And it would fail silently.** The running kernel contains an explicit
modversion bypass (`e5-src/kernel/module.c` `check_version()`:
`/* fx3: bypass all module version/crc checks */ return 1;`), and the boot
cmdline only enforces the `5.15.` series magic (`fx3.mod_strict_abi=1`). A
stale 5.15 module with wrong CRCs **loads** and then dereferences a different
`struct mhi_device` layout. That is a memory-corruption path, not a clean
`-ENOEXEC`.

**Decision: keep the deployed upstream `mhi.ko` and add an upstream-ABI
controller + UCI.** This is possible because the GKI source already knows the
SDX55:

* `e5-src/drivers/bus/mhi/host/pci_generic.c` has
  `{ PCI_DEVICE(0x17cb, 0x0306) }` → `mhi_qcom_sdx55_info`
  (`.fw = "qcom/sdx55m/sbl1.mbn"`), and
* `mhi_fw_load_handler()` in `boot.c` downloads `fw_image` over BHI when the
  device is in PBL/EDL and then waits for SBL/mission mode — the exact
  flashless-SDX55 flow.

Two gaps remained, both closed here:

1. The upstream `17cb:0306` entry uses a **generic 12-channel table** with no
   SAHARA channel, so `mdm_helper` could never open a SAHARA pipe. The boot-27
   DTB still carries the stock 4.19 `mhi_channels`/`mhi_events` nodes; they are
   the authoritative oracle. `tools/generate_sdx55m_mhi_tables.py` converts
   them into C (45 channels, 17 event rings) and
   `tools/patch_upstream_pci_generic.py` splices them plus the on-device
   firmware paths into a copy of `pci_generic.c`.
2. The firmware name must be `sdx55m/sbl1.mbn` (the device has
   `/vendor/firmware_mnt/image/sdx55m/sbl1.mbn`), not `qcom/sdx55m/sbl1.mbn`.
   `firmware_class.path` on this device is the multi-path qcom variant, so a
   relative name resolves through it.

MSI robustness: the upstream controller asks for `1 + num_events` vectors but
**falls back to a single shared MSI** and clears the per-ring IRQs when the
platform grants fewer (`pci_generic.c:642-660`). The msm controller's
"≥10 vectors" risk does not apply.

### 2.4 MHI UCI — the SAHARA/EFS pipes — **was missing, built here**

`libmdmimgload.so` drives the modem's flashless boot through
`/dev/mhi_0306_02.01.00_pipe_2` (SAHARA) and `_pipe_10` (EFS sync, `ks`), and
`mdm_helper` uses the same nodes. Node naming is a 4.19 contract produced by
the msm `misc.c`: `mhi_<devid>_<domain>.<bus>.<slot>_pipe_<chan>`. The upstream
core names the controller `mhiN`, so `mhi_dev_uci` computes the 4.19 name from
the PCI endpoint itself. The msm `mhi_uci.c` needs only three adjustments for
the upstream client ABI (1-arg `mhi_prepare_for_transfer`, no
`mhi_device_ioctl`/`tiocm`/`MHI_CB_DTR_SIGNAL`, node naming) — see
`patches/0003-mhi-uci-upstream-abi.patch`.

### 2.5 QRTR over MHI — present, one conditional detail

`qrtr_mhi.ko` is already loaded and upstream-ABI; it binds the `IPCR` channel,
which the new table provides (20/21). It looks for a
`compatible = "qcom,qrtr-mhi"` node to read `qcom,dev-id`/`qcom,net-id`; the
FX3 DTB has none, so the endpoint registers with `QRTR_EP_NET_ID_AUTO` instead
of the stock **net id 3**. QMI service discovery goes through `qrtr-ns`, so
this normally still works, but if RIL cannot reach the modem after SSCTL comes
up, the fix is a three-property DT node (fragment provided in
`patches/0004-qrtr-mhi-net-id.dtso.txt`) or a one-line default in a rebuilt
`qrtr_mhi.ko`. **No action taken now** — it is not on the critical path for
`gsm.version.baseband`.

### 2.6 IPA / rmnet — not required for baseband; not built

`CONFIG_IPA3`, `CONFIG_RMNET`, `CONFIG_QCOM_QMI_RMNET` are unset in the Image
and no IPA/rmnet module is loaded; `ipacm`/`netmgrd` run idle. `qcom,ipa@1e00000`
is in the DT but has no driver, which is harmless. Data/IMS (Milestone B) needs
`mhi_dev_netdev`, datarmnet (`rmnet_core`, `rmnet_ctl`, shs/perf) and optionally
IPA v4.5 (the sources exist under
`oneplus11_a16/vendor/qcom/opensource/{datarmnet,datarmnet-ext,dataipa}` but
were **not** ported here). Nothing in Milestone A depends on them.

### 2.7 User space / SELinux — already compatible

Existing stock policy already labels everything this package creates:

| Path | Label | Source |
|---|---|---|
| `/dev/esoc.*` | `vendor_esoc_device` | `vendor_file_contexts.boot27:804` |
| `/dev/mhi_.*` | `vendor_mhi_device` (and `_pipe_4` → `vendor_mhi_diag_device`) | `:805-806` |
| `/dev/subsys_.*` | `vendor_ssr_device` | `:895` |
| `/sys/devices/platform/soc/soc:qcom,mdm0/subsys[0-9]+/name` | `vendor_sysfs_ssr` | `:1346` |
| `/sys/devices/platform/soc/soc:qcom,mdm0/subsys[0-9]+/restart_level` | `vendor_sysfs_ssr_toggle` | `:1347` |
| `/dev/block/.../by-name/mdm1m9kefs{1,2,3}`, `mdmddr` | `vendor_efs_boot_dev` | `:1174-1177` |

No policy change is required. What *is* required is that the new `.ko` files
live in `/vendor/lib/modules/5.15/` and are loaded by `vendor_modprobe`
(`u:r:vendor_modprobe:s0`) per `fx3_device_analysis/MODULE_LAYOUT.md` — the
retired `/data/local/tmp/fx3mods` + `kernel`-domain loader cannot work under
Enforcing.

### 2.8 Kernel config / vmlinux — no change required

`MHI_BUS`, `MHI_BUS_PCI_GENERIC`, `MHI_UCI`, `QRTR`, `QRTR_MHI`, `RMNET`,
`IPA3`, `QCOM_ESOC` are all unset in the boot-27 `.config`, yet `mhi`, `qrtr`,
`qrtr_mhi`, `qcom_sysmon`, `qmi_helpers`, `qcom_ipc_logging` are all loaded as
external `.ko`. That is the established pattern for this port: everything the
modem needs is a module, and the `Image` already exports every symbol used
(the A1 audit verified 0 missing imports; this package re-verified it for all
four modules).

---

## 3. What was built and verified (offline)

`out/` (all with exact vermagic, `__cfi_check`, `module_layout 0x0222dd63`,
**0 unresolved symbols, 0 CRC mismatches**):

| Module | Size | Depends | Role | Deployable now |
|---|---|---|---|---|
| `qcom_esoc.ko` | 2,358,536 | `qcom_ipc_logging,qcom_sysmon` | ESOC bus + `esoc-mdm-4x`/`pon`/`drv`, `remoteproc esoc0`, `/dev/esoc-0` | **yes** |
| `fx3_esoc_subsys_shim.ko` | 304,624 | — | 4.19 SSR ABI: `/sys/bus/msm_subsys/devices/subsys0/name`, `/dev/subsys_esoc0` | **yes** |
| `mhi_pci_generic.ko` | 428,808 | `mhi` | MHI PCI controller for `17cb:0306` with the SDX55M tables + `sdx55m/sbl1.mbn` | **yes** |
| `mhi_dev_uci.ko` | 405,072 | `mhi` | SAHARA/EFS/DIAG/QMI/TF/DCI/DUN pipes as `/dev/mhi_0306_02.01.00_pipe_N` | **yes** |

Validator output (`logs/modvalidation.txt`, `tools/validate_fix_modules.py`):

```
fx3_esoc_subsys_shim.ko: ok=37  mism=0 miss=0 cfi_check=yes cfi_jt=15 module_layout=0x0222dd63 vermagic=ok PASS
mhi_dev_uci.ko:          ok=52  mism=0 miss=0 cfi_check=yes cfi_jt=15 module_layout=0x0222dd63 vermagic=ok PASS
mhi_pci_generic.ko:      ok=64  mism=0 miss=0 cfi_check=yes cfi_jt=26 module_layout=0x0222dd63 vermagic=ok PASS
qcom_esoc.ko:            ok=137 mism=0 miss=0 cfi_check=yes cfi_jt=68 module_layout=0x0222dd63 vermagic=ok PASS
RESULT: PASS
```

Notes on the two ported modules:

* `mhi_pci_generic.ko` has **zero new ABI surface**: it is built from the same
  `e5-src` tree and include set as the deployed `mhi.ko`, so its imports match
  the loaded provider exactly (modpost reported no CRC disagreement). It only
  *adds* a channel table and the SDX55M device data. `strings` shows the modalias
  `alias=pci:v000017CBd00000306…`, the controller name `fx3-sdx55m` and the
  firmware name `sdx55m/sbl1.mbn`.
* Two symbols used by upstream `pci_generic.c` are trimmed out of this
  `vmlinux` (`CONFIG_TRIM_UNUSED_KSYMS`): `pci_try_reset_function`,
  `pci_pme_capable`. The patch uses the exported `pci_reset_function()` and
  the identical inline `pdev->pme_support & (1 << PCI_D3hot)` test, so the
  module has no unresolved import.
* `mhi_dev_uci.ko` imports only `vmlinux` + the deployed `mhi` and
  `qcom_ipc_logging` exports (52/52 matched).

### 3.1 Reproduce

```sh
cd /home/bruce/kernel_build/fx3_device_analysis/bringup-20261207/modem-fix
./build-all.sh            # rebuilds all four .ko, validates, regenerates SHA256SUMS
sha256sum -c SHA256SUMS   # must be all OK
```

Inputs are hash-pinned in `logs/inputs.sha256`; toolchain identity in
`logs/compiler-version.txt`.

### 3.2 The SDX55M MHI table (generated, not hand-written)

`work/mhi0.dts` is the `qcom,mhi@0` subtree extracted from
`boot-integrated-27-enforcing.img`; `work/sdx55m-tables.c` is the generated C.
Counts: **45 channels, 17 event rings**, matching the 4.19 DT exactly
(SBL: SAHARA 2/3, BL 25; AMSS control: LOOPBACK, DIAG, QDSS, EFS, QMI0/1,
IP_CTRL, IPCR, TF 22/23, DCI, DUN; data: IP_HW0 100/101, IP_HW_ADPL 102,
IP_HW_QDSS 103, IP_HW0_RSC 104, IP_HW_MHIP_0/1 105-108, RMNET_CTL 109/110;
satellite: ADSP_0..3, SLPI_0..3, AUDIO_VOICE_0 80).

One mapping is a judgement call and is flagged in the generator header: DT
`mhi,chan-dir = <0>` (the eight ADSP/SLPI channels and AUDIO_VOICE_0) is
normalised to `DMA_FROM_DEVICE`; everything else is taken verbatim. Those
channels are voice/satellite only and are not touched by Milestone A; if
voice is ever brought up, verify them against the 4.19 driver.

### 3.3 What was deliberately **not** shipped

The msm-kernel MHI cohort (`mhi.ko` replacement from msm source,
`mhi_cntrl_qcom.ko`, `mhi_dev_uci.ko` msm ABI, `qrtr-mhi.ko` msm ABI) **was
built successfully** in `work/mhi-cohort/`, `work/cohort-mhi-cntrl/`,
`work/cohort-mhi-uci/`, `work/cohort-qrtr-mhi/` (including a compiled
`0x0306` table patch) and then **rejected**, because it changes 31/31 MHI
export CRCs and would require rebuilding `cnss2`, `qca_cld3_wlan`, `qrtr_mhi`
and `q6_dlkm`, with the modversion bypass turning any omission into silent
memory corruption. It is kept as evidence and as the fallback design if the
upstream controller ever fails on this hardware.

---

## 4. Remaining blockers / open items

| # | Item | Impact | Workaround / next step |
|---|---|---|---|
| 1 | **`pm-service` with only `subsys0`** | `vendor.per_mgr` may keep exiting 255 even when `/dev/subsys_esoc0` exists | test path votes manually (§5 step P4); if it still exits, trace it and add read-only `subsysN` entries for adsp/cdsp/slpi in the shim |
| 2 | QRTR net-id 3 | RIL might not find the modem endpoint if clients hardcode node 3 | DT node from `patches/0004-qrtr-mhi-net-id.dtso.txt`, or rebuild `qrtr_mhi` with a `0x0306 → 3` default |
| 3 | Firmware path | `sdx55m/sbl1.mbn` must be reachable through `firmware_class.path` | pre-check P0; set the parameter explicitly if needed |
| 4 | WAKE# delivery (GPIO 87 → PDC) | no enumeration if the edge is not delivered | manual `echo 1 > /sys/bus/platform/devices/1c10000.qcom,pcie/enumerate` |
| 5 | MSI vectors | RC2 may grant fewer than 18 vectors | driver degrades to one shared MSI automatically; only a WARN appears |
| 6 | Data / IMS | no rmnet, rmnet_ctl, netdev, IPA | Milestone B; sources exist but are unported |
| 7 | Modem PMIC warm reset (`qpnp_pon_modem_pwr_off`) | ESOC resolves it with `__symbol_get()`; if the deployed `20-qpnp-power-on.ko` does not export it, the SPMI warm reset is skipped | check `/proc/kallsyms` (P3); the module still loads |

No blocker requires a `vmlinux` change. None requires a DTB change for
Milestone A.

---

## 5. Exact live bring-up procedure for `7f95dee9` (not executed here)

Rules: one reviewed run per image, preserve first-run evidence, keep the
rollback image, stop at the first unexpected panic/oops. Two deployment
options, both per `MODULE_LAYOUT.md`:

**Option A (recommended, repeatable):** put the four modules in
`/home/bruce/coloros_port/build/portrom/images/vendor/lib/modules/5.15/`,
regenerate `modules.dep`, add a `fx3_modem_modules` service to the fx3 rc
(placed **after** `fx3_cnss_modules`, so `mhi.ko` and `qrtr_mhi` are up), then
`mk_erofs.sh vendor` and flash only the logical `vendor` partition via
`fastbootd`.

Suggested rc block:

```
service fx3_modem_modules /vendor/bin/vendor_modprobe.sh -d /vendor/lib/modules/5.15 qcom_esoc fx3_esoc_subsys_shim
    disabled
    oneshot
    seclabel u:r:vendor_modprobe:s0

service fx3_modem_mhi_modules /vendor/bin/vendor_modprobe.sh -d /vendor/lib/modules/5.15 mhi_pci_generic mhi_dev_uci
    disabled
    oneshot
    seclabel u:r:vendor_modprobe:s0

on post-fs
    exec_start fx3_modem_modules
    exec_start fx3_modem_mhi_modules
```

`mhi.ko` itself stays in the boot ramdisk (first stage) where it already is;
`modprobe` skips the dependency because the module is already loaded.

**Option B (single diagnostic boot, no new image):** push the four `.ko` to
`/data/local/tmp/mdm/` and `insmod` them from a root shell **before**
restarting `per_mgr`. This is only acceptable for a one-shot bring-up capture;
it is not the shipping path and it does not survive a reboot.

### P0 — pre-checks (read-only, all must pass)

```sh
adb shell su -c 'uname -r; cat /proc/version'
#   5.15.197-o-g5f6c469e916c-dirty ...
adb shell su -c 'getprop ro.baseband; getprop ro.boot.baseband'         # mdm / mdm
adb shell su -c 'lsmod | grep -E "^(mhi|qrtr|qrtr_mhi|qcom_sysmon|qmi_helpers|qcom_ipc_logging|pci_msm_drv) "'
adb shell su -c 'lsmod | grep -E "mhi_pci_generic|mhi_dev_uci|qcom_esoc" || echo clean'
adb shell su -c 'cat /sys/module/firmware_class/parameters/path'
#   must contain /vendor/firmware_mnt/image
adb shell su -c 'ls -l /vendor/firmware_mnt/image/sdx55m/sbl1.mbn /vendor/firmware_mnt/image/sdx55m/edl.mbn'
adb shell su -c 'ls -l /dev/block/bootdevice/by-name/mdm1m9kefs1 /dev/block/bootdevice/by-name/mdm1m9kefs2 \
                  /dev/block/bootdevice/by-name/mdm1m9kefs3 /dev/block/bootdevice/by-name/mdmddr'
adb shell su -c 'cat /proc/device-tree/soc/qcom,mdm0/compatible; echo; cat /proc/device-tree/soc/qcom,mdm0/qcom,mdm-link-info; echo'
#   qcom,ext-sdx55m / 0306_02.01.00
adb shell su -c 'ls /sys/bus/pci/devices; ls /sys/bus/esoc /sys/bus/msm_subsys 2>/dev/null || echo no-esoc-yet'
adb shell su -c 'ip -br addr show wlan0'                               # WiFi baseline
adb shell su -c 'dmesg -c >/dev/null'                                  # clean slate
```

Save the P0 output; it is the "before" half of the evidence.

### P1 — load ESOC and the SSR shim (cannot power the modem yet)

```sh
adb shell su -c 'insmod /data/local/tmp/mdm/qcom_esoc.ko allow_panic=0; echo rc=$?'
adb shell su -c 'insmod /data/local/tmp/mdm/fx3_esoc_subsys_shim.ko allow_boot=0; echo rc=$?'
adb shell su -c 'cat /sys/bus/esoc/devices/esoc0/esoc_name /sys/bus/esoc/devices/esoc0/esoc_link_info'
#   expect SDX55M 0306_02.01.00
adb shell su -c 'ls -lZ /dev/esoc-0 /dev/subsys_esoc0'
#   vendor_esoc_device, vendor_ssr_device
adb shell su -c 'cat /sys/bus/msm_subsys/devices/subsys0/name'
#   esoc0
adb shell su -c 'for r in /sys/class/remoteproc/*; do echo $r $(cat $r/name) $(cat $r/state); done'
#   one esoc0 offline
adb shell su -c 'dmesg | tail -30'
```

Fail-fast: if `esoc0` is missing, the DT binding did not match
(`qcom,ext-sdx55m`); if `/dev/subsys_esoc0` is mislabelled, SELinux will say so
in `dmesg | grep avc`.

### P2 — load MHI controller and UCI **before** powering on

```sh
adb shell su -c 'insmod /data/local/tmp/mdm/mhi_pci_generic.ko; echo rc=$?'
adb shell su -c 'insmod /data/local/tmp/mdm/mhi_dev_uci.ko; echo rc=$?'
adb shell su -c 'dmesg | tail -20'
```

Both must load with `rc=0`. No PCI device exists yet (the modem is off), so
nothing binds; that is expected.

### P3 — confirm the PMX55 warm-reset provider

```sh
adb shell su -c 'grep -w qpnp_pon_modem_pwr_off /proc/kallsyms || echo MISSING-PON-EXPORT'
```

If missing, the ESOC driver logs `qpnp_pon_modem_pwr_off unavailable; SPMI warm
reset skipped` and power-on proceeds without the PMX55 warm reset. Continue;
note it in the evidence.

### P4 — arm and power on

Keep `dmesg -w | grep -E "esoc|mdm|subsys|mhi|pci-msm|0002:01|17cb|rproc"` in a
second shell, then:

```sh
adb shell su -c 'echo 1 > /sys/module/fx3_esoc_subsys_shim/parameters/allow_boot'
adb shell su -c 'setprop ctl.restart vendor.per_mgr'
# or, independent of pm-service, hold a vote for 180 s:
adb shell su -c '(sleep 180 < /dev/subsys_esoc0) >/dev/null 2>&1 &'
```

Expected sequence (each line is the acceptance marker for the next step):

```
esoc-mdm: powering up esoc0
esoc-mdm: Warm reset done using SPMI            (or the "skipped" notice)
esoc-mdm: Setting AP2MDM_STATUS = 1
esoc-mdm: Queueing the request: ESOC_REQ_IMG
pci-msm 1c10000.qcom,pcie: ... link up / enumeration
pci 0002:01:00.0: [17cb:0306] type 00 class 0xff0000
mhi_pci_generic 0002:01:00.0: MHI PCI device found: fx3-sdx55m
mhi_pci_generic 0002:01:00.0: Requested to power on
mhi_pci_generic 0002:01:00.0: Wait for device to enter SBL or Mission mode
mhi_uci: ... pipe_2 ... /dev/mhi_0306_02.01.00_pipe_2
```

```sh
adb shell su -c 'ls -l /dev/mhi_*'
adb shell su -c 'cat /sys/bus/pci/devices/0002:01:00.0/{vendor,device,class}'
#   0x17cb 0x0306 0xff0000
adb shell su -c 'cat /sys/bus/esoc/devices/esoc0/esoc_link_info'      # 0306_02.01.00
```

If the link stays down ~10 s (WAKE# not delivered):

```sh
adb shell su -c 'echo 1 > /sys/bus/platform/devices/1c10000.qcom,pcie/enumerate; sleep 2'
adb shell su -c 'ls /sys/bus/pci/devices'
```

If MHI loads but the SBL does not advance, check
`dmesg | grep -i firmware` for `Error loading firmware` — that is the
`firmware_class.path`/file case (P0).

### P5 — let the modem boot

Once `/dev/mhi_0306_02.01.00_pipe_2` exists, stock `mdm_helper`/`ks` take over
(they are started by `ro.baseband=mdm`). Watch for:

```
mhi_uci: channel:SAHARA successfully probed
... SBL -> AMSS ...
qrtr_mhi: Qualcomm MHI QRTR driver probed
sysmon-qmi: esoc0's SSCTL service
```

Acceptance (Milestone A):

```sh
adb shell 'getprop gsm.version.baseband'          # non-empty
adb shell 'getprop gsm.sim.state; getprop gsm.operator.alpha'
adb shell 'service call iphonesubinfo 1'          # IMEI
adb shell 'logcat -d -b radio | grep -iE "qcril|qmi|ssctl" | tail -80'
```

### P6 — abort / kill switches at any point

```sh
adb shell su -c 'echo 0 > /sys/module/fx3_esoc_subsys_shim/parameters/allow_boot'
adb shell su -c 'pkill -f "sleep 180"'
adb shell su -c 'for r in /sys/class/remoteproc/*; do [ "$(cat $r/name)" = esoc0 ] && echo stop > $r/state; done'
```

`qcom_esoc.ko` no longer panics on err-fatal or boot failure (that is what
`allow_panic=0` means); a failed boot leaves `esoc0` in `RPROC_CRASHED` and
returns `-EIO` to the voter.

### P7 — evidence + regression

```sh
adb shell su -c 'dmesg > /data/local/tmp/mdm/dmesg-p5.txt'
adb shell su -c 'cat /sys/kernel/debug/ipc_logging/esoc-mdm/log_cont > /data/local/tmp/mdm/esoc-ipc.txt'
adb pull /data/local/tmp/mdm/dmesg-p5.txt
adb pull /data/local/tmp/mdm/esoc-ipc.txt
adb shell 'ip -br addr show wlan0; ping -c3 -W2 $(ip route | awk "/default/{print \$3;exit}")'
```

WiFi must still be up (this package does not touch `mhi.ko`, `cnss2` or
`qca_cld3_wlan`). If it is not, the boot used the wrong module set — stop.

### P8 — clean unload (optional)

```sh
adb shell su -c 'stop vendor.per_mgr; stop vendor.mdm_helper'
adb shell su -c 'rmmod mhi_dev_uci mhi_pci_generic fx3_esoc_subsys_shim qcom_esoc'
adb shell su -c 'start vendor.mdm_helper; start vendor.per_mgr'
```

`rmmod` returns `EBUSY` while `/dev/esoc-0`, `/dev/subsys_esoc0` or a vote is
still open — stop the holders first.

---

## 6. Rollback

Nothing here changes partitions other than `vendor` (Option A) or `/data`
(Option B). Rollback for Option A is the recorded boot-27 vendor image
`../enforcing-full/rollback/vendor-boot27.img`
(SHA-256 `86c38b44609939ceaaad6ab44e0ee44521003213929bd3dc0355fdefd801b5e1`);
flash only the logical `vendor` partition. Option B is `rmmod` + reboot.

---

## 7. Files in this package

```
MODEM_FIX_REPORT.md          this document
SHA256SUMS                   sha256sum -c verified
build-all.sh                 one-shot rebuild + validate + rehash
out/qcom_esoc.ko             ESOC + esoc-mdm-4x/pon/drv, safety-patched
out/fx3_esoc_subsys_shim.ko  4.19 SSR ABI shim
out/mhi_pci_generic.ko       upstream-ABI MHI PCI controller, 17cb:0306 + SDX55M tables
out/mhi_dev_uci.ko           upstream-ABI SAHARA/EFS/DIAG/QMI pipes
patches/0001-fx3-a1-qcom_esoc-safety.patch
patches/0002-mhi-pci-generic-sdx55m-0306.patch
patches/0003-mhi-uci-upstream-abi.patch
patches/0004-qrtr-mhi-net-id.dtso.txt      optional QRTR net-id node (not required for A)
src/                         qcom_esoc sources, shim source, build.sh, validator
tools/                       table generator, patch appliers, module validator
work/mhi0.dts                qcom,mhi@0 subtree of the boot-27 DTB (input)
work/sdx55m-tables.c         generated 45-channel / 17-ring C tables
work/boot27.dts / mhi0.dts   decompiled boot-27 device tree (evidence)
work/mhi-cohort/ …           rejected msm-MHI-cohort build (evidence, not shipped)
logs/                        build logs, modvalidation.txt, compiler + input hashes
```

### 7.1 Provenance

* Kernel source: `/home/bruce/kernel_build/.kernel-sources/e5-src`
* Build output: `/home/bruce/kernel_build/.kernel-sources/e5d9-v8-kernel-out`
* Clang: `clang-r450784e` (14.0.7), `LLVM=1 LLVM_IAS=1 ARCH=arm64`
* Provider export sets: `bringup-20261207/all-exports.symvers`,
  `e5d9-v8-kernel-out/{vmlinux,Module}.symvers`,
  `review-wifi-20261205/wifi-8/work/pci-msm/Module.symvers`
* ESOC/ssr source baseline: msm-kernel `8b939bbf6d3011c609584555ff690bd1f53af696`
* Boot-27 image: `enforcing-fix/boot-integrated-27-enforcing.img`,
  SHA-256 `5068085ca161e21550077a8543cfab6aca0424485df492491b868ba6680f984e`
