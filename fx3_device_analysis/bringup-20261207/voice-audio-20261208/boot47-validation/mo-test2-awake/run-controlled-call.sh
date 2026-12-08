#!/usr/bin/env bash
set -u
OUT=fx3_device_analysis/bringup-20261207/voice-audio-20261208/boot47-validation/mo-test2-awake
mkdir -p "$OUT"
{
  date '+host_time=%F %T.%3N %z'
  adb shell 'date "+device_time=%F %T.%3N"; logcat -b radio -d -v threadtime 2>/dev/null | grep -aE "Phone-0.*isImsRegistered|getImsRegistrationTechnology|imsRadiolog.*state = REGISTERED" | tail -12; dumpsys connectivity 2>/dev/null | grep -m1 "extra: IMS"; dumpsys telephony.registry 2>/dev/null | grep -m1 "mSignalStrength=SignalStrength"'
} > "$OUT/pre-call-state.txt" 2>&1
L=$(adb shell 'su -c "dmesg | wc -l"' 2>/dev/null | tr -dc '0-9')
echo "$L" > "$OUT/dmesg-line-before.txt"
echo "dmesg_line_before=$L" | tee "$OUT/run-log.txt"
adb shell 'am start -a android.intent.action.CALL -d tel:10000' > "$OUT/am-start.txt" 2>&1
echo "dialed at $(date '+host %F %T.%3N')" | tee -a "$OUT/run-log.txt"
sleep 1
adb shell 'su -c "/system/bin/tinymix -D 0"' > "$OUT/tinymix-incall-t1.txt" 2>&1 || true
{
  echo '---pcm status t1---'
  adb shell 'su -c "for f in /proc/asound/card0/pcm2p/sub0/status /proc/asound/card0/pcm2c/sub0/status; do echo ==\$f==; cat \$f 2>&1; done"'
  echo '---telecom t1---'
  adb shell 'dumpsys telecom 2>/dev/null | grep -aE "Call id=|state=|DisconnectCause|ImsReasonInfo" | tail -50'
} > "$OUT/incall-t1.txt" 2>&1
sleep 3
adb shell 'su -c "/system/bin/tinymix -D 0"' > "$OUT/tinymix-incall-t4.txt" 2>&1 || true
{
  echo '---pcm status t4---'
  adb shell 'su -c "for f in /proc/asound/card0/pcm2p/sub0/status /proc/asound/card0/pcm2c/sub0/status; do echo ==\$f==; cat \$f 2>&1; done"'
  echo '---telecom t4---'
  adb shell 'dumpsys telecom 2>/dev/null | grep -aE "Call id=|state=|DisconnectCause|ImsReasonInfo" | tail -70'
} > "$OUT/incall-t4.txt" 2>&1
sleep 4
adb shell 'input keyevent 6' > "$OUT/endcall.txt" 2>&1 || true
echo "endcall at $(date '+host %F %T.%3N')" | tee -a "$OUT/run-log.txt"
sleep 2
{
  date '+host_time=%F %T.%3N %z'
  adb shell 'date "+device_time=%F %T.%3N"; logcat -b radio -d -v threadtime 2>/dev/null | grep -aE "Phone-0.*isImsRegistered|getImsRegistrationTechnology|call failure|ImsReasonInfo|imsRadiolog" | tail -50; dumpsys telecom 2>/dev/null | grep -aE "SET_DISCONNECTED|DisconnectCause|ImsReasonInfo|state=" | tail -80'
} > "$OUT/post-call-state.txt" 2>&1
L2=$(adb shell 'su -c "dmesg | wc -l"' 2>/dev/null | tr -dc '0-9')
echo "$L2" > "$OUT/dmesg-line-after.txt"
adb shell "su -c 'dmesg | tail -n +$((L+1))'" > "$OUT/dmesg-delta.txt" 2>&1 || true
adb logcat -b all -d -v threadtime > "$OUT/logcat-all.raw.txt" 2>&1 || true
grep -aEi 'voice_start_usecase|cannot start|broken pipe|adev_set_parameters|update_calls|voicemmode1|voicemmode1-call|usecase: 41|EPIPE|q6asm|get_audio_client|voc_start|voice_start|start_channel|pcm_start' "$OUT/logcat-all.raw.txt" > "$OUT/logcat-audio-window.txt" || true
grep -aEi 'call failure cause|ImsReasonInfo|imsRadiolog|qmi_ril_voice|qcril_qmi_voice|SETUP_DATA_CALL|RILJ|dial' "$OUT/logcat-all.raw.txt" | tail -1200 > "$OUT/logcat-radio-window.txt" || true
grep -aEi 'voice|voicemmode|q6asm|apr|glink|mhi|pcm|epipe|broken|audio' "$OUT/dmesg-delta.txt" > "$OUT/dmesg-audio-delta.txt" || true
echo "done L=$L L2=$L2" | tee -a "$OUT/run-log.txt"
