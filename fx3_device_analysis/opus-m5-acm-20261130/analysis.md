# M5 ACM 无数据根因分析（Opus 研究子代理）

日期：2026-11-30
性质：只读源码/日志/二进制反汇编；**未做任何设备操作**（无 adb/fastboot/su/刷写/启动），未 git 提交。
唯一写入：本文件。

标签约定：**CONFIRMED** = 有日志时间戳/源码/反汇编直接证据；**HYPOTHESIS** = 推理，证据支持但未实测；**UNKNOWN** = 证据不足。

源码根目录记为 `K=/home/bruce/kernel_build/oneplus11_a16/kernel_platform/msm-kernel`。

---

## 0. 一句话结论

**M5 的 “rx=0” 不是 host、DWC3 或 SMMU 的问题，而是设备端 echo 子进程在 USB 配置完成前约 0.5 s 就已经退出了（CONFIRMED）。** 原因是 `M5_SYS_poll` 被定义为 `7`：这是 x86_64 的 `poll` 号，而在 arm64 上 7 是 `fsetxattr`，arm64 根本没有 `poll` 系统调用，只有 `ppoll`（73）。所以每次 “poll” 都立即返回负值，`continue` 120 次，大约 100 µs 就跑完整个循环。子进程退出后 ttyGS0 被最后一次 close，于是 `gserial_connect()` 看到 `port.count==0`，**根本不会向 ep1out 排队 OUT 请求**。主机的 bulk OUT 因此一直被 NAK：tty `write()` 照常返回（只是提交了 URB），pyusb `dev.write` 在 5 s 超时后报 110。`faults=0` 也说明不了什么，因为 bulk 数据阶段从来没有发起过 DMA。

`no_smmu_fault layer=host_or_tty` 这个 verdict 本身有误导性：它的前提是 “child 运行了 120 s”，但这个前提不成立。

---

## 1. 关键证据链

### 1.1 时间戳：child 在 USB CONFIGURED 之前就退出了（CONFIRMED）

两次运行（同一镜像 SHA256 `0ef39b14…a2a5`）的 ffs-capture.bin（kmsg，同一内核时钟）：

| 事件 | acm120 | acm121 |
|---|---|---|
| `ACM-ECHO child=start` | 19.574759 | 19.565653 |
| `child=termios rc=0` | 19.574840 | 19.565758 |
| **`child=exit rx=0 tx=0 errors=0`** | **19.574941**（termios 后约 0.1 ms） | **19.565857**（约 0.1 ms） |
| `android_work: USB_STATE=CONNECTED` | 19.908702 | 19.895454 |
| `android_work: USB_STATE=CONFIGURED` | 20.075314 | 20.066277 |
| parent `bytes=0 wait_s=5…120` | 24.57 … 139.6 | 24.57 … 139.6 |

来源：`strings ffs-capture.bin`，[acm120 capture](/home/bruce/kernel_build/fx3_device_analysis/exp-boot1/device-logs/usbfix-msm-dwc3-m5-acm120-20261130/ffs-capture.bin)，[acm121 capture](/home/bruce/kernel_build/fx3_device_analysis/exp-boot1/device-logs/usbfix-msm-dwc3-m5-acm121-20261130/ffs-capture.bin)。早先的 30 s 版本（`m5-acm`、`m5-acm3`）在 test.log 里也是 `child=termios` 之后紧接着出现 `child=exit`，同一缺陷（CONFIRMED，见 [m5-acm3 test.log:277-279](/home/bruce/kernel_build/fx3_device_analysis/exp-boot1/device-logs/usbfix-msm-dwc3-m5-acm3-20261130/test.log:277)）。

所以 “child 运行 120 s” 这个前提**不成立**：120 s 窗口里只有 parent 在睡眠打点，parent 打印的 `bytes=0` 是 child 退出后共享内存里冻结的值。

### 1.2 源码与二进制：poll 号错误（CONFIRMED）

- [m5_acm_helpers.c:21](/home/bruce/kernel_build/fx3_device_analysis/m5-acm-20261130/builder/m5_acm_helpers.c:21)：`#define M5_SYS_poll 7`；镜像内源码见 [init_kexecfull.c:723](/home/bruce/kernel_build/fx3_device_analysis/m5-acm-20261130/m5_acm120/init_kexecfull.c:723)。
- [K/include/uapi/asm-generic/unistd.h:51](/home/bruce/kernel_build/oneplus11_a16/kernel_platform/msm-kernel/include/uapi/asm-generic/unistd.h:51)：`#define __NR_fsetxattr 7`；`:230` `#define __NR_ppoll 73`；arm64 没有 `__NR_poll`。
- 循环 [m5_acm_helpers.c:334-341](/home/bruce/kernel_build/fx3_device_analysis/m5-acm-20261130/builder/m5_acm_helpers.c:334)：`rc=sc4(M5_SYS_poll,&pfd,1,1000,0); if(rc<=0) continue;`。负返回值**不计入 errors**，所以显示 `errors=0`。
- 反汇编 `init_kexecfull`（sha256 `661eeea5…4a14a`，`llvm-objdump -d`）：
  ```
  2214ec: mov w1,#1 ; 2214f0: mov w2,#1000 ; 2214f4: mov x3,xzr
  2214f8: mov w8,#7 ; 2214fc: svc #0
  221500: cmp x0,#1 ; 221504: b.lt 0x2214d8   ; 回到 add w14,#1 / cmp w14,#120
  ```
  也就是 `fsetxattr(fd=(int)&pfd, name=1, value=1000, size=0)`，返回 -EBADF/-EFAULT（<1），循环 120 次后直接退出（CONFIRMED）。
- [audit_m5.py:250](/home/bruce/kernel_build/fx3_device_analysis/m5-acm-20261130/builder/audit_m5.py:250) 只检查源码里有没有 `M5_SYS_poll` 和 `,1,1000,0` 字串，不核对 arm64 的调用号，所以审计放行了这个缺陷。

### 1.3 child 退出后 ttyGS0 的内核状态（CONFIRMED，源码）

1. parent 在 fork 之后立刻 `close(fd)`（[m5_acm_helpers.c:418](/home/bruce/kernel_build/fx3_device_analysis/m5-acm-20261130/builder/m5_acm_helpers.c:418)），child `exit_group` 时关掉最后一个引用，触发 `gs_close`。
2. `gs_close`（[K/drivers/usb/gadget/function/u_serial.c:676-725](/home/bruce/kernel_build/oneplus11_a16/kernel_platform/msm-kernel/drivers/usb/gadget/function/u_serial.c:676)）：此时 `port_usb==NULL`（还没 set_alt），所以 `kfifo_free`（:718-719），`port.count=0`、`port.tty=NULL`（:724-725）。
3. 约 0.5 s 后主机 SET_CONFIGURATION，`acm_set_alt`（[K/drivers/usb/gadget/function/f_acm.c:423-466](/home/bruce/kernel_build/oneplus11_a16/kernel_platform/msm-kernel/drivers/usb/gadget/function/f_acm.c:423)）调用 `gserial_connect`（:461）。
4. `gserial_connect`（[u_serial.c:1302-1356](/home/bruce/kernel_build/oneplus11_a16/kernel_platform/msm-kernel/drivers/usb/gadget/function/u_serial.c:1302)）：先 `usb_ep_enable(in/out)`（:1321-1328，端点**已使能**），然后 `if (port->port.count)`（:1347）为假，**不调用 `gs_start_io`**，只调用 `gser->disconnect`（:1353-1354，通知 DCD/DSR=0）。
5. 即使后来有人调用 `gs_start_rx`，它也会在 `tty==NULL` 时 break（[u_serial.c:315-318](/home/bruce/kernel_build/oneplus11_a16/kernel_platform/msm-kernel/drivers/usb/gadget/function/u_serial.c:315)）。

结论：ep1out 已使能，但 0 个 usb_request、0 个 TRB。DWC3 对主机的 bulk OUT 一律 NAK，也不会产生任何 bulk DMA。

### 1.4 主机侧现象与上述机制完全吻合（CONFIRMED）

- tty 路径：`acm_tty_write` 把数据 memcpy 进 wb，`usb_submit_urb` 之后**立即返回 count**（[K/drivers/usb/class/cdc-acm.c:807-858](/home/bruce/kernel_build/oneplus11_a16/kernel_platform/msm-kernel/drivers/usb/class/cdc-acm.c:807)，:850/:858；`acm_start_wb` :228-239）。bulk URB 没有超时，被 NAK 时会无限挂起。**所以 write 返回成功并不能证明数据离开了主机控制器。**主机读 35 s 没有数据，是因为设备端没人写。
- pyusb 路径（[/tmp/m5-pyusb.json](/tmp/m5-pyusb.json)）：`line_state: true`，说明 SET_CONTROL_LINE_STATE 和 SET_LINE_CODING（7 字节 OUT 数据阶段）都经 EP0 成功了。随后报错 `[Errno 110] Operation timed out`，此时 `elapsed_s - found_after_s = 49.052 - 44.046 = 5.006 s`，正好等于 `dev.write(..., timeout=5000)`。读循环里的 `USBTimeoutError` 会被 `continue` 吞掉，不会进入外层 errors（[acm_probe_pyusb.py:97](/home/bruce/kernel_build/fx3_device_analysis/m5-acm-20261130/acm_probe_pyusb.py:97) 写、:107 读超时被吞）。所以 **110 来自 bulk OUT 写超时，也就是设备 NAK**（CONFIRMED）。
- 所谓 pyusb 的 if1 claim 不可靠，其实不是 claim 的问题：detach if0 时，cdc_acm 的 `acm_disconnect` 会顺带 `usb_driver_release_interface` 释放 if1（[cdc-acm.c:1603-1605](/home/bruce/kernel_build/oneplus11_a16/kernel_platform/msm-kernel/drivers/usb/class/cdc-acm.c:1603)），之后 claim if1 是成功的（没有 claim 报错）。真正失败的是数据阶段。
- `set_configuration: Resource busy`：usbfs 的 `proc_setconfig` 在任何接口被内核驱动 claim 时返回 -EBUSY（[K/drivers/usb/core/devio.c:1547-1561](/home/bruce/kernel_build/oneplus11_a16/kernel_platform/msm-kernel/drivers/usb/core/devio.c:1547)）。这是预期行为，而且设备已经处于 config 1，根本不需要再 set_configuration。

### 1.5 SMMU/DMA：faults=0 不能作为证据，但 EP0 DMA 正常（CONFIRMED / HYPOTHESIS）

- 这次运行里 bulk OUT/IN 一次 DMA 都没有发生（见 1.3），所以 `fault_delta=0` **既不证明也不否定** bulk DMA 正常（CONFIRMED）。
- EP0 是通过 DMA 工作的：`dwc->ep0_trb` 和 `dep->trb_pool` 由 `dma_alloc_coherent(dwc->sysdev, …)` 分配（[K/drivers/usb/dwc3/gadget.c:4516](/home/bruce/kernel_build/oneplus11_a16/kernel_platform/msm-kernel/drivers/usb/dwc3/gadget.c:4516)、:503），setup 包用 `ep0_trb_addr` 做 DMA（[K/drivers/usb/dwc3/ep0.c:285](/home/bruce/kernel_build/oneplus11_a16/kernel_platform/msm-kernel/drivers/usb/dwc3/ep0.c:285)），数据阶段用 `bounce_addr`（:991/1017/1042）。在 SMMU 已 bound 的前提下，主机完成了枚举、取描述符、SET_CONFIGURATION，pyusb 的 SET_LINE_CODING 7 字节 OUT 也成功了，说明 **USB 控制器在当前 SMR/S2CR 状态下的 DMA 读写在 coherent 内存上是工作的**（CONFIRMED，EP0 范围内）。
- bulk 请求走 `usb_gadget_map_request_by_dev(dwc->sysdev, …)` 流式映射（[gadget.c:1583](/home/bruce/kernel_build/oneplus11_a16/kernel_platform/msm-kernel/drivers/usb/dwc3/gadget.c:1583)），`sysdev` 是父设备 `a600000.ssusb`（[K/drivers/usb/dwc3/core.c:1397-1402](/home/bruce/kernel_build/oneplus11_a16/kernel_platform/msm-kernel/drivers/usb/dwc3/core.c:1397)），和 EP0 是同一个 DMA 设备、同一个 SID 和 domain。所以 bulk DMA 出问题的先验概率低（HYPOTHESIS）。S1 记录 reset 时 sCR0 的 USFCFG=0（unmatched stream 走 bypass），即使 SMR[0] VALID 被 `arm_smmu_test_smr_masks` 清掉，USB SID 也会落到 bypass，这和 EP0 正常的现象一致（HYPOTHESIS）。

---

## 2. 问题 1：失败层排序

| 排名 | 层 | 判定 | 理由 / 证据 |
|---|---|---|---|
| **1** | **设备用户态 ttyGS0 消费者（echo child 生命周期，属于 “ttyGS0 line discipline/tty 打开状态” 这一层）** | **CONFIRMED 根因** | child 在 CONFIGURED 前 0.5 s 退出（1.1）；`M5_SYS_poll=7` 实际调用的是 fsetxattr（1.2）。 |
| 2 | 设备 f_acm/u_serial 激活（acm_set_alt → gserial_connect → gs_start_io） | **CONFIRMED，但只是第 1 名的后果，不是独立故障** | [u_serial.c:1347-1355](/home/bruce/kernel_build/oneplus11_a16/kernel_platform/msm-kernel/drivers/usb/gadget/function/u_serial.c:1347)：count==0 时不排队 RX/TX。DTR 在设备侧**不参与门控**：[f_acm.c:390-394](/home/bruce/kernel_build/oneplus11_a16/kernel_platform/msm-kernel/drivers/usb/gadget/function/f_acm.c:390) 的 FIXME 写明只保存 `port_handshake_bits`，不阻止数据流。 |
| 3 | DWC3 ep1out/ep1in enable | 低概率，**UNKNOWN（未观测）** | `usb_ep_enable` 在 count 判断之前就执行了（u_serial.c:1321-1328），没有失败日志。但 DALEPENA 没读过。 |
| 4 | DWC3 DMA / SMMU SMR0 | 低概率，**本次运行未被检验** | 没有发生过 bulk DMA（1.5）；EP0 DMA 正常（CONFIRMED）；同一个 sysdev/SID（HYPOTHESIS：bulk 也正常）。 |
| 5 | 主机 cdc_acm URB/tty | 最低，**主机侧无故障（CONFIRMED）** | write 返回只是 URB 提交成功（cdc-acm.c:850-858）；pyusb 写超时正好 5.0 s，指向设备 NAK；而且无论主机怎么配置，设备 tty 已经关闭，数据都进不去。 |

---

## 3. 问题 2：主机 write 返回但设备未收到

### 3.1 能解释现象的 URB/端点状态

- **状态 A（本次的实际情况，CONFIRMED）**：设备 ep1out 已使能，但没有 TRB/请求。主机控制器对 bulk OUT 每个微帧重试，设备持续 NAK，URB 保持 in-flight 状态（无超时）。tty `write` 返回 13；cdc_acm 有 `ACM_NW` 个 wb 被占用，`chars_in_buffer` 会报告 >0（[cdc-acm.c:871-883](/home/bruce/kernel_build/oneplus11_a16/kernel_platform/msm-kernel/drivers/usb/class/cdc-acm.c:871)），`tcdrain()` 会永久阻塞。
- 状态 B（假想）：ep1out 没有使能（DALEPENA 对应位为 0）。在 HS 下，DWC3 对未使能端点的处理同样表现为无响应或 NAK，主机现象与 A 相同，必须靠设备侧寄存器来区分。
- 状态 C（假想）：URB 完成（usbmon 能看到 `Bo C 0`），但设备 rx=0。说明 DWC3 已经 ACK 并且 DMA 写入了内存，问题在设备侧 DMA 目的地址（SMMU/IOVA/一致性）或 u_serial 的 rx push。
- 状态 D（假想）：URB 以 `-EPIPE` 完成（STALL）。主机 dmesg 会出现 `acm_write_bulk - nonzero urb status: -32`。

### 3.2 主机是否必须发送 SET_CONTROL_LINE_STATE / SET_LINE_CODING

- **不必须（CONFIRMED，源码）**。设备 f_acm 只保存 line coding 和 handshake bits（[f_acm.c:361、384-394](/home/bruce/kernel_build/oneplus11_a16/kernel_platform/msm-kernel/drivers/usb/gadget/function/f_acm.c:384)），u_serial 的数据流不检查 DTR。
- 主机 cdc_acm 本来也会自动发送这两个请求：`acm_probe` 里有 `acm_set_line`（[cdc-acm.c:1495](/home/bruce/kernel_build/oneplus11_a16/kernel_platform/msm-kernel/drivers/usb/class/cdc-acm.c:1495)）；open 时 `acm_port_activate` 会提交 ctrl/read URB 并调用 `acm_tty_set_termios`（:685-721）；tty_port 会通过 `acm_port_dtr_rts` 拉高 DTR/RTS（:665-683）；tcsetattr 在 line coding 变化时会再发一次（:1071-1106）。
- 主机侧需要注意的一点（HYPOTHESIS，影响修复之后的运行）：设备的 `acm_connect/disconnect` 会通过中断端点通知 DCD/DSR（[f_acm.c:577-591](/home/bruce/kernel_build/oneplus11_a16/kernel_platform/msm-kernel/drivers/usb/gadget/function/f_acm.c:577)）。如果主机 tty 没设 CLOCAL，DCD 下降沿会触发 `tty_port_tty_hangup`（[cdc-acm.c:314-318](/home/bruce/kernel_build/oneplus11_a16/kernel_platform/msm-kernel/drivers/usb/class/cdc-acm.c:314)）。acm_probe.py 已经设置 CLOCAL 并以 O_NONBLOCK 打开，所以没问题，保持现状即可。

### 3.3 pyusb Resource busy 的正确做法

1. 先 `cfg = dev.get_active_configuration()`。如果 `bConfigurationValue == 1` 就**不要调用** `set_configuration()`（EBUSY 的来源见 devio.c:1547-1561）。
2. 对 if0 和 if1 都调用 `is_kernel_driver_active` / `detach_kernel_driver`。detach if0 之后 if1 通常已被 cdc_acm 释放，但仍应检查一遍。
3. `claim_interface(0)` 和 `claim_interface(1)`。
4. 可选：先 `dev.read(ep_in, 512, timeout=…)` 读 greeting（修复之后），再 `dev.write`。`dev.write` 超时（110）就等同于设备 NAK 的判据。
5. 结束时调用 `usb.util.release_interface` 和 `dev.attach_kernel_driver(0)`，把 ttyACM0 恢复回来。

现有 probe 已经基本做到了 2-3，**本次 pyusb 失败不是 claim 造成的**（CONFIRMED，见 1.4）。

### 3.4 tty 路径是否真的把数据写了出去

URB 已经提交，但从未完成（HYPOTHESIS，强推论：在状态 A 下必然如此；可以用 usbmon 或 TIOCOUTQ 直接证实，见 4.3）。

---

## 4. 问题 3：评审 M5b（greeting + DWC3 regdump + handoff-SMR）

M5b 目录 `/home/bruce/kernel_build/fx3_device_analysis/m5b-20261130/` **尚不存在**，以下评审基于计划描述（UNKNOWN：M5b 的实际实现）。

### 4.1 致命问题：如果 M5b 沿用当前的 child 代码，greeting 也一定会丢

- greeting 如果在 CONFIGURED 之前写入：`gs_write` 只把数据 `kfifo_in` 进缓冲，因为 `port_usb==NULL` 不会 start_tx，然后**照样返回 count**（[u_serial.c:735-748](/home/bruce/kernel_build/oneplus11_a16/kernel_platform/msm-kernel/drivers/usb/gadget/function/u_serial.c:735)）。所以设备侧的 `tx` 计数会**虚报成功**。
- child 随后因为 poll 缺陷在约 100 µs 内退出，`gs_close` 在 `gser==NULL` 分支走 `kfifo_free`（u_serial.c:718-719），greeting 被丢弃（CONFIRMED，由源码推出）。
- 后果：M5b 会观察到 “greeting 也到不了主机”，容易被误判为 ep1in/DMA/SMMU 读路径故障。**M5b 必须先修复 poll（改为 ppoll 73），否则 greeting 实验的结论不可信。**
- 另外，greeting 必须在 `/sys/class/udc/a600000.dwc3/state` 变为 `configured` **之后**再写，并且 tty 要一直保持打开。否则即使 poll 修好了，greeting 也只是在 kfifo 里等待 `gs_start_io`（这种情况下仍然能发出去，但时序难以解释）。

### 4.2 缺少的关键观测（按价值排序）

| # | 观测 | 位置/方法 | 一锤定音的判据 |
|---|---|---|---|
| **O1** | **child 生命周期**：每次 ppoll 的 rc/revents（前 5 次 + 直方图）、`child=exit` 时距 child=start 的单调时钟秒数、负 rc 计入 errors 并记录第一个 rc | init 内 klog | `child=exit elapsed_s≈120`，否则后面所有结论作废。**这一条就能锤死本次的问题。** |
| O2 | UDC 状态 | `/sys/class/udc/a600000.dwc3/state`、`current_speed`，在窗口开始、5 s、结束时各读一次 | 应为 `configured` / `high-speed`（Bus 005 是 USB2） |
| **O3** | **gadget/dwc3 tracepoints** | 挂载 tracefs（`CONFIG_TRACING=y`、`CONFIG_FTRACE=y` 已确认，见 [kernel-ikconfig.txt](/home/bruce/kernel_build/fx3_device_analysis/m5-acm-20261130/m5_acm120/logs/kernel-ikconfig.txt)；dwc3 `trace.o` 编入 core，见 [K/drivers/usb/dwc3/Makefile:11](/home/bruce/kernel_build/oneplus11_a16/kernel_platform/msm-kernel/drivers/usb/dwc3/Makefile:11)），打开 `events/gadget/usb_ep_enable`、`usb_ep_queue`（[K/drivers/usb/gadget/udc/trace.h:178/264](/home/bruce/kernel_build/oneplus11_a16/kernel_platform/msm-kernel/drivers/usb/gadget/udc/trace.h:178)）以及 `events/dwc3/dwc3_ctrl_req`、`dwc3_ep_queue`、`dwc3_gadget_ep_cmd`、`dwc3_prepare_trb`、`dwc3_complete_trb`、`dwc3_event`（[K/drivers/usb/dwc3/trace.h:68-280](/home/bruce/kernel_build/oneplus11_a16/kernel_platform/msm-kernel/drivers/usb/dwc3/trace.h:68)）。窗口结束时把 `trace` 尾部（如 32 KiB）转储到 kmsg | 没有 `dwc3_ep_queue ep1out`：问题在 u_serial/tty 层。有 queue 和 prepare_trb、但没有 complete_trb：问题在 DWC3/链路。有 complete_trb 但 rx=0：问题在 DMA 内容/u_serial push。`dwc3_ctrl_req` 还能直接看到 SET_CONTROL_LINE_STATE 的 wValue（也就是 DTR），可以替代读不到的 `port_handshake_bits`。 |
| O4 | DWC3 regdump | `/sys/kernel/debug/a600000.dwc3/regdump`（[K/drivers/usb/dwc3/debugfs.c:1020](/home/bruce/kernel_build/oneplus11_a16/kernel_platform/msm-kernel/drivers/usb/dwc3/debugfs.c:1020)）：DCTL(0xc704) bit31 RUN_STOP=1；DSTS(0xc70c) CONNECTSPD=0(HS)、USBLNKST=0(U0/ON)、DEVCTRLHLT=0；**DALEPENA(0xc720) 预期包含物理端点 0,1,2(ep1out),3(ep1in),5(ep2in notify)**，约为 `0x2f`（HYPOTHESIS：取决于 autoconfig 分配）；GEVNTCOUNT(0)(0xc40c) 在空闲时应接近 0；GUSB2PHYCFG(0)(0xc200) 看 SUSPHY/ENBLSLPM；GUSB3PIPECTL(0)(0xc2c0) 对 HS 不关键，只做记录 | DALEPENA 缺 bit2 意味着 ep1out 未使能，那就是 DWC3 层的问题 |
| O5 | 每端点 debugfs | `.../ep1out/{trb_ring,transfer_type,GDBGEPINFO,rx_request_queue}`、`.../ep1in/...`（debugfs.c:973-981） | ep1out trb_ring 里有 HWO=1 的 TRB，说明请求确实交给了硬件 |
| O6 | DEPCMD | 不建议直接读寄存器（瞬态值）；用 O3 的 `dwc3_gadget_ep_cmd` trace 记录 StartTransfer 的 cmd/status 更可靠 | status≠0 意味着 DWC3 命令失败 |
| O7 | 设备 ttyGS0 TIOCMGET | **没用**：u_serial 的 `gs_tty_ops` 没有 tiocmget（[u_serial.c:852-862](/home/bruce/kernel_build/oneplus11_a16/kernel_platform/msm-kernel/drivers/usb/gadget/function/u_serial.c:852)），`tty_tiocmget` 会返回 -ENOTTY（[K/drivers/tty/tty_io.c:2540-2548](/home/bruce/kernel_build/oneplus11_a16/kernel_platform/msm-kernel/drivers/tty/tty_io.c:2540)）。改为记录 TCGETS 回读的 c_cflag，确认 CLOCAL/CREAD 生效 | — |
| **O8** | **主机 TIOCMGET 的 CD/DSR** | acm_probe.py 在 open 后和 write 前各读一次（[cdc-acm.c:920-929](/home/bruce/kernel_build/oneplus11_a16/kernel_platform/msm-kernel/drivers/usb/class/cdc-acm.c:920)：CD/DSR 来自设备的 serial_state 通知） | **CD=1 说明设备 ttyGS0 已打开并且已 connect**（只有 count>0 时才会调用 acm_connect）。这是一个**仅靠主机就能远程判断设备 tty 状态**的指标，额外还证明中断 IN 端点的 DMA 正常 |
| **O9** | **主机 TIOCOUTQ** | write 后 1 s、5 s 各调用一次 `ioctl(fd, TIOCOUTQ)` | >0 并一直保持，说明 bulk OUT URB 未完成（设备 NAK）；变成 0 说明设备已 ACK，问题在设备内部 |
| **O10** | **主机 usbmon** | 主机 PC 执行 `modprobe usbmon`，`cat /sys/kernel/debug/usb/usbmon/5u`（Bus 005）。注意设备内核 `CONFIG_USB_MON` 未设置，这只在主机侧可用 | 出现 `Bo S` 而没有 `Bo C`，就是 NAK 的铁证；`Bi S` 一直挂起说明设备没有发送 IN 数据；`Ci/Co` 控制传输完成则说明 EP0 正常 |
| O11 | SMMU 全局错误寄存器 | 现有 fault 计数只匹配 dmesg 里的 “fault/unhandled”。如果 handoff 模块提供 debugfs，补读 sGFSR/CB FSR | 用于在 bulk DMA 真的发生之后，区分静默挂起和打印出来的 fault |

### 4.3 handoff-SMR 变体（模块 `6d00a28b…` + DT `qcom,handoff-scan`）

- **不应和 greeting/poll 修复放进同一轮**（单变量原则）。目前 USB 在 “SMR 软件模型为空 + USFCFG bypass” 的状态下 EP0 已经正常（CONFIRMED）；handoff 会改变 SMR[0] 的命运（不再被 test_smr_masks 写 0），从而让 USB SID 可能命中 bootloader 的 S2CR（类型不明，可能是 TRANS 到某个 CB），**这有可能让当前正常的 EP0 DMA 变坏**（HYPOTHESIS）。
- 它的价值在 M6（SMMU 正规化）阶段，而不是 M5 的数据路径。建议推迟到 M5c ACM 回环通过之后再单独跑一轮。

---

## 5. 问题 4：最小修复 / 单变量实验

### 5.1 先 host 侧还是 device 侧

**先 device 侧（CONFIRMED 依据）**：只要设备 ttyGS0 没有保持打开，任何 host 侧调整（stty、DTR、pyusb 控制请求）都不可能让数据进入设备，因为 ep1out 没有请求。host 侧只需要**加观测**（O8/O9/O10），不需要改行为。

### 5.2 M5c：单变量 = 把 poll 换成 ppoll(73)

改动（只改 init helper，不改内核、DT、模块、SMMU、pullup、gadget 配置）：

```c
#define M5_SYS_ppoll 73
struct m5_timespec { long tv_sec; long tv_nsec; };
...
struct m5_timespec ts = {1, 0};
rc = sc5(M5_SYS_ppoll, (long)&pfd, 1, (long)&ts, 0 /*sigmask NULL*/, 8);
if (rc < 0) { m5_acm_stats->errors++; /* 首次记录 rc */ continue; }
if (rc == 0) continue;
```

同一轮允许加入的**纯观测**（不改变 USB 行为）：O1（exit 时的 elapsed 和 rc 直方图）、O2（UDC state）、主机侧 O8/O9/O10。O3/O4 可以加，但会增加 init 的复杂度，建议放在 M5c 的第二个镜像里（M5c-obs），或者在 M5c 失败时再加。

`audit_m5.py` 应把检查改为 “`M5_SYS_ppoll 73` 存在，且不存在 `M5_SYS_poll 7`”，并对编译产物做反汇编断言：`mov w8,#0x49` 后面紧跟 `svc #0`。

**预期证据（若根因判断正确）**

- 设备：`child=exit` 出现在 child=start 后约 120 s；`ACM-ECHO bytes=13 tx=20 write_rc=20`；verdict 为 `ECHO-DATA-SEEN rx=13 tx=20`。
- 主机：acm_probe 收到 `FX3ACM:FX3-ACM-PING\n`；TIOCMGET 的 CD=1、DSR=1；TIOCOUTQ 回到 0；usbmon 能看到 `Bo C` 和 `Bi C`。

**证伪条件**

- F1：修复后 child 仍然提前退出，说明 ppoll 参数/ABI 还有问题（看 O1 的 rc）。这仍属于 init 层问题。
- F2：child 跑满 120 s，主机 CD=1，但 TIOCOUTQ 一直 >0、usbmon 只有 `Bo S`：设备已打开但 ep1out 不收数据，**转向 DWC3 层**（O3/O4/O5）。
- F3：TIOCOUTQ 变为 0（`Bo C 0`）但设备 rx=0：DWC3 已接收，但数据没到 tty，**转向 DMA/SMMU 或 u_serial rx push**（O3 的 complete_trb、O11）。
- F4：设备 rx>0 但 tx 的 write_rc 正常，主机却收不到：IN 路径问题（见 6.1 的镜像分析）。

**回退**：直接回到 M5 镜像 `0ef39b14…a2a5`（已知能达到 M4 的枚举状态）。M5c 不改内核、DT 和 SMMU，风险等同于 M5。

### 5.3 第二个变量（只在 M5c 通过后再做）

依次为：greeting（主动 IN，验证主机先读后写）→ handoff-SMR 变体 → SS/ICC。每一项单独一轮。

---

## 6. 问题 5：修复 poll 之后的分支

前提：M5c 的 O1 已证明 child 跑满窗口、tty 一直打开，并且 greeting 在 UDC state 为 `configured` 之后才写。

### 6.1 greeting 能到主机，但 ping 到不了设备

- 已证明：ep1in 已使能、IN TRB/DMA（内存→控制器的读方向）正常、u_serial TX 正常、主机 Bi 正常（CONFIRMED，若出现这种结果）。
- 下一步按顺序：
  1. 主机 TIOCOUTQ / usbmon：如果 `Bo` 没完成，看设备 trace 里有没有 `dwc3_ep_queue ep1out`（u_serial `gs_start_rx` 的 QUEUE_SIZE 个请求）。没有：u_serial/tty 层问题（例如 `port.tty` 为 NULL、throttle）。有但没有 `complete_trb`：查 DALEPENA bit2、ep1out trb_ring 的 HWO、StartTransfer 的 DEPCMD status，属于 DWC3 层。
  2. 如果 `Bo C 0` 已完成但设备 rx=0：看 `dwc3_complete_trb ep1out` 的 size/residue。有 complete：DMA 写入目的地址失败或写到了别处（SMMU 写方向权限 / IOVA / 一致性，HYPOTHESIS），这时读 O11（sGFSR/CB FSR），检查 `dma-coherent` 属性与 SMMU S2CR 属性是否一致；没有 complete：DWC3 事件缓冲（GEVNTCOUNT）或中断问题。
  3. 主机侧对照：用 pyusb 直接 bulk write 一次，排除 cdc_acm 的影响。

### 6.2 greeting 也到不了主机

- 先看主机 TIOCMGET：
  - CD=0：设备 tty 没有 connect（count==0 或 notify 失败），回到 O1/O2，查 init 层或 f_acm 激活。
  - CD=1：设备已打开并已 connect，而且**中断 IN 的 DMA 正常**。这时 bulk IN 失败就指向 ep1in 特定问题。
- 设备 trace：
  - 没有 `usb_ep_queue ep1in`：说明 greeting 仍停在 kfifo 里（`gs_start_tx` 没有被调用，或写在 connect 之前且之后没有触发），属于 u_serial 层。
  - 有 queue 但没有 complete：DWC3 IN 或 DMA 读方向有问题，读 DALEPENA bit3、ep1in trb_ring、DEPCMD status、SMMU sGFSR。
- 主机 usbmon：`Bi S` 一直挂起，说明设备从未提供数据；`Bi C -71/-EPROTO`，说明是链路或 PHY 问题（再查 GUSB2PHYCFG/DSTS）。
- 只有在 “trace 证明 TRB 已提交、HWO=1、长时间不完成，并且 CD=1（中断 IN 正常）” 这个组合下，才把 SMMU 作为主嫌疑。即便如此，仍要先排除 bulk 与 interrupt 端点在 FIFO/TxFIFO 分配上的差异（`rx_fifo_size`、GTXFIFOSIZ），属于 HYPOTHESIS。

---

## 7. 三层区分矩阵（不把 SMMU fault 当成唯一解释）

| 观测组合 | host tty | device ACM/tty | DWC3/DMA/SMMU |
|---|---|---|---|
| 设备 child 提前 exit（本次） | — | **故障（CONFIRMED）** | 未检验 |
| 主机 CD=0 | 正常 | 未打开或未 connect | 未检验 |
| 主机 CD=1，`Bo S` 无 C，设备无 `ep_queue ep1out` | 正常 | u_serial 未排队 | — |
| 主机 CD=1，`Bo S` 无 C，设备有 queue/prepare_trb 无 complete | 正常 | 正常 | **DWC3 ep1out**（DALEPENA/DEPCMD） |
| `Bo C 0`，设备有 complete_trb，但 rx=0 | 正常 | rx push 问题 | 或 **DMA 写落点**（SMMU/IOVA） |
| `Bo C 0`，设备无 complete_trb | 正常 | — | DWC3 事件/中断 |
| 设备 rx>0 且 tx 成功，`Bi S` 无 C | 正常 | 正常 | **DWC3 ep1in / DMA 读** |
| 一切都通，但只在 handoff-SMR 变体下失败 | — | — | **SMMU S2CR/CB handoff** |

---

## 8. CONFIRMED / HYPOTHESIS / UNKNOWN 汇总

**CONFIRMED**

- `M5_SYS_poll=7` 在 arm64 上是 `fsetxattr`；镜像二进制在 0x2214f8 处执行 `mov w8,#7; svc #0`；echo child 在 termios 后约 0.1 ms 退出，比 USB CONFIGURED 早约 0.5 s（acm120 和 acm121 两次均如此；早先的 30 s 版本 test.log 也是同样序列）。
- tty 关闭后 `gserial_connect` 不会 `gs_start_io`，ep1out 已使能但没有请求，主机 bulk OUT 被 NAK。
- 主机 tty write 返回只代表 URB 已提交；pyusb 的 110 是 5.0 s bulk write 超时；EBUSY 来自 `proc_setconfig`，属于预期行为。
- 设备 f_acm 不按 DTR 门控数据；SET_LINE_CODING 和 SET_CONTROL_LINE_STATE 对数据流不是必需的。
- EP0 DMA 在当前 SMMU 状态下正常；本次运行没有发生 bulk DMA，所以 `faults=0` 不能作为任何结论的依据。
- 设备 ttyGS0 不支持 TIOCMGET（-ENOTTY）。

**HYPOTHESIS**

- 修复 ppoll 后 ACM 回环会直接通过（先验较高，因为 EP0 DMA 和 bulk 共用同一个 sysdev/SID）。
- DALEPENA 预期约为 0x2f。
- USFCFG=0 的 bypass 是当前 USB DMA 能工作的原因。handoff-SMR 有可能改变这一点。
- M5b 如果沿用现有 child 代码，greeting 会被 kfifo_free 丢弃。

**UNKNOWN**

- M5b 的实际实现（目录尚未生成）。
- bulk 流式 DMA 在当前 SMMU 状态下是否正常（从未被执行过）。
- 主机时钟上 45 s 与设备内核时钟 20.07 s CONFIGURED 之间约 20 s 的偏移来源（不影响结论：child exit 早于 CONFIGURED 是同一内核时钟内的比较）。
- SMR[0] 是否就是 USB SID 对应的条目。

---

## 9. 中文总结（约 200 字）

**最强根因**（CONFIRMED）：init 把 `poll` 写成了 x86 调用号 7，在 arm64 上实际执行的是 fsetxattr。echo 子进程因此在 0.1 ms 内跑完 120 次循环退出，比 USB CONFIGURED 早 0.5 s。ttyGS0 被关闭后，`gserial_connect` 不会给 ep1out 排队请求，主机 bulk OUT 一直被 NAK：write 照常返回，pyusb 5 s 超时。这和 SMMU 无关，`faults=0` 不提供任何信息。

**最小单变量实验**：只把调用改为 ppoll(73)，同时记录 child 的退出时长，并在主机侧记录 TIOCMGET CD、TIOCOUTQ 和 usbmon。M5b 的 greeting 必须先合入这个修复，handoff-SMR 推迟到之后单独跑。

**最不确定的点**：bulk 流式 DMA 从来没有实际跑过，所以修复之后 SMMU 是否仍能放行 bulk 数据，目前还未知。
