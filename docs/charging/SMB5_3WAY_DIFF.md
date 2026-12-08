# Three-way SMB5 comparison

**SOURCE_VERIFIED** — A is the retained Qualcomm 4.19 pair in the latest maintained tree, B is the in-use OPLUS replacement from the same tree, and C is the identified downstream 5.15 donor. **UNVERIFIED** independent CAF release equivalence for A. The A/C shorthand platform and lib means qpnp-smb5.c and smb5-lib.c. [Paths and provenance](GOLDEN_BASELINE.md).

| Category | A → B → C source evidence | Route A disposition |
| --- | --- | --- |
| PMIC register / hardware control | **SOURCE_VERIFIED** A initializes Qualcomm PMIC/regmap (A/platform:3553). B combines platform and library and selects board operations by gauge/cell topology (B:23–30,17164–17210). C has regmap and separate IIO (C/platform:3016–3062). | **KEEP** C PMIC owner and Path1 board match. **PORT** board operations through a typed API. **DROP** duplicate register access. |
| USB attach/detach | **SOURCE_VERIFIED** A/lib:5635 handles plug IRQ. B runs fast-charge and DPDM cleanup (B:7040–7259). C/lib:5656–5744 handles DPDM and plug/detach. | **KEEP** C IRQ and presence. **ADAPT** B's cancellation to session events. |
| APSD | **SOURCE_VERIFIED** A/lib:5844 handles source change. B adds OPLUS reclassification and switch state (B:2116–2135,7456–7506). C/lib:1129–1190,5932–5954 exposes APSD and DPDM path. | **KEEP** C default BC1.2. **ADAPT** serialized VOOC/data mux arbitration. |
| Type-C | **SOURCE_VERIFIED** A/platform:2148 and A/lib:6504 handle setup/attach. B adds board CC and fault resources (B:8194,11547–11588). C/platform:2861 and C/lib:6254 register class and check role. | **KEEP** C CC owner. **PORT** board detection/fault semantics. **DROP** second role owner. |
| PD policy | **SOURCE_VERIFIED** A/lib:4620 sets PD active. B:16713–16764,17070–17161 couples PDO selection to converter control and private SVID handling. C/lib:4730 and C/platform:2909–2947 use the deployed IIO interface. | **KEEP** C USBPD/PDPHY. **ADAPT** confirmed-contract and typed request API. **UNVERIFIED** private SVID/PPS parity. |
| DWC3 / extcon / role switch | **SOURCE_VERIFIED** A/lib:316, B:1208, C/lib:319 implement extcon state. The deployed dependency includes HS PHY DPDM, SMB5, USBPD/PDPHY, SSPHY and DWC3 (E/hsphy-dpdm-smb5-20261129/report/INHERITED_RUNTIME_EVIDENCE.md:18–43, E/bringup-20261207/chg/FAST_CHARGE_AUDIT.md:18–19). | **KEEP** existing publishers and consumers. **DROP** duplicate or synthetic role publication. |
| Charger ID | **SOURCE_VERIFIED** A and C classify USB via APSD (A/lib:5844, C/lib:1129–1190). B adds charger-ID ADC and GPIO/pinctrl (B:10438–10618). | **PORT** the board path. **ADAPT** ownership against APSD, data and VOOC. |
| VOOC arbitration | **SOURCE_VERIFIED** A/lib:4620 is generic PD, B:7080–7115,17164–17210 carries board VOOC cleanup and charger operation selection, C/lib:4793–4840 carries generic PD/PPS and optional pump selection. | **PORT** the original V1 policy with adapted transport. **DROP** the reduced-protocol route. Default gate closed. |
| Votables | **SOURCE_VERIFIED** A/lib:7944, B:9949, C/lib:8139 share 16 literal names. A alone has QNOVO_DISABLE in the measured scope. C adds BAT_TEMP_IRQ_DISABLE relative to B. Identical names still require checking each client, vote reducer, application and rollback. | **KEEP** C voting registry and safety clients. **ADAPT** named client votes, physical MP2650 enforcement and detach withdrawal. |
| USB connector thermal | **SOURCE_VERIFIED** A and C carry PMIC temperature/mitigation paths. B adds board sensors, monitor and discharge (B:11228–11257,11547–11736, V1/charger_ic/oplus_usbtemp.c:170–333,620–841; C/lib:4264; A/lib thermal anchors in JSON). | **PORT** board sampling, fault latch and recovery. **ADAPT** ordered source shutdown/discharge. |
| Battery safety | **SOURCE_VERIFIED** A/Makefile:4–8 and Path1/Kbuild:2 include JEITA helpers, C/lib:8139–8275 provides policy votes, B adds real auth/HMAC, dual-cell, short, timeout and failure actions (V1/oplus_charger.c:8389–8469,9182–9253; V1/gauge_ic/oplus_bq27541.c:6046–6064). | **KEEP** PMIC protections. **PORT** pack/cell and converter protection. **UNVERIFIED** limits until verified against actual pack. |
| Suspend/resume | **SOURCE_VERIFIED** B:16887–16932,17666 binds RTC/SOC callbacks. A/platform:3804–3816 and C/platform:3274–3287 do not bind the OPLUS lifecycle. | **ADAPT** elapsed time, sample freshness and session fencing. Keep USB PM changes separate. |
| Shutdown/remove | **SOURCE_VERIFIED** A/platform:3763–3802 and C/platform:3217–3253 handle teardown. B:17596–17653 adds vendor actions. Path1 quiesce adds APID31 handling (E/apid31-quiesce-v2-20261129/REBUILD.md:21–31). | **KEEP** reviewed Path1 shutdown. **ADAPT** V1 reverse teardown, timer/work cancellation and safe recovery. **UNVERIFIED** live parity. |
| Power-supply ABI | **SOURCE_VERIFIED** A has legacy arrays, B:12594,13079,13201,13435,13573,13618 adds board ABI and OPLUS class, C/platform:831,979,1080,1194,2922 defines four smaller arrays and IIO. | **KEEP** C supplies/core ABI. **ADAPT** verified ColorOS attributes. **DROP** fake values, private enum-number reuse and a second battery supply. |

## Static measurements

**SOURCE_VERIFIED** — The evidence collector counts unique names and all preprocessor arms for the two A/C files and the composite B file. DT literals, call/definition identifiers and array constants are source-review measures. The JSON contains exact names and edges. [Evidence, smb5_metrics](evidence/phase0-3.json).

| Measure | A | B | C | B/C delta |
| --- | ---: | ---: | ---: | --- |
| Platform/library LOC | 12,128 | 17,678 | 11,814 | Full port carries B's 17,678 lines of review surface |
| DT binding literals | 61 | 70 | 63 | 55 shared, 15 B-only, 8 C-only |
| Named IRQ table entries | 64 | 64 | 64 | All names shared. Ownership and wake behavior still differ by implementation |
| Literal votable names | 17 | 16 | 17 | 16 shared, 1 C-only |
| Distinct properties in arrays | 86 | 84 | 27 | 24 shared, 60 B-only, 3 C-only |
| Distinct oplus_, usbpd_, iio_ call/definition identifiers | 3 | 184 | 5 | Review proxy including internal and conditional code |

**SOURCE_VERIFIED** — A→C across the platform, library and corresponding headers is +1,299/−1,669 by git diff --no-index. C→Path1's two source files are +139/−14 and both headers compare equal. **INFERRED** — This establishes the cost of the existing compatibility slice. Final bridge LOC remains **UNVERIFIED**.
