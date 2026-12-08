#!/system/bin/sh
# fx3: make every hang/panic actually produce a dump in opporeserve5 (PHOENIX2.0)
# Installed by the port; runs from /data/adb/service.d at late boot.
{
  echo 1  > /proc/sys/kernel/sysrq
  echo 60 > /proc/sys/kernel/hung_task_timeout_secs
  echo 1  > /proc/sys/kernel/hung_task_panic
  echo 1  > /proc/sys/kernel/softlockup_panic
  echo 1  > /proc/sys/kernel/panic_on_oops
  echo 1  > /proc/sys/kernel/panic_on_rcu_stall
  echo 1  > /proc/sys/kernel/hung_task_all_cpu_backtrace
  echo 20 > /proc/sys/kernel/panic
} >/dev/null 2>&1
# Keep the kprobe lock-path probes armed when the tracing module is present.
T=/sys/kernel/tracing
if [ -d "$T" ]; then
  echo 0 > $T/tracing_on 2>/dev/null
  echo 0 > $T/events/kprobes/enable 2>/dev/null
  echo > $T/kprobe_events 2>/dev/null
  echo 'p:fx3chk dsi_display_check_status'   >> $T/kprobe_events 2>/dev/null
  echo 'r:fx3chk_r dsi_display_check_status' >> $T/kprobe_events 2>/dev/null
  echo 'p:fx3lp1 dsi_panel_set_lp1'          >> $T/kprobe_events 2>/dev/null
  echo 'r:fx3lp1_r dsi_panel_set_lp1'        >> $T/kprobe_events 2>/dev/null
  echo 1 > $T/events/kprobes/enable 2>/dev/null
  echo 1 > $T/tracing_on 2>/dev/null
fi
echo "fx3-crash-capture: hung_task_panic=$(cat /proc/sys/kernel/hung_task_panic) timeout=$(cat /proc/sys/kernel/hung_task_timeout_secs) sysrq=$(cat /proc/sys/kernel/sysrq) panic=$(cat /proc/sys/kernel/panic)"
