#!/system/bin/sh
D=/data/local/tmp/kgsl-test2
exec >> $D/final.log 2>&1
echo "=== final $(date -u +%FT%TZ) up=$(cut -d' ' -f1 /proc/uptime)"
echo "--- pid map ---"
for p in 20238 29294 29828 28812 1206; do
  if [ -d /proc/$p ]; then echo "$p $(tr '\0' ' ' < /proc/$p/cmdline)"; else echo "$p gone"; fi
done
echo "--- ctx create/destroy ---"
grep -aE "kgsl_context_create|kgsl_context_destroy" $D/trace.txt | tail -12
echo "--- dmesg kgsl errors ---"
dmesg | grep -aiE "gpu fault|gpu hang|kgsl.*(error|fail|reset|recovery)|recovery" | tail -10
echo "--- tracer stats ---"
for c in 0 1 2 3 4 5 6 7; do echo "cpu$c: $(tr '\n' ' ' < /sys/kernel/tracing/per_cpu/cpu$c/stats 2>/dev/null)"; done
echo "--- cleanup ---"
echo 0 > /sys/kernel/tracing/tracing_on
for p in gsl_ep0 gsl_ep1 gsl_ret0 gsl_ret1 gsl_err; do [ -e /sys/kernel/tracing/events/uprobes/$p/enable ] && echo 0 > /sys/kernel/tracing/events/uprobes/$p/enable; done
for p in kgsl_gc kgsl_gcr; do [ -e /sys/kernel/tracing/events/kprobes/$p/enable ] && echo 0 > /sys/kernel/tracing/events/kprobes/$p/enable; done
echo > /sys/kernel/tracing/uprobe_events
echo > /sys/kernel/tracing/kprobe_events
echo "cleanup kprobes=$(wc -l < /sys/kernel/tracing/kprobe_events) uprobes=$(wc -l < /sys/kernel/tracing/uprobe_events)"
echo "=== done"
