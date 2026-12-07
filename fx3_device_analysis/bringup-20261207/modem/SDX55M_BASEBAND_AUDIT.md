# SDX55M "Baseband Unknown" — Feasibility & Porting Audit (Find X3 PEDM00 / SM8250 / 5.15.197)

Date: 2026-12-07. Read-only audit. No device access, no source/DT edits, no builds.
Scope: why the 5.15 port shows 基带未知 and what is needed to boot the external
SDX55M over PCIe2 + MHI + QRTR (Milestone A) and then data/voice (Milestone B).

## 0. Executive summary

* **Root cause.** The running 5.15 kernel has none of the external-modem stack loaded:
  no ESOC (`/dev/esoc-0`, `/sys/bus/esoc`), no QCOM MHI controller for PCIe2, no
  MHI UCI pipes, and no SSR char-dev ABI (`/dev/subsys_esoc0`,
  `/sys/bus/msm_subsys`). `vendor.per_mgr` (`/vendor/bin/pm-service`) exits 255 on
  every 5.15 boot, so nothing ever powers the modem. RC2 (`1c10000.qcom,pcie`) does
  probe in `00-pci-msm-drv.ko` with deferred enumeration (`boot_option=0x1`), but no
  endpoint ever appears because the modem is never powered.
* **Feasible without changing `Image`.** Every Image-level symbol the needed
  msm-kernel 5.15 sources call is exported in the trimmed `vmlinux.symvers`
  (`rproc_*`, legacy `gpio_*`, `__kfifo_*`, `__register_chrdev`, `of_icc_get`,
  `icc_set_bw`, `pci_*`, `request_firmware*`, `dma_*`). Module-level providers that
  are already loaded cover the rest: `qcom_sysmon`, `qmi_helpers`, `qrtr`,
  `qcom_ipc_logging`, `msm_pcie_*` from `00-pci-msm-drv`, and
  `qpnp_pon_modem_pwr_off` from `20-qpnp-power-on`. Section 3 has the detail.
* **The ESOC/MHI-QCOM sources exist in the 5.15 reference tree.**
  `oneplus11_a16/.../msm-kernel/drivers/remoteproc/esoc*.c` is ESOC ported to
  remoteproc, with `qcom,ext-sdx55m` support.
  `drivers/bus/mhi/{host,controllers,devices}` holds the QCOM MHI host with
  `misc.c`, `mhi_qcom.c`/`mhi_arch_qcom.c`, `mhi_uci.c`, `mhi_netdev.c` and
  `mhi_satellite.c`. `net/qrtr/mhi.c` is the matching qrtr-mhi.
* **Four hard blockers.**
  1. **MHI ABI split.** The deployed `mhi.ko` is the upstream GKI host from
     `e5-src`, without `MHI_BUS_MISC`. The QCOM controller needs the msm-kernel host,
     whose `include/linux/mhi.h` changes the layout of `struct mhi_controller` and
     `struct mhi_device` and the signature of `mhi_prepare_for_transfer()`. That host
     is incompatible with the deployed WiFi cohort (`60-cnss2.ko`, `10-qrtr-mhi.ko`)
     and with `q6_dlkm.ko`. They must be rebuilt as one cohort. **This touches the
     working WiFi.**
  2. **No SDX55 (0x0306) entry in the 5.15 `mhi_qcom.c`.** It only has 0x0308,
     0x0309, 0x0111, 0x0116 and debug. A `mhi_pci_dev_info` and a
     channel/event table must be added, ported from the 4.19 DT `mhi_channels` and
     `mhi_events`.
  3. **Stock userspace expects the 4.19 SSR ABI.** `libmdmdetect.so` reads
     `/sys/bus/msm_subsys/devices/*/name` and opens `/dev/subsys_%s`. The 5.15 ESOC
     registers a remoteproc (`esoc0`, `auto_boot=false`) and nothing creates either
     path. A small shim module is needed: `msm_subsys` bus + `subsysN/name=esoc0`
     + `/dev/subsys_esoc0`, where open calls `rproc_boot` and release calls
     `rproc_shutdown`.
  4. **The 5.15 ESOC panics by design.**
     * `esoc_bus.c:215` sets `recovery_disabled = true`, so
       `esoc_clink_request_ssr()` calls `panic()` on any MDM err-fatal.
     * `BOOT_FAIL_ACTION_DEF = BOOT_FAIL_ACTION_PANIC` (`esoc-mdm-drv.c:18`).
     * On a bring-up device, both must be patched to NOP / no panic.
* **DT is close to correct.**
  * The `/soc/qcom,mdm0` GPIOs and pinctrl are complete.
  * `qcom,pcie@1c10000` clocks and resets have already been rewritten to
    `qcom,gcc-sm8250` IDs (all 11 clocks and 2 resets verified below).
  * One addition is needed, on `/soc/qcom,pcie@1c10000/pcie2_rp/qcom,mhi@0`:
    `interconnect-names`, `interconnects` (aggre1_noc MASTER_PCIE_2 → mc_virt
    SLAVE_EBI1) and `qcom,mhi-bus-bw-cfg`. Without them, `mhi_arch_pcie_init()`
    returns `-ENOENT`.

## 1. Evidence base

| Item | Source |
|---|---|
| Running DT | `review-integrated-20261206/impl-wifi18/work/final-effective.dts` (boot-18, WiFi native) |
| Kernel | `.kernel-sources/e5-src` = android13-5.15 GKI common (no `drivers/esoc`, upstream `drivers/bus/mhi/host` only) |
| Config | `out-ksu/.config`: `CONFIG_MHI_BUS` not set in Image, `CONFIG_QRTR` not set, `CONFIG_RMNET` not set, `CONFIG_PCIE_QCOM=y` (upstream, unused for kona), `CONFIG_REMOTEPROC=y`, `CONFIG_REMOTEPROC_CDEV=y`, `CONFIG_CFI_CLANG=y` (not permissive), `CONFIG_LTO_CLANG_THIN=y`, `CONFIG_TRIM_UNUSED_KSYMS=y`, `CONFIG_MODVERSIONS=y` (source has a modversion check bypass; missing symbols still fail) |
| Stock 4.19 modem boot (ground truth) | `stock-noise-baseline-20261203/dmesg-stock-150s.txt` lines 5376–5577 |
| 5.15 boot showing per_mgr failure | `review-integrated-20261206/impl-cnss2fix2/run-20261206/boot21-5.15.kmsg` lines 5502–6763, 9517–9596 |
| Stock vendor userspace | `/tmp/e5d9-v7-pedm.GFB6G7/vendor-tree/vendor/{bin/mdm_helper,bin/ks,bin/pm-service,lib64/libmdmdetect.so,lib64/libmdmimgload.so,etc/init/hw/init.target.rc,bin/init.mdm.sh}` (strings only) |
| SELinux file contexts | `android-firststage-inputs-20261130/vendor/etc/selinux/vendor_file_contexts` |
| 4.19 config | `android_kernel_oneplus_sm8250/arch/arm64/configs/vendor/kona-perf_defconfig` (ESOC*, MHI_QCOM/UCI/NETDEV/SATELLITE, QRTR_MHI, IPA3, RMNET_IPA3, IPA3_MHI_PRIME_MANAGER, RMNET, QCOM_QMI_RMNET, RMNET_CTL, MSM_SUBSYSTEM_RESTART) |

### 1.1 Stock 4.19 modem bring-up sequence (what we must reproduce)

```
27.068 Binder:1864 (pm-service) subsys-restart: __subsystem_get(): ... esoc0   <- /dev/subsys_esoc0 open
27.130 msm_pcie_enable: RC2 PERST assert/release, PHY ready, link trained     <- WAKE#-triggered enumerate
27.196 pci 0002:01:00.0: [17cb:0306]  (Gen3 x2)
27.242 mhi 0002:01:00.0: sdx55m/sbl1.mbn  (found /vendor/firmware_mnt/image/sdx55m/sbl1.mbn)  <- BHI
       ... SBL -> SAHARA via /dev/mhi_0306_02.01.00_pipe_2 (ks: mdm1m9kefs1..3, mdmddr) ...
29.531 RC2 link retrain (AMSS)
29.618 rmnet_mhi%d netdev probe (IP_HW0)
29.720 sysmon-qmi: ... esoc0's SSCTL service                                  <- QRTR over MHI up
31.281 cnss-daemon: ro.baseband : [mdm]
```

The enumeration is **not** done by mdm_helper. `pci-msm.c` `handle_wake_irq()` →
`handle_wake_func()` → `msm_pcie_enumerate()` runs when the endpoint asserts WAKE#
(GPIO87). `boot_option=0x1` = NO_PROBE_ENUMERATION only; WAKE enumeration stays
enabled. The same code is in the 5.15 port
(`review-wifi-20261205/wifi-8/work/pci-msm/.../pci-msm.c:6185-6215,6713-6735`).
A manual fallback exists: `echo 1 > /sys/bus/platform/devices/1c10000.qcom,pcie/enumerate`
(`DEVICE_ATTR_WO(enumerate)`, port line 2396–2408).

### 1.2 Current 5.15 state (boot21 kmsg)

* `pci-msm 1c10000.qcom,pcie: ... RC2 ready driver=pci-msm boot_option=0x1 deferred=1`.
  The RC2 host is healthy and enumeration is deferred.
* `init: Service 'vendor.per_mgr' (pid 1134) exited with status 255`, restarted
  repeatedly.
* `vendor.mdm_launcher` starts `vendor.mdm_helper` because `ro.baseband=mdm`.
  mdm_helper then finds no ESOC (`"ESOC framework not detected"` path in the
  binary).
* `qcom,qpnp-power-on ... pmxprairie@8:qcom,power-on@800: PMIC@SID8 Power-on reason ...`.
  The PMX55 modem PMIC PON (`qcom,modem-reset`) is bound, so the SDX55 warm reset
  path through `qpnp_pon_modem_pwr_off()` has a live device.
* `oplus_mdmrst` is loaded (`/dev/mdmreason` provider).

## 2. Hardware & DT topology (final-effective.dts)

PCIe topology: **RC0 `qcom,pcie@1c00000` = QCA6390 WiFi (working)**, RC1
`qcom,pcie@1c08000` = wil6210 (unused), **RC2 `qcom,pcie@1c10000` = SDX55M**.

### 2.1 `/soc/qcom,mdm0` (line 19347, phandle 0x60)

| Property | Value | Note |
|---|---|---|
| compatible | `qcom,ext-sdx55m` | matches 5.15 `esoc-mdm-4x.c:1277` → `sdx55m_ops` |
| `qcom,ap2mdm-status-gpio` | TLMM **56** | required |
| `qcom,ap2mdm-errfatal-gpio` | TLMM **57** | required |
| `qcom,mdm2ap-errfatal-gpio` | TLMM **1** | required; IRQ via `gpio_to_irq()` (`esoc-mdm-4x.c:638`) |
| `qcom,mdm2ap-status-gpio` | TLMM **3** | required; IRQ via `gpio_to_irq()` (`:655`) |
| pblrdy / soft-reset GPIO | absent | correct for SDX55: soft reset = SPMI warm reset of PMX55 (`esoc-mdm-pon.c:69-82`); no PBLRDY → `ESOC_REQ_IMG` queued to mdm_helper |
| pinctrl | `mdm_active` = <0x61 ap2mdm_active gpio56/57 ds16> <0x62 mdm2ap_active gpio1/3>; `mdm_suspend` = <0x63> <0x64> | names match 5.15 `mdm_pinctrl_init()` (`:715,720`) |
| `qcom,mdm-link-info` | `"0306_02.01.00"` | must match the MHI UCI node names `/dev/mhi_0306_02.01.00_pipe_N` |
| `qcom,ssctl-instance-id` | 0x10 | sysmon SSCTL instance for `esoc0` |
| `qcom,sysmon-id` 0x14, `qcom,esoc-skip-restart-for-mdm-crash`, `qcom,support-shutdown`, `qcom,sfr-query`, `qcom,pil-force-shutdown` | | parsed or ignored by the 5.15 driver; harmless |
| `interrupt-map` (self as parent → TLMM 1/3) | 4.19-style | unused by 5.15 (it uses `gpio_to_irq`); harmless |

GPIOs 1, 3, 56, 57, 85, 86 and 87 are outside the TLMM reserved ranges
`[28..31, 40..43]` that previous bring-up validated.

PMX55 PON: `/soc/.../qcom,pmxprairie@8/qcom,power-on@800` with `qcom,modem-reset`.
It is bound on 5.15.

### 2.2 `/soc/qcom,pcie@1c10000` (RC2, line 32962, phandle 0x172)

* `cell-index=2`, `linux,pci-domain=2`, `compatible="qcom,pci-msm"`, `device_type="pci"`,
  `bus-range=<0 1>`. The last two were added by the wifi17 overlay.
* `qcom,boot-option=<1>`, `perst-gpio`=TLMM 85, `wake-gpio`=TLMM 87, pinctrl
  `default` = clkreq GPIO86 (`pci_e2`), perst GPIO85, wake GPIO87.
* Supplies: `gdsc-vdd` = `pcie_2_gdsc` (0x177, GCC GDSC); `vreg-0p9` = pm8150_l5
  (0x7b, 880 mV); `vreg-1p8` = pm8150_l9 (0x7c, 1.2 V); `vreg-cx` = pm8150_s3_level
  (0x66). `vreg-3p3` is absent (stock used a dummy too).
* `msi-parent` = `qcom,pcie2_msi@17a10040` (0x173, SPIs 0x340–0x35f, 32 vectors,
  separate from RC0).
* `iommu-map = <0x0 &apps_smmu 0x1d00 1>, <0x100 &apps_smmu 0x1d01 1>`. Apps SMMU
  is `qcom,qsmmu-v500` (0x47). `qcom,smmu-sid-base=0x1d00`.
* `reg-names = parf, phy, dm_core, elbi, iatu, conf`. There is no `mhi`/`tcsr`/`rumi`
  resource; stock 4.19 logged the same "not found" messages, so this is benign.
* `qcom,msm-bus,*` (4.19). There are no `interconnects` on RC2. The port continues
  with "legacy MSM-bus-only contract", as it already does for RC0.

**Clock-ID check (4.19 → 5.15).** The node points at `qcom,gcc@100000`
(`compatible = "qcom,gcc-sm8250"`, phandle 0x16). IDs were checked against
`e5-src/include/dt-bindings/clock/qcom,gcc-sm8250.h`:

| clock-names | cell | 5.15 ID name | OK |
|---|---|---|---|
| pcie_2_pipe_clk | 0x16 0x43 (67) | GCC_PCIE_2_PIPE_CLK | ✓ |
| pcie_2_ref_clk_src | 0x15 0x00 | RPMH_CXO_CLK (`qcom,sm8250-rpmh-clk`) | ✓ |
| pcie_2_aux_clk | 0x3f (63) | GCC_PCIE_2_AUX_CLK | ✓ |
| pcie_2_cfg_ahb_clk | 0x41 (65) | GCC_PCIE_2_CFG_AHB_CLK | ✓ |
| pcie_2_mstr_axi_clk | 0x42 (66) | GCC_PCIE_2_MSTR_AXI_CLK | ✓ |
| pcie_2_slv_axi_clk | 0x44 (68) | GCC_PCIE_2_SLV_AXI_CLK | ✓ |
| pcie_2_ldo | 0x46 (70) | GCC_PCIE_MDM_CLKREF_EN | ✓ (correct MDM clkref) |
| pcie_2_slv_q2a_axi_clk | 0x45 (69) | GCC_PCIE_2_SLV_Q2A_AXI_CLK | ✓ |
| pcie_tbu_clk | 0x04 (4) | GCC_AGGRE_NOC_PCIE_TBU_CLK | ✓ |
| pcie_phy_refgen_clk | 0x30 (48) | GCC_PCIE2_PHY_REFGEN_CLK | ✓ |
| pcie_ddrss_sf_tbu_clk | 0x16 (22) | GCC_DDRSS_PCIE_SF_TBU_CLK | ✓ |
| resets | 0x0e (14) / 0x11 (17) | GCC_PCIE_2_BCR / GCC_PCIE_2_PHY_BCR | ✓ |

These came from `review-wifi-20261205/wifi-8/dt/pcie-clocks.dts` fragment@1. The
`pci-msm-drv` "validated 12-cell legacy clock vector for 11 clocks" path accepts
them (boot21 kmsg line 1905). **No further clock work is needed for RC2.**

### 2.3 `/soc/qcom,pcie@1c10000/pcie2_rp/qcom,mhi@0` (line 33023, phandle 0x3e2)

* `esoc-0 = <&mdm0>`, `esoc-names = "mdm"`. 5.15 `mhi_arch_qcom.c:518`
  (`devm_register_esoc_client(dev, "mdm")`) consumes this.
* `mhi,name="esoc0"`, `mhi,max-channels=0x6f`, `mhi,timeout=2000`, `mhi,buffer-len=0x8000`,
  `mhi,sfr-support`.
* `qcom,iommu-group` → `mhi_0_iommu_group` (`qcom,iommu-dma="fastmap"`, pool
  `0x20000000+0x1fffffff`, coherent). 5.15 `mhi_qcom.c:1103-1139` consumes this.
* `qcom,msm-bus,*` 4 cases (0 / 0 / 500000 / 1000000 KBps). **This is the 4.19 format and
  5.15 does not read it.**
* **Missing for 5.15 `mhi_arch_pcie_init()` (`mhi_arch_qcom.c:462-490`):**
  `interconnect-names` (any string), `interconnects`, `qcom,mhi-bus-bw-cfg`
  (`MHI_BUS_BW_CFG_COUNT` × {avg, peak}). Without them probe returns
  `-ENOENT`/`-EINVAL`.
  * The icc providers exist in this DT: `qcom,kona-aggre1_noc` (phandle 0x668) and
    `qcom,kona-mc_virt` (0x66b).
  * `MASTER_PCIE_2` = 49 and `SLAVE_EBI1` = 512 (`msm-kernel/include/dt-bindings/interconnect/qcom,kona.h`).
  * Stock QCOM kona places PCIe2 on aggre1
    (`qcom/proprietary/devicetree/qcom/kona-pcie.dtsi:648`).
* Channels (4.19 DT; the 5.15 controller ignores DT channels and uses a C table):
  LOOPBACK 0/1, SAHARA 2/3 (SBL), DIAG 4/5, QDSS 8/9, EFS 10/11, QMI0 14/15,
  QMI1 16/17, IP_CTRL 18/19, IPCR 20/21, TF 22/23, BL 25, DCI 26/27, DUN 32/33,
  ADSP_0..3 50/51/70/71, SLPI_0..3 52/53/72/73, AUDIO_VOICE_0 80, IP_HW0 100/101,
  IP_HW_ADPL 102, IP_HW_QDSS 103, IP_HW0_RSC 104, IP_HW_MHIP_0 105/106,
  IP_HW_MHIP_1 107/108, RMNET_CTL 109/110.
* Events: 17 rings (EV0 ctrl, EV1 data, EV2..; hw-ev rings for ch 100–110; offload rings
  11–14 client-managed). MSI indices up to 9, so **≥10 MSI vectors** are needed
  (rounded to 16).
* `mhi_devices`: `mhi_qrtr` (`IPCR`, `qcom,net-id=<3>`, early-notify),
  `mhi_rmnet@0` (`IP_HW0`, `rmnet_mhi`, mru 0x8000, rsc child), `mhi_rmnet@1`,
  `mhi_dev@2` (ADSP_0 satellite), `mhi_dev@3` (SLPI_0 satellite), QDSS devs.

### 2.4 Data-path nodes (Milestone B)

* `qcom,ipa@1e00000`: `qcom,ipa-hw-ver=0x11` (IPA v4.5), `qcom,ipa-hw-mode=0`,
  `qcom,mhi-event-ring-id-limits=<9 11>`, smmu cb nodes `ipa_smmu_{ap,uc,wlan,11ad}`.
* `qcom,ipa-mpm` (MHI-prime manager; `qcom,mhi-chdb-base=0x64300300`, which is the RC2 BAR).
* `qcom,ipa_fws` and `qcom,ipa_uc` PIL nodes (4.19 `subsys-pil-tz`; on 5.15 these
  need a `qcom_q6v5_pas`-style loader or the dataipa in-driver loader).
* `qcom,msm-audio-apr/qcom,voice-mhi-audio` (voice MHI voting; `q6_dlkm` exports
  `voice_mhi_start/end`).

## 3. Kernel config & driver-stack gap matrix

`Image` = present in `out-ksu/vmlinux.symvers` (8638 syms). `mod` = already exported
by a loaded module (`bringup-20261207/all-exports.symvers`, plus
`wifi-8/work/pci-msm/Module.symvers`).

| Function | 4.19 (stock) | 5.15 running | 5.15 reference source | Gap |
|---|---|---|---|---|
| ESOC core + `/dev/esoc-0` + `/sys/bus/esoc` | `CONFIG_ESOC*=y` | **missing** | `msm-kernel/drivers/remoteproc/esoc_{bus,dev,client}.c`, `esoc-mdm-{4x,pon,drv,dbg-eng}.c` → single `qcom_esoc.ko` (`CONFIG_QCOM_ESOC{,_DEV,_CLIENT,_MDM_4X,_MDM_DRV}=m`) | build out-of-tree; uapi `esoc_ctrl.h` ioctls are **identical** to 4.19 (diff = SPDX + kernel-only struct only) |
| SSR char-dev ABI (`/dev/subsys_esoc0`, `/sys/bus/msm_subsys`) | `subsystem_restart.c` | **missing** | none in msm-kernel 5.15 | **new shim module** (Section 4.3) |
| PCIe RC2 | `pci-msm` built-in | `00-pci-msm-drv.ko` binds RC0+RC2 | — | none (verify multi-MSI on RC2) |
| MHI core | `MHI_BUS=y` (QCOM) | `mhi.ko` = upstream GKI host, **no MISC** (31 exports; no `mhi_controller_set_privdata`, `mhi_bdf_to_controller`, ...) | `msm-kernel/drivers/bus/mhi/host/{init,main,pm,boot,misc}.c` with `CONFIG_MHI_BUS_MISC=y` | **replace + cohort rebuild** (Section 5, B1) |
| MHI QCOM controller | `MHI_QCOM=y` | **missing** | `controllers/mhi_qcom.c` + `mhi_arch_qcom.c` → `mhi_cntrl_qcom.ko` | **add 0x0306 SDX55 dev_info + tables** |
| MHI UCI (`/dev/mhi_0306_02.01.00_pipe_{2,10,14,...}`) | `MHI_UCI=y` | **missing** | `devices/mhi_uci.c` → `mhi_dev_uci.ko`; node name = `dev_name(parent)_pipe_N`, parent renamed `mhi_%04x_%02u.%02u.%02u` by `misc.c:310` → matches 4.19 naming | build |
| QRTR over MHI | `QRTR_MHI=y` | `10-qrtr-mhi.ko` (upstream, bound to upstream mhi bus; serves WiFi IPCR) | `msm-kernel/net/qrtr/mhi.c` (`qcom,net-id` parse) | rebuild against msm MHI |
| QRTR core / NS | built-in | `qrtr.ko` (msm, kernel NS `qrtr_ns_init`) | — | none |
| sysmon/SSCTL | `sysmon-qmi` | `qcom_sysmon.ko` (`qcom_add_sysmon_subdev` etc.) | — | none |
| PMX55 warm reset | `qpnp-power-on` | `20-qpnp-power-on.ko` (msm source exports `qpnp_pon_modem_pwr_off`, `qpnp-power-on.c:708-744`); SID8 node bound | — | **verify the deployed .ko exports it** (`nm`/`modinfo`) |
| MHI netdev (`rmnet_mhi0`) | `MHI_NETDEV=y` | missing | `devices/mhi_netdev.c` | Milestone B |
| MHI satellite (ADSP/SLPI ↔ SDX55) | `MHI_SATELLITE=y` | missing | `devices/mhi_satellite.c` | Milestone B (voice) |
| RMNET | `RMNET=y`, `RMNET_CTL`, `QCOM_QMI_RMNET` | `CONFIG_RMNET` not set | `vendor/qcom/opensource/datarmnet{,-ext}` (rmnet_core, rmnet_ctl, qmi/dfc) | Milestone B |
| IPA/GSI | `IPA3=y`, `RMNET_IPA3`, `IPA3_MHI_PRIME_MANAGER` | missing | `vendor/qcom/opensource/dataipa` (IPA v4.5 code paths present) + `msm-kernel/drivers/platform/msm/ipa_fmwk` | Milestone B (MHI-prime offload / tethering; basic data can run over `mhi_netdev` + rmnet without IPA) |

### 3.1 Import check (static, source-identifier based)

Every exportable identifier called by the candidate sources was intersected with
`Image` ∪ loaded-module exports.

* `esoc*.c`: 73 kernel APIs needed, **0 missing** (`rproc_alloc/add/del/free/report_crash/boot/shutdown`,
  `gpio_request/free`, `gpio_to_desc`, `gpiod_*_raw`, `of_get_named_gpio_flags`,
  `devm_pinctrl_get`, `pinctrl_*`, `request_threaded_irq`, `irq_set_irq_wake`,
  `__kfifo_*`, `__class_create`, `device_create`, `__register_chrdev`,
  `register_reboot_notifier`). External: `qcom_add_sysmon_subdev`,
  `qcom_sysmon_get_reason`, `qcom_sysmon_shutdown_acked` → `qcom_sysmon.ko` ✓;
  `qpnp_pon_modem_pwr_off` → `20-qpnp-power-on.ko` (verify).
* MHI host (+misc), controllers, uci, netdev, satellite, qrtr-mhi: **0 real misses**.
  The flagged `memset_io`, `ioremap`, `mutex_destroy`, `page_address`,
  `of_node_put` are macros or inlines here: `__memset_io`/`__ioremap` are exported,
  and `CONFIG_OF_DYNAMIC` is off, so `of_node_put` is inline. `of_icc_get`,
  `icc_set_bw`, `pci_alloc_irq_vectors_affinity`, `pci_*_saved_state`,
  `request_firmware*` are present. `msm_pcie_{pm_control,register_event,deregister_event,
  set_target_link_speed,set_link_bandwidth,l1ss_timeout_*,allow_l1,prevent_l1,
  enumerate}` → `00-pci-msm-drv.ko` ✓. `ipc_log_*` → `qcom_ipc_logging.ko` ✓.
* **Conclusion: no `Image` rebuild is required for Milestone A.** Compile with the
  pinned clang r450784e, `LLVM=1`, against `out-ksu` (vermagic
  `5.15.197-o-g5f6c469e916c-dirty SMP preempt mod_unload modversions aarch64`), as the
  WiFi modules were. That keeps CFI/LTO jump tables consistent. Re-run the
  repository's ELF import audit (the wifi-2/wifi-8 `abi_validate.py` flow) on the
  real `.ko`s, because the static scan above cannot see macro-expanded symbols.

## 4. Userspace ABI (stock vendor, strings evidence)

### 4.1 What the binaries require

* `libmdmdetect.so` reads `/sys/bus/esoc/devices` with `esoc_name`, `esoc_link`
  and `esoc_link_info`. All three are provided by 5.15 `esoc_bus.c:14-36`, bus
  name `"esoc"`.
* `libmdmdetect.so` also reads `/sys/bus/msm_subsys/devices` and `%s/%s/name`, and
  uses `/dev/subsys_%s`. Its error string is "Failed to locate registered ssr name
  for %s". **5.15 provides none of these.**
* `mdm_helper` opens the ESOC node and uses `ESOC_WAIT_FOR_REQ`,
  `ESOC_GET_STATUS`, IMG_XFER_DONE, `ESOC_BOOT_DONE` and boot-fail-action ioctls.
  It also opens `/dev/subsys_%s`. It uses `/dev/mhi_%s%s` with `_pipe_10` (EFS
  sync) and runs `/vendor/bin/ks`.
* `libmdmimgload.so` uses `/dev/mhi_%s%s` with `_pipe_2` (SAHARA),
  `/dev/block/bootdevice/by-name/{mdm1m9kefs1,mdm1m9kefs2,mdm1m9kefs3,mdmddr}` and
  the sahara mapping. The SDX55M boots **flashless/EFS-from-AP**, so SAHARA via
  UCI is mandatory.
* `pm-service` (`vendor.per_mgr`, `user system`) links `libmdmdetect` and
  `libperipheral_client`. It exits 255 on 5.15. The most likely cause is that no
  SSR entries are found; this is inferred and not yet traced.
* SELinux labels already exist: `/dev/esoc.*` → `vendor_esoc_device`,
  `/dev/mhi_.*` → `vendor_mhi_device`, `/dev/subsys_.*` → `vendor_ssr_device`,
  `/sys/devices/platform/soc/soc:qcom,mdm0/subsys[0-9]+/name` → `vendor_sysfs_ssr`.
  **The shim must parent its `subsysN` device under the `soc:qcom,mdm0` platform
  device** so that genfs labelling matches.

### 4.2 Expected 5.15 sequence once Milestone A is in place

1. `pm-service` opens `/dev/subsys_esoc0` (shim) → `rproc_boot(esoc0)` →
   `mdm_rproc_powerup()`. It blocks until mdm_helper registers the request engine
   (`esoc-mdm-drv.c:424-428`).
2. mdm_helper does `ESOC_REG_REQ_ENG`. Then `ESOC_PWR_ON` →
   `mdm4x_do_first_power_on()` runs: PMX55 SPMI warm reset, `AP2MDM_STATUS`=1, and
   `ESOC_REQ_IMG` is queued.
3. SDX55 asserts WAKE# (GPIO87) → pci-msm `handle_wake_func()` →
   `msm_pcie_enumerate(2)` → `17cb:0306` → `mhi_pci_probe()` →
   `mhi_qcom_power_up()` → BHI `sdx55m/sbl1.mbn`. The file is found via
   `firmware_class.path` `/vendor/firmware_mnt/image`, which is already set.
4. SBL EE: UCI `SAHARA` pipe 2 appears → mdm_helper/ks push EFS/mdmddr →
   mission mode. Then IPCR → qrtr-mhi (net-id 3), and `esoc0` SSCTL comes up via
   sysmon. mdm_helper sends `ESOC_IMG_XFER_DONE`/`ESOC_BOOT_DONE` →
   `pon_done` → rproc RUNNING.
5. rild/qcrild talk QMI (DMS/NAS/UIM) over AF_QIPCRTR → `gsm.version.baseband`
   and IMEI. The QMI0/QMI1 UCI pipes also exist for legacy clients.

### 4.3 Shim module spec (`fx3_ssr_compat.ko`, new, ~200 LOC, GPL)

* Register `bus_type msm_subsys`. Create `subsys0` with attribute `name` =
  `"esoc0"`, parented to the `soc:qcom,mdm0` device.
* Register char dev `/dev/subsys_esoc0`. `open()` calls
  `rproc_get_by_phandle(mdm0)` or looks up `esoc0` by name, then `rproc_boot()`.
  `release()` calls `rproc_shutdown()`. Gate shutdown on refcount, as
  `subsystem_put` did.
* Optional: add read-only `subsysN` entries for adsp/cdsp/slpi, so that
  `pm-service` does not abort on other peripherals. Check `pm-service` behaviour
  with only `esoc0` present; it may be sufficient.
* Quick-test alternative that avoids the shim: write `start` to
  `/sys/class/remoteproc/remoteprocN/state` (`N` where `name == esoc0`) from
  `fx3-persist.sh` after mdm_helper is up. This is enough to prove "baseband
  version". It leaves `pm-service` dead, so clients that vote through
  `libperipheral_client` (cnss-daemon, IMS, rild variants) may stall. Treat it as a
  diagnostic only.

## 5. Phased bring-up plan

### Milestone A — Baseband version + IMEI + RIL/QMI

**A-DT (single overlay, raw phandles valid for this exact DTB only):**

```dts
/dts-v1/;
/plugin/;
&{/soc/qcom,pcie@1c10000/pcie2_rp/qcom,mhi@0} {
	interconnect-names = "icc_path";
	interconnects = <0x668 49 0x66b 512>;   /* aggre1_noc MASTER_PCIE_2 -> mc_virt SLAVE_EBI1 */
	qcom,mhi-bus-bw-cfg = <0 0>, <250000 0>, <500000 0>, <1000000 0>, <2000000 0>;
};
```

* `MHI_BUS_BW_CFG_COUNT` = 5 is confirmed (`mhi_arch_qcom.c:56`).
* Apply the overlay with the same `fdtoverlay` + effective-tree diff gate as wifi17/18.
* No `qcom,mdm0` or RC2 changes are needed.

**A-modules (new, built from msm-kernel 5.15 sources against `out-ksu`):**

| Order | Module | Source / patch |
|---|---|---|
| (existing) | `00-pci-msm-drv.ko`, `20-qpnp-power-on.ko`, `qcom_sysmon`, `qmi_helpers`, `qrtr`, `qcom_ipc_logging`, `qcom_iommu_util`, `icc-rpmh`/`qnoc-kona`, `pinctrl-kona` | already loaded |
| B1 | **`mhi.ko` (replacement)** | msm-kernel `host/` with `CONFIG_MHI_BUS=m`, `CONFIG_MHI_BUS_MISC=y`. **Shared with WiFi.** |
| B2 | `60-cnss2.ko` rebuild | same cnss2 source chain (msifix8) built with `CONFIG_MHI_BUS_MISC=y` against msm `mhi.h`; cnss2 already has `#if IS_ENABLED(CONFIG_MHI_BUS_MISC)` paths (`pci.h:14`, `pci.c:369,783,2049,6420…`) |
| B3 | `10-qrtr-mhi.ko` rebuild | msm-kernel `net/qrtr/mhi.c` (new `mhi_prepare_for_transfer(dev, flags)` ABI) |
| B4 | `q6_dlkm.ko` (+ consumers if needed) rebuild | imports `mhi_*`; rebuild against msm `mhi.h` (Route-B precedent: 28-artifact audio cohort) |
| A1 | `qcom_esoc.ko` | msm `drivers/remoteproc/esoc*` (needs `include/linux/esoc_client.h`, `uapi/linux/esoc_ctrl.h`). **Patches:** (a) `esoc_bus.c:215` `recovery_disabled=false` or remove the `panic()` in `esoc_clink_request_ssr()`; (b) `BOOT_FAIL_ACTION_DEF` → `BOOT_FAIL_ACTION_NOP`; (c) keep `qcom,esoc-skip-restart-for-mdm-crash` honoured |
| A2 | `mhi_cntrl_qcom.ko` | msm `controllers/mhi_qcom.c` + `mhi_arch_qcom.c`. **Patch:** add `{ PCI_DEVICE(0x17cb, 0x0306), &mhi_qcom_sdx55_info }` with `.name="esoc0"`, `.fw_image="sdx55m/sbl1.mbn"`, `.edl_image="sdx55m/edl.mbn"`, `.sfr_support=true`, `.timesync=true` (TF ch 22/23 exist), `.allow_m1=false`, `.dma_data_width=64`, plus a channel/event table derived from 2.3. SDX65's `modem_qcom_sdx65_mhi_channels` is a near match and lacks TF/ADSP/SLPI. SAHARA must be `MHI_EE_SBL`; IPCR needs the early-notify/auto-queue semantics |
| A3 | `mhi_dev_uci.ko` | msm `devices/mhi_uci.c` (SAHARA, EFS, QMI0/1, DIAG, TF, DCI, DUN) |
| A4 | `fx3_ssr_compat.ko` | new shim (Section 4.3) |

Load order: `pci-msm-drv` → `mhi` → `qrtr-mhi` → `cnss2` stack (unchanged order) →
`qcom_esoc` → `mhi_cntrl_qcom` → `mhi_dev_uci` → `fx3_ssr_compat`. All of this must
happen before `vendor.per_mgr` restarts settle. init restarts it, so late loading
is tolerable.

**Offline acceptance gates (before any device run):**

* vermagic and `module_layout` CRC `0x0222dd63` match.
* 0 unresolved imports for the full cohort, the ramdisk and `/data` set together.
* No duplicate export owners (old `mhi.ko` fully removed from the ramdisk *and* `fx3mods`).
* `qpnp_pon_modem_pwr_off` resolved to `20-qpnp-power-on.ko`.
* `strings` shows `esoc0` and `0306` in the new controller.
* The DT effective-diff contains only the 3 properties above.

**Runtime acceptance:**

* `/sys/bus/esoc/devices/esoc0/esoc_name` = `SDX55M`, `esoc_link_info` = `0306_02.01.00`.
* `/dev/esoc-0` and `/dev/subsys_esoc0` exist.
* `init.svc.vendor.per_mgr=running`.
* `pci 0002:01:00.0 [17cb:0306]`, then `sdx55m/sbl1.mbn` loaded.
* `/dev/mhi_0306_02.01.00_pipe_2` and `_pipe_10` exist.
* `esoc0's SSCTL service` appears.
* `getprop gsm.version.baseband` is non-empty; `service call iphonesubinfo` returns
  the IMEI.
* WiFi regression check: `wlan0` up and connected, as on boot-18.

### Milestone B — Mobile data / voice / IMS

1. `mhi_dev_netdev.ko` (msm `devices/mhi_netdev.c`) → `rmnet_mhi0` on IP_HW0
   (100/101), with the RSC child on 104.
2. datarmnet `rmnet_core.ko` (+ `rmnet_ctl.ko` on RMNET_CTL 109/110), plus
   `rmnet_offload`/`rmnet_shs`/`rmnet_perf` from datarmnet-ext as needed. Then
   `qmi_rmnet`/`dfc` for flow control. `netmgrd` configures `rmnet_data*` on top of
   `rmnet_mhi0`.
3. `mhi_dev_satellite.ko` (ADSP_0..3 / SLPI_0..3) plus `voice_mhi` in `q6_dlkm`
   (`qcom,voice-mhi-audio`), so that ADSP↔SDX55 voice works over PCIe. This depends
   on the audio stack already working.
4. IPA (dataipa `ipam`/`gsim` + `ipa_fmwk`, hw v4.5) with `IPA3_MHI_PRIME_MANAGER`
   for IP_HW_MHIP_0/1 (105–108) HW offload and tethering. It also needs
   `ipa_fws`/`ipa_uc` firmware load (4.19 used `subsys-pil-tz`; on 5.15 use the
   dataipa PIL path / `qcom_mdt_loader` + `qcom_scm_pas`). **Not required for basic
   data.**
5. IMS: modem-side IMS over rmnet/QMI and the `ims*` daemons. It depends on 1–2.

## 6. Risks & blockers

| # | Severity | Risk | Mitigation |
|---|---|---|---|
| R1 | **Blocker** | MHI ABI split. msm `mhi.h` changes `struct mhi_controller` (adds `fallback_fw_image`, `tme_supported_image`, `session_id`, `M3_fast`, `runtime_last_busy`, `img_pre_alloc`), `struct mhi_device` (`ul_event_id`, `dl_event_id`, `tiocm`), `struct mhi_link_info` (`sequence_num`), enums (`MHI_ER_BW_SCALE/TIMESYNC`, callbacks) and `mhi_prepare_for_transfer()`'s signature. The modversion bypass would let stale `cnss2`/`qrtr-mhi`/`q6_dlkm` load and then **corrupt memory**. | Rebuild the full cohort (B1–B4) and treat WiFi as re-validated. Fallback: a privately-namespaced MHI stack (bus renamed, no exports, single combined module) used only for SDX55. It isolates WiFi but is a large, unusual fork. Not recommended. |
| R2 | **Blocker** | No 0x0306 entry in the 5.15 `mhi_qcom.c`; a wrong channel/event table → SBL/SAHARA hang. | Port the tables 1:1 from the DT in 2.3. Keep the 4.19 `mhi_qcom.c` and DT as the oracle. |
| R3 | **Blocker** | `pm-service` needs `/sys/bus/msm_subsys` + `/dev/subsys_esoc0`. | Shim A4. Trace pm-service (strace/logcat) once to confirm what else it needs. |
| R4 | **Device safety** | ESOC panics on err-fatal and on boot fail (`esoc_bus.c:247-251`, `esoc-mdm-drv.c:18,394`). | Patch A1(a)(b) before the first run. mdm_helper may still set the fail action through ioctl from `persist.vendor.mdm_helper.fail_action`; check that prop. |
| R5 | High | RC2 multi-MSI: SDX55 needs ≥10 vectors (EV MSI 0–9). The pci-msm port previously hit `ENOSPC` and root-port MSI holder issues on RC0 (msifix3/6). | Verify `msm_msi` bitmap allocation for 16 vectors on RC2 offline. Keep the msifix6 root-port intercept. Log `MSI:` lines on the first run. |
| R6 | High | Enumeration depends on a WAKE# IRQ on GPIO87 (TLMM→PDC). If it is not delivered, there is no endpoint. | Fallback: write `1c10000.qcom,pcie/enumerate` after `ESOC_PWR_ON`. Log `wake_counter`. |
| R7 | High | PCIe0 coexistence. The same `pci-msm-drv` instance and the shared `mhi.ko` both serve WiFi. A new `mhi.ko` regression kills WiFi (ADB-over-WiFi was the original goal). | Stage A as a separate image. Keep boot-18 as the fallback. Gate on WiFi parity. |
| R8 | Medium | `qpnp_pon_modem_pwr_off` export not confirmed in the deployed `20-qpnp-power-on.ko`. `mdm4x_do_first_power_on()` ignores the soft-reset return value, so failure is silent and the modem may not reset. | `nm`/`modinfo` the deployed `.ko`. Log `esoc_mdm_log` "Warm reset done using SPMI". |
| R9 | Medium | SELinux: shim sysfs paths need `vendor_sysfs_ssr` labels (parent under `soc:qcom,mdm0`). The new `mhi_*` sysfs paths differ from the 4.19 genfscon (`.../0306_02.01.00_QMI0` etc. vs msm 5.15 naming). | Check `avc` denials. Current runs log `permissive=1` in places; confirm the enforcing state. |
| R10 | Medium | `mhi_qcom` `qcom,iommu-dma="fastmap"` needs `qcom_iommu_util` fastmap support on 5.15 for the 0x1d01 SID. The WiFi `cnss_pci_iommu_group` analogue already works. | Watch for SMMU faults on SID 0x1d01. |
| R11 | Low | `mhi_qcom` defaults (`skip_forced_suspend`, M3/runtime PM, DRV) were tuned for SDX65. | Start with `debug_mode=MHI_DEBUG_NO_LPM` (`mhi_qcom.c` debugfs/param) to disable LPM during bring-up. |
| R12 | Low | No `Image` change needed (verified). A future Image rebuild with a different `UNUSED_KSYMS_WHITELIST` could trim `rproc_*`/`gpio_*`. | Add these symbols to the focused whitelist if the Image is ever rebuilt. |

## 7. Recommended next actions (ordered)

1. **Offline, cheap.** Confirm that `qpnp_pon_modem_pwr_off` is exported by
   `fx3mods/20-qpnp-power-on.ko`. Diff
   `mhi_qcom.c`'s SDX65 table against the DT in 2.3 and draft the 0x0306 table.
2. **Offline build (worktree; no device).** Build `qcom_esoc.ko` (with the panic/NOP
   patches) and `fx3_ssr_compat.ko`. These do not touch the MHI ABI, so they can be
   tested first. ESOC GPIO power-up plus WAKE#-driven RC2 enumeration (`17cb:0306`
   seen by pci-msm with no MHI driver bound) is a **safe intermediate milestone A0**
   that proves power, reset and the link without touching WiFi.
3. **Offline build.** Build the MHI cohort B1–B4 + A2/A3 and run the full ABI audit.
   Pack a separate image on top of boot-18 plus the A-DT overlay.
4. Run on the device once each image under the existing one-run-per-image rules.
   Gate on Milestone A acceptance plus WiFi parity.
5. Milestone B only after A is stable.

## 8. Key source references

* 5.15 ESOC: `oneplus11_a16/kernel_platform/msm-kernel/drivers/remoteproc/esoc_bus.c:193-252`, `esoc-mdm-drv.c:411-489,595,648-664`, `esoc-mdm-4x.c:29-49,554-574,974-1045,1248-1287`, `esoc-mdm-pon.c:69-82,282-286`, `esoc_dev.c:208-392`, `Makefile:32-38`, `Kconfig:230-294`.
* 5.15 MHI QCOM: `drivers/bus/mhi/controllers/mhi_qcom.c:79-176,313-397,1093-1300,1356-1383`, `mhi_arch_qcom.c:125-178,440-560`; `host/misc.c:300-316`; `devices/mhi_uci.c:650-658,759-768`.
* 4.19 reference: `android_kernel_oneplus_sm8250/drivers/esoc/*`, `drivers/bus/mhi/devices/mhi_uci.c:607-612`, `drivers/pci/controller/pci-msm.c:2440-2452`.
* pci-msm 5.15 port: `fx3_device_analysis/review-wifi-20261205/wifi-8/work/pci-msm/drivers/pci/controller/pci-msm.c:2396-2408,6185-6215,6713-6735`.
* PON: `msm-kernel/drivers/input/misc/qpnp-power-on.c:700-744`.
