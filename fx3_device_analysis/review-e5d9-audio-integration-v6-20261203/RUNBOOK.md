# E5D9 Kona vendor DLKM runbook

## Offline DLKM gate

Status is **PORT-BIGGER-THAN-SHIMS**. The [single-owner manifest](cohort-manifest.json) records the target set with `deployable: false`. The v5 hold, delay and bypass diagnostics and their [falsification procedure](../review-e5d9-audio-integration-v5-20261203/RUNBOOK.md#hold-falsification) remain the transport reference.

From this directory, run the probes and read the scratch paths printed by the script. Both recorded builds stopped with `make_exit=2`. The final command independently reads the v5 hold image and stock ELFs, merges the pinned stock overlay in scratch and reruns the v5 ramdisk ABI gate.

```bash
bash probe.sh baseline
bash probe.sh single-owner
python3 -u audit-apr.py
```

Before enabling a combined build on the E5 kernel base:

1. Retain `qcom_apr.ko` as the only owner of `apr_audio_svc` and retain the early `q6core.ko` client. Remove `audio_apr` from the vendor init invocation and remove all `audio_apr.ko`/`apr_dlkm.ko` entries from the load, alias and dependency files. Audit built-ins, ramdisk and vendor module roots for competing APR and GPR providers. Preserve the APRv2 DT binding and ensure each required service has its matching client. Verify population of the Kona machine, Listen and codec platform devices that were created beneath the legacy APR node.
2. Port the legacy APR consumers plus the PDR/SSR, ION/DMA-BUF, ASoC, compress, SoundWire and codec interfaces recorded in the [probe report](REPORT.md). Build all 27 vendor init targets and three closure modules against the pinned E5 kernel. Require clean MODPOST and final AArch64 `.ko` output. Record the target kernel release and flags, module structure size, actual object hashes and export CRCs.
3. Reopen the selected image and derive one dependency graph from the exact vmlinux and the actual carried, rebuilt and vendor-stage ELFs. Check each undefined symbol, CRC, namespace, driver alias, load phase and provider order. Generate dependency, alias and load files from this graph. Recheck the vendor init invocation against the staged filenames. Load the early APR transport once and keep the vendor cohort ordered after its prerequisites. The manifest inventory order is the stock init reference and its `audited_vendor_load_order` stays unset until this check passes.
4. Require a separate candidate manifest and offline readback of the final DT, ramdisk, vendor module inventory and all load metadata. The v5 packer implements the 93-entry diagnostic closure. A combined-image command requires a packer and validator that consume the new audited closure.

## Future acceptance evidence

Apply the [v5 same-boot acceptance procedure](../review-e5d9-audio-integration-v5-20261203/RUNBOOK.md#same-boot-audio-acceptance-after-the-ownership-blocker-is-closed) after separate device authorization. Verify the sole APR transport owner, service-client binding, Q6 reply, platform-device inventory and auditable vendor cohort loads before testing the ALSA card, PCMs, speaker, mic and SoundTrigger. Keep the existing mapper, FastRPC and HAL ordering checkpoints.
