## 死亡机制排名

1. **Stage 1 首因是 SoundTrigger HAL 初始化重试卡住 `system_server` 主线程。** 六代进程都报主线程阻塞 69 秒。第六代的 watchdog 栈落在 `DefaultHalFactory.create → ServiceManager.isDeclared`，主线程同时反复打印连接默认 SoundTrigger HIDL 实例。前五代缺少同等栈证据。CamX SIGABRT 是并行故障。Stage 1 整轮退出发生在约 899 秒，与已记录的 900 秒候选看门狗期限吻合。此前 `BatteryService.startShutdownActivity` 属于其他启动。 [六次 watchdog 记录起点](/tmp/opencode/fx3live/logcat-stuck.txt:2745) · [第六代主线程栈](/tmp/opencode/fx3live/logcat-stuck.txt:23069) · [900 秒期限](/home/bruce/kernel_build/fx3_device_analysis/review-battery-20261204/slice-battery-stage2/run0-stock/reserve5-v26-report.json:2539) · [899 秒采样](/tmp/opencode/fx3live/track.csv:51) · [早期关机栈](/home/bruce/kernel_build/fx3_device_analysis/review-e5d9-audio-integration-v8-20261203/slice-combined-v2.21/run2/oplus-shutdown-checkpoint.txt:7)
2. **Stage 2 首选解释是 Android 启动或服务重启失效，伴随显示与 USB 失联。** 约 363 秒时 PID 1 仍处理服务退出和 `UPDATABLE_CRASHING`。这证明当时还有用户态执行。全局内核停顿仍可能发生在最后落盘之后，排序第二。单纯 SMB5/USB 路径失效能解释掉线，但缺少同时解释画面冻结的证据，排序第三。`hb done` 内嵌 kmsg 时间约为 121 秒，外层 `t_ms=362855` 是记录时间。362.805 秒另有独立进度采样。 [PID 1 活动](/home/bruce/kernel_build/fx3_device_analysis/review-battery-20261204/slice-battery-stage2/run1/reserve5-v26-report.json:13) · [服务退出计数](/home/bruce/kernel_build/fx3_device_analysis/review-battery-20261204/slice-battery-stage2/run1/reserve5-v26-report.json:73) · [心跳字段](/home/bruce/kernel_build/fx3_device_analysis/review-battery-20261204/slice-battery-stage2/run1/reserve5-v26-report.json:3562) · [进度采样](/home/bruce/kernel_build/fx3_device_analysis/review-battery-20261204/slice-battery-stage2/run1/reserve5-v26-report.json:3738)

## HOW TO FIX

- **Stage 3 先做可诊断的 Stage 2。** 保持 Image/DTB 哈希 `94c4cc16…` / `8f5378f8…`。`/lib/modules/5.15/modules.load` 保持 Stage 2 顺序，继续排除 `qpnp-smb5-main.ko`，保留末尾 `fx3_battery_bringup.ko` 和现有音频、USB 模块顺序。`/init` 移植 v2.22 的采集过滤和持久记录机制，保留原 init 交接。开跑前对打包后镜像重读校验，确认过滤作用于主环、checkpoint 和头部副本。 [打包读回](/home/bruce/kernel_build/fx3_device_analysis/review-battery-20261204/slice-battery-stage2/logs/packed-readback.log:3) · [v2.22 采集路径](/home/bruce/kernel_build/fx3_device_analysis/review-e5d9-audio-integration-v8-20261203/slice-combined-v2.22/tools/init-v222.c:815)
- **USB 分开验证每一层。** 保留已匹配的 PHY、DWC3、角色切换与 gadget 依赖，以及原有授权 adbd 路径。采样角色、UDC 状态、`sys.usb.config`、`sys.usb.state` 和 `init.svc.adbd`。只有 UDC 存在且外围设备角色已成立时才绑定 ADB FunctionFS。缺 VBUS 或角色通知时，ramdisk 重启 adbd 无法补齐它。备用通道可用已配置的独立网络接口加授权 ADB，先确认其不经过 Find X3 的 USB 链路。 [既有 USB 依赖证据](/home/bruce/kernel_build/fx3_device_analysis/hsphy-dpdm-smb5-20261129/source/input/evidence/smb5-consumer-runtime-20261129.md:41)
- **相机降噪作为单独的 ramdisk 诊断变量。** 如果需要在此镜像抑制风暴，先从同版 vendor rc 核实实际服务名和启动动作，再在该 rc 被 init 解析前覆盖其定义，去除 class、显式 `start` 和 lazy `interface_start` 入口。单加 `disabled` 或开机后 `ctl.stop` 只能覆盖部分路径。若现有 `/init` 无法在解析前建立受控覆盖，保留 provider 并归档其首个 tombstone。暂缓加入 `camera.ko`，直到 ABI、供应者和设备节点要求有实证。SoundTrigger 优先记录实际 HIDL 实例的注册、退出及等待栈，单凭声卡注册成功不足以决定该改哪个 HAL。 [CamX 初始化栈](/tmp/opencode/fx3live/logcat-stuck.txt:146) · [SoundTrigger 等待栈](/tmp/opencode/fx3live/logcat-stuck.txt:23075)
- **预先约定证伪条件。** 如果 Stage 3 再次在相近时间冻结并掉 USB，而同一启动的持久记录证明 SoundTrigger 已成功 attach，且 `system_server` 主线程持续处理消息直到冻结前，则可排除 Stage 1 的 SoundTrigger 阻塞机制复现。若掉线后仍能观察到连续的同一启动心跳和可交互画面，则可排除该时段的全局内核停顿。

## HOW TO CAPTURE LOGS

- **固定 Image 的这轮在 `/init` 读取 `/dev/kmsg` 时过滤。** 按消息类型聚合重复的 `FX3E5BQ dev_open`，保留各进程/域首条及每 10 秒计数，完整保留首个新 errno、SSR/IOMMU、Oops、panic 和 shutdown。消费端过滤保护 reserve，内核 printk 环仍会受到写入压力。若后续允许改内核，在 FastRPC 的 `dev_open` 打印点做同样的限频，保留错误分支。 [重复记录实例](/home/bruce/kernel_build/fx3_device_analysis/review-battery-20261204/slice-battery-stage2/run1/reserve5-v26-log.txt:5736)
- **复用 v2.22 布局，在现有 2 MiB 诊断区内分配。** 79 个 4 KiB durable event 页保存首发事件，其中预留 16 页给分段栈或 tombstone 摘要。64 个 4 KiB checkpoint 页中预留 48 页，每 5 秒保存一帧，覆盖最近 240 秒，余下 16 页保存异常边沿。帧含 boot ID、序号、单调时间、CRC、`system_server` PID/启动时间、SoundTrigger 状态、USB role/UDC/adbd、bootanim/boot_completed 和丢弃计数。另用两个 4 KiB 页交替记录已提交序号。异常首发同步落盘，离线验证断电截尾和旧 boot 隔离。硬停顿时可以恢复此前已刷盘的页。 [现有页布局与记录实现](/home/bruce/kernel_build/fx3_device_analysis/review-e5d9-audio-integration-v8-20261203/slice-combined-v2.22/tools/init-v222.c:81)
- **主机并行保留原始流、传输错误和 USB 枚举。** 以下是获准启动后的采集命令。先用外层 `adb devices -l` 和内层 `adb devices -l` 核对 8T 网络端点及 PEDM00 USB 序列号。`dmesg -w` 需事先验证目标的读取权限和命令支持。 [既有 OTG 命令路径](/tmp/opencode/fx3live/q1.sh:2)

```bash
A=/home/bruce/android-sdk/platform-tools/adb
O=192.168.144.228:5555
B=/data/adb/modules/adb-ndk/system/bin
S=7f95dee9
R=/home/bruce/kernel_build/fx3_device_analysis/review-battery-20261204/stage3-capture
mkdir "$R" || exit 1
"$A" connect "$O"
hop() { "$A" -s "$O" shell -T "su -c '$B/adb -s $S $*'"; }
hop logcat -b all -v epoch >"$R/logcat.txt" 2>"$R/logcat.err" &
hop shell dmesg -w >"$R/kmsg.txt" 2>"$R/kmsg.err" &
for ((i=0; i<200; i++)); do
  date -u +%FT%TZ
  timeout 4 "$A" -s "$O" shell -T "su -c 'lsusb; $B/adb devices -l'"
  sleep 5
done >"$R/otg-usb.txt" 2>&1
```

- **掉线后保持拓扑，连续拍摄屏幕和独立时钟。** 记最后一帧动画、掉线、一次短按电源的反馈、振动及强制恢复时刻。若有透明 USB 记录仪，同步记录 VBUS/电流和链路断开。恢复 stock 后先读取 reserve，逐层检查命令退出码、长度和哈希，再解码 CRC/boot ID。尾部 2 MiB 读法沿用既有范围，先核对本轮诊断布局与分区大小。 [既有尾部读取命令](/tmp/opencode/fx3live/dump-rsv5.sh:3)

```bash
"$A" -s "$O" exec-out \
  "su -c \"$B/adb -s $S exec-out su -c 'dd if=/dev/block/by-name/oplusreserve5 bs=4096 skip=15872 count=512'\"" \
  >"$R/reserve5.tail.bin" 2>"$R/reserve5.err"
test "$(stat -c %s "$R/reserve5.tail.bin")" -eq 2097152 &&
  sha256sum "$R/reserve5.tail.bin" >"$R/reserve5.tail.sha256"
```

采集区分配、相机关停和备用 ADB 路径均为待验证设计。本次只读复核未执行这些命令或设备操作。

