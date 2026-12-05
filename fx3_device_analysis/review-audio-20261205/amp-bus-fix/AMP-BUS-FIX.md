# PEDM00 amp-bus DTB repair — `/soc/i2c@884000`

**Offline-only delivery.** No device access, adb/fastboot execution, partition write, flash/boot operation, git commit/push, secret handling, or kernel-source copy occurred while building this package.

Result: **CANDIDATE_BUILT_OFFLINE_VALIDATION_PASS**

## 1. Candidate and exact boot command

| Item | Value |
|---|---|
| Candidate image | `/home/bruce/kernel_build/fx3_device_analysis/review-audio-20261205/amp-bus-fix/boot-stage13-touch-neon4-ksu-v3.2.2-kgsl-abi-fix-ampbus.img` |
| Size | **98,844,672 bytes** |
| Size cap | 100,663,296 bytes |
| SHA-256 | **`5b75c55f2c7454a4b7b4c2398568a221f526c1dab999a17e25bc9a4394971f40`** |
| Base image | `/home/bruce/kernel_build/fx3_device_analysis/review-launcher-20261205/kgsl-fix/boot-stage13-touch-neon4-ksu-v3.2.2-kgsl-abi-fix.img` |
| Base SHA-256 | `31bff422c55f3921ff2448d2560fef0159e3ad678aadc776780f53584d0318e2` |

Authorized temporary-boot command, boot-only and never flash:

```sh
fastboot boot /home/bruce/kernel_build/fx3_device_analysis/review-audio-20261205/amp-bus-fix/boot-stage13-touch-neon4-ksu-v3.2.2-kgsl-abi-fix-ampbus.img
```

## 2. Scope of the change

The only semantic image change is replacement of the raw DTB payload. The raw DTB removes exactly two properties from `/soc/i2c@884000`:

```diff
 			clock-names = "se-clk\0m-ahb\0s-ahb";
 			clocks = <0x16 0x79 0x16 0x87 0x16 0x88>;
-			dmas = <0x2c6 0x00 0x01 0x03 0x40 0x00 0x2c6 0x01 0x01 0x03 0x40 0x00>;
-			dma-names = "tx\0rx";
 			pinctrl-names = "default\0sleep";
 			pinctrl-0 = <0x2c9>;
 			pinctrl-1 = <0x2ca>;
```

No `i2c@888000`/charging change was copied. No kernel Image, ramdisk member, module, bootconfig, DTBO, or source-tree file was changed.

Key files produced by this delivery (DTC/overlay logs and intermediate decompilations are retained under `work/`):

| File | Purpose |
|---|---|
| `/home/bruce/kernel_build/fx3_device_analysis/review-audio-20261205/amp-bus-fix/build-ampbus-dtb.py` | Extracts the pinned KGSL-image DTB, applies the narrow DTS deletion, compiles, overlays, and validates it |
| `/home/bruce/kernel_build/fx3_device_analysis/review-audio-20261205/amp-bus-fix/pack-ampbus.py` | Repacks the pinned KGSL image with only the DTB payload changed and performs readback validation |
| `/home/bruce/kernel_build/fx3_device_analysis/review-audio-20261205/amp-bus-fix/work/ampbus-raw.dts` | Patched raw DTS |
| `/home/bruce/kernel_build/fx3_device_analysis/review-audio-20261205/amp-bus-fix/work/ampbus-raw.dtb` | Patched raw DTB packed into the candidate |
| `/home/bruce/kernel_build/fx3_device_analysis/review-audio-20261205/amp-bus-fix/work/ampbus-dtb.diff` | Exact raw-tree unified diff |
| `/home/bruce/kernel_build/fx3_device_analysis/review-audio-20261205/amp-bus-fix/work/ampbus-effective.diff` | Exact stock-DTBO effective-tree unified diff |
| `/home/bruce/kernel_build/fx3_device_analysis/review-audio-20261205/amp-bus-fix/work/ampbus-effective.dtb` | Offline patched raw DTB + unmodified stock DTBO effective tree |
| `/home/bruce/kernel_build/fx3_device_analysis/review-audio-20261205/amp-bus-fix/dtb-validation.json` | Machine-readable DTB validation, PASS |
| `/home/bruce/kernel_build/fx3_device_analysis/review-audio-20261205/amp-bus-fix/validation.json` | Machine-readable image/CPIO validation, PASS |
| `/home/bruce/kernel_build/fx3_device_analysis/review-audio-20261205/amp-bus-fix/boot-stage13-touch-neon4-ksu-v3.2.2-kgsl-abi-fix-ampbus.img` | Candidate boot image |
| `/home/bruce/kernel_build/fx3_device_analysis/review-audio-20261205/amp-bus-fix/boot-stage13-touch-neon4-ksu-v3.2.2-kgsl-abi-fix-ampbus.img.sha256` | Candidate hash sidecar |
| `/home/bruce/kernel_build/fx3_device_analysis/review-audio-20261205/amp-bus-fix/SHA256SUMS` | Artifact hash manifest for the report, scripts, validation files, image and DT artifacts |

## 3. Root cause addressed

The pinned KGSL base DTB contains `/soc/i2c@884000` with `dmas`/`dma-names` whose first phandle is `0x2c6`. In the same tree, phandle `0x2c6` is `/soc/qcom,gpi-dma@800000` (`compatible = "qcom,gpi-dma"`). The pinned 5.15 `.config` contains no `CONFIG_QCOM_GPI_DMA` entry at all, so that DMA-engine supplier cannot bind; `CONFIG_I2C_QCOM_GENI=y` is present. With firmware devlink enforcement, the I2C controller can remain blocked behind the absent GPI DMA supplier before its adapter or child clients are created.

The 5.15 GENI I2C driver itself uses the QUP wrapper/GENI SE FIFO or SE-DMA path and does not need the absent Linux GPI dmaengine supplier for basic adapter operation. Removing the dangling DMA consumer reference follows the same validated failure class as the prior charging-bus repair, but is applied only to `i2c@884000`.

## 4. DTB construction and validation

The base DTB was extracted directly from the pinned KGSL candidate image, not copied from the charging or WiFi deliveries. The unmodified extracted DTS recompiles byte-identically to the original DTB, proving a clean decompile/compile chain before the patch.

| Artifact | Size | SHA-256 |
|---|---:|---|
| Base raw DTB extracted from KGSL image | 576,210 | `3157c2de649fd5fe1124e6203709c13b57244a2445235947d4e8803ca38160d2` |
| Patched raw DTB packed in candidate | 576,130 | `711e4c2aa3a3de8d9ece60ae0740a384f3b2185e3e9eff1af0521375a360189e` |
| Base raw + stock DTBO effective DTB | 1,147,119 | `906216d3b19356b18e8d15589b892ddca8b7550631728cebe37c5252dd885049` |
| Patched raw + stock DTBO effective DTB | 1,147,039 | `bd212e96b358c6fef9eeab7b9c1ca23b730a4138a02631d0b895df674b025149` |
| Unmodified stock DTBO input | 657,822 | `568bfdda1182c544dff3c6b3d5f1aeed0c75210b4c59b5435527c967792c1cf6` |

Validation facts from `dtb-validation.json` (`PASS`):

- KGSL base image hash matched `31bff422c55f3921ff2448d2560fef0159e3ad678aadc776780f53584d0318e2`.
- Extracted base DTB hash matched `3157c2de649fd5fe1124e6203709c13b57244a2445235947d4e8803ca38160d2`.
- Unmodified base DTS recompiled byte-identically to that DTB.
- Patched DTB decompiled back to the exact patched DTS.
- Raw-tree structural delta: exactly one contiguous deletion block containing the two intended property lines; no insertions or replacements.
- Effective-tree structural delta after applying the unmodified stock DTBO: exactly the same two deletions; no insertions or replacements.
- The patched DTB is 80 bytes smaller than the base DTB.
- `/soc/i2c@884000` retains `compatible = "qcom,i2c-geni"`, `status = "ok"`, clocks `0x16 0x79 0x16 0x87 0x16 0x88`, both pinctrl states, and `qcom,wrapper-core = <0x2c3>`.
- The effective patched node has no direct `dmas` or `dma-names` property.
- Required effective children are all present: `tfa98xx@34`, `tfa98xx@35`, `fsa4480@42`, `nq@64`, `qcom,smb1390@10`, and `qcom,smb1390_slave@18`. The overlay-added `halo,hl6111r@25` child is also preserved.
- The base effective DTB independently matches the previously generated stock effective DTB byte-for-byte (`906216d3...`), corroborating that the stock DTBO merge path was not altered.

Note: the tree's literal status string is `"ok"`, matching the runtime `/proc/device-tree` observation and the stock tree. It was deliberately preserved rather than normalized to `"okay"`.

## 5. Packed-image validation

`validation.json` is `PASS`; every boolean check is true.

| Component | State / SHA-256 |
|---|---|
| Kernel Image | byte-identical, `6f1c834c48037d43175b3632437ddc2bf80ec042d2c0438ba2fa2c5cad2247f5` |
| Ramdisk | byte-identical, `d75aacff61152b2640cb58f5d58e9aa839b15398516328afea2c8312f6bf8875` |
| Bootconfig footer | byte-identical, `87929f6a915f38953e0bccf23099acbce703c95e6d8981e7c6d7d7d2fa02a22c` |
| Bootconfig payload | byte-identical and checksum-valid |
| DTB | patched readback exact, `711e4c2aa3a3de8d9ece60ae0740a384f3b2185e3e9eff1af0521375a360189e` |
| `msm_kgsl.ko` in ramdisk | KGSL ABI-fix module preserved byte-identically, `a688a05500fd431da5f3591917ac2cdc2e6fcbb6166a3d37f716e1afc476bf1b` |
| `tfa98xx-v6_dlkm.ko` in ramdisk | present and preserved byte-identically, `284c4b44831f04fb503818237649774b4903a90a411b2ab2f637e0ee585b8739` |
| second / recovery-DTBO sections | empty in base and candidate |

CPIO validation:

- 157 records before and after.
- Member order exact.
- Added members: none.
- Removed members: none.
- Payload diffs: none.
- Metadata diffs: none.
- Raw record diffs: none.
- Gzip member and gzip padding are byte-identical.
- `modules.load` is byte-preserved; SHA-256 `15250738e7c5147a7c3085c8022fef77e8c49a6a8b38ad82d791759277586fab`.

Boot-image layout validation:

- Android boot v2, page size 4096, header size 1660.
- Output file readback is byte-exact and its hash matches the sidecar.
- The only boot-header byte difference is zero-based offset **1648**, inside the little-endian DTB-size field at bytes 1648–1651.
- All non-DTB bytes before the DTB section, excluding that DTB-size field, are byte-identical.
- DTB section offset: **98,267,136**.
- Base and patched DTB padded section size are both **577,536 bytes**, so total image size is unchanged at 98,844,672 bytes.
- The patched DTB's section padding is zero-filled (1,406 padding bytes).
- Section extents exactly equal the output file size.
- Output is below the 100,663,296-byte cap.

## 6. Runtime acceptance checklist

Use one authorized boot only, preserve first-run evidence, and do not retry in a loop. The command is repeated here for the device owner:

```sh
fastboot boot /home/bruce/kernel_build/fx3_device_analysis/review-audio-20261205/amp-bus-fix/boot-stage13-touch-neon4-ksu-v3.2.2-kgsl-abi-fix-ampbus.img
```

Suggested evidence capture; replace `SERIAL` and `RUN` appropriately:

```sh
S='SERIAL'
RUN='ampbus-run-YYYYMMDD-hhmmss'
mkdir -p "$RUN"
adb -s "$S" wait-for-device
adb -s "$S" shell 'uname -a; getprop ro.product.vendor.model; getprop ro.build.fingerprint; cat /proc/sys/kernel/random/boot_id /proc/uptime' > "$RUN/identity.txt"
```

1. **Confirm the candidate boot identity.** Record `uname`, boot ID, uptime, KSU state, and confirm this is the temporary candidate boot rather than a fallback/stock boot.

2. **Find the `i2c@884000` adapter.**

   ```sh
   adb -s "$S" shell 'for a in /sys/bus/i2c/devices/i2c-*; do [ -e "$a" ] || continue; printf "%s name=" "$a"; cat "$a/name" 2>/dev/null; printf "  of_node="; readlink -f "$a/of_node" 2>/dev/null; echo; done' > "$RUN/i2c-adapters.txt"
   adb -s "$S" shell 'dmesg | grep -Ei "884000|Geni-I2C|gpi-dma|gpi_dma|waiting.*supplier|probe.*defer"' > "$RUN/i2c-dmesg.txt"
   ```

   Acceptance: one `Geni-I2C` adapter's `of_node` resolves to the node/unit address for `i2c@884000`, and dmesg contains the driver probe line `Geni-I2C adapter i2c-N added`. There must be no persistent `i2c@884000` entry in `/sys/kernel/debug/devices_deferred` and no continuing `gpi-dma`/supplier dependency for this controller.

   **Adapter-number caveat:** the tree carries alias `i2c2 = "/soc/i2c@884000"`, so a successful adapter may legitimately be `i2c-2` even though the preliminary expectation was `i2c-4` or higher. Do not reject `i2c-2`; the authoritative check is the adapter's OF node/address, not the numeric prediction.

3. **Confirm both amplifier clients bind.**

   ```sh
   adb -s "$S" shell 'for c in /sys/bus/i2c/devices/*-0034 /sys/bus/i2c/devices/*-0035; do if [ -e "$c" ]; then echo "$c present"; ls -ld "$c"; if [ -L "$c/driver" ]; then readlink -f "$c/driver"; else echo "$c has no driver link"; fi; else echo "$c absent"; fi; done; grep "^tfa98xx_v6_dlkm " /proc/modules' > "$RUN/tfa-bindings.txt"
   adb -s "$S" shell 'dmesg | grep -Ei "tfa98xx|tfa9874|884000|Geni-I2C"' > "$RUN/tfa-dmesg.txt"
   ```

   Acceptance:

   - I2C clients exist at addresses `0x34` and `0x35` on the new adapter.
   - Both have driver symlinks.
   - `tfa98xx_v6_dlkm` remains loaded and its `/proc/modules` use count is greater than the current failing baseline's zero; if it is zero despite both driver links and clean probe logs, record that as a refcount semantics discrepancy rather than silently ignoring it.
   - dmesg contains per-address probe evidence such as `entry addr=0x34`/`0x35`, TFA9874 detection/revision evidence, and `Probe completed successfully` (exact text may carry the v6 driver's prefix).
   - There are no new I2C NACK/timeout loops, regulator failures, reset failures, or repeated probe deferrals for either address.

4. **Verify audible playback while separating the known q6 APR bug.**

   Use the already established speaker-capable ALSA card/device from the audio analysis; do not assume a card number without reading the live tables.

   ```sh
   adb -s "$S" shell 'cat /proc/asound/cards; cat /proc/asound/pcm' > "$RUN/asound.txt"
   # Use a known-low-volume 1 kHz stereo WAV and the verified speaker PCM C/D values.
   adb -s "$S" shell 'tinymix -D VERIFIED_CARD' > "$RUN/tinymix-before.txt"
   adb -s "$S" shell 'tinyplay /data/local/tmp/VERIFIED_1KHZ.wav -D VERIFIED_CARD -d VERIFIED_DEVICE' > "$RUN/tinyplay.stdout.txt" 2>&1
   adb -s "$S" shell 'cat /proc/asound/cardVERIFIED_CARD/pcmVERIFIED_DEVICEp/sub0/hw_params /proc/asound/cardVERIFIED_CARD/pcmVERIFIED_DEVICEp/sub0/status 2>/dev/null' > "$RUN/pcm-after.txt"
   adb -s "$S" shell 'dmesg | grep -Ei "q6asm|q6adm|q6afe|apr|ASM_|ADM_|AFE_|WRITE_DONE|EOS|CLOSE"' > "$RUN/q6-apr-dmesg.txt"
   ```

   Acceptance for this candidate's scope:

   - The 1 kHz `tinyplay` tone is audible at the speaker, or the failure is shown to occur after successful amp binding and is classified as the separate q6 APR/DSP/route issue.
   - A Settings ringtone preview is audible at the speaker, or its q6/APR evidence is captured separately in `q6-apr-dmesg.txt`.
   - Do not treat the already-confirmed session-zero duplicate-dispatch warning, EOS timeout, or CLOSE failure as evidence that this DTB change failed if the adapter and both amps bound. Those are part of the separate confirmed APR/q6 defect line.

5. **Regression checks.**

   - Touch input still works in normal UI use; capture input events or a short operator confirmation.
   - KernelSU root still works, for example `su -c id` from the established authorized root path.
   - Launcher/UI rendering is unchanged; no new KGSL/`GPU_COMMAND` errors appear in dmesg/logcat relative to the KGSL candidate baseline.
   - No new crashes, watchdog triggers, thermal shutdowns, or repeated I2C transfer errors occur during the two audio stimuli.

6. **Preserve evidence.** Keep `identity.txt`, `i2c-adapters.txt`, `i2c-dmesg.txt`, `tfa-bindings.txt`, `tfa-dmesg.txt`, ALSA/mixer captures, playback output, q6/APR capture, and regression notes together in the first-run directory. Do not overwrite them on any later run.

## 7. Risks and boundaries

- This is an offline construction and validation result only. It has not yet been booted or proven audible on hardware.
- The candidate removes the dangling DMA-engine consumer reference; it does not enable the absent `CONFIG_QCOM_GPI_DMA` driver and does not rewrite GENI clock, pinctrl, wrapper, interrupt, regulator, reset, firmware, or codec configuration.
- If the adapter appears but TFA probe fails with NACKs, regulator/reset errors, unsupported revision, or container/firmware errors, that is a new downstream amplifier problem and should be diagnosed from its first error rather than by broadening this DT patch.
- Even with both amplifiers bound, audible playback may still fail because the q6 APR duplicate-dispatch/EOS/CLOSE defect is independently confirmed. This candidate only removes the I2C bus blocker; it does not claim to fix q6 routing, DSP status, ADM/AFE backend configuration, mixer controls, calibration, or firmware container behavior.
- `qcom,smb1390@10` remains present but `status = "disabled"` in the stock effective tree; `qcom,smb1390_slave@18` remains present and enabled. No charging/pump behavior was changed.
- The adapter number is not the semantic acceptance key because DT aliases influence I2C numbering. The OF node/unit address is authoritative.
- The stock DTBO binary and dtbo partition are untouched. Runtime correctness still depends on the bootloader applying the same stock DTBO merge as on the validated KGSL baseline.
- No charging policy, power limits, partition layout, bootloader state, vbmeta/verity state, or stock recovery path was modified.
