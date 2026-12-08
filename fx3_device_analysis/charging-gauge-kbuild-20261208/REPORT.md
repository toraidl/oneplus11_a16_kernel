# Find X3 gauge slice external Kbuild gate

**Status: FAILED.** The pinned 5.15 external Kbuild reached the expected
Clang r450784e toolchain, but compilation stopped in the first gauge object
before the BQ27541/SH366002 objects, gauge-module link, or modpost. The failure
is recorded in [kbuild.log](evidence/kbuild.log) and
[blockers.txt](evidence/blockers.txt). No `fx3_oplus_gauge.ko` was produced.
This is a source/API integration failure, not a successful module gate.

## Inputs and scope

- Worktree branch: `t3/fx3-gauge-kbuild-gate`; initial worktree HEAD was
  `c5473957b9128e59077ed5f0bf3225f58e3b0811`, whose history includes the
  requested registry base commit `05121a389`.
- 4.19 reference: maintained OPLUS tree at
  `8e94f0df0ba0f1f08748d3c5d4a02fcdf2475cf4`, read-only.
- 5.15 source/output: the pinned `review-ksu-20261205/build-v3.2.2/e5-src`
  and `out-ksu` inputs. Image, `.config`, and `Module.symvers` SHA-256 values
  are recorded before and after in
  [input-identities.txt](evidence/input-identities.txt) and
  [input-hashes-after.txt](evidence/input-hashes-after.txt); all three hashes
  remained identical to the specified values.
- CFI, ThinLTO, and MODVERSIONS remain active. The exact `.config` has
  `CONFIG_CFI_CLANG=y`, `CONFIG_LTO_CLANG_THIN=y`, and
  `CONFIG_MODVERSIONS=y`. The observed compile command contains
  `-fsanitize=cfi` and `-flto=thin`; no CFI/config/CRC bypass was used.
- No device, ADB, fastboot, module insertion, install, packaging, or kernel
  tree modification was performed. Kbuild mounted the kernel source/output
  read-only and wrote only under this delivery's ignored `artifacts/` path.

## Source inventory

The board-facing source units selected are `oplus_gauge.c`,
`gauge_ic/oplus_bq27541.c`, and `gauge_ic/oplus_sh366002.c`, with their headers.
The BQ driver family is selected in the 4.19 gauge Makefile alongside the
SH366002 helper. We retained the full BQ family translation unit rather than
pruning its BQ28Z610 protection/authentication paths. Its actual transitive
headers and OPLUS helper contracts are enumerated in
[source-inventory.txt](evidence/source-inventory.txt).

The 4.19 `bq27541_parse_dt()` selects BQ28Z610 through
`qcom,batt_bq28z610` and the optional balancing property; the audit maps the
client to `888000:0x55` and a two-cell board. The gauge files do not directly
call `get_project()`, `is_project()`, `get_prj()`, or
`get_Oplus_Boot_Mode()`. They do reach real engineering/PTCRB temperature
policy and RF-FTM register-access gates. There is no project-20061 constant or
boot-mode substitution in this slice.

Kconfig and source Makefile conditions are captured in
[source-inventory.txt](evidence/source-inventory.txt). The external build adds
`CONFIG_OPLUS_SM8250_CHARGER` only as a preprocessor selector for the 4.19
Kona header branch; it does not change the pinned kernel `.config`.

## Hardware-closed module shape

The staged Kbuild contains only the gauge core, BQ27541 family, SH366002
helper, and a provider lifecycle declaration. `fx3_gauge_provider_init()`
registers and publishes `FX3_PROVIDER_ID_GAUGE`; its only readiness result is
`-EAGAIN` (not ready). Exit unregisters and drains that declaration.

The staged BQ source removes the 4.19 `of_match_table`, I²C ID table,
`MODULE_DEVICE_TABLE`, `module_i2c_driver()`, and callable
`bq27541_driver_init()/exit()` registration path. The probe body remains in
source for review, marked unused, but has no driver/table reference in this
gate. Because no ELF module linked, this is source-level evidence only; the
required final ELF reachability proof was not possible.

## Build and verification outcome

The external provider-registry dependency was rebuilt from its read-only
source into this delivery's scratch output using the same exact 5.15 tree; its
six API exports were present in the locally generated registry
`Module.symvers`. The gauge build then failed while compiling
`oplus_gauge.o`. The compiler found the old SM8250 header's by-value
`struct usbpd_svid_handler` and `enum power_supply_typec_power_role` undefined
in the target API. The target does provide `enum typec_role`; no
`usbpd_svid_handler` definition exists in the target source. A second source
blocker is direct access to the private OPLUS charger struct's
`authenticate` field. Exact lines and fix shapes are in
[blockers.txt](evidence/blockers.txt).

The pinned `Module.symvers` also has no exports for representative
engineering-version, RF-FTM, switching, VOOC, PPS/UFCS, or tracking helpers
referenced by the gauge source. Their final import count is unknown because
LTO and modpost never received a compiled gauge object.

| Gate item | Result |
| --- | --- |
| Kbuild source compilation | FAILED at `oplus_gauge.o` |
| Gauge module / `.ko` hash | Not produced |
| Gauge strict modpost | Not reached |
| Gauge imports / kernel CRCs | 0 checked; no `.ko` |
| `module_layout` CRC | Not checked |
| Gauge exports / namespaces | 0 checked; no `.ko` |
| Gauge vermagic / ELF arch / type | Not checked |
| Gauge CFI/ThinLTO linked module | Not reached; compile flags were present |
| Hardware registration path | Removed from staged source; ELF proof unavailable |

The evidence directory contains the attempted build log and explicit
`NOT PRODUCED` records for `modinfo`, `nm`, `readelf`, `modprobe --show-modversions`,
and CRC/export inspection. The verification script fails closed when the
module is absent; after the interrupted run was resumed, that script was
executed again and exited 2 with the same fail-closed inventory. The build
itself was not rerun because the pinned first failure log already contained
the complete compile failure and rerunning it would only overwrite evidence.

Three additional audits close the static evidence gaps without changing the
result: [helper-symvers-check.txt](evidence/helper-symvers-check.txt) parses
the exact pinned `Module.symvers` and records 29 absent OPLUS helper symbols
plus the present `module_layout` positive control;
[probe-closure-source-audit.txt](evidence/probe-closure-source-audit.txt)
records the source-level absence of an OF/I2C registration path while keeping
the ELF proof explicitly open; and
[api-blocker-excerpts.txt](evidence/api-blocker-excerpts.txt) preserves the
exact file:line excerpts behind the blockers.

`SHA256SUMS` records source/script/evidence hashes. There is no local gauge
`.ko` hash because no `fx3_oplus_gauge.ko` was produced. The registry `.ko`
remains an ignored scratch build artifact and is not the gauge artifact.

## Smallest next step

Define the narrow typed gauge-to-charger inputs for authentication/SOC
selection and the real engineering-mode/RF-FTM/protection helper contracts.
Remove the gauge dependency on the full private `oplus_charger.h` layout,
without copying private structs, then rebuild against the same pinned output.
Only after the C objects compile should the gate proceed to strict modpost,
complete import/CRC/export verification, and final ELF proof that no I²C/OF
probe path is reachable.
