# E5 audio cohort v8 — APR client and dependency slice

**Status: partial E5-ABI-verified candidate; not deployable.** The patch redirects the legacy APR call sites through the new client shim and removes the duplicate q6 readiness definition/export from donor source. The adapter object and loader ELF were built against the E5 target. The final q6/USF ELFs and complete 23-module ELF audit were not produced because the E5 audio source build stops on the absent legacy ION header. The manifest labels this boundary explicitly.

## Target and ownership

- E5 target release: `5.15.197-o-g5f6c469e916c-dirty`; expected vermagic is pinned in the manifest. Target `vmlinux` SHA-256: `e301aa127094b0c4226fb79b5f3b4f2b0b53b0bcda638233e6c4f88a5c48bb92`. The adapter/loader builds use `review-e5aw-dmaheap-20261202/kernel`. I checked the similarly named v5 `work/vendor-out` and `work/dlkm-probe/vendor-out`; both report the non-loadable `g8b939bbf6d30` release, so neither was used. See [`evidence/target-inputs.txt`](evidence/target-inputs.txt).
- APR transport remains solely `qcom_apr.ko`: E5 CRCs are `__apr_driver_register=0xda1ec41e`, `apr_driver_unregister=0x5ae40f26`, `apr_send_pkt=0x9a4d5908`, `aprbus=0x4bfc2343`.
- `q6core_is_adsp_ready` remains solely in early `q6core.ko` at `0x7e52e977`. The patch removes the duplicate function and export from donor `q6_dlkm` source.
- The client shim links into `q6_dlkm`; loader and USF clients are redirected to `q6_apr_*`. `q6_dlkm` candidate dependencies drop `apr_dlkm` and add `qcom_apr` plus `q6core` to the remaining notifier/event/MHI dependencies. `adsp_loader_dlkm` now depends on `q6_dlkm`; `usf_dlkm` drops `apr_dlkm` and depends on `q6_dlkm`.

## Per-import resolution and CRC pairs

Legacy import CRCs below are from the v7 24-module probe ELF audit. Shim CRCs were emitted by the E5-target adapter API probe. “Final ELF blocked” means the source mapping is present but that consuming module was not linked in this slice. The two legacy `apr_send_pkt` CRC mismatches are redirected through the shim; only the shim’s native E5 APR import uses `0x9a4d5908`.

| Consumer | Legacy import | Legacy CRC | New shim symbol | Shim CRC | Resolution evidence |
|---|---|---:|---|---:|---|
| `adsp_loader_dlkm.ko` | `apr_get_modem_state` | `0x95d35054` | `q6_apr_get_modem_state` | `0x51a03bc5` | E5 loader ELF `__versions` verified |
| `adsp_loader_dlkm.ko` | `apr_get_q6_state` | `0x0a483fec` | `q6_apr_get_q6_state` | `0xc349e8a6` | E5 loader ELF `__versions` verified |
| `adsp_loader_dlkm.ko` | `apr_set_modem_state` | `0xffce7c23` | `q6_apr_set_modem_state` | `0x502a3ad7` | E5 loader ELF `__versions` verified |
| `q6_dlkm.ko` | `apr_deregister` | `0x521d8898` | `q6_apr_deregister` | `0x0b7ae0c9` | same-module shim; E5 API probe verified, final q6 ELF blocked |
| `q6_dlkm.ko` | `apr_get_q6_state` | `0x0a483fec` | `q6_apr_get_q6_state` | `0xc349e8a6` | same-module shim; E5 API probe verified, final q6 ELF blocked |
| `q6_dlkm.ko` | `apr_register` | `0x9320e0a8` | `q6_apr_register` | `0xcaafbcab` | same-module shim; E5 API probe verified, final q6 ELF blocked |
| `q6_dlkm.ko` | `apr_reset` | `0x72409b16` | `q6_apr_reset` | `0x14b858cf` | same-module shim; E5 API probe verified, final q6 ELF blocked |
| `q6_dlkm.ko` | `apr_send_pkt` | `0xd93f171c` | `q6_apr_send_pkt` | `0x0d560b1b` | same-module shim; E5 API probe verified, final q6 ELF blocked |
| `usf_dlkm.ko` | `apr_deregister` | `0x521d8898` | `q6_apr_deregister` | `0x0b7ae0c9` | q6 provider shim CRC measured; final USF ELF blocked |
| `usf_dlkm.ko` | `apr_register` | `0x9320e0a8` | `q6_apr_register` | `0xcaafbcab` | q6 provider shim CRC measured; final USF ELF blocked |
| `usf_dlkm.ko` | `apr_reset` | `0x72409b16` | `q6_apr_reset` | `0x14b858cf` | q6 provider shim CRC measured; final USF ELF blocked |
| `usf_dlkm.ko` | `apr_send_pkt` | `0xd93f171c` | `q6_apr_send_pkt` | `0x0d560b1b` | q6 provider shim CRC measured; final USF ELF blocked |

### Native adapter imports

| Adapter import | E5 provider | E5 CRC | E5 API-probe `__versions` |
|---|---|---:|---|
| `__apr_driver_register` | `qcom_apr.ko` | `0xda1ec41e` | match |
| `apr_driver_unregister` | `qcom_apr.ko` | `0x5ae40f26` | match |
| `apr_send_pkt` | `qcom_apr.ko` | `0x9a4d5908` | match; differs from donor `0xd93f171c` |
| `q6core_is_adsp_ready` | `q6core.ko` | `0x7e52e977` | match |

## Implementation

- Added an APR client compatibility layer inside `q6_dlkm`. It registers a native 5.15 `apr_driver`, binds existing ADSP APR service devices, tracks legacy handles/ports, maps callbacks and reset events, and sends packets through native `apr_send_pkt`. Legacy APR calls in audio headers and `adsp-loader.c` map to `q6_apr_*` functions. Reset callbacks set both the legacy reset fields and `opcode=RESET_EVENTS`.
- The compatibility layer is registered before Q6 clients initialize and unregistered before their callback owners are torn down.
- Removed donor `q6core_is_adsp_ready` implementation/export from `q6core.c`; callers now resolve against the E5 early `q6core.ko` provider.
- APR modem state uses shim-local state for the existing loader duplicate-load guard. That state is not a modem SSR telemetry source; modem restart-state parity remains a limitation.

## Dependency and load-order manifest

[`cohort-manifest.json`](cohort-manifest.json) lists all 23 non-APR cohort modules. It drops `apr_dlkm`, records the candidate module dependency edges, and supplies a topological load order with original v6 vendor inventory order as tie-breaker. Its hashes/dependencies for modules not rebuilt remain v7 probe baselines. It is deliberately marked non-deployable and does not claim to be regenerated from 23 rebuilt ELFs.

Candidate early providers are `pdr_interface.ko`, `qcom_apr.ko`, and `q6core.ko`; `mhi.ko` is also required before q6 for the four MHI imports. `boot_mode.ko` remains missing for TFA.

## Verification and residual

- E5-target adapter API probe built and linked: SHA-256 `d18655999d064ec9c5d4c88f7ffdca30da547ed0fc6916220f822da93223f3c2`; dependencies `qcom_apr,q6core`; native APR CRCs match E5. It is not the final q6 module.
- `adsp_loader_dlkm.ko` built against E5: SHA-256 `b66fa255ef831b316263ecfd87e9000c9e218779f7ca9217b8206192ccd633f4`; vermagic matches E5; depends on `q6_dlkm`; all three rewritten state imports match the shim CRCs.
- E5 Kbuild compiled patched `q6-apr-compat.o` and `q6_init.o`. Building `q6core.o` stopped at `include/dsp/audio_cal_utils.h:8:10` because the E5 tree lacks `linux/msm_ion.h`; consequently `q6_dlkm.ko` was not linked. `usf_dlkm.ko` was not linked for the same legacy ION dependency.
- Remaining audited missing imports after the APR mapping: four MHI symbols in `q6_dlkm`, plus `get_boot_mode` in `tfa98xx-v6_dlkm`. These are outside this slice.
- The effective E5 APR service set is CORE/AFE/ASM/ADM. LSM and USM are absent from effective DT service population; the adapter API mapping does not prove Listen/USF runtime service availability or functionality.
- No full 23-module `nm -u` / `__versions` closure check was possible. Only the adapter API probe and loader ELF were verified. See [`evidence/build-checks.txt`](evidence/build-checks.txt), [`evidence/target-inputs.txt`](evidence/target-inputs.txt), and [`evidence/APR-IMPORT-RESOLUTION.tsv`](evidence/APR-IMPORT-RESOLUTION.tsv).

## Files

- Source patch: [`patches/0001-q6-apr-client-compat.patch`](patches/0001-q6-apr-client-compat.patch)
- Candidate manifest: [`cohort-manifest.json`](cohort-manifest.json)
- E5 provider CRC ledger: [`evidence/E5-APR-PROVIDERS.tsv`](evidence/E5-APR-PROVIDERS.tsv)
- Source ownership check: [`evidence/single-owner-source-check.txt`](evidence/single-owner-source-check.txt)
