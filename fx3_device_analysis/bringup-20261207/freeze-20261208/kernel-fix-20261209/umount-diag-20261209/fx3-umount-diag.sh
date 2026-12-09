#!/system/bin/sh
# D1 launcher (one-shot, remove after capture): copy diag runner to /dev
# tmpfs and launch it detached. The runner holds no fd on /data.
cp /data/local/tmp/fx3-umount-diag-run.sh /dev/fx3-umount-diag-run.sh 2>/dev/null || exit 0
chmod 755 /dev/fx3-umount-diag-run.sh
nohup sh /dev/fx3-umount-diag-run.sh >/dev/null 2>&1 &
exit 0
