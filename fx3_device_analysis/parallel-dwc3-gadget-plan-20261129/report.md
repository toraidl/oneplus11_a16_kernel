# DWC3 release role scheme + 5.15 UDC/gadget acceptance path (offline static research)

Date: 2026-11-29. Executor: research sub-agent (OpenCode Go GLM-5.3, T3 thread delegation).
Only writable directory: `fx3_device_analysis/parallel-dwc3-gadget-plan-20261129/`. This task did not execute any device commands (no ADB/fastboot/ARTEMIS), did not build anything, did not apply any patch or DT change to any tree, did not modify shared sources/DT/PROGRESS, and did not spin up sub-agents. All `draft/` files are **unapplied drafts**; the existence of a draft does not equal any repair or fix.
Not redone (division of labor per main thread): SSPHY/USB0 clock numeric/provider contract (Devin, `ssphy-clock-contract-repair-20261129/`), SCM/kexec (DeepSeek). IOMMU implementation is not re-reviewed, and IOMMU policy is not modified (see §4).

Required reading and its role in this report: this report is built on the basis of `parallel-opencode-glm-dwc3-20261129/report.md` (artifact anchoring, glue/core same-origin proof, module closure) and **absorbs all 6 corrections in `parallel-opencode-glm-dwc3-20261129-main-review.md`**, especially: the old "OTG gadget never runs ⇒ UDC never appears" is a wrong unconditional prediction, superseded by the runtime branch tree in §1.1 of this report; `dev_dbg` cannot serve as a gate (re-verified at artifact level, §2.1); "cannot find role switch ⇒ UDC never appears" is downgraded to "role control missing" (not equivalent to UDC missing).

## 0. Artifact and identity anchoring (all conclusions in this report are pinned to these)

| Item | Value | Source |
|---|---|---|
| Baseline gate image | `49a2b1f4a5d7a650cfe7975209da6f6863aef2e33f7cd662c576c8b31199c5af` | `usbpd-pdphy-iio-live-gate-20261129/candidate/usb-cascade-repair.img` |
| This baseline capture | `4bbfc4b2b333b6a0d81a9cee575565adb4c6bc0b0ea70acf04ab69c7ba71f094` | `exp-boot1/device-logs/usbfix-usbpd-pdphy-iio-live-reviewed-20261129/ffs-capture.bin` |
| Exact kernel Image | `0ff4cfba48ec933b9aa5683a3ccd0240e0f1640ea1cd1c544fc261e29448de0d` | gate `candidate/kernel.Image` |
| Exact vmlinux | `8d05d7468729dbc47466405bed77e94f088495c97ecfc6a5ef17e21c749dfe0`; banner `5.15.197-o-g5f6c469e916c-dirty` | `oneplus11_a16/kernel_platform/common/vmlinux` |
| kernel-first symbol table | `b728e000817dc26692a2a6f2dd69fbd8104a47e83cbbcd764f29a23dd79ea90f` | `common/Module.symvers` |
| peer symbol table | `925ddca2c4bde9d8c9b1e902e74e3119194cc33036a1dfe2164204394b1512ae` | `out/kona-thinlto/msm-kernel/Module.symvers` |
| dwc3-msm.ko (actual artifact) | `2ebc53cc55123d5d5915080453bf7d6e5218e1b2435716b7c0c74e20032fe6af` | `out/kona-thinlto/dist/dwc3-msm.ko` |
| redriver.ko / phy-msm-ssusb-qmp.ko / eud.ko | `8ae9cd77…`/`a7c0f5db…`/`e886fd44…` (full values see SHA256SUMS.txt) | `out/kona-thinlto/dist/` |
| Effective tree (base+stock DTBO) | `c03dc79fcb2356b460109006bef8e9154e8d6fba355ee875f1d15b081fcb5ce7` | `hsphy-dpdm-smb5-20261129/source/input/mask-baseline/candidate-effective-base-plus-stock-dtbo.dts` |
| Current 31-module package | clang-clk/iio/usbpd/qpnp series (including qcom_ipc_logging.ko) | `usbpd-pdphy-iio-live-gate-20261129/candidate/build-audit.json` |
| cmdline (this baseline) | contains `ignore_loglevel`, `androidboot.usbcontroller=a600000.dwc3`; **no** `deferred_probe_timeout` (i.e. 0) | gate `candidate/cmdline.txt` |

Re-verification of the "core/glue same origin" chain (method same as the old report, independently re-run): `diff -q` shows the two trees' `dwc3/{core.c,core.h,drd.c,gadget.c,ep0.c}` are byte-identical (0-line difference). Therefore, the line numbers of the built-in core (common tree) cited below are exactly the line numbers of the running code; the glue's `platform_get_drvdata(mdwc->dwc3)` field access has no layout mismatch.

**Baseline state wording** (per main-thread requirement): USBPD/PDPHY/14 IIO/7 IRQ/HS+SMB5 and TLMM173/RTC/ADC5/PDC/SPMI have passed on the above gate; **SSPHY/EUD/DWC3 are "not yet loaded", UDC "not yet tried and absent"** — this is not the result of a failed attempt, and this report is not allowed to and does not describe it as a failure.

**A static observation unrelated to this task but which the implementer should know** (no action taken, it belongs to the passed gate artifact): the baseline capture's diagnostic line is `FX3DIAG: 88eb000.ssphy not-bound`, while USB0's SS PHY node is `ssphy@88e8000` (`usb_qmp_dp_phy`, referenced by the dwc0 `usb-phy=<0x182 0x183>` pair, see evidence/effective-dt-usb-nodes.txt); `88eb000` is USB1's disabled SS PHY (`usb_qmp_phy`). The baseline line references the disabled node. The matrix in this report uniformly uses `88e8000.ssphy`.

## 1. Task 1: two role schemes (target DT vs legacy drd+glue alias)

### 1.1 Corrected stock-DT runtime branch tree (supersedes the old report §2.3's unconditional conclusion)

The exact runtime code's decision chain (all lines = built-in core running code; glue lines = dwc3-msm.ko source, which is in the same compiled artifact as the actual .ko):

1. glue `dwc3_msm_probe`→`dwc3_msm_parse_core_params` reads `dr_mode` from the **child node** (`dwc3-msm-core.c:5688-5692`, `usb_dr_modes[]={ ,host,peripheral,otg }` has no `drd`) ⇒ `mdwc->dr_mode=UNKNOWN`.
2. Child (built-in `dwc3_probe`) `dwc3_get_properties`: `dwc->dr_mode=usb_get_dr_mode(dev)` is likewise UNKNOWN (core.c:1394).
3. `dwc3_core_is_valid` (core.c:776-797, **called before `dwc3_get_dr_mode`** at :1701) reads GSNPSID → `dwc->ip` (DWC3=0x5533 / DWC31=0x3331 / DWC32=0x3332, core.h:1188-1190); for DWC31/32 it further reads `DWC3_VER_NUMBER/VER_TYPE`.
4. `dwc3_get_dr_mode` (core.c:48-101): UNKNOWN→OTG (:54-55); then if `mode==OTG && (!ROLE_SWITCH || no usb-role-switch) && !DWC3_VER_IS_PRIOR(DWC3,330A)` (:84-90):
   - `DWC3_VER_IS_PRIOR(DWC3,330A)` = `IP_IS(DWC3)&&rev<0x5533330a` (core.h:1514-1515). **For any DWC31/32 IP this macro is false** ⇒ forced `PERIPHERAL` and prints the permanent dev_warn `Configuration mismatch. dr_mode forced to gadget` (**branch A**; string already verified in vmlinux, evidence/vmlinux-core-observability.txt).
   - Only when IP=DWC3 and rev<330A does OTG survive ⇒ `dwc3_core_init_mode` OTG → `dwc3_drd_init` (drd.c:565-617): the child has no `usb-role-switch`; `dwc3_get_extcon` (drd.c:441-479) — the child has no `extcon` property (stock DTBO fragment@9 only adds extcon to the **parent**, see evidence/effective-dt-usb-nodes.txt), no `linux,extcon-name`; the child uses `usb-phy` not `phys`, so `of_parse_phandle(np,"phys",0)=NULL`, and `of_graph_is_present(NULL)` is null-safe (drivers/of/property.c:40-54) ⇒ edev=NULL ⇒ **hardware OTG path** (drd.c:588-613): `dwc3_otg_get_irq` finds unnamed interrupt index0=SPI 133 by the "otg"→"dwc_usb3"→index0 fallback (drd.c:137-165, child `interrupts=<0 0x85 4>`); `dwc3_set_mode(PRTCAP_OTG)` → async `drd_work`→`__dwc3_set_mode` (core.c:146-249) → `dwc3_otg_update` (drd.c:328-413) reads `DWC3_OSTS.CONIDSTS`:
     - CONIDSTS=1 → DEVICE → `dwc3_gadget_init` → **UDC appears (branch B1, autonomous, no role control)**;
     - CONIDSTS=0 → HOST → `dwc3_host_init`+`otg_set_vbus(true)` → **xhci host + VBUS-driving risk (branch B2, and on stock DT there is no software path to pull it back)**.
5. glue's `dwc3_msm_core_init`'s `desired_dr_role==0 && dr_mode==OTG → -EAGAIN` gate (:5607-5612): in branch B, `dwc3_set_mode(PRTCAP_OTG)` has already synchronously set desired=3 nonzero (drd.c:613) ⇒ passes; in branch A dr_mode=PERIPHERAL ⇒ not triggered.
6. Role control: on stock DT `usb_role_switch_find_by_fwnode(child)` returns NULL (:5641, `roles/class.c:186-199` returns NULL not ERR) ⇒ `mdwc->dwc3_drd_sw=NULL`; `usb_role_switch_set_role(NULL,…)` silently returns 0 (`roles/class.c` IS_ERR_OR_NULL early exit). **"Role control missing" ≠ "UDC missing"** (the difference between branches A/B1 both yielding a UDC).
7. glue probe-time startup condition (:6134-6142): with cable attached, `dwc3_msm_extcon_register` first reads extcon initial state at probe (:4810-4819), and if `EXTCON_USB=1` then vbus_active=true ⇒ **skips the dpdm-skip condition and directly queues sm_work**; if EXTCON_USB=0 at that moment and dpdm is already enabled ⇒ sm_work is parked until an event (dpdm DISABLE→:5263-5267, or an ID event: 4637-4666 which does not check dr_mode). This is the runtime unknown of "whether the state machine self-starts on the current connection" (see §6).

**Conclusion wording boundary**: on stock DT, the UDC **may** appear autonomously in all three forms (A/B1), and B2 is the host-role risk branch; which branch runs depends on the runtime GSNPSID/OSTS readings, which cannot be replaced by static analysis. The old report's "OTG gadget never runs" prediction is invalid as a gate.

### 1.2 Scheme A (target DT, recommended): child `dr_mode="otg"` + `usb-role-switch`

- Draft: `draft/dt-child-otg-role-switch.dts.txt` (unapplied, only changes the child node's last property block; parent node untouched).
- Isomorphism with the same 5.15 reference tree: `qcom/proprietary/devicetree/qcom/kalama-usb.dtsi:81-83` is exactly `dr_mode="otg"; usb-role-switch;`.
- Property support verified in the exact kernel: "otg" ∈ `usb_dr_modes` (common.c); `usb-role-switch` consumed by drd.c:569-571; `role-switch-default-mode` supported by `usb_get_role_switch_default_mode` (common.c:204-221, absent ⇒ default PERIPHERAL per drd.c:541-547).
- Runtime chain (static prediction): glue parses OTG (restores vbus notifier gate :4721-4724, restart gate :2963-2965, LPM suspend protection :3925-3936); probe-time extcon initial state vbus=1 → `queue_work(resume_work)` → `dwc3_resume_work` (:3940+) → `dwc3_ext_event_notify` → sm_work → UNDEFINED → `pm_runtime_resume_and_get(parent)` (clocks/gdsc/icc, `dwc3_msm_resume`) → `dwc3_msm_core_init` → HS/SS `usb_phy_init` → `of_platform_populate` synchronous child probe → `dwc3_drd_init`→`dwc3_setup_role_switch` → default PERIPHERAL → `dwc3_set_mode(DEVICE)` (core.c:275-282, **only takes effect when dr_mode==OTG**) → async drd_work → `__dwc3_set_mode` → `dwc3_gadget_init` ⇒ **UDC at/near child probe**; child role sw registered as `/sys/class/usb_role/a600000.dwc3-role-switch` (`roles/class.c:345` `%s-role-switch`, child desc has no .name ⇒ uses dev_name). The glue then `find_by_fwnode` gets a non-NULL `dwc3_drd_sw` ⇒ full role control (extcon-driven + sysfs mode).
- Forced-peripheral branch turned off: presence of usb-role-switch makes the condition at core.c:84-90 false ⇒ the kmsg of this scheme **must not** contain `Configuration mismatch` (this is also a discrimination criterion).
- **No source patches needed (0 patches)**.

### 1.3 Scheme B (legacy drd + glue alias) and comparison

Scheme B = keep child `dr_mode="drd"`, patch the glue at :5688-5692 to normalize "drd"→"otg" (old report `patch/drd-alias-glue-only.patch`, still not applied). Effect: glue-side OTG gates fully restored, but the **child path is completely unchanged** — still the A/B1/B2 branch tree, and role control remains NULL (the alias patch does not register a role switch). If UDC+role control is the goal, Scheme B still has to add the child's `usb-role-switch` (i.e. half of Scheme A), and at that point the child `dr_mode` can just be changed to "otg" directly, making the alias patch redundant.

| Dimension | Scheme A (target DT) | Scheme B (drd+glue alias) |
|---|---|---|
| Source patches | **0** | 1 (glue parse alias; non-upstream semantics) |
| glue dr_mode | OTG | OTG (via alias) |
| Child resolution | OTG + role switch, default DEVICE | UNKNOWN→OTG, no role switch |
| UDC timing | drd_work after child probe, default DEVICE | Branch-dependent: A=at child probe (sticky PERIPHERAL); B1=depends on OSTS; B2=host risk |
| Role control | extcon + sysfs mode + child role sw | **none** (dwc3_drd_sw NULL silent) |
| VBUS/restart/suspend gates | restored | restored (glue side) |
| Forced-gadget warning line | must not appear | depends on branch (A appears) |
| Stock DTBO overwrite risk | none (fragments don't touch the child) | none |
| Default-role risk | default DEVICE (safe) | B2 may default to HOST (see 1.4) |

**Decision**: prefer Scheme A (standard, zero patches, restores all gates, yields controllable roles). Scheme B is only a fallback if rebuilding the base DTB were impossible (it isn't — the base DTB is built by this project, current gate uses `candidate/dtb-v3e.dtb`). Do not touch the global `usb_dr_modes` (common parser) — adding a "drd" string to common.c would affect all `usb_get_dr_mode` consumers, unnecessary (the old report's conclusion on this point holds).

### 1.4 Default role device vs host risk and host-side expectations on the current connection (no device manipulated)

Current connection = runner host PC, device as sink. On that connection:
- **Scheme A**: default DEVICE; after gadget bind the host side should see a **new** USB device (reviewed VID:PID, ≠22d9:2767), enumerated as CDC-ACM, VBUS supplied by the host side, no VBUS sourcing into the PC from this side. Only remaining role-flip path: PDPHY extcon emits `EXTCON_USB_HOST=1` (adapter misdetect), after which the glue switches HOST and sources VBUS (low probability; same code shape as 4.19 stock which has long run safely on the same cable semantics).
- **Branch B2** (stock DT + IP<DWC3 330A + OSTS reads 0): the child **autonomously enters host role**: xhci platform registration + `otg_set_vbus(true)` ⇒ real risk of driving VBUS into the host port; and on stock DT there is **no software path** to pull back to DEVICE (no role switch). If this branch is hit in phase D2R: record evidence, do not force it back, let the phase end. This is exactly the reason Scheme A is recommended.
- **Branch A** (forced-peripheral): default DEVICE, no host risk, but role semantics frozen (no role control).
- Host-side expectation for all cases: the new 5.15 identity appears only in the 5.15 session window; the 4.19 reader (22d9:2767) appears only after returning to stock; both are distinguishable (see §3).

### 1.5 Base+stock overlay applicability boundary

Base DTB is project-built; stock DTBO's USB0-related fragments only target the **parent** (fragment@9→`usb0`=`/soc/ssusb@a600000`, adds extcon only) and the SS PHY (fragment@10→`usb_qmp_dp_phy`=`/soc/ssphy@88e8000`); **no fragment targets the dwc3 child** ⇒ child node property additions/modifications in the next base-DTB build variant survive the stock overlay. The change is fastboot-boot temporary, does not write any partition. The parent node **must not** get `usb-role-switch` added (that would make the glue register its own role switch and change default-mode semantics, :6092-6111).

## 2. Task 2: actual artifact observability audit

### 2.1 Compilation-level facts (stronger than the old report: artifact-level verification)

- Exact kernel: IKCONFIG `# CONFIG_DYNAMIC_DEBUG is not set` + `CONFIG_DYNAMIC_DEBUG_CORE=y` (:6721-6722); vendor module build .config likewise (:7551-7552). ⇒ `dev_dbg` is compiled out as no-op in **both** builds.
- `dwc3-msm.ko` has no `__dyndbg` section (readelf -S verified 0, evidence/dwc3-msm-ko-observability.txt).
- Old report's gate lines **re-verified as unusable**: `Adding to IOMMU failed` (of_iommu dev_dbg) is absent from vmlinux strings; composite's `%s config #%d: %s` (DBG) absent. Main review correction #4 holds.
- Sm_work/resume_work/XCVR-type glue diagnostics do **not** go into kmsg but exist as IPC log formats (verified in .ko strings: `XCVR: ID set` etc. are `ipc_log_string` strings, debug-ipc.h:170-173). **qcom_ipc_logging.ko is already in the current 31-module package**; the glue at probe `ipc_log_context_create` creates `a600000_ssusb`/`_reg_dumps`/`_trace` contexts (:5496+); the exact kernel `CONFIG_DEBUG_FS=y`(:6762) ⇒ `/sys/kernel/debug/ipc_logging/a600000_ssusb/log` is a readable backchannel (needs debugfs mount; pure userspace read, no code changes).

### 2.2 Existing always-on kmsg marker inventory (all verified present in actual artifacts)

glue (dwc3-msm.ko, evidence/dwc3-msm-ko-observability.txt):
(a) probe/parse stage: `unable to get hsphy/ssphy device`, `no extcon provide`(dev_info), `no extcon device found`, `error getting clock or gdsc.`, `get_irq for %s failed`, `need pwr_event_irq exiting L1`;
(b) core_init stage: `failed to init HS PHY`/`failed to init SS PHY`, `failed to find dwc3 child`, `failed to add create dwc3 core`, `failed to get dwc3 platform device`, `Failed to get dwc3 device`, `Failed to set mode`(-EAGAIN gate);
(c) role-switch: `failed to find dwc3 drd role switch` — **only prints on IS_ERR; the NULL case is completely silent** (find_by_fwnode returns NULL, not ERR);
(d) post-init IDLE direct markers: `dwc3 msm iommu fault handler registered`(dev_info)/`dwc3 msm iommu domain not available`(dev_err) — proving sm_work completed core_init and entered IDLE; then `DWC3 exited from low power mode`/`DWC3 in low power mode`(dev_info);
(e) role changes: **OPLUS_FEATURE_CHG_BASIC dev_err `%s: cur_role:%s new_role:%s`** (:4883-4887, present in .ko — every role request has a line); `Turn on host: FORCE_GEN1_MASK`, `USB bus reset recovery triggered`, `dwc3 gadget lpm : %s…`(pr_info).

built-in core (vmlinux, evidence/vmlinux-core-observability.txt):
`Configuration mismatch. dr_mode forced to %s` (branch-A discriminator); `this is not a DesignWare USB3 DRD Core`; `failed to initialize core/gadget/dual-role/host` (dev_err_probe); `failed to allocate event buffers`/`can't allocate event buffer`; `failed to allocate ep0 trb`/`failed to allocate trb pool for %s`/`failed to request irq #%d --> %d`; `ep0 out start transfer failed: %d` (first ep0 transfer failure = first visible DMA layer fault point); gadget bind success `gadget: configfs-gadget ready` (composite.c:2409 dev_info `"%s ready"`, composite->name=`configfs-gadget`, configfs.c:1743); bind failure `UDC core: couldn't find an available UDC or it's busy: %d`/`…added [%s] to list of pending drivers` (udc/core.c:1579 pr_info).

sysfs (all existing, no code changes):
- `/sys/bus/platform/devices/a600000.ssusb/driver`→`msm-dwc3` (**probe success is otherwise completely silent**, this symlink is the only direct proof);
- `/sys/bus/platform/devices/a600000.ssusb/{mode,orientation,speed,bus_vote,enable_l1_suspend,…}` (driver `.dev_groups`, :7349; **mode can be read for current role and written with `peripheral`/`host` to initiate a role request** — mode_store→dwc3_msm_set_role→ext_event_notify→sm_work, which is exactly the **existing userspace self-start/rescue path when parked in §1.1 item 7**);
- `/sys/class/udc/a600000.dwc3/{state,function,current_speed,maximum_speed}` (UDC registered ⇒ existence is itself acceptance); UDC name = dev_name=`a600000.dwc3` (udc/core.c:1313);
- Scheme A only: `/sys/class/usb_role/a600000.dwc3-role-switch` (class name `usb_role`, roles/class.c:396; child desc has no name ⇒ `%s-role-switch`); userspace read-only (desc.allow_userspace_control not set);
- `/sys/class/extcon/*` (pdphy/eud states); `/sys/kernel/debug/devices_deferred` (dd.c prints name+deferred_probe_reason);
- debugfs IPC logs (see 2.1).

### 2.3 Coverage gaps and the private diagnostics draft

Gaps (all belonging to "must be runtime-discriminated but kmsg-invisible"): the value of the glue's parsed dr_mode; the child's ip/revision/version_type; current/desired role; the NULL-vs-valid role-switch pointers. Filling approach in order of preference:
1. **Zero-code discrimination** (usable first): forced-line present/absent + `udc`/`usb_role` sysfs presence + mode readback + OPLUS role lines + iommu-domain line, which already covers branch discrimination (§ matrix D2R);
2. **Private minimal glue diagnostics draft** `draft/dwc3-msm-minimal-diag.draft.patch` (not applied, not compiled): 5 `dev_info` callsites only, zero MMIO (only reads `dwc->ip/revision/version_type/dr_mode/current_dr_role/desired_dr_role/role_sw` and mdwc fields, all of which are struct fields the core has already populated when `of_platform_populate` returns); outputs exactly parse branch/IP version/current+desired role/role-switch pointer state/first error (`core_init failed ret=%d`, the preceding dev_err already names the failing step); anchors :5645/:5690/:6142/:6940/:6949 all verified against the current tree. Whether to apply it is decided by a later review — this task does not authorize compilation.

## 3. Task 3: 5.15 UDC + gadget host-enumeration acceptance (minimum function closure)

### 3.1 Function closure: the exact kernel already contains everything; zero new kernel components

Verified from the exact vmlinux IKCONFIG (evidence/ikconfig-gadget-excerpt.txt) and nm/strings:
`CONFIG_USB_GADGET=y`(:4662), `USB_LIBCOMPOSITE=y`(:4692), `USB_F_ACM=y`(:4693)+`USB_CONFIGFS_ACM=y`(:4712), `USB_F_FS=y`(:4702)+`USB_CONFIGFS_F_FS=y`(:4721), `USB_CONFIGFS=y`(:4709)+UEVENT(:4710), `CONFIG_CONFIGFS_FS=y`(:6178), `CONFIG_DEBUG_FS=y`(:6762), `CONFIG_PSTORE_RAM=y`(:6214), `USB_ROLE_SWITCH=y`(:4779); `acm_bind`/`composite_bind`/`dwc3_gadget_init`/`dwc3_drd_init`/`usb_add_gadget_udc`/`usb_role_switch_register` all in vmlinux; f_acm.c:854 `DECLARE_USB_FUNCTION_INIT(acm,…)`, f_fs.c:3903 ditto for `ffs` ⇒ **built-in function drivers auto-register at boot**. Therefore configfs+ACM (or FFS) gadget needs **no new modules, no new built-ins**; still missing are only the controller-stage modules (redriver/dwc3-msm + D0/D1 providers, planned separately by others). `usb_f_diag.ko` is not needed; mass-storage is explicitly not instantiated; no adbd/Android userspace; no partition/userdata writes; no ADC reads or charging-policy changes.

### 3.2 Acceptance path (draft only, `draft/gadget-acceptance-commands.draft.sh`, not run)

Preconditions: D0/D1/D2/D3 PASS (see matrix) + **G0 IOMMU/DMA audit gate closed** (enumeration itself is ep0 TRB DMA, §4; before G0 closes, step 5+ must not run).
Order and key points (all RAM-only):
1. mount configfs (`/sys/kernel/config`), write an FX3DIAG line per step;
2. create `usb_gadget/g515acc`: idVendor/idProduct use **reviewed values ≠22d9:2767** (placeholder 1209:0515, matching the existing host watcher pattern `exp-boot1/watch-acm.sh`); bcdUSB=0x0200 (HS enumeration suffices, independent of SSPHY lane state); bcdDevice incremented per attempt;
3. instantiate `functions/acm.0` + `configs/b.1` + `strings/0x409`, strings embed the **runtime-read-back** `/proc/sys/kernel/osrelease` (= `5.15.197-o-g5f6c469e916c-dirty`) and RUN_ID — hardcoding is forbidden so that any 4.19 capture can never satisfy the validator;
4. `echo a600000.dwc3 > …/UDC` bind: success triples = kmsg `gadget: configfs-gadget ready` + sysfs `udc/…/state` reaches `Configured` + OPLUS role line; failure markers are the two always-on UDC core lines;
5. device side waits for state=Configured with a hard 45s timeout; host side (runner, existing watch pattern) polls new VID:PID with a **180s** timeout, on hit records `515-GADGET-APPEARED`+iProduct/iSerial/bcdDevice/bInterfaceClass(02);
6. (optional, beyond the enumeration minimum) ACM ttyGS0 echo single loop — L3 DMA layer, needs a manual mknod (`CONFIG_DEVTMPFS` unset, read major from /proc/devices);
7. `FX3DIAG: SESSION-END` then enters the existing reboot-to-stock flow unchanged: no retry, no second arm, STOP_ALL_TESTS untouched, nothing persistent written to the device so there is nothing to "restore".

**5.15 identity distinguishability (fivefold)**: VID:PID≠22d9:2767; iProduct contains runtime osrelease+RUN_ID; host-side hit timestamped inside the 5.15 session window (4.19 reader appears only after stock restore, validator rejects 22d9:2767 as 5.15 evidence); bcdDevice versioned per attempt; device-side DBGC window contains the bind/ready/Configured/SESSION-END sequence. **The 4.19 FFS reader (22d9:2767) and capture return values are still used only as the collection-chain evidence**, not as USB success.

**Final kexec collection preservation**: all device-side markers land in the existing DBGC 4MiB pstore window via `/dev/kmsg` **before** the kexec handoff (DeepSeek domain); the capture format and kexec flow need no changes — this is the "preservation" requirement's fulfillment method. Fallback (if any future review requires enumeration before kexec): markers are likewise retained by the same pstore window; ordering is the implementer's call.

If enumeration cannot be completed under the current frozen image: the only missing pieces are the controller-stage modules and the G0 gate (see matrix), **no recommendation to rebuild the whole kernel**; alternatives: FFS function (CONFIGFS_F_FS built-in, reusing the ffswriter-shape ep0 userspace protocol, larger init change, documented as backup).

## 4. Task 4: IOMMU as an unaudited independent precondition (DMA layering)

Not re-reviewing SMMU implementation, not changing policy; only giving "when DMA is really allocated/submitted" and the thresholds. Software timeout direct-mapping (of_iommu ETIMEDOUT chain, old report §3, main review correction #5 accepted) ≠ hardware DMA correctness; bootloader translation state **unknown** (`qcom,skip-init` is a necessary but not sufficient hint; it must never be claimed as bypass).

| Layer | When actually touched | Content | Acceptance meaning |
|---|---|---|---|
| L0 glue probe | `a600000.ssusb` device_add→of_dma_configure | **No allocation**; DMA policy (direct-map vs SMMU) locked in here: ARM_SMMU=n, module unloaded, initcalls_done, deferred_probe_timeout=0 ⇒ ETIMEDOUT⇒direct-map | Silent in kmsg (`Adding to IOMMU failed` is dev_dbg compiled out, artifact-level verified); policy decision must be reviewed and recorded, not an "acceptance" |
| L1 child/core probe | `dwc3_probe`→`dwc3_alloc_event_buffers` | `dma_alloc_coherent(sysdev=parent, core.c:416)` (sysdev=parent due to `linux,sysdev_is_parent`); core_init→`event_buffers_setup` submits GEVNTADR; **from then on the device hardware DMA-writes events into the buffer** | **The first real hardware DMA starts at L1, not L3**; "controller-only" acceptance already exercises DMA; wrong translation state manifests here (event timeout/corruption), not just at bulk data |
| L2 gadget init/UDC registration | `dwc3_gadget_init` | ep0_trb (gadget.c:4516), per-ep TRB pool (:503), bounce (:4531) all dma_alloc_coherent; irq(:2880); UDC device_add; **enumeration executes ep0 control TRBs** | Enumeration acceptance ⇒ first TRB execution, must be gated on G0 |
| L3 real data | ACM bulk | ttyGS data path (optional layer) | Beyond the enumeration minimum |

Required thresholds:
- **Before L1**: a reviewed, recorded DMA-policy decision (either explicitly accept the risk of a direct-map trial, or take the SMMU module line as a separate **new hardware init stage** first — closure/order arm_smmu→qcom_iommu_util→iommu-logger before dwc3-msm, per old report §3; this report does not re-audit that line, nor does it deem it ready);
- **Before L2/enumeration**: in the same session, the L1 event path is proven live (post-init IDLE marker appears, no event timeout/corruption lines);
- **Do not recommend directly enabling USB DMA as trial-and-error**; bootloader state retained as unknown. Therefore this report **does not claim functional acceptance is currently executable** — G1 is marked blocked-by-G0 in the matrix.

## 5. Phased path and matrix summary (machine-readable version: `phases-acceptance-matrix.json`)

D0 SSPHY+USB0 clocks (Devin) → D1 EUD/SCM gate (DeepSeek; **hard precondition**: the parent's extcon pair <pdphy,eud> must both be registered, otherwise the glue probe defers) → D2 controller release (redriver→dwc3-msm; **role scheme recommended = A, draft already delivered**) → D2R runtime branch discrimination (zero-code markers preferred; diag draft pending review) → D3 UDC registration acceptance (no gadget bind) → G0 IOMMU/DMA audit gate (external, blocking) → G1 configfs gadget bind + host enumeration (draft commands, fivefold identity, 45s/180s hard timeouts, stock recovery unchanged) → G2 optional ACM data loop. Each phase's judgment basis, timeout, and evidence channels are itemized in the JSON; all commands/patches are drafts, none run.

## 6. Static facts / predictions / unknowns

**Static facts** (file:line re-verified, artifacts anchored by SHA): all line numbers in §0-§4 (core.c/drd.c/roles/class.c/of property.c/dd.c/gadget.c/ep0.c/composite.c/udc core.c/dwc3-msm-core.c/debug-ipc.h); both builds' DYNAMIC_DEBUG=n; always-on string inventories; ikconfig gadget closure; vmlinux symbol list; parent/child effective nodes and DTBO fragment targets; three-layer DMA allocation sites; glue probe self-start conditions; sysfs/IPC observability surface; current baseline's 31-module list and SHAs; 88eb000 vs 88e8000 observation.

**Predictions** (static reasoning, not executed): under Scheme A, UDC registers at/near child probe and the forced warning line is absent; on the current cable-connected connection (EXTCON_USB=1 at glue probe) both schemes' state machines self-start; probe-time parking has a sysfs mode rescue path; G1 marker triples and fivefold identity discriminability; sm_work after D3 enters LPM with `DWC3 in low power mode`.

**Unknowns** (must be resolved at runtime, no static substitute): kona's GSNPSID/ip/revision/version_type (decides branch A vs B, the sole purpose of the D2R phase); OSTS CONIDSTS reading in the unlikely B branch (decides B1 vs B2); EXTCON_USB instantaneous state at glue probe + dpdm enabled state (decides self-start vs parking); bootloader SMMU translation state (decides whether direct-mapping holds at L1); whether PDPHY emits EXTCON_USB_HOST mid-session; EUD/SCM reads (DeepSeek). **UDC absence is not a tried failure**; likewise this report makes no claim that any functional acceptance is already executable (G1 blocked on G0).

## 7. Deliverables index

| File | Content |
|---|---|
| `report.md` | This report |
| `phases-acceptance-matrix.json` | Machine-readable phases/acceptance/thresholds/unknowns matrix (D0-D3,G0-G2 + scheme comparison + DMA layering + observability inventory) |
| `draft/dt-child-otg-role-switch.dts.txt` | Scheme A minimal DT draft (unapplied; only modifies child node; includes boundaries and expected effects) |
| `draft/dwc3-msm-minimal-diag.draft.patch` | Private minimal glue diagnostics draft (unapplied, not compiled; dev_info only, zero MMIO; anchor line numbers verified) |
| `draft/gadget-acceptance-commands.draft.sh` | G1 acceptance command draft (not run; order/mounts/fields/UDC bind/identity/timeouts/stock recovery) |
| `evidence/ikconfig-gadget-excerpt.txt` | Exact vmlinux IKCONFIG key lines (gadget/configfs/role/debugfs/iommu) |
| `evidence/vmlinux-core-observability.txt` | vmlinux symbols + always-on strings + absent-string verification (dev_dbg compiled out) |
| `evidence/dwc3-msm-ko-observability.txt` | dwc3-msm.ko modinfo + always-on strings + IPC-log strings + no __dyndbg |
| `evidence/vendor-module-build-config.txt` | Vendor build .config key lines + release-string identity anchor (banner vs vermagic) |
| `evidence/effective-dt-usb-nodes.txt` | Effective-tree parent/child node verbatim + DTBO fragment@9/@10 + phy phandle anchors |
| `SHA256SUMS.txt` | SHA256 manifest of all deliverables in this directory |

Execution boundary restated: all of the above are research/draft products, directly usable by subsequent implementation tasks; this task authorizes no device or source-code fixes.
