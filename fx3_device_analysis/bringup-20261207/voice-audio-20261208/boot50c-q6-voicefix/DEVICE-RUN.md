# boot50c first device run (19:10-19:16)

Flashed boot50c (0897bd8f) by dd, readback identical; boot48b backed up to
/sdcard/boot48b-backup.img (first 90,996,736 bytes hash 68f24756).

## Boot

boot_completed=1, Display State=ON, q6_dlkm loaded, rproc running,
baseband=Q_V1_P14, sim=LOADED, operator=CHN-CT, network=NR_SA.

## Call

One controlled call to 10000 while streaming logcat -b all and dmesg -w.

    19:15:45.255  qcril: vsid=297816064;call_state=2;call_type=LTE
    19:15:45.302  voice_start_usecase: enter usecase:voicemmode1-call
    19:15:45.425  voice_start_usecase: exit: status(0)
    19:15:45.806  adev_set_parameters: call_state=1 (cleanup)
    19:15:45.945  imscause:401  CODE_MEDIA_INIT_FAILED / Internal Codec Failure

So the hostless path and the voice_mhi DMA map both ran (no dma_mapping_error anywhere in
dmesg), but the call still dies at local media init. The same window shows:

    q6asm_get_audio_client: invalid session: 0   (repeated)
    msm-pcm-routing: ASoC: error at soc_component_read_no_lock ... -5
    msm_pcm_playback_close: CMD_EOS failed, cmd_pending 0x8

i.e. the ADSP ASM/voice session is not established, which is one layer deeper than the
DMA mapping. The display also logged repeated "dsi-ctrl-0: Command transfer failed" in the
same window, so the panel path is still unstable.

Next: establish whether the ADSP audio services (ASM/voice) are up and registered over APR
before the call, and why msm-pcm-routing read/write returns -EIO.
