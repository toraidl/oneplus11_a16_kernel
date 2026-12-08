#!/usr/bin/env bash
set -u
LABEL=${1:?label}
OUT=/home/bruce/kernel_build/fx3_device_analysis/bringup-20261207/voice-nr5g-20261208/$LABEL
mkdir -p "$OUT"
date '+host_time=%F %T.%3N %z' > "$OUT/meta.txt"
adb shell 'date "+device_time=%F %T.%3N"; echo rat=$(getprop gsm.network.type); echo bb=$(getprop gsm.version.baseband); for i in rmnet_data0 rmnet_data1 rmnet_data2; do echo ==$i; ip -6 addr show dev $i 2>/dev/null | grep inet6; ip -6 route show table ${i#rmnet_} 2>/dev/null | head; done; dumpsys connectivity 2>/dev/null | grep -i "extra: IMS" -m1' > "$OUT/pre-state.txt" 2>&1
adb shell 'su -c "logcat -b all -c"' >/dev/null 2>&1 || true
# device-side tcpdump bounded to 55s; host-side streams bounded by timeout
adb shell 'su -c "timeout 55 tcpdump -i rmnet_data1 -nn -s0 -U -w /data/local/tmp/ims-'$LABEL'.pcap >/data/local/tmp/tcpdump-'$LABEL'.log 2>&1"' >/dev/null 2>&1 &
TPID=$!
timeout 55 adb shell 'logcat -b all -v threadtime' > "$OUT/logcat-stream.txt" 2>&1 &
LPID=$!
timeout 55 adb shell 'su -c "dmesg -w"' > "$OUT/dmesg-stream.txt" 2>&1 &
DPID=$!
sleep 1
date '+dial_host=%F %T.%3N %z' | tee -a "$OUT/meta.txt"
adb shell 'input keyevent 224 >/dev/null 2>&1; am start -a android.intent.action.CALL -d tel:10000' > "$OUT/am-start.txt" 2>&1
ended=0
for t in 8 10 12 14 16 18 20 22 25 28 31 34 37; do
  sleep $((t==8?8:2))
  if grep -aqE 'CALL_ACTIVE|state = CALL_ACTIVE|ACTIVE' "$OUT/logcat-stream.txt" 2>/dev/null; then
    sleep 4
    adb shell 'input keyevent 6' >/dev/null 2>&1 || true
    echo "ended_active_after_${t}s" >> "$OUT/meta.txt"
    ended=1
    break
  fi
done
if [ "$ended" = 0 ]; then
  sleep 3
  adb shell 'input keyevent 6' >/dev/null 2>&1 || true
  echo ended_timeout_window >> "$OUT/meta.txt"
fi
sleep 3
adb shell 'su -c "pkill tcpdump"' >/dev/null 2>&1 || true
sleep 1
adb pull "/data/local/tmp/ims-$LABEL.pcap" "$OUT/ims.pcap" > "$OUT/adb-pull-pcap.txt" 2>&1 || true
adb shell 'su -c "cat /data/local/tmp/tcpdump-'$LABEL'.log 2>/dev/null; rm -f /data/local/tmp/ims-'$LABEL'.pcap /data/local/tmp/tcpdump-'$LABEL'.log"' > "$OUT/tcpdump-log.txt" 2>/dev/null || true
adb shell 'date "+device_time=%F %T.%3N"; echo rat=$(getprop gsm.network.type); dumpsys telephony.registry 2>/dev/null | grep -m1 mImsCallDisconnectCause; dumpsys telephony.registry 2>/dev/null | grep -m1 "mServiceState=" | cut -c1-500; dumpsys telecom 2>/dev/null | grep -aE "SET_DISCONNECTED|DisconnectCause|ImsReasonInfo|TIMED_OUT" | tail -50' > "$OUT/post-state.txt" 2>&1
date '+finish_host=%F %T.%3N %z' >> "$OUT/meta.txt"
# concise extracted evidence
grep -aEi 'imsRadiolog|onCallStateChanged|call failure cause|ImsReasonInfo|SET_DISCONNECTED|TIMED_OUT|voice_start_usecase|adev_set_parameters|AudioController|CALL_ALERTING|CALL_ACTIVE|CALL_DIALING|sip|335|401' "$OUT/logcat-stream.txt" > "$OUT/key-logcat.txt" || true
grep -aEi 'voice|voicemmode|q6asm|apr|mhi|pcm|broken|epipe|rmnet|ipa|esoc|mdm|pcie|errfatal|linkdown' "$OUT/dmesg-stream.txt" > "$OUT/key-dmesg.txt" || true
wait $TPID $LPID $DPID 2>/dev/null || true
