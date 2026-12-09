#!/system/bin/sh
# D1 one-shot diagnostic (2026-12-09): identify what still holds /data busy
# after init's service-kill phase. Runs from /dev tmpfs, holds no /data fd.
# Survives sysrq 'e' (SIGTERM) via trap ''; sysrq 'i' at the umount timeout
# will kill it, after the dump below has been emitted to /dev/kmsg.
trap '' TERM HUP
exec >/dev/null 2>&1
cd /
K=/dev/kmsg
log() { echo "FX3_UMNT_DIAG: $*" >> "$K"; }
log "start pid=$$"
i=0
while [ -z "$(getprop sys.powerctl)" ] && [ "$i" -lt 3600 ]; do sleep 1; i=$((i + 1)); done
log "powerctl=$(getprop sys.powerctl) after ${i}s"
i=0
while [ "$(getprop init.svc.vold)" = "running" ] && [ "$i" -lt 300 ]; do sleep 1; i=$((i + 1)); done
log "vold=$(getprop init.svc.vold) after ${i}s; dumping remaining holders"
for d in /proc/[0-9]*; do
  p=${d#/proc/}
  [ "$p" = "$$" ] && continue
  nm=$(grep '^Name:' "$d/status" 2>/dev/null)
  st=$(grep '^State:' "$d/status" 2>/dev/null)
  th=$(grep '^Threads:' "$d/status" 2>/dev/null)
  log "pid=$p $nm $st $th cwd=$(readlink "$d/cwd" 2>/dev/null)"
  for f in "$d"/fd/*; do
    t=$(readlink "$f" 2>/dev/null)
    case "$t" in
      /data*|*dm-13*) log "  fd ${f##*/} -> $t" ;;
    esac
  done
  grep 'dm-13' "$d/mountinfo" 2>/dev/null | while read -r line; do
    log "  mountinfo $line"
  done
done
log "sysrq-w blocked tasks:"
echo w > /proc/sysrq-trigger
log "done"
exit 0
