#!/system/bin/sh
T=/sys/kernel/tracing
D=/data/local/tmp/kgsl-test
rm -rf $D 2>/dev/null
mkdir -p $D
exec >> $D/run.log 2>&1
echo "=== kgsl repro $(date -u +%FT%TZ)"
echo "kernel=$(uname -r) boot=$(cat /proc/sys/kernel/random/boot_id) up=$(cut -d' ' -f1 /proc/uptime)"
echo "libgsl=$(sha256sum /vendor/lib64/libgsl.so)"
echo 0 > $T/tracing_on
echo > $T/trace
echo > $T/uprobe_events
echo 4096 > $T/buffer_size_kb
echo global > $T/trace_clock
for e in \
  kgsl/adreno_drawctxt_wait_start kgsl/adreno_drawctxt_wait_done \
  kgsl/adreno_cmdbatch_queued kgsl/adreno_cmdbatch_submitted \
  kgsl/adreno_cmdbatch_retired kgsl/adreno_cmdbatch_fault \
  kgsl/adreno_gpu_fault kgsl/kgsl_drawobj_timeline \
  kgsl/kgsl_context_create kgsl/kgsl_context_detach kgsl/kgsl_context_destroy \
  kgsl/adreno_drawctxt_invalidate kgsl/kgsl_waittimestamp_entry \
  kgsl/kgsl_waittimestamp_exit kgsl/kgsl_register_event kgsl/kgsl_fire_event \
  dma_fence/dma_fence_emit dma_fence/dma_fence_init \
  dma_fence/dma_fence_enable_signal dma_fence/dma_fence_signaled \
  dma_fence/dma_fence_wait_start dma_fence/dma_fence_wait_end; do
  if [ -e "$T/events/$e/enable" ]; then
    echo 1 > "$T/events/$e/enable" && echo "ev ok $e" || echo "ev FAIL $e"
  else
    echo "ev missing $e"
  fi
done
addp() { echo "$1" >> $T/uprobe_events && echo "uprobe ok: $1" || echo "uprobe FAIL: $1"; }
addp 'p:gsl_ep0 /vendor/lib64/libgsl.so:0x1eb254 arg=%x2:x64 cmdsize=+16(%x2):u32 numcmds=+20(%x2):u32 objsize=+32(%x2):u32 numobjs=+36(%x2):u32 syncsize=+48(%x2):u32 numsyncs=+52(%x2):u32 ctx=+56(%x2):u32 ts=+60(%x2):u32'
addp 'p:gsl_ep1 /vendor/lib64/libgsl.so:0x1eb284 arg=%x2:x64'
addp 'r:gsl_ret0 /vendor/lib64/libgsl.so:0x1eb258 rec=%x22:x64 ret=%x0:x64'
addp 'r:gsl_ret1 /vendor/lib64/libgsl.so:0x1eb288 rec=%x22:x64 ret=%x0:x64'
addp 'p:gsl_err /vendor/lib64/libgsl.so:0x1eb268 err=%x0:x64'
for p in gsl_ep0 gsl_ep1 gsl_ret0 gsl_ret1 gsl_err; do
  echo 1 > $T/events/uprobes/$p/enable && echo "enable ok $p" || echo "enable FAIL $p"
done
echo "uprobes=$(cat $T/uprobe_events | wc -l)"
echo "--- wake ---"
dumpsys window 2>/dev/null | grep -m1 mCurrentFocus
input keyevent KEYCODE_WAKEUP
sleep 1
wm dismiss-keyguard
sleep 2
input swipe 720 2800 720 800 250
sleep 2
echo "focus_after_wake=$(dumpsys window 2>/dev/null | grep -m1 mCurrentFocus)"
echo "FX3_MARK repro_begin" > $T/trace_marker
echo 1 > $T/tracing_on
echo "--- launcher swipe 1 ---"
input swipe 720 2800 720 700 250
sleep 3
echo "FX3_MARK home1" > $T/trace_marker
input keyevent KEYCODE_HOME
sleep 2
echo "--- launcher swipe 2 ---"
input swipe 720 2800 720 700 250
sleep 3
input keyevent KEYCODE_HOME
sleep 2
echo "FX3_MARK mms" > $T/trace_marker
am start -W -n com.android.mms/.ui.ConversationList
sleep 3
echo "focus_mms=$(dumpsys window 2>/dev/null | grep -m1 mCurrentFocus)"
input swipe 720 2400 720 1000 250
sleep 2
input swipe 720 1000 720 2400 250
sleep 1
input keyevent KEYCODE_BACK
sleep 1
echo "FX3_MARK repro_end" > $T/trace_marker
sleep 2
echo 0 > $T/tracing_on
cat $T/trace > $D/trace.txt
echo "trace_lines=$(wc -l < $D/trace.txt)"
echo "focus_end=$(dumpsys window 2>/dev/null | grep -m1 mCurrentFocus)"
logcat -d -t 3000 2>/dev/null | grep -aiE "ANR in|Input dispatching timed out|kgsl" | tail -60 > $D/anr.txt
for c in 0 1 2 3 4 5 6 7; do echo -n "cpu$c "; cat $T/per_cpu/cpu$c/stats 2>/dev/null | tr '\n' ';'; echo; done > $D/stats.txt
tar czf /data/local/tmp/kgsl-test.tgz -C /data/local/tmp kgsl-test
echo "=== done $(date -u +%FT%TZ)"
