# PEDM00 5.15 TFA98xx speaker firmware fix — offline candidate

Date: 2026-12-05  
Scope: one offline boot-image candidate only. No device access, adb, fastboot execution, flashing, partition writes, service manipulation, camera-service changes, or git push were performed.

## Deliverable

| item | value |
|---|---|
| candidate image | `boot-stage13-touch-neon4-ksu-v3.2.2-kgsl-abi-fix-ampbus-tfa-fw.img` |
| absolute path | `/home/bruce/kernel_build/fx3_device_analysis/review-audio-20261205/tfa-fix-20261205/boot-stage13-touch-neon4-ksu-v3.2.2-kgsl-abi-fix-ampbus-tfa-fw.img` |
| size | 98,811,904 bytes |
| size cap | 100,663,296 bytes |
| SHA256 | `694e954164bcbef32529470646e50b410693167898c5c6ce9c507a713b7a4d2d` |
| offline validation | PASS (`validation.json`) |
| test boot command for a human operator | `fastboot boot /path/to/boot-stage13-touch-neon4-ksu-v3.2.2-kgsl-abi-fix-ampbus-tfa-fw.img` |

Do not flash this image; use the one-boot command above so failure returns to the installed boot image after reboot.

## Root cause addressed

Runtime evidence on the amp-bus candidate showed both NXP amplifiers bound (`2-0034` and `2-0035`, driver `tfa98xx`), `tfa98xx_v6_dlkm` loaded, card `kona-mtp-snd-card` present, and tinyplay returning success but producing no audible speaker output. The smart-amp container existed only at `/odm/firmware/tfa98xx.cnt` (3979 bytes), while bootconfig supplied exactly:

```text
/vendor/firmware,/vendor/firmware_mnt/image
```

No copy existed under either searched directory. The first-stage init sequence loads kernel modules before first-stage partition mounts. Therefore the TFA firmware request can fire before `/odm` is mounted; even after `/odm` is mounted, the configured search list still did not contain `/odm/firmware`.

## Change made

Two complementary boot-image-only changes were made. Neither writes to any device partition.

1. **Pre-mount firmware copy:** added the stock 3979-byte `tfa98xx.cnt` container to the boot ramdisk as `/vendor/firmware/tfa98xx.cnt`, creating only the `vendor/` and `vendor/firmware/` initramfs directories. `/vendor/firmware` was already the first kernel firmware search directory, so an early asynchronous firmware request can resolve the file directly from the initramfs before `/vendor` is mounted over it.
2. **Post-mount fallback path:** changed bootconfig `kernel.firmware_class.path` to exactly:

   ```text
   /vendor/firmware,/vendor/firmware_mnt/image,/odm/firmware
   ```

   This preserves both original entries and appends the real ODM firmware directory. If the firmware request is delayed until after first-stage mounts, the kernel can use the device's own `/odm/firmware/tfa98xx.cnt` copy.

No kernel, module, DTB source, service, or partition change was required for this firmware fix.

## Firmware provenance and container validation

The standalone `tfa98xx.cnt` in this directory was extracted offline from the local stock `PEDM00_14.0.0.3002(CN01)` OTA (`odm.new.dat.br` reconstructed with `sdat2img.py`, then read with `extract.erofs`). It matches the runtime-reported size of 3979 bytes.

Offline structural validation reproduces the checks in `tfa_load_cnt_v6()`:

| check | result |
|---|---|
| file length | 3979 bytes |
| declared container size | 3979 bytes, equal to file length |
| header | `PM`, version `3_`, subversion `01` |
| customer/application/type | `OPPO` / `TFA` / `9874` |
| CRC32 LE | declared `0x05f22334`, calculated `0x05f22334` |
| device/profile/live-data counts | 2 / 3 / 0 |
| length <= `TFA_MAX_CNT_LENGTH` (256 KiB) | yes |
| expected `tfa_load_cnt_v6()` acceptance | yes |

SHA256:

```text
3fef1668c1c2e4f8b4b7068379c4395a64a4c43c5360ef2ba884dc66d9abc349  tfa98xx.cnt
```

## DAI-link and machine-driver assessment

No machine-driver patch was needed or made.

Evidence:

- Effective DT node `oplus,audio-drv` carries:
  - `oplus,speaker-i2s-id = <0x02>` (TERT_MI2S)
  - `oplus,speaker-codec-name = "tfa98xx.2-0035", "tfa98xx.2-0034"`
  - `oplus,speaker-codec-dai-name = "tfa98xx-aif-2-35", "tfa98xx-aif-2-34"`
  - `oplus,speaker-vendor = "nxp"`
- The sound node enables `qcom,mi2s-audio-intf`.
- `techpack/audio/asoc/kona.c` contains the OPlus hook that requests `extend_codec_i2s_be_dailinks` before copying the MI2S backend links.
- The packed `machine_dlkm.ko` binary contains an undefined reference to `extend_codec_i2s_be_dailinks`; `audio_extend_dlkm.ko` exports that exact symbol.
- `modules.load` order is `audio_extend_dlkm.ko` (98), `tfa98xx-v6_dlkm.ko` (116), then `machine_dlkm.ko` (125). Thus the extension driver has parsed the DT properties, the TFA DAIs are registered before the machine driver runs, and the machine driver can replace the TERT_MI2S RX backend codec components through the OPlus hook.
- `extend_codec_be_dailink()` replaces RX link index `i2s_id * 2` (for id 2, the TERT_MI2S RX backend) with the two TFA codec components when `snd_soc_find_dai()` finds both.

The previous runtime absence of TFA controls is therefore not, by itself, proof that the DAI link is absent. TFA mixer/codec controls are only created after the component is bound and firmware initialization completes; the confirmed firmware-path failure alone prevents the firmware-dependent controls from appearing. The runtime checklist below explicitly distinguishes the three cases: firmware still failing, DAI replacement failing, or downstream ADSP/q6 failure.

## Mandatory baseline preservation

The candidate was built from the mandatory image:

```text
boot-stage13-touch-neon4-ksu-v3.2.2-kgsl-abi-fix.img
SHA256 31bff422c55f3921ff2448d2560fef0159e3ad678aadc776780f53584d0318e2
```

Readback validation confirms:

| component | result |
|---|---|
| kernel Image | byte-preserved, SHA256 `6f1c834c48037d43175b3632437ddc2bf80ec042d2c0438ba2fa2c5cad2247f5` |
| amp-bus DTB | exact patched DTB, SHA256 `711e4c2aa3a3de8d9ece60ae0740a384f3b2185e3e9eff1af0521375a360189e` |
| `msm_kgsl.ko` | byte-preserved, SHA256 `a688a05500fd431da5f3591917ac2cdc2e6fcbb6166a3d37f716e1afc476bf1b` |
| `tfa98xx-v6_dlkm.ko` | byte-preserved, SHA256 `284c4b44831f04fb503818237649774b4903a90a411b2ab2f637e0ee585b8739` |
| `machine_dlkm.ko` | byte-preserved |
| `audio_extend_dlkm.ko` | byte-present and byte-preserved |
| second / recovery_dtbo sections | empty, unchanged |
| unrelated CPIO records | no raw metadata/content differences |

## Offline module ABI validation

The whole ramdisk module gate was run against the target `vmlinux` and `modules.builtin` for `5.15.197-o-g5f6c469e916c-dirty`:

- kernel vermagic: `5.15.197-o-g5f6c469e916c-dirty SMP preempt mod_unload modversions aarch64`
- all module vermagic flags match
- `this_module` size check passes
- export collisions: 0
- module/builtin name clashes: 0
- `__versions` entries: 8533
- **CRC mismatches: 0**
- modules.options unknown parameters: 0
- load-order errors: 0

The gate reports six unresolved CRC references and related link/dependency diagnostics inside the pre-existing `fx3_override` touch helper modules. The identical lines occur when the same gate is run against the unmodified mandatory baseline image; they are baseline properties unrelated to this audio change, not regressions. Since the audio and KGSL modules are byte-preserved, this candidate introduces no new ABI exposure.

## Exact runtime checklist

Run these checks after a single **test boot** of the candidate. Do not flash.

### 1. Identity and path evidence

```sh
cat /proc/version
cat /sys/module/firmware_class/parameters/path
cat /sys/module/tfa98xx_v6_dlkm/parameters/fw_name
```

Expected:

```text
5.15.197-o-g5f6c469e916c-dirty ... SMP preempt mod_unload modversions aarch64
/vendor/firmware,/vendor/firmware_mnt/image,/odm/firmware
tfa98xx.cnt
```

FAIL if the firmware path lacks `/odm/firmware` or `fw_name` is not `tfa98xx.cnt`.

### 2. Amp binding evidence

```sh
cat /sys/bus/i2c/devices/2-0034/name /sys/bus/i2c/devices/2-0035/name
readlink /sys/bus/i2c/devices/2-0034/driver
readlink /sys/bus/i2c/devices/2-0035/driver
ls /sys/module/tfa98xx_v6_dlkm >/dev/null && echo tfa-module-present
```

Expected: both names are `tfa98xx`, both driver links end in `/tfa98xx`, and `tfa-module-present` prints.

### 3. Firmware-load success evidence

```sh
dmesg | grep -Ei 'tfa98xx|tfa9874|firmware init complete|container loading|direct firmware|request_firmware'
```

PASS requires all of the following:

- `Container loading requested: 0`
- at least one `Firmware init complete`
- no `Direct firmware load for tfa98xx.cnt failed`
- no `request firmware failed`, `CRC error`, `wrong header type`, or `container sub-version not supported`

If the direct firmware-load line is absent but `Firmware init complete` is present, firmware loading still passed; kernel firmware-loader messages may be log-level suppressed.

### 4. DAI replacement / card-link evidence

```sh
dmesg | grep -Ei 'extend_codec|use_extern_spk|dailink replace|tfa98xx-aif|tfa98xx\.2-003'
```

PASS requires evidence equivalent to:

- `use_extern_spk 1`
- both `tfa98xx.2-0035` / `tfa98xx-aif-2-35` and `tfa98xx.2-0034` / `tfa98xx-aif-2-34` found
- `use nxp dailink replace`

If instead the log says `dai tfa98xx.2-003x not register, so extend be dailink failed`, record it exactly: that is a DAI-link failure independent of firmware loading and must not be mistaken for a q6 playback failure.

### 5. TFA controls evidence

```sh
tinymix | grep -Ei 'TFA98XX|TFA |TFA_|Playback Volume|CHIP_SELECTOR|F0 Calibration'
```

PASS requires visible TFA controls. Exact names depend on profiles in the container, but expected examples include one or more of:

- `TFA98XX Volume`
- `TFA98XX ANA Volume`
- `<device> Profile`
- `<profile> Playback Volume`
- `TFA_CHIP_SELECTOR`
- `TFA F0 Calibration`
- `TFA Default Impedance`

If these are absent while `Firmware init complete` is present and the DAI replacement log passed, capture full `tinymix` output and full kmsg before changing anything.

### 6. Speaker-route and audible-tone test

Use the same 48 kHz stereo test WAV and mixer route already used in the runtime evidence:

```sh
tinymix set 'MI2S_RX Audio Mixer MultiMedia1' On Off
tinymix set 'TERT_MI2S_RX_DL_HL Switch' On
tinymix set 'TERT_MI2S_RX Audio Mixer MultiMedia1' On Off
tinyplay /data/local/tmp/aw8697/test-1k.wav
echo tinyplay_rc=$?
```

PASS requires both:

1. `tinyplay` exits `rc=0`; and
2. a clear audible tone is heard from the speaker.

If `rc=0` but there is still no audible tone while sections 1-5 all pass, do **not** treat this as a TFA firmware failure. Capture the evidence and classify it as a downstream ADSP/q6 path issue. The separately documented q6/APR session-zero/EOS defect is outside this candidate and may still prevent audibility even with correct amp firmware and routing.

### 7. Runtime evidence to preserve

Before rebooting, capture:

```sh
cat /proc/version
cat /sys/module/firmware_class/parameters/path
dmesg
tinymix
ls -l /sys/bus/i2c/devices/2-0034/driver /sys/bus/i2c/devices/2-0035/driver
```

Label the capture `tfa-fw-runtime` and keep it with the run record.

## Remaining risks and non-goals

- This is offline validation only. It proves image construction, path availability by construction, stock container integrity, DAI-hook presence/order, and module ABI. It cannot prove acoustic output without a device run.
- The q6/APR session-zero/EOS issue documented in the audio-native analysis remains out of scope. It can independently block sound after the amplifier is initialized.
- No camera service or camera module was touched.
- No machine-driver source was patched; therefore there is no large-patch blocker to report.
- No push was performed.
