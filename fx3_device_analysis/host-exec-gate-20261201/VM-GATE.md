# E4f wrapper QEMU-virt 执行门（H0/H1）

日期：2026-12-01  
状态：**H0/H1 执行部分 PASS；H2 写路径与设备行为仍未测。**  
设备：仍 hang、无 USB；本报告全部为主机离线工作，未调用 adb/fastboot/EDL。

## 1. 结论

- **已观察**：用真实 E4 内核（`5.15.197-o-g5f6c469e916c-dirty #4`）在 `qemu-system-aarch64 -M virt` 中启动，最终镜像解出的 wrapper 作为 **PID 1** 执行了 `/init.stock`；token 报告 `pid=1`，fd 0/1/2 全部为 `/dev/null`（char 1:3），exec 后无 fd 3–31 泄漏。
- **已观察**：旧版（`long syncpipe[2]`）wrapper 在同一夹具中超时挂起，无 token；红/绿对照成立。
- **已观察**：最终 wrapper（`320dd915…`）的 13 个场景全部通过，包括 fd 全开/全闭/部分关闭、kmsg 不可打开、exec 失败、`/dev/null` 不可打开、dup3 失败、ack 延迟/丢弃/EINTR/时钟失败/fcntl 失败。
- **已观察**：ack 延迟 1.04 s、时钟失败 1.34 s、fcntl 失败 1.04 s 均在上限 1.5 s 内转入 exec；正常路径 0.008 s。
- **边界**：这是 QEMU `virt` + E4 内核的模拟环境，不是手机；没有 UFS、没有 50 个模块、没有 stock init 的真实首阶段，也没有块写入。H2 的盘上行为、reserve5 标签/几何/故障注入仍未测。

## 2. 环境与产物

| 项 | 值 |
|---|---|
| QEMU | `qemu-system-aarch64` 10.2.1（Ubuntu 包下载后解压到 `/tmp`，未安装到系统） |
| guest 内核 | E4 `kernel.Image`，SHA-256 `5e97d120678e6f38fb65c334d1e3a7866d92d9263ad7c48401ad4b8c763aebf4`，41,875,968 B |
| 最终 boot image | `c9598b3cfe4dff58c68e3a8715665aa87164f8f1143a1f82d76dbbbb045cd813`，53,633,024 B |
| 解出的 wrapper | `320dd9156b91f6742c75a8ecb17a9631610c3d28d83fc704493f7dac4aa06d9b`，21,856 B |
| 旧版 red control | `6c10ae540a884189ce39b30b19385e3378403d6a4b0630bd48063dadb9cbf47a`，20,584 B（git `dacbe127b` 的旧源重编） |
| boot 夹具 | `build/boot-init` `920191a08cfd915ea3cade8718ab474cc3deba929472f15423074f3f3c632239` |
| 编译 | Android clang 14.0.7 / r450784e，`--target=aarch64-linux-android21 -nostdlib -static` |
| 运行 | `-M virt -cpu cortex-a57 -m 1024 -smp 1 -nodefaults -serial stdio -display none -no-reboot` |
| 无设备透传 | 没有 `-drive`/`-blockdev`/`-netdev`；guest 无真实块设备可写 |

原始环境与哈希见 `vm/logs/environment.txt`；逐场景串口日志见 `vm/logs/*.log`，退出码见 `*.rc`。

## 3. 方法

1. `extract_final_wrapper.py` 从最终 boot image v2 的 ramdisk 中解出 `init`，校验大小/SHA 后作为 `/init`。
2. `build_initramfs.py` 生成 newc/gzip initramfs：`/init` 为 bootstrap，`/init.wrapper` 为待测 wrapper，`/init.stock` 为假 init；按场景预置 `dev/kmsg`、`dev/null`、fd 模式与 seccomp 注入模式。
3. `boot-init` 在 guest 内挂载 procfs、应用 fd 模式、安装 seccomp user-notification 注入器，然后 `execve("/init.wrapper")`；wrapper 以 PID 1 运行，clone logger 子进程，ack 后 `execve("/init.stock")`。
4. 假 `/init.stock` 在打开 ttyAMA0 **之前**检查 fd 3–31 泄漏，再写 token、PID、fd 模式/rdev 到 `ttyAMA0`，退出；串口日志由 host 捕获。
5. 外层 `timeout` 硬限制每次运行；QEMU `-no-reboot` 禁止 guest 复位宿主机；无块/网络后端。

## 4. 结果矩阵

| 场景 | rc | token | 关键标记 | 结论 |
|---|---:|---:|---|---|
| normal | 0 | 1 | `LOGGER_ARMED`、`EXEC_STOCK_INIT` | PASS，pid=1，fd 0–2 null，无泄漏 |
| red-old（旧 ABI） | 124 | 0 | 无 ack/exec | PASS（按预期挂起，证明红例） |
| kmsg-unopenable | 0 | 1 | 无 armed 标记（kmsg 本身不可写） | PASS，仍 exec |
| execfail（空 init.stock） | 0 | 0 | `EXEC_FAIL ERR=-8` | PASS，转 reboot/exit，不循环 |
| null-unopenable | 0 | 0 | `STD_FDS_FAIL ERR=-1` | PASS，fail-closed |
| partial（fd 1 关闭） | 0 | 1 | `LOGGER_ARMED` | PASS，fd 0–2 全 null |
| closed（fd 0/1/2 全关） | 0 | 1 | `LOGGER_ARMED` | PASS，fd 0–2 全 null |
| ack-delay（ack 延迟 1.1 s） | 0 | 1 | `LOGGER_SYNC_TIMEOUT`、`ARMED_UNCONFIRMED` | PASS，1.042 s 后 exec |
| ack-drop（ack 写 EIO） | 0 | 1 | `LOGGER_SYNC_EOF`、`ARMED_UNCONFIRMED` | PASS |
| ack-eintr（read 持续 EINTR） | 0 | 1 | `LOGGER_SYNC ERR=-4`、`ARMED_UNCONFIRMED` | PASS，0.061 s 后 exec |
| ack-dup3（dup3 EPERM） | 0 | 0 | `STD_FDS_FAIL ERR=-1` | PASS，fail-closed |
| ack-clock（monotonic 失败 + ack 保持） | 0 | 1 | `CLOCK_GETTIME ERR=-5`、`LOGGER_SYNC_TIMEOUT` | PASS，1.337 s 后 exec |
| ack-fcntl（F_SETFL 失败 + ack 保持） | 0 | 1 | `LOGGER_SYNC_TIMEOUT`、`ARMED_UNCONFIRMED` | PASS，1.039 s 后 exec |

`verify_vm_logs.py` 13/13 PASS，`verify_rc=0`；原始输出见 `vm/logs/verify.stdout`。

## 5. 本轮发现并修正的夹具问题

- **seccomp 注入器 EINVAL**：`SECCOMP_IOCTL_NOTIF_RECV` 要求用户缓冲区全零（`check_zeroed_user`），`struct seccomp_notif n` 未初始化导致 supervisor 永远拿不到通知。已改为 `= {0}`；否则 ack-eintr/clock 会被误判为 wrapper 挂起。
- **dup3 模式映射**：`build_initramfs.py` 写 `dup3`，`boot_init` 只认 `u`，导致该场景根本没注入。已映射为 `u`；修正后 `STD_FDS_FAIL` 按预期出现。
- **假 init 自身 fd 误报**：fixture 先打开 ttyAMA0 再检查泄漏，会把自身 fd 3 当成 wrapper 泄漏。已改为先检查、后打开输出。
- **extract 常量**：更新到最终镜像 `c9598b3c…` / wrapper `320dd915…`，避免继续验证旧 `a65d…`。

## 5.1 独立复审补充：arm64 O_NOFOLLOW

Sol High 的独立复审被内容策略拦截，但其最后一条消息指出一个真实 ABI 缺陷：arm64 的
`O_NOFOLLOW` 是 `0100000`，而源码使用了 asm-generic 的 `00400000`；在 arm64 上后者
对应 `O_LARGEFILE`，因此 `/dev/sdf17` 的 open 实际上会跟随符号链接。已核实
`arch/arm64/include/uapi/asm/fcntl.h`，修正为 `0100000`，加静态断言，并在审计中新增
`arm64_open_flag_abi`（当前 23/23）。最终 wrapper `320dd915…` 重新跑完 13/13。
这不是 VM 门失败，而是源码/审计漏掉的打开标志问题；H2 需要在新镜像上重跑写路径。

## 6. 仍未覆盖（H1/H2 缺口）

- `pipe2`/`clone` 失败无法在不改生产源的情况下注入；只能静态审查。
- 没有真实块设备，因此没有验证 `pwrite`、`fsync`、短写、EIO、reserve5 标签/几何；这是 H2，需要假盘夹具或设备。
- QEMU 是 `virt` 环境，未加载 50 个模块，未运行真实 `/init.stock`，不能证明手机上的 UFS/stock init 行为。
- QEMU/库来自 `/tmp` 下载解包，不在 git 中；重建需按 `vm/README` 的前置说明准备。

## 7. 判定

**H0/H1 的 wrapper 执行、fd 安全、超时/失败路径已在真实 AArch64 内核 VM 中通过。** 可以进入 H2 写行为夹具和 H3 表单；仍**不能**据此启动手机或 E4f-r2。设备侧顺序仍是：恢复后保存 run1 现场 → 主机/VM 门 → E2c 单页 U → H5 写保护决策 → G/F。
