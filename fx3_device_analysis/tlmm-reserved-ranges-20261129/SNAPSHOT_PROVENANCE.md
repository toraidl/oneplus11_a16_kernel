# Snapshot provenance

All files written by this task are under `fx3_device_analysis/tlmm-reserved-ranges-20261129/`.

- `source/input/INPUTS.json` records origin path, file size and SHA256 for each copied build input. The stock DTBO entry is independently extracted from the copied `dtbo.img` using its Android DT table fields; it matches both `dtbo.0-recorded` and the expected entry length/hash.
- `source/input/v30h-module-build-environment.json`, `v30h-diagnostic-manifest.json` and `v30h-source-build-command.txt` preserve the frozen v30h module/Image provenance available in the workspace.
- `source/input/gpiolib.c`, `gpiolib-of.c`, `pinctrl-msm.c`, `pinctrl-kona.c`, their header/config snapshots, and the v30h patched module source/diffs are preserved for source review. The core source copies describe the current checkout; their exact built-in linkage to the old frozen Image is not established.
- `source/tools/` contains the copied boot packer, boot unpacker, module CRC audit, DTC/UFDT binaries and required shared libraries. Their hashes are in `source/tools/TOOL_SHA256SUMS.txt`.
- `candidate/arm-a-tlmm-reserved-ranges/` contains the built image, source C and ELF init, uncompressed/compressed CPIO, candidate base/effective DTBs, actual boot-v2 component readback, consumer audits, actual packed module extractions and CRC report.
- No full kernel was rebuilt. No device command was run. No shared source, progress log, other candidate, or existing device log was edited.
