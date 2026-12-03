# E5BV Find X3 audio QRTR and APR diagnostics

The full QRTR candidate is [E5BV-kona-audio-qrtr.img](E5BV-kona-audio-qrtr.img). The [manifest](SHA256SUMS), [readback](payload-readback.txt), [module ABI evidence](module-abi.txt) and [offline ABI gate](offline-gate.txt) pin the image and its inputs. The base is E5BQ `e43dd324e56097664d21287a29952ba2cceb2b2770df96784c64c18b29992502`.

This is an offline delivery. Runtime module load, IPCRTR binding, QMI locator discovery, audio PD UP, daemon INIT, and APR responses still require device evidence. No device operation, commit or push was performed.

## Changes

- Build `qrtr.ko` and `qrtr-smd.ko` from the OnePlus 5.15 tree with the prepared vendor module configuration, which already has `CONFIG_QRTR=m`, `CONFIG_QRTR_SMD=m`, node ID 1 and wakeup timeout 0. The frozen kernel Image remains E5BQ's. The QRTR core registers AF_QIPCRTR and its kernel name service. The standard SMD driver matches the `IPCRTR` RPMSG name and logs successful endpoint registration on each edge it binds.
- Place QRTR and QRTR_SMD after the GLINK providers and before `qmi_helpers.ko`, `pdr_interface.ko` and `frpc-adsprpc.ko`. The packed module dependency and alias tables name the actual ELF dependencies, including QRTR's IPC logging provider and QRTR_SMD's QRTR and GLINK providers.
- Replace three modules. `qcom_glink.ko` records APR receive-intent publication, the FIFO send return, remote consumption, inbound DATA and callback handoff. It logs the ordering of the original CORE probe and APR announce without changing CORE scheduling. Edge IRQ logging is ratelimited. `pdr_interface.ko` records locator server discovery, domain lookup, notifier registration and its first service state. `frpc-adsprpc.ko` records actual PDR state, the audiopd readiness gate and matching FastRPC process-group TX, RX and wait state. [GLINK patch](src/qcom_glink_native.patch) · [PDR patch](src/pdr_interface.patch) · [FastRPC patch](src/adsprpc.patch)
- Keep E5BQ's helper and its 6 s mount/MDT/path/offline gate and +130 s watchdog, the 8 MiB boot log, token-zero CORE q6core, and the existing APR RX and dispatch markers. The helper continues to emit `FX3SEL E5BQ` and write `/dev/fx3-e5bq-diag.txt`. The APR driver and q6core still emit their E5BP and E5BK markers.
- The [8T runner](run-e5bv-8t.sh) preserves a raw `dmesg -w` stream and the +10/+20/+30/+45 s daemon snapshots. Each window saves raw kernel logs and logcat, the init service definitions, `init.svc.*`, `init.svc_debug_pid.*`, `ro.boottime.*`, the secure device node and accessible FastRPC FDs, the IPCRTR and APR driver symlinks, and the boot ID and uptime bracketing the collection. It records missed windows and unverified boot IDs. `result.code=0` certifies the runner's live-and-stock-return checks only.

## Offline build and verification

```sh
./build.sh
PYTHONDONTWRITEBYTECODE=1 python3 pack.py
./verify.sh
```

The [builder](build.sh) verifies [source and configuration inputs](src/build-inputs.sha256), compiles in local copies of the E5BQ vendor output, and confirms that the prepared config, symbol registry and generated ABI inputs remain identical. The [packer](pack.py) verifies the final image's boot v2 header, CPIO record order and metadata, complete module inventory, export ABI, modversions, dependency closure and modules.load order against the frozen `vmlinux`. The [verifier](verify.sh) independently reopens the published image and reruns the ABI gate, checksum and script syntax checks.

The final ramdisk contains 98 modules. Three existing module payloads and the load, dependency and alias tables are replaced. The kernel Image, DTB, command line, helper, APR and q6core modules, 93 existing module payloads and all other CPIO records compare byte-for-byte to E5BQ. The boot header changes the ramdisk size field. `qrtr.ko` and `qrtr-smd.ko` have the module init entry points and the expected `net-pf-42` and `rpmsg:IPCRTR` aliases.

## First-run markers

Review [ALLOW_RUN](ALLOW_RUN), STOP state and stock #155 identity/recovery before staging one temporary boot on PEDM00/OP4E5D USB `7f95dee9`. Use the actual boot ID, device uptime and raw kernel timestamps when comparing observations.

| Stage | Required evidence |
|---|---|
| ADSP start | Existing E5BQ helper path readback, `start_write_enter`, `start_write_rc=0`, `state=running`, and PAS READY. Record actual start time. E5BP's mount time suggests an effective start near 6.8–7.0 s if the mount repeats. |
| Router | Init records the two QRTR module loads, then `FX3E5BV qrtr_smd_bound channel=IPCRTR` on the ADSP device. The ADSP IPCRTR driver symlink resolves to `qcom_smd_qrtr`. `glink_rpmsg_open rc=0` alone is only device registration. |
| Locator and notifier | FastRPC reports `pdr_add_lookup enabled for avs/audio`. Then `pdr_locator_server node=… port=…`, `pdr_locate service=avs/audio path=msm/adsp/audio_pd instance=… rc=0`, `pdr_notifier_lookup … rc=0`, and `pdr_listener … rc=0`. Check the FastRPC callback for the real UP state. |
| Audio PD | `FX3E5BV pdr_state cid=0 path=msm/adsp/audio_pd lookup=audio_pdr_adsprpc state=UP ispdup=1`. If vendor init starts audiopd, followed by `pdr_gate … ispdup=1 rc=0`. |
| FastRPC INIT | For each PID and scalar, match `pg_tx … ctx=… rc=0` to `pg_rx … ctx=… retval=…` and `pg_wait_done … interrupted=0 ctx_is_work_done=1`. Match the context ID using the driver's PD-bit mask if TX includes routing bits that the response omits. For actual audio daemon success also require `static_init_done proc=audiopd invoke_rc=0 rc=0` and final `init_done rc=0`. Sensors attach and audio create-static remain distinct. |
| APR advertise | `glink_announce_enter … ack=1 intentless=0` followed by `glink_intent_tx … liid=… size=512 fifo_rc=0` and `glink_announce_done`. Compare against the TX marker for each CORE request. The first probe may precede advertise. The preserved retries at +10, +20, +30, +45, +55 and +80 s relative to CORE probe provide later observations, subject to boot and capture survival. |
| APR wire | `glink_tx_data … riid=… len=20 fifo_rc=0`, `glink_rx_done … riid=… known=1`, then `glink_rx_data … liid=… len=…`, `glink_rx_handoff … callback=1`, and `FX3E5BP apr_rx`. The remote intent ID used for TX differs from the local intent ID used for inbound DATA. IRQ activity alone identifies traffic on the edge, not an APR payload. |
| CORE reply | `apr_rx_dispatch` then `FX3E5BP q6core_rx op=0x1290d token=0 expected=0 request=0x1290c`. `FX3E5BK q6core_retry … rc=0 state=<nonzero>` establishes that CORE reports ready. A correlated BASIC response also establishes the round trip. |

## Decision tree

1. If ADSP start is absent, use the helper's mount, MDT and path checkpoints. If the start write is pending or fails, use its PAS trace and preserve the run. If ADSP is up and the QRTR module load or binding is absent, inspect init's module/load errors, `/proc/modules`, and the ADSP IPCRTR sysfs entry.
2. If IPCRTR binds and `pdr_locator_server` is absent, establish the original provider of QMI Service Locator `0x40` and its ordering from the stock configuration and boot logs. Kernel QRTR name service and the QMI service locator are different layers. If locator discovery works but the domain lookup or listener fails, use the `pdr_locate` result, returned instance and notifier listener status to choose the next trace. Keep the actual audio PDR gate.
3. If the firmware PD reaches UP but daemon properties and first-start timestamps are absent, follow the unfiltered init/vold/keystore evidence to class main. A daemon that reaches `pdr_gate ispdup=0 rc=-107` stopped locally, before the DSP invoke. With `ispdup=1`, use the static INIT and context-paired RX to distinguish local allocation or map failure, transport failure and a DSP retval. A bare `retval=-1` without a matching RX is inconclusive.
4. Classify APR using a CORE request sent after successful intent publication. FIFO TX failure is local. FIFO success without matching `RX_DONE` leaves remote consumption unconfirmed. `RX_DONE` without DATA after audio PD UP points to firmware service or routing. DATA without handoff or `apr_rx` puts the next inspection at the GLINK drop/intent/endpoint boundary. An APR callback with missing CORE reply routes the investigation to APR validation, service dispatch, response opcode, or token correlation.
5. After one confirmed CORE round trip, use the existing firmware-version request and legacy fallback to inventory LSM service `0x0d`. Treat LSM session open/close, ALSA card registration and SoundTrigger as subsequent independent checks.
