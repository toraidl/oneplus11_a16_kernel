# reserve5-tools

Host-only, read-only reserve5 dump analysis for the audited PEDM00 / OP4E5D
Find X3 artifacts. The parser accepts a raw snapshot only after it verifies the
64 MiB size and all eight physical slot headers: kernel release, bootcount,
`log number:[slot / 8]`, `bootcount % 8`, and writer start offset. It refuses to
force this geometry when a check disagrees.

## Run against the archived verified snapshots

From `/home/bruce/kernel_build`:

```sh
python3 fx3_device_analysis/reserve5-tools/reserve5_analyze.py \
  --raw fx3_device_analysis/exp-boot1/device-logs/reserve-snapshot-stock-20261128-2340/oplusreserve5.raw \
  --sidecar fx3_device_analysis/exp-boot1/device-logs/reserve-snapshot-stock-20261128-2340/proc-boot_dmesg.raw \
  --identity-json fx3_device_analysis/reserve5-tools/identity-pedm00-stock-capture.json \
  --out fx3_device_analysis/reserve5-tools/output/stock-snapshot

python3 fx3_device_analysis/reserve5-tools/reserve5_analyze.py \
  --pre fx3_device_analysis/exp-boot1/device-logs/usbfix-tlmm-v30i-gpio23/oplusreserve5-pre.raw \
  --post fx3_device_analysis/exp-boot1/device-logs/usbfix-tlmm-v30i-gpio23/oplusreserve5-post.raw \
  --pre-sidecar fx3_device_analysis/exp-boot1/device-logs/usbfix-tlmm-v30i-gpio23/proc-boot_dmesg-pre.raw \
  --post-sidecar fx3_device_analysis/exp-boot1/device-logs/usbfix-tlmm-v30i-gpio23/proc-boot_dmesg-post.raw \
  --identity-json fx3_device_analysis/reserve5-tools/identity-pedm00-stock-capture.json \
  --out fx3_device_analysis/reserve5-tools/output/v30i-gpio23-pre-post
```

Each output directory contains `report.json`, a concise `report.md`,
`run-manifest.json` (invocation, parser/source hash, input and sidecar sizes and
hashes, and output hashes), and `SHA256SUMS.txt`. Omitting identity JSON records
each identity field as `unknown`. Sidecars are optional; a writer extent is used
only for the single slot whose bootcount, slot number, kernel release, and
absolute writer start all match the raw image. A mismatched same-boot sidecar is
a hard error.

## Interpretation

- The exact stock class is limited to `4.19.325-perf+`; a release beginning
  `5.15.` is labeled as a 5.15 candidate record, not proof of a successful boot
  or logger enablement.
- Without a bound same-boot writer extent, the report leaves the active end
  unknown. Marker locations are not treated as an active end or as proof that a
  panic belongs to that boot. Old tail candidates are explicitly surfaced.
- A same-boot `Finish! write_block_cnt` bounds completed full blocks and allows
  one further partial block. `Stop record write_block_cnt` occurs before the
  finalization loop, so it is only a lower bound; the parser does not use it to
  classify stale-tail messages as beyond the final writer end.
- Same-slot comparisons hash and compare all 2 MiB, and chronology sorts by
  embedded bootcount.
- The CLI opens input snapshots and sidecars for reading only. It has no ADB,
  fastboot, ARTEMIS, or device-control path.

The parser is standard-library Python 3. No external test framework is used;
run its focused real-archive and malformed-input checks from the repository
root with:

```sh
python3 fx3_device_analysis/reserve5-tools/selfcheck.py
```

The real archive verification commands above are preserved in each generated
`run-manifest.json`.
