# boot50: q6_dlkm.ko with the voice_mhi DMA fix

Base: boot48b (`68f24756…`, seamless display + Sol 0001/0002 + boot47 audio).
Only member changed: `lib/modules/5.15/q6_dlkm.ko`.

- image: `boot-q6-voicefix.img`, 91,000,832 B, sha256 `fb16c04b8845c14797f089f0add4c12d38f6d8360ad93d9f377efac18cc160c4`
- module: sha256 `98780193f54c8cea941fff261ced06ec31226106bafda7ca3c385df971a0e823`
- packer: `pack-q6-boot.py` (readback asserts kernel/DTB unchanged, member order kept, only q6 changed, vermagic match)

## Patch

`dsp/voice_mhi.c`: select the DMA-capable device (`mhi_dev->mhi_cntrl->cntrl_dev`) instead of
`md->parent`, which on 5.15 mainline MHI is the virtual `mhiN` device without a `dma_mask`;
that made `dma_map_resource()` fail and skipped
`VSS_IPKTEXG_CMD_SET_MAILBOX_MEMORY_CONFIG` (0x1333B) to the ADSP MVM. Also fixes the unmap
length (was PAGE_SIZE, now the mapped size), clears `iova_pcie.base`, and guards the
mailbox-config callback on a non-zero iova.

## Build chain

Recorded `.cmd` lines from the audio build were replayed (compile voice_mhi.o, archive q6_dlkm.o,
ThinLTO, link) with the clang-r450784e toolchain. Only `voice_mhi.c` differs from the tree's
baseline source.

## ABI

- patched vs unpatched rebuild of the same tree: identical imports and exports (only code changed).
- unpatched rebuild vs the module on the device: all import CRCs match; the rebuild adds one
  import (`sysfs_streq`, an exported kernel symbol), so the local audio source snapshot is one
  helper call ahead of the boot-27 module. Keep the original module for rollback.

## Test plan

Flash boot50, boot, wait for baseband/SIM/IMS, then place one controlled call with streaming
`logcat -b all` + `dmesg -w`. Success criterion: past `CALL_ALERTING` without
`ImsReasonInfo 401 CODE_MEDIA_INIT_FAILED`. If it still fails, capture the voice_mhi / APR lines
and fall back to boot48b.
