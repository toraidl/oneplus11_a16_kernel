# Main review and single-run scope

The original IIO-map candidate e9b38e6b29bf00fc8d4b7e467c9ad8668dc9faaa25a5444a837efe460917fe4a is preserved unchanged. Its base consumer references target the pinned stock overlay's final SMB5 phandle. The base alone is not a self-contained IIO mapping: actual overlay application must be checked live.

This independent candidate adds only an init observer/gate. It retains the mapped base DTB fbbc3359587697fd572097014290f5f5a0efc0f30e8c3fd0902de136cc332aca and every packaged module byte. The gate reads runtime PDPHY io-channels/names and the target SMB5 phandle/#io-channel-cells. Before either USBPD or PDPHY module is loaded, it requires all fourteen ordered names, property IDs, references to the live target provider, one argument cell, and the existing SMB5 binding. A mismatch records the raw DT values and skips those two loads while preserving the baseline reader/capture path. No ADC or regulator values are sampled by the observer.

Image SHA256: 49a2b1f4a5d7a650cfe7975209da6f6863aef2e33f7cd662c576c8b31199c5af.

Validation: boot-v2 payload/cmdline readback PASS; CPIO differs from the e9b38 candidate only at init. All 31 module payloads are byte-identical to the existing strict 1,448-import audit (zero mismatch/untracked). The exact C validator passed fifteen host fixtures including alternate valid live phandles, unmerged base mismatch, truncated/extra properties, wrong IDs/names/provider cells, and reserved phandles. Build failure r1 is retained; the corrected build uses the existing readprop function and rejects implicit function declarations.

The pinned wrapper completed read-only pre collection and parser validation on 2026-11-29, tag usbfix-usbpd-pdphy-iio-live-reviewed-20261129. It must recheck same boot, sole target USB identity, stock boot completion, battery, image hash and absent root STOP immediately before execution. Existing execution evidence prevents retries.

Authorized runtime scope is exactly one temporary boot through:

```sh
python3 /home/bruce/kernel_build/fx3_device_analysis/usbpd-pdphy-iio-live-gate-20261129/builder/reviewed_run.py iio-live --boot
```

Do not clear STOP, retry, flash, reboot manually, modify a partition, change charging controls, or add any other modules. If preflight fails, preserve the failure and stop before boot. No other agent may operate this device during the run.

After a valid 5.15 capture, independently require the live IIO gate and all fourteen channel records, the existing TLMM 173/PDC/SPMI/RTC/ADC/HS/SMB5 baseline, USBPD parent/extcon association, PDPHY binding, all seven exact IRQ actions, and absence of corresponding lookup/request errors. The inherited IRQ helper can mask errors, so module load and binding alone do not pass. First-probe evidence must come from the 5.15 FFS capture, not restored stock /proc/boot_dmesg. Record safe stock recovery, wrapper post snapshots and reserve5 comparison. A gate/probe failure is diagnostic evidence; do not silently widen scope or claim USB-PD negotiation or UDC success. UDC absence remains expected with controller stages unloaded.
