# Boot-27 Camera provider SIGPIPE 单次采集

在已获准复现的 boot-27 上，从 root shell 运行下列命令。先确认 `dumpsys media.camera` 已公布 8 个设备，且目标应用已退出。保持 enforcing 和当前进程的信号处理设置。命令给每次运行创建独立目录。若存在可执行的 arm64 strace，可在运行前设定 `STRACE=/绝对路径/strace`。缺少 strace 时仍采集信号发起者和内核栈。

```sh
set -eu
P=$(pidof android.hardware.camera.provider@2.4-service_64)
set -- $P
[ "$#" -eq 1 ]
P=$1
[ "$(getenforce)" = Enforcing ]
D=$(mktemp -d /data/local/tmp/fx3-cam-sigpipe.XXXXXX)
M=/sys/module/camera/parameters
OLD_MDL=$(cat "$M/debug_mdl")
OLD_PRIO=$(cat "$M/debug_priority")
OLD_TYPE=$(cat "$M/debug_type")
T=/sys/kernel/tracing
[ -d "$T/instances" ] || T=/sys/kernel/debug/tracing
I="$T/instances/${D##*/}"
S=
L=
cleanup() {
    [ -z "$S" ] || kill -INT "$S" 2>/dev/null || true
    [ -z "$L" ] || kill "$L" 2>/dev/null || true
    printf '%s\n' "$OLD_MDL" > "$M/debug_mdl"
    printf '%s\n' "$OLD_PRIO" > "$M/debug_priority"
    printf '%s\n' "$OLD_TYPE" > "$M/debug_type"
    if [ -d "$I" ]; then
        echo 0 > "$I/tracing_on"
        rmdir "$I"
    fi
}
trap cleanup EXIT
mkdir "$I"
echo 0 > "$I/tracing_on"
echo 512 > "$I/buffer_size_kb"
E="$I/events/signal/signal_generate"
echo 'sig == 13' > "$E/filter"
echo 'stacktrace if sig == 13' > "$E/trigger"
echo 1 > "$E/enable"
cat "$E/trigger" > "$D/signal-trigger.txt"
echo 0 > "$M/debug_type"
echo 0 > "$M/debug_priority"
echo 4456858 > "$M/debug_mdl"
cat "$M/debug_mdl" > "$D/debug_mdl.txt"
printf '%s\n' "$P" > "$D/provider-pid.txt"
cat /proc/"$P"/status > "$D/provider-status.before"
cat /proc/"$P"/maps > "$D/provider-maps.before"
ls -l /proc/"$P"/fd > "$D/provider-fd.before"
for n in /sys/class/video4linux/*/name; do printf '%s ' "$n"; cat "$n"; done > "$D/video-names.txt"
dmesg > "$D/dmesg.before"
logcat -b all -v epoch -T 1 > "$D/logcat.txt" 2>&1 &
L=$!
STRACE=${STRACE:-$(command -v strace || true)}
if [ -n "$STRACE" ]; then
    "$STRACE" -ff -ttt -T -i -yy -s 24 -o "$D/provider.strace" \
        -e trace=ioctl,openat,close,close_range,dup,dup2,dup3,fcntl,pipe,pipe2,socket,socketpair,connect,shutdown,write,writev,sendto,sendmsg,sendmmsg,kill,tkill,tgkill,rt_sigqueueinfo,rt_tgsigqueueinfo,rt_sigaction \
        -p "$P" 2> "$D/strace-attach.txt" &
    S=$!
    sleep 1
    if ! kill -0 "$S" 2>/dev/null; then
        S=
        echo 'strace attach failed, continuing with tracefs' >> "$D/strace-attach.txt"
    fi
fi
echo 1 > "$I/tracing_on"
printf 'start pid=%s\n' "$P" > "$I/trace_marker"
date +%s.%N > "$D/launch.epoch"
cat /proc/uptime > "$D/launch.uptime"
am start -W -n com.oplus.camera/.Camera > "$D/am-start.txt" 2>&1 || true
printf 'finish pid=%s\n' "$P" > "$I/trace_marker"
echo 0 > "$I/tracing_on"
cat "$I/trace" > "$D/sigpipe.trace"
dmesg > "$D/dmesg.after"
pidof android.hardware.camera.provider@2.4-service_64 > "$D/provider-pid.after" || true
printf '%s\n' "$D"
```

`4456858` 启用 CORE、ISP、CRM、SYNC、ICP、HFI 和 MEM。现场日志需要保留 `CAM-CORE`，其中包含 `cam-isp CAM_ACQUIRE_HW size ...`。现有内核配置开启 signal tracepoint 和 kernel stack tracing，未开启 `CONFIG_FTRACE_SYSCALLS`。tracefs 独立实例的 `signal_generate` 会记录所有 SIGPIPE，以便发现外部发信者。事件头的任务是发信上下文，事件载荷的 `pid` 是目标线程。对照 strace 文件名中的 TID 和旧 provider 进程的线程，避免把新 provider 或其他系统进程的信号混入。

判读时先找发信内核栈。如果出现 `pipe_write`，从 strace 的 `write(fd<pipe:[inode]>, ..., 8) = -1 EPIPE` 提取 fd、inode、TID 和调用地址，向前追同一 pipe 的 `close` 或 `dup*`。若栈落在 socket 或显式发信路径，先跟踪对应的 socket fd 或发信进程。用 `provider-maps.before` 将 strace 地址换算到 ELF 文件偏移。对照发信前最后一组 `/dev/v4l-subdev*`、`/dev/video*` ioctl 及其返回值，再检查失败的 CamX 操作是否触发后续进程退出。如果 strace 附加被拒绝，保留 `strace-attach.txt` 和 tracefs 实例的输出。

## Boot-28 后续采集

Boot-28 的 `dmesg.after` 从退出清理开始，复现期内的 ioctl 日志已被环形缓冲覆盖。重复上述单次复现时，将 `echo 512 > "$I/buffer_size_kb"` 改为 `echo 2048 > "$I/buffer_size_kb"`，并在 `echo 1 > "$I/tracing_on"` 前执行以下命令。它们在独立实例中启用 CamX 对应的驱动 tracepoint、保存内核日志流，并记录 ioctl 入口和退出。即使设备缺少 strace，内核探针仍可区分未调用、VFS/安全层拒绝及驱动返回。这里的 `__arm64_sys_ioctl` 参数以 arm64 `pt_regs` 的三个寄存器槽读取，`op` 与 `size` 只用于已过滤的 24 字节 `VIDIOC_CAM_CONTROL` 请求。

```sh
echo 2 > "$M/debug_type"
echo 1 > "$I/events/camera/cam_log_debug/enable"
dmesg -w > "$D/dmesg.follow" 2>&1 &
DM=$!
G=fx3_cam_ioctl
K="$T/kprobe_events"
printf '%s\n' 'p:fx3_cam_ioctl/enter __arm64_sys_ioctl fd=+0(%x0):s32 cmd=+8(%x0):x32 op=+u0(+16(%x0)):x32 size=+u4(+16(%x0)):u32' >> "$K"
printf '%s\n' 'r:fx3_cam_ioctl/leave __arm64_sys_ioctl rc=$retval:s64' >> "$K"
echo 'cmd == 0xc01856c0' > "$I/events/$G/enter/filter"
echo 1 > "$I/events/$G/enable"
cat "$I/trace_pipe" > "$D/camera-live.trace" &
TP=$!
```

为使探针和日志进程在中止时也回收，在原脚本中把 `G=fx3_cam_ioctl`、`K="$T/kprobe_events"`、`DM=` 和 `TP=` 放在注册 `trap` 前，且在 `cleanup()` 末尾加上以下命令。目录删除会关闭该实例的事件。关闭 `tracing_on` 后先等待一秒再退出脚本，让正在读取 `trace_pipe` 的进程写完尾部记录。

```sh
[ -z "$DM" ] || kill "$DM" 2>/dev/null || true
[ -z "$TP" ] || kill "$TP" 2>/dev/null || true
printf '%s\n' '-:fx3_cam_ioctl/leave' >> "$K" 2>/dev/null || true
printf '%s\n' '-:fx3_cam_ioctl/enter' >> "$K" 2>/dev/null || true
```

用同 TID 的下一条 `leave` 匹配 `enter`。预期 IFE acquire 条目为 `fd=13 op=0x151 size=32` 或 `size=120`，对应 fd 需要与该轮的 `provider-fd.before` 及 `video-names.txt` 交叉确认。若探针注册报错，保存错误并回收已创建的事件。探针配置尚未在设备上执行。
