# boot50b: q6_dlkm voice_mhi fix, bootconfig footer preserved

boot50 (`fb16c04b…`) hung at the first boot logo because `pack-q6-boot.py` dropped the
156-byte `#BOOTCONFIG` trailer that follows the ramdisk gzip member. That trailer carries
`kernel.firmware_class.path=/vendor/firmware,/vendor/firmware_mnt/image,/odm/firmware`,
`kernel.log_buf_len=4M` and `kernel.audit=0`; without it the kernel only searched
`/lib/firmware`, so cdsp/ADSP and Adreno `a650_*` firmware failed with -ENOENT and the panel
never came up. Evidence: in the boot50 slot the `audit(` lines appear (417) and `cdsp.mdt`
fails repeatedly while the boot48b slot has neither; the last boot50 log line is 7.98 s.

Fix: the packer now keeps `unused_data` (`footer`), refuses a base without `#BOOTCONFIG`,
appends it after the new gzip member, and asserts the re-read footer is byte-identical.

- image: `boot-q6-voicefix.img`, 91,000,832 B, sha256 `ae55d8edd3f51d1885cffe6040b519cca1bd3daec303e8f823279a7a7050c530`
- only member changed: `lib/modules/5.15/q6_dlkm.ko` (`98780193…`)
- footer verified: 156 bytes, `#BOOTCONFIG` present, identical to boot48b

Known caveat: this q6_dlkm was rebuilt from the audio source snapshot in
`/tmp/opencode/audio16-src`, which predates the `FX3_NATIVE_AUDIO` baseline carried by the
boot48b module (it uses the older `fx3_populate_gate` path). Audio may therefore regress even
if the DMA fix works; the newer source was not found on disk. Test the call first, then decide
whether to recover that baseline.
