# NR5G MO call re-test after clean reboot, 2026-12-08 17:19/17:23

## Bottom line

The earlier two `CODE_SIP_REQUEST_TIMEOUT` (335) calls are **not** representative of the clean-boot
primary failure. After a clean reboot, two controlled MO calls to 10000 both:

1. used `call_type=NR5G` despite the OPLUS VoNR backoff state;
2. reached `CALL_ALERTING`, proving the modem/IMS signaling path reached the network at least once;
3. then failed locally within ~0.5 s with qcril cause 333 / IMS 401 `CODE_MEDIA_INIT_FAILED`;
4. had the hostless audio path fully execute: `AudioController` → `AudioFlinger` → `audio_hw_primary`
   → `voice_start_usecase: enter usecase:voicemmode1-call` → `exit: status(0)` with no Broken pipe.

Therefore the primary next breakpoint is again media/voice DSP path (`voc_start_voice_call()`,
voice_mhi/DMA/APR codec bring-up), not VoNR provisioning, not P-CSCF expiry, and not the display patch.

## 17:19 fresh-boot NR call

Evidence: `nr-fresh-1720/`

```text
17:19:52.878 imsRadiolog: > dial_1_6 address="10000"
17:19:52.950 adev_set_parameters: call_state=2;call_type=NR5G;vsid=297816064
17:19:52.975 voice_start_usecase: enter usecase:voicemmode1-call
17:19:53.162 voice_start_usecase: exit: status(0)
17:19:53.430 onCallStateChanged: CALL_ALERTING
17:19:53.466 qcril_qmi_voice_all_call_status_ind_end_hdlr: call failure cause 333
17:19:53.478 ImsReasonInfo :: {401 : CODE_MEDIA_INIT_FAILED, 0, Internal Codec Failure}
17:19:54.063 Telecom SET_DISCONNECTED / TelephonyCause 36
```

The IMS network was CONNECTED/VALIDATED on `rmnet_data1` with current P-CSCF addresses. The AP-side
`tcpdump -i rmnet_data1` capture saw zero packets even though the call reached ALERTING, so this
capture method is not a valid SIP reachability test on this Qualcomm IMS architecture: the SIP/IMS
control path is modem-side or otherwise bypasses the AP rmnet packet path. Zero packets must not be
interpreted as “INVITE never left the modem”.

## OPLUS VoNR backoff discovery

Immediately after the 17:19 media failure, OPLUS backoff logic ran:

```text
SipInternalErrorBackoffIssue: processSipInternal vonr backoff
NAS-VonrBackoffIssue: mVonrCallFailThreshold=1
NAS-VonrBackoffIssue: mVonrFailAndDropCounter=1
NAS-VonrBackoffIssue: triggerDisableVonr
OplusVoNrSwitchBase: enabled=false / getLatestVoNrState : false
```

This is a strong explanation for why repeated later calls can look different from the first clean
call: OPLUS deliberately changes VoNR/SA behavior after IMS internal/media failures. The 17:04 SIP
request timeout should therefore be treated as a possible backoff/secondary network-state artifact,
not as proof that the SIM lacks VoNR or that the P-CSCF is permanently unreachable.

## 17:23 post-backoff control call

Evidence: `post-backoff-1726/`

Even with `getLatestVoNrState : false`, the controlled call still used NR5G and again reached
ALERTING before local media failure:

```text
17:23:29.947 qcril keyValPairs: vsid=297816064;call_state=2;call_type=NR5G
17:23:30.145 voice_start_usecase: exit: status(0)
17:23:30.183 Codec=AMR_NB
17:23:30.184 qcril: call state ALERTING for conn id 1
17:23:30.268 ImsReasonInfo :: {401 : CODE_MEDIA_INIT_FAILED, 0, Internal Codec Failure}
17:23:30.609 Telecom SET_DISCONNECTED / TelephonyCause 36
```

The script later sent END key while OPLUS silent-redial/cleanup activity was still present, causing
extra local-call-decline/incoming-rejected noise. The decisive MO leg above is unaffected.

## Answers to the three coordinator questions

1. **Most likely class:** not SIM-not-provisioned and not stale P-CSCF. Clean-boot evidence shows
   VoNR signaling reaches ALERTING. The repeated SIP timeouts are most plausibly backoff/modem-state
   fallout after local media-init failures. The primary defect is media initialization.
2. **Better SIP reachability test:** AP-side ping/tcpdump is weak or invalid. Ping can be filtered;
   tcpdump on `rmnet_data1` captured zero packets even in a call that reached ALERTING. Use qcril/modem
   SIP/QMI diagnostics or the observed `CALL_ALERTING` transition as the practical reachability proof.
3. **LTE lock:** the bitmask command is indeed base-2. Correct no-NR mask for the observed original
   mask `11011111101111111111` is `1011111101111111111`; restore with `11011111101111111111`.
   LTE remains a useful control, but it is no longer the first priority because NR signaling is proven
   to reach ALERTING and the same local media failure occurs.

## Separate modem restart incident

At 17:09-17:11 the modem underwent a subsystem restart and failed to boot again:

```text
esoc0 power-up vote dropped/powering up
Booting fw image sdx55m/sbl1.mbn
msm_pcie_handle_linkdown: PCIe link is down for RC2
mdm-4x esoc0: booting failed
remoteproc remoteproc3: can't start rproc esoc0: -5
```

This postdates the 17:04 SIP-timeout calls and explains the later complete loss of cellular service
and rmnet interfaces. It is an independent critical issue in modem subsystem restart/boot recovery,
not evidence about the original INVITE timeout. Snapshot hash and extracted timeline are in
`modem-crash-20261208-1714/`.
