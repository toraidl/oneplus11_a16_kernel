#!/system/bin/sh
# F1+D1 install (run as root). Backups already made as *.bak-20261209-f1.
set -x
chmod 755 /data/local/tmp/fx3-guard-loop.sh.new /data/local/tmp/fx3-guard.sh.new /data/local/tmp/fx3-umount-diag-run.sh /data/local/tmp/fx3-umount-diag.sh.new
mv /data/local/tmp/fx3-guard-loop.sh.new /data/local/tmp/fx3-guard-loop.sh
mv /data/local/tmp/fx3-guard.sh.new /data/adb/service.d/fx3-guard.sh
mv /data/local/tmp/fx3-umount-diag.sh.new /data/adb/service.d/fx3-umount-diag.sh
chmod 755 /data/local/tmp/fx3-guard-loop.sh /data/adb/service.d/fx3-guard.sh /data/adb/service.d/fx3-umount-diag.sh
# stop old loop (still running from /data inode)
for d in /proc/[0-9]*; do
  if grep -q 'fx3-guard-loop' "$d/cmdline" 2>/dev/null; then
    p=${d#/proc/}
    echo "killing old guard loop pid=$p"
    kill -TERM "$p" 2>/dev/null
  fi
done
sleep 2
for d in /proc/[0-9]*; do
  if grep -q 'fx3-guard-loop' "$d/cmdline" 2>/dev/null; then
    p=${d#/proc/}
    echo "old guard loop still alive pid=$p, SIGKILL"
    kill -9 "$p" 2>/dev/null
  fi
done
sleep 1
# start new loop from /dev tmpfs
cp /data/local/tmp/fx3-guard-loop.sh /dev/fx3-guard-loop.sh
chmod 755 /dev/fx3-guard-loop.sh
nohup sh /dev/fx3-guard-loop.sh >/dev/null 2>&1 &
echo "started new guard loop"
# start D1 diag runner from /dev (one-shot; launcher in service.d re-starts it next boot if still present)
cp /data/local/tmp/fx3-umount-diag-run.sh /dev/fx3-umount-diag-run.sh
chmod 755 /dev/fx3-umount-diag-run.sh
nohup sh /dev/fx3-umount-diag-run.sh >/dev/null 2>&1 &
echo "started D1 diag runner"
sleep 2
echo ===VERIFY_PS===
ps -A -o PID,PPID,STAT,NAME,ARGS 2>/dev/null | grep -E 'fx3-guard-loop|fx3-umount-diag' | grep -v grep
echo ===VERIFY_FD===
for d in /proc/[0-9]*; do
  if grep -q 'fx3-guard-loop\|fx3-umount-diag' "$d/cmdline" 2>/dev/null; then
    p=${d#/proc/}
    echo "pid=$p args=$(tr '\0' ' ' < $d/cmdline)"
    ls -l "$d/fd" 2>/dev/null
  fi
done
echo ===VERIFY_SYSCTL===
cat /proc/sys/kernel/hung_task_panic /proc/sys/kernel/hung_task_timeout_secs
echo ===VERIFY_FILES===
ls -l /data/adb/service.d/fx3-guard.sh /data/adb/service.d/fx3-umount-diag.sh /dev/fx3-guard-loop.sh /dev/fx3-umount-diag-run.sh
grep -E 'getprop|trap' /dev/fx3-guard-loop.sh
