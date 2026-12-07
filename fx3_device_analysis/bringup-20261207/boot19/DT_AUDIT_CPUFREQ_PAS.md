# Boot-19 DT / cpufreq-hw / PAS audit

**Scope:** static, read-only audit of the supplied effective DT and E5 5.15 source/config. No ADB, device actions, builds, or kernel/DT source edits were performed.

**Overall decision: NO-GO to apply all three bring-up changes to boot-19 as one boot candidate.** The cpufreq issue has a narrow, source-supported DT repair, but its driver is disabled in both inspected configs and its alternate clock ID is invalid for this 5.15 GCC provider. SLPI/CDSP PAS enablement has several independent probe blockers and would auto-boot the DSPs. The GENI I2C DMA properties are not consumed by the audited GENI I2C driver; removing them is not needed to avoid GPI DMA deferral.

## 1. qcom,cpufreq-hw

**Verdict: NO-GO as-is; candidate DT correction is clear, but requires an Image rebuild/config change and hardware enable-bit validation.**

### Source and DT findings

- The effective node is at final-effective.dts:17114-17128. It says compatible = qcom,cpufreq-hw-epss, but E5 source only matches qcom,cpufreq-hw and qcom,cpufreq-epss (e5-src/drivers/cpufreq/qcom-cpufreq-hw.c:382-385). qcom,cpufreq-hw-epss therefore cannot bind this driver.
- CONFIG_ARM_QCOM_CPUFREQ_HW is explicitly not set at review-ksu-20261205/build-v3.2.2/out-ksu/.config:623 and /tmp/e5d9-v8-kernel-out/.config:623. It is the tristate declared in e5-src/drivers/cpufreq/Kconfig.arm:164-167 and selects the object in Makefile:69. This config evidence means a DT-only edit cannot create the driver or a cpufreq policy.
- The generic cpufreq core itself is enabled as CONFIG_CPU_FREQ=y in both configs (:599), so this is specifically the absent QCOM HW driver, not a disabled cpufreq core.
- Clock ID audit:

  | Effective specifier | Effective provider | 5.15 binding result | Assessment |
  |---|---|---|---|
  | xo: <0x15 0x00> | phandle 0x15 is the RPMh clock controller (final-effective.dts:36788-36792); not xo-board | RPMH_CXO_CLK = 0 (e5-src/include/dt-bindings/clock/qcom,rpmh.h:8-10) | Correct for this driver; xo-board is a separate fixed clock, phandle 0x372 (final-effective.dts:5264-5270). |
  | alternate: <0x16 0xd1> | phandle 0x16 is GCC (final-effective.dts:17677-17684) | GPLL0 = 0, GPLL0_OUT_EVEN = 1 (e5-src/include/dt-bindings/clock/qcom,gcc-sm8250.h:10-11); the last defined GCC clock ID is 199 (:206-209). | Invalid: 0xd1 = 209 is outside this 5.15 GCC clock range. The same numeric value means GPLL0 only in the 4.19 qcom,gcc-kona.h (:221-222). E5's 5.15 reference DTS uses &gcc GPLL0 (ID 0), sm8250.dtsi:4095-4096,4109-4110. |

  Driver probe requires both names xo and alternate and reads both rates (qcom-cpufreq-hw.c:588-600). The effective first clock is valid RPMh CXO; the second must be GCC GPLL0 ID 0 for this source. A bad clock ID should make clock lookup/probe fail; this is not evidence of a CPU-domain MMIO fault.
- Domain resources/indexing: E5 source obtains IORESOURCE_MEM directly by index args.args[0] (qcom-cpufreq-hw.c:457-468); it does not expect freq-domain@... children. It maps only the selected resource and reads EPSs enable at offset 0x0 (:372-380,476-498). The effective parent reg has three direct 0x1000 resources at :17127-17128; CPU nodes point to domain indexes 0, 1, 2 (:2083, :2210, :2301). This structure/index mapping is internally consistent and each resource is large enough for the EPSs offsets through 0x320.
- #freq-domain-cells = <2> at :17115 matches each CPU phandle plus two arguments; driver groups CPUs by the first argument (qcom-cpufreq-hw.c:262-270) and uses it as resource index (:457-468).
- qcom,skip-enable-check at :17126 is not inspected anywhere in this driver. The driver always checks bit 0 at domain offset 0 and fails the CPU policy with -ENODEV if clear (:493-498). The live hardware state of that bit is unknown from this offline audit; enabling the driver without verifying the EPSs state can still leave policies unavailable.
- The source uses EPSs match data with LUT row size 4 and offsets enable=0, domain_state=0x20, freq_lut=0x100, volt_lut=0x200, intr_clr=0x308, perf_state=0x320 (:372-380). It does not read the legacy qcom,lut-row-size property. The source has no direct sched-walt.ko dependency/hook in this driver; any scheduler policy interaction is through generic cpufreq operation, not this DT node.
- The 4.19 Kona DT uses the legacy compatible qcom,cpufreq-hw-epss and GPLL0 numeric 209 (android_kernel_oneplus_sm8250/arch/arm64/boot/dts/vendor/qcom/kona.dtsi:325-338). Do not carry that 4.19 clock ID or compatible unchanged into this E5 driver.

### Exact proposed DT hunk (source-compatible values; not applied)

~~~diff
 qcom,cpufreq-hw {
 	#freq-domain-cells = <0x02>;
 	clock-names = "xo\0alternate";
-	clocks = <0x15 0x00 0x16 0xd1>;
-	compatible = "qcom,cpufreq-hw-epss";
+	clocks = <0x15 0x00 0x16 0x00>;
+	compatible = "qcom,cpufreq-epss";
~~~

Optionally remove the ineffective qcom,skip-enable-check property to avoid suggesting E5 honors it; this does not change driver behavior. Retain the three direct reg tuples and CPU qcom,freq-domain references. Build/config work required: enable CONFIG_ARM_QCOM_CPUFREQ_HW=y, rebuild/install the matching Image, rebuild the DTB/DTBO containing the hunk, and validate that all three EPSs reg_enable bits are set before considering boot acceptance.

**Causality limit:** an absent cpufreq driver explains why this kernel cannot register this driver's policies, consistent with an empty cpufreq sysfs directory. Static evidence alone does not prove it caused the reported ~113-second boot delay.

## 2. SLPI and CDSP qcom_q6v5_pas

**Verdict: NO-GO.** The inspected E5 configs do not enable the required QCOM SMEM dependency or show a built PAS driver. Even after enabling it, the current effective DT is incompatible with several exact probe requirements. Do not enable both nodes for boot-19 from a compatible-string-only patch.

### Config, source match, and ADSP comparison

- CONFIG_QCOM_SMEM is explicitly not set in both inspected .config files (:5372), CONFIG_QCOM_SYSMON is not set (:5311), and neither .config contains an enabled CONFIG_QCOM_Q6V5_PAS assignment. QCOM_Q6V5_PAS depends on OF, ARCH_QCOM, QCOM_SMEM, and RPMSG options (e5-src/drivers/remoteproc/Kconfig:191-204). ARCH_QCOM, OF and generic RPMSG are enabled, but the required Qualcomm SMEM/SysMon/PAS configuration is not ready. Enabling it requires a kernel config/Image rebuild and satisfying the Kconfig dependencies.
- The E5 match table accepts qcom,sm8250-slpi-pas and qcom,sm8250-cdsp-pas (qcom_q6v5_pas.c:831-858), not the effective nodes' qcom,pil-tz-generic (final-effective.dts:36210-36214,36239-36244). The correct compatibles are the SM8250 names, not qcom,kona-* in this source.
- The supplied ADSP node is qcom,kona-adsp-pas, with qcom,firmware-name, vendor proxy fields and legacy supply fields (final-effective.dts:19220-19245). That compatible is also absent from this E5 source match table: it has only qcom,sm8250-adsp-pas at qcom_q6v5_pas.c:852. Therefore boot-18 ADSP success is not proof that this precise E5 PAS driver/config is what drove that boot; source/build provenance needs reconciliation before treating ADSP as a working template.
- E5 descriptors set SLPI to slpi.mdt, PAS ID 12, auto-boot true, active power domain load_state, proxy domains lcx,lmx (qcom_q6v5_pas.c:750-767); CDSP to cdsp.mdt, PAS ID 18, auto-boot true, active load_state, proxy cx (:640-656). Because both auto-boot, a successful bind immediately attempts DSP boot.

### Property-by-property audit

| Property | Effective SLPI (:36210-36236) | Effective CDSP (:36239-36266) | E5 source expectation / result |
|---|---|---|---|
| compatible | qcom,pil-tz-generic | qcom,pil-tz-generic | Must match qcom,sm8250-slpi-pas / qcom,sm8250-cdsp-pas; current nodes do not bind this driver. |
| reg | 0x5c00000, 0x4000 | 0x8300000, 0x100000 | PAS source does not use these reg tuples for MMIO. Reference SM8250 uses SLPI 0x5c00000+0x4000, CDSP 0x8300000+0x10000 (oneplus11_a16/kernel_platform/msm-kernel/arch/arm64/boot/dts/qcom/sm8250.dtsi:2087-2089,2153-2155). CDSP effective size differs; reconcile against exact target layout before changing it, but it is not used by this PAS driver path. |
| IRQs | 5 extended interrupts; names qcom,wdog, qcom,err-fatal, qcom,proxy-unvote, qcom,err-ready, qcom,stop-ack | Same legacy names | qcom_q6v5_init() looks up exactly wdog, fatal, ready, handover, stop-ack (qcom_q6v5.c:219-285). Current names will fail lookup. Preserve the effective ordered interrupt specifiers only after confirming their provider/trigger mapping; rename the five names to match the code/reference. |
| clocks | <0x15 0> / xo | <0x15 0> / xo | Correct RPMh clock-controller phandle and RPMH_CXO_CLK=0; PAS calls devm_clk_get("xo") (qcom_q6v5_pas.c:285-308). No GCC clock IDs are present on either PAS node. |
| power domains | absent | absent | Required by the SM8250 descriptors: SLPI load_state, lcx, lmx; CDSP load_state, cx (qcom_q6v5_pas.c:756-763,646-652). adsp_pds_attach() attaches each descriptor name by power-domain-names (:323-358). Reference topology is in sm8250.dtsi:2102-2105,2168-2170. Missing names/providers block probe. |
| regulators | vdd_cx-supply, vdd_mx-supply | vdd_cx-supply | Source requests regulator supplies named cx and px (qcom_q6v5_pas.c:311-320); these vendor vdd_* names do not satisfy those names. The reference upstream nodes omit explicit supplies, so whether dummy regulators are acceptable in this exact build is unverified. Do not blindly relabel CX/MX as CX/PX. |
| memory-region | <0xa1> | <0x95> | Present. PAS parses and maps the referenced reserved-memory node (qcom_q6v5_pas.c:376-402). Region bounds/firmware fit were not proven here. |
| SMEM state | <0xa3 0>; name qcom,force-stop | <0x97 0>; name qcom,force-stop | qcom_q6v5_init() requests state name exactly stop (qcom_q6v5.c:285-289). Upstream SM8250 nodes use qcom,smem-state-names = "stop" (sm8250.dtsi:2109-2110,2174-2175). Current name is a probe blocker; confirm the existing state phandle/bit remains the right output line, then rename. |
| firmware | qcom,firmware-name = "slpi" | qcom,firmware-name = "cdsp" | PAS reads property firmware-name without qcom, (qcom_q6v5_pas.c:421-430); if absent it uses descriptor defaults slpi.mdt and cdsp.mdt (:750-754,640-644). The vendor-prefixed properties do not override the PAS image name. Actual firmware files/access path were not inspected, so existence is unknown. |
| glink-edge | no child | no child | The 5.15 reference places a child glink-edge under each remoteproc (sm8250.dtsi:2114-2123,2179-2188). The PAS probe also adds its remoteproc GLINK subdevice (qcom_q6v5_pas.c:480-485), but that does not make the absent DT child appear. Integrate the matching edge subtree/interrupt and mailbox phandles only after verifying target IPCC topology. |
| sensor qcom,rproc-handle | no rproc phandle on SLPI node | not applicable to the SSC sensor node | qcom,msm-ssc-sensors has qcom,firmware-name = "slpi" but no qcom,rproc-handle (final-effective.dts:32384-32390). The 5.15 sensors_ssc.c requires that property and calls rproc_get_by_phandle() (oneplus11_a16/kernel_platform/msm-kernel/drivers/soc/qcom/sensors_ssc.c:86-100,345-365). Add the actual SLPI phandle reference in the source DT (slpi: ... then qcom,rproc-handle = <&slpi>;) after adopting the PAS node; do not guess a raw phandle number in this decompiled effective file. |

### Exact recommended DT edits (source-DTS form; prerequisites still block boot)

~~~diff
- compatible = "qcom,pil-tz-generic";   /* SLPI */
+ compatible = "qcom,sm8250-slpi-pas";
- interrupt-names = "qcom,wdog", "qcom,err-fatal", "qcom,proxy-unvote",
-                  "qcom,err-ready", "qcom,stop-ack";
+ interrupt-names = "wdog", "fatal", "ready", "handover", "stop-ack";
- qcom,smem-state-names = "qcom,force-stop";
+ qcom,smem-state-names = "stop";
+ firmware-name = "slpi.mdt";           /* keep qcom,firmware-name="slpi" for SSC */
+ power-domains = <&aoss_qmp AOSS_QMP_LS_SLPI>,
+                 <&rpmhpd SM8250_LCX>, <&rpmhpd SM8250_LMX>;
+ power-domain-names = "load_state", "lcx", "lmx";

- compatible = "qcom,pil-tz-generic";   /* CDSP */
+ compatible = "qcom,sm8250-cdsp-pas";
  /* same plain five interrupt names and "stop" state-name correction */
+ firmware-name = "cdsp.mdt";
+ power-domains = <&aoss_qmp AOSS_QMP_LS_CDSP>, <&rpmhpd SM8250_CX>;
+ power-domain-names = "load_state", "cx";

 qcom,msm-ssc-sensors {
+        qcom,rproc-handle = <&slpi>;
 }
~~~

The phandle labels above are from the SM8250 reference DTS vocabulary and must be resolved in the actual target DTS source. Merge correct glink-edge children using target IPCC nodes, confirm reserved-memory and SMEM provider mapping, and establish firmware availability before enabling the nodes. Explicitly resolve the regulator-name mismatch/constraints. Do not apply this partial hunk as a boot-ready patch. A successful PAS path requires a rebuilt Image with CONFIG_QCOM_Q6V5_PAS=y and its Kconfig dependencies satisfied, plus the DTB/DTBO changes.

## 3. GENI I2C dmas / dma-names

**Verdict: GO to leave the current properties untouched; no GPI-related DT change is required for the audited driver. Removing them is not the mechanism that selects FIFO.**

- Effective enabled nodes all declare GPI dmas/dma-names: NFC i2c@984000 (final-effective.dts:8254-8269), PMIC i2c@988000 (:8287-8302), charger i2c@994000 (:8487-8505). Their DMA phandle 0x27f resolves to the effective qcom,gpi-dma@900000 provider (:18261-18276).
- E5 i2c-qcom-geni.c matches qcom,i2c-geni (:791-796) and its probe uses wrapper/MMIO/clocks/IRQ/ICC; it contains no dma_request_chan() or devm_dma_request_chan() consumer path (:555-688). Consequently dma-names and dmas do not make this driver wait for a GPI channel, and absence of a GPI module does not by itself defer this I2C probe.
- Transfer mode is selected by GENI serial-engine logic: both RX and TX use i2c_get_dma_safe_msg_buf() and choose internal GENI_SE_DMA or FIFO (i2c-qcom-geni.c:383-402,419-449). DMA prep is dma_map_single() plus programming the GENI SE registers (drivers/soc/qcom/qcom-geni-se.c:688-709,724-748), not GPI DMA channel acquisition. Mapping/setup failure falls back to FIFO; buffer eligibility may select FIFO directly.
- Therefore deleting the three dmas/dma-names pairs is not needed for a FIFO fallback and will not force FIFO while SE DMA remains usable. If removed for unrelated DTS cleanup, it should not alter this driver's selection path; no such cleanup is recommended for boot-19 based on this audit. No kernel rebuild is implicated; a DTB/DTBO rebuild would be needed only if someone independently changes those properties.

## Required gates before any boot-19 candidate

1. Reconcile the actual boot-18 kernel source/config against the supplied E5 source/config: the inspected config has cpufreq-hw disabled and QCOM_SMEM disabled, and its PAS match table does not accept the effective qcom,kona-adsp-pas ADSP node.
2. For cpufreq, rebuild Image with the driver enabled; fix the EPSs compatible and GCC GPLL0 ID; preserve the three indexed resources; confirm EPSs enable bits and OPP/clock lookups in a controlled validation plan.
3. For PAS, enable all required config dependencies and complete the named IRQ, power-domain, SMEM, GLINK, sensor rproc phandle, memory-region and firmware checks before adding enabled/auto-boot nodes.
4. No physical boot outcome or boot-time improvement is claimed by this offline audit.
