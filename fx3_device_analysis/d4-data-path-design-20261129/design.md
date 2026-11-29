# D4：枚举成功后的最小 USB 数据路径验证设计

**性质：纯静态设计。没有连接设备、执行 ADB/fastboot、访问 `/dev`、启动 host 枚举或执行数据传输。** 这是后续获授权实测的操作方案，不是 D4 已通过的证据。

## 结论

先沿用 D3 的单一 `acm.usb0` gadget 做一轮很小的 ACM 双向往返：host 通过 `/dev/ttyACM*` 发一条短 ASCII 请求；5.15 init 经 `/dev/ttyGS0` 读到请求并回 ACK；host 校验 ACK。设备端数据 API 是 TTY 的 `openat/read/write/close`，不是 configfs 回调。

FunctionFS 是另一条独立备选路径：ep0 只负责注册 descriptors/strings 和后续 control/setup 事件；真正的 bulk 数据走 FunctionFS endpoint 文件（例：`/dev/usb-ffs/d4/ep1`、`ep2`）。首次 D4 建议不要把 ACM 与 FFS 放在同一轮 gadget 中。

## 阶段边界和前提

- D2 已证实：本次记录的镜像中 `a600000.ssusb`/DWC3 probe、PHY init、GDSC vote 和 `/sys/class/udc/a600000.dwc3` 注册通过。D2 镜像删除了 `ssusb` 的 `iommus`，并记录 `dwc3 msm iommu domain not available`；所以该成功是绕过 apps-SMMU 的路径，不能证明 translated DMA/SMMU 安全。
- D2 没有 gadget 枚举或 endpoint 数据传输。D3 仍是 configfs + ACM 绑定及 host 轮询阶段；只有同一次 5.15 窗口内 host 实际看到设备，才进入本设计的数据往返步骤。
- 所给内核配置含 `CONFIG_USB_CONFIGFS=y`、`CONFIG_USB_F_ACM=y`、`CONFIG_USB_F_FS=y`、`CONFIG_USB_LIBCOMPOSITE=y`，均内建。D4 不要求增加内核模块或改 PHY。
- 传输阶段假设 host 可用 USB 线连接 gadget。若这条线同时承载 ADB，切换到 gadget 可能导致 ADB 断开；host 侧监测/接收必须独立于该 ADB 会话。

## 1. Host 如何判定枚举

先在 host 上启动内核日志观察，再让 D3 完成 gadget bind：

```sh
dmesg -w
```

枚举后采集：

```sh
lsusb -nn
lsusb -t
lsusb -v -d VID:PID
```

用实际 D3 的 VID:PID、序列号和物理拓扑识别目标，不能只按动态设备节点编号认设备。

### ACM 判据

1. `dmesg` 出现新 USB device、读到设备描述符并完成 configuration；日志中没有反复 disconnect/reset 或 descriptor/configuration 错误。
2. `lsusb -nn` 中目标 VID:PID 存在；`lsusb -v` 显示 CDC ACM 控制接口及 CDC 数据接口（典型 interface class `02` 与 `0a`）。
3. Host 的 `cdc_acm` 驱动绑定后，udev/devtmpfs 通常创建 `/dev/ttyACM<N>`。这个节点是 host 驱动绑定的附加判据，不是枚举本身的必要条件：若 `lsusb` 已看到设备但节点缺失，应记录为“枚举成功、ACM host 驱动/节点未就绪”，不能把它写成链路未枚举。
4. 实际字节往返必须使用已确认属于该 VID/PID/序列号的端口。`ttyACM0` 会因插拔、其他串口设备和 host 分配顺序变化；有 udev 时优先用 `/dev/serial/by-id/`，否则每轮按 sysfs/udev 属性和设备拓扑重新匹配。

若 D3 用的是本树 `d3_gadget_helpers.c`，其暂定 VID/PID 是 `1d6b:0104`；验收记录应以最终打包镜像中的 gadget 描述符为准。

### FunctionFS 判据

1. `dmesg`/`lsusb -nn` 显示新设备；`lsusb -v -d VID:PID` 能读取与 FFS helper 提供的 interface、配置和 endpoint 描述符相符的 descriptor，并且配置已被 host 选择。
2. FunctionFS 通常是自定义/厂商类 interface，不会自动创建 `/dev/ttyACM*`。因此“没有 ttyACM 节点”对 FFS 不是失败。Host 应用须按接口 class/subclass/protocol 和 VID/PID 找到该接口，再用 libusb 或同等 USB host API claim interface 并按描述符 endpoint 地址发起 bulk transfer。
3. `lsusb` 只证明 host 看到了设备/描述符；即使配置成功，也不证明 bulk 数据已经通过。仍须做下文的 OUT→设备读、设备写→IN 双向字节校验。

## 2. 设备端最小读写路径

### ACM：通过 gadget TTY

`acm.usb0` 的 FunctionFS/configfs 对象只负责创建/绑定 ACM function。ACM function 通过 gserial 分配一个端口并注册 `ttyGS*`；当前通常是 `/dev/ttyGS0`，但若有其他 gadget serial function 占用端口，编号可以不同。源码中 ACM 激活时调用 `gserial_connect()`；gserial 注册 TTY class device，供 devtmpfs 或用户态设备管理器建立节点。

建议单行小协议（均用 ASCII，不发大块或二进制负载）：

1. D4 helper 在 gadget 绑定后用 `openat(AT_FDCWD, "/dev/ttyGS0", O_RDWR | O_NONBLOCK, 0)` 打开设备端 TTY；若路径尚未创建，有限次数检查后失败退出，不无限等待。
2. Host 打开匹配的 `/dev/ttyACM<N>`，设置 raw/no-echo/no-software-flow-control（例如 host 端 `stty -F <port> raw -echo -ixon -ixoff 115200`），发送 `D4-HOST:<nonce>\n`。
3. 设备端重复 `read(fd, buf, remaining)`，累积到换行，验证内容/nonce；遇到 `-EAGAIN` 或 `-EINTR` 时短暂休眠后重试，并使用固定总期限。
4. 设备端 `write(fd, "D4-ACK:<nonce>\n", len)`，处理部分写，直到完整写出或超时/错误。换行可能受 TTY 输出处理转换成 CRLF；host 比较时允许尾部 `\r`，但 ACK token/nonce 必须匹配。
5. Host 在有限期限内读到并校验 ACK。若 TTY echo 产生请求回显，host 丢弃不匹配 ACK 的行；不把回显当作设备应答。
6. 关闭 fd，保存设备侧收到请求/发送 ACK 的长度和返回值，以及 host 收到 ACK 的原始字节。

这样可避免依赖设备侧 ioctl/termios 布局，且只需要现有的 `openat`、`read`、`write`、`close` syscall wrapper；行协议兼容默认 canonical TTY，host 侧仍建议 raw 模式并解析回显/CRLF。若改成无换行二进制协议，则设备端必须额外通过 `ioctl(TCGETS/TCSETS)` 配 raw termios，不能假设默认 TTY 是 raw。

**TTY 不可用时的分层判断：** `ttyGS0` 节点不存在可能是 devtmpfs/设备节点创建问题，不能单独证明 ACM 未枚举；节点存在但 open/read/write 报错则记录 syscall 原始负返回值。ACM port number 和 host tty 编号都要作为动态值处理。

### FunctionFS：ep0 管理，epN 传数据

设备端 mount 实例示例：`mount -t functionfs d4 /dev/usb-ffs/d4`。一个单独且持续存活的 FFS helper 执行：

1. `openat(..., "/dev/usb-ffs/d4/ep0", O_RDWR, 0)`。
2. `write(ep0, descriptors_blob, descriptors_len)`，随后 `write(ep0, strings_blob, strings_len)`。两次完整写入并通过内核格式校验后，实例才转为 ACTIVE，endpoint 文件才会创建；D3 的 configfs gadget 应在该 helper 完成注册后再绑定 UDC。
3. 按其 descriptors 中端点的声明顺序打开数据 endpoint。可把第一个 endpoint 声明为 bulk OUT、第二个声明为 bulk IN，则通常分别对应 `ep1`、`ep2`。`epN` 是 FunctionFS 为声明顺序创建的逻辑文件名，不保证 N 等于 USB `bEndpointAddress` 的 endpoint number；host 侧必须按实际 descriptor 地址操作。若使用 `FUNCTIONFS_VIRTUAL_ADDR`，命名规则会变成地址式 `epXX`，须相应调整路径。
4. gadget 枚举后设备端 `openat(..., "/dev/usb-ffs/d4/ep1", O_RDWR | O_NONBLOCK, 0)`、`openat(..., "/dev/usb-ffs/d4/ep2", O_RDWR | O_NONBLOCK, 0)`。host 对描述符里的 OUT 地址发短 nonce；设备 `read(ep1, ...)` 完整接收后，对 IN endpoint 的文件 `write(ep2, ack, len)`；host 从对应 IN 地址读并比对 ACK。
5. 每次 read/write 都处理 partial result、`-EAGAIN`、`-EINTR` 和固定 deadline；完成后关闭 endpoint fd。`ep0` 不是 bulk 数据口，不能拿它代替 `ep1/ep2`；ep0 setup event 处理只用于 FunctionFS 控制请求。

FunctionFS 的 descriptor/string 写入不是 D4 传输判据。测试的关键是已枚举后 host 的 bulk OUT/IN 与设备 `epN` 文件构成一轮双向字节往返。

## 3. Freestanding init syscall 设计

现有 init 使用 AArch64 `svc #0` wrapper，直接返回 Linux syscall 原始结果（成功为非负，失败为 `-errno`），并已有 `SYS_openat=56`、`close=57`、`read=63`、`write=64`、`nanosleep=101`。不需要 libc、stdio、pthread 或动态链接器。

推荐新增窄小的 `d4_transfer_once()` helper，而非在 init 主流程里做无限阻塞：

```text
fd = sc4(SYS_openat, AT_FDCWD, path, O_RDWR|O_NONBLOCK, 0)
if fd < 0: log OPEN_FAIL(path, fd); return FAIL

deadline = 固定重试预算，例如 100 次 × 100 ms
while 未收满请求且预算未耗尽:
    n = sc3(SYS_read, fd, buf+used, cap-used)
    if n > 0: used += n
    else if n == -EAGAIN 或 -EINTR: nanosleep(0, 100000000)
    else: log READ_FAIL(fd, n); FAIL

while ack 尚未完整写出且预算未耗尽:
    n = sc3(SYS_write, fd, ack+sent, ack_len-sent)
    if n > 0: sent += n
    else if n == -EAGAIN 或 -EINTR: nanosleep(0, 100000000)
    else: log WRITE_FAIL(fd, n); FAIL

sc3(SYS_close, fd, 0, 0)
log RX_len、TX_len、token match、超时/错误；成功才输出 D4_PASS
```

代码必须使用已有 `sc3/sc4` 参数顺序；`openat` 的 dirfd 是 `AT_FDCWD=-100`。`nanosleep` 传 `struct timespec { long sec; long nsec; }`。若需避免 100 次重试被多次操作重复消耗，给每个方向一个绝对预算/共享剩余预算。每次记录路径、syscall 名、原始 rc、字节数和阶段；不能只记录“函数返回成功”。不要在 syscall 失败时把负 errno 当 libc `errno` 处理。

ACM 路径使用 `/dev/ttyGS0`；FFS 路径使用 `/dev/usb-ffs/d4/epN`。启动 helper 前检查目标节点/挂载状态。任何路径不匹配、节点缺失或 FFS ep files 未创建均在数据阶段前失败，不能以此下结论说 USB 电气链路坏。

## 4. 通过与失败判据

将结论拆成三个层次，避免用枚举替代传输证据：

| 层次 | PASS | FAIL/未通过 |
|---|---|---|
| Host 枚举 | host `dmesg` + `lsusb` 找到目标 VID/PID，描述符和配置符合该 gadget；ACM 还确认 CDC ACM interface/驱动绑定，FFS 确认自定义 interface 与 endpoints | 超时仍无设备；descriptor/configuration 错误；反复 disconnect/reset；ACM 未绑定 cdc_acm 或节点未创建时单独记为枚举后的 ACM host 配置失败 |
| 设备收到 host 字节 | Host 实际发出指定 nonce；设备 `read` 累积到完整请求、长度和内容校验一致 | read 超时、-EIO/-ESHUTDOWN/-ENODEV 等错误、内容/长度不符；不允许把“host write 返回成功”当作设备收到 |
| Host 收到设备字节 | 设备 `write` 完整 ACK；host 在 deadline 内读到匹配 nonce 的完整 ACK；FFS bulk API 无 `PIPE`/STALL、`TIMEOUT`、`NO_DEVICE` 等错误 | 设备写失败/部分写到期；host 收不到/内容不符；bulk API 返回 stall/timeout/disconnect；设备日志出现相关 endpoint/UDC 错误 |

**整轮 D4 PASS** 要求三个层次都通过，并且 host 和设备都保留原始字节/长度/时间戳；无 stall、无 timeout、无传输期间的 UDC detach/reset 或控制器错误。仅 `lsusb` 出现是“枚举 PASS、数据路径未验证”；仅设备 `write()` 返回正长度也不够，必须有 host 收到 ACK 的证据。失败应保留日志与原始返回码，不进入吞吐/PHY 调参。

## 5. 风险与结束清理

- **ADB 断开：** gadget 绑定/枚举会改变同一 USB 物理连接上的 USB function。若 ADB 正走这条线，ADB 丢失是预期风险，不可把它误判成 5.15 死机；host 的日志/传输 helper须独立运行并保存记录。
- **ACM 端口漂移：** host `/dev/ttyACM<N>` 和设备 `/dev/ttyGS<N>` 都不是跨启动稳定标识。按序列号、接口和 USB 拓扑动态确认；不可把 ttyGS0 或 ttyACM0 永久写死为唯一设备身份。
- **FFS reader 冲突：** 每个 FunctionFS mount/name 只允许一个管理 helper 持有 ep0/endpoint；不要同时启动另一个 FFS reader、adbd/MTP 或复用相同 mount。两套进程争用 ep0 会破坏 descriptors/setup 生命周期，多个 reader 争用 endpoint 会造成读走、丢失或交错字节。
- **kexec 前控制器未收尾：** 结束传输后先停止 host I/O，设备侧关闭 TTY/endpoint fd，并将 configfs gadget 的 `UDC` 正常 unbind（写 `none`），停止 FFS helper并卸载实例。此操作只解除 gadget bind，不等同于 UDC platform driver 注销；不能假设 kexec 会调用 driver remove/shutdown 或自动释放 DWC3。若该窗口后必须 kexec，应将是否能安全停止/重置控制器作为单独 gate，保存现场，不以 D4 PASS 推导 kexec 清理已通过。
- **D2 的 DMA 边界：** D2 的 UDC 成功运行在删除 `iommus` 的 bypass 变体上；小包传输成功只能证明该特定镜像/配置下的软件数据通路有往返，不能证明启用 apps-SMMU 后也正确，更不能推导 DMA 隔离属性。
- **TTY/FunctionFS 模式差异：** ACM line discipline 可能做 canonical/echo/CRLF 处理；使用带换行的短 token 并在 host 解析回显/CRLF。FFS `epN` 是 raw endpoint 字节流，host 地址必须从 descriptors 读取。不要混用两种协议的判据。

## 6. D4 明确不做

- 不做大流量、持续流、吞吐/延迟 benchmark，不把枚举速度或当前 `current_speed` 当 SS 实际链路训练证明。
- 不强制 USB 速度、不测 SS 速率、不写/改 PHY、GDSC、clock、reset、DWC3 role、IOMMU、extcon、role-switch、UDC `soft_connect` 或寄存器。
- 不同时绑定 ACM、FFS、ADB、MTP、RNDIS 或 mass-storage；一轮仅一个最小 function。
- 不增加用户态 FFS 竞争 reader，不将 FFS ep0 当数据端点，不以 host `lsusb` 或设备端 `write()` 单方成功宣称双向传输成功。
- 不把一次 D4 数据往返扩展成 kexec/恢复链路验收，也不宣称 apps-SMMU/DMA 安全已验证。

## 200 字内总结

首选单 ACM 小包往返：host 在 `/dev/ttyACM<N>` 发 nonce，5.15 init 用 `/dev/ttyGS0` 读入并回 ACK；host 收到匹配 ACK 才算双向通过。FFS 则由 ep0 注册描述符、ep1/ep2 承载 bulk OUT/IN。最大风险是 gadget 切换使 USB ADB 断开，以及 kexec 前 UDC 未安全收尾。
