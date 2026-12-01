# Find X3 E4f wrapper 主机执行门（H0/H1）

> **2026-12-01 追加：** 本文件记录首次主机盘点（当时无 QEMU）。随后使用下载解包的
> `qemu-system-aarch64` 10.2.1 与真实 E4 内核在 QEMU `virt` 中执行了 H0/H1：
> 最终 wrapper 13/13 场景通过，见 [VM-GATE.md](VM-GATE.md) 与 `vm/logs/`。
> 下面“未执行/未测”的段落保留为首次盘点历史记录。

日期：2026-12-01

## 结论

- **[已证实] 产物准备和镜像取样通过。** 从最终 boot image v2 解出的 `/init` 为 21,280 B，SHA-256 与计划中的 `a65d825b542df42f05c5b05f4036cef44227709829e2291675ded18e4d63de9f` 完全一致；候选被放入构造出的 QEMU initramfs。
- **[已观察] 构建脚本通过，AArch64 ELF 和 fake root archive 已生成。** `build_gate.sh` 退出码 0；CPIO 列表确认 `/dev/kmsg` 是普通文件、`/dev/console` 是普通文件、`/dev/null` 是字符设备 1:3。
- **[已观察] H0/H1 的 AArch64 运行未执行。** 主机没有 `qemu-aarch64`、`qemu-aarch64-static` 或 `qemu-system-aarch64`；也没有可用于 QEMU `virt` 机型的通用 AArch64 Linux kernel。`run_gate.sh` 因缺少两项退出 77。没有运行 x86 shim 或模型，不能把本次交付算作 H0/H1 PASS。
- **[已证实] 当前源代码仍有 H1 必须修复项。** 忽略 `F_SETFL`、`dup3` 返回值，EINTR 重试不检查截止时间；单调时钟失败可令等待持续无界。源代码没有被修改。

## 证据标记

本文使用以下标记：

- **已观察**：本轮实际命令输出或文件内容。
- **已证实**：由本轮检查的字节、ELF、构建结果或源代码直接确定。
- **推断/假设**：来自尚未运行的夹具设计或执行语义，必须在 AArch64 VM 真跑后确认。
- **未测**：本轮没有获得运行证据。

## 输入与产物身份

- **[已证实] 最终镜像**：`fx3_device_analysis/phase2-ufs-e4f-reserve5-20261130/candidate/phase2-ufs-e4f.img`，53,633,024 B，SHA-256 `2b0a0255061df1613b1ae667cd56b3c2375c17e0e749f48985b6f24561b9cba6`。
- **[已证实] 镜像解包定位**：Android boot header v2，page size 4096；ramdisk offset 41,881,600，ramdisk size 11,169,805。脚本按 header 长度解析并从 gzip/newc 中提取 `init`，不从 `candidate/init` 复制。
- **[已证实] 实际解出的 fixed wrapper**：21,280 B，SHA-256 `a65d825b542df42f05c5b05f4036cef44227709829e2291675ded18e4d63de9f`。输出为 `build/fixed-init.from-boot-image`。
- **[已证实] Red control**：从 git commit `dacbe127b` 的指定路径取出旧源，源 SHA-256 `5521554f1dff1922c44544c44d0fd59cdccc78fe1bc2cba4c9bb319daa1d671d`；用与 `tools/rebuild.sh` 相同的 Android clang 参数编译为 AArch64 静态 ELF，20,584 B，SHA-256 `6c10ae540a884189ce39b30b19385e3378403d6a4b0630bd48063dadb9cbf47a`。
- **[已证实]** fixed wrapper、old wrapper、boot bootstrap、fake `/init.stock` 均由 Android clang 编为 AArch64 静态 ELF；`readelf` 对 fixed wrapper 显示 `Type: EXEC`、`Machine: AArch64`，无 `PT_INTERP`。
- **[已观察]** 构建及哈希原始记录见 `logs/build-gate.out`、`logs/prepared-hashes.txt`、`logs/extract-final-wrapper.log`。交付报告、脚本、源码、构建产物和日志的 SHA-256 在 `SHA256SUMS`（清单不自引用）。

## 主机环境盘点

- **[已观察]** `qemu-aarch64`、`qemu-aarch64-static`、`qemu-system-aarch64`、podman、docker 不在 PATH。
- **[已观察]** binfmt_misc 显示 `enabled`，但目录只有 `python3.14` 项，没有 AArch64 ELF handler。
- **[已观察]** `/usr/bin/unshare` 存在；实际探测 `unshare --user --map-root-user --mount --pid --fork true` 得到 `write failed /proc/self/uid_map: Operation not permitted`，退出 1。
- **[已观察]** 可用 `/usr/bin/gcc`、`/usr/bin/timeout`、`/usr/bin/strace`、`/usr/bin/cpio`、`/usr/bin/gzip`、`/usr/bin/readelf`；Android clang 位于 `oneplus11_a16/kernel_platform/prebuilts/clang/host/linux-x86/clang-r450784e/bin/clang`，版本 14.0.7。
- **[已观察]** 原始盘点与 namespace 探测在 `logs/environment-inventory.txt`。

## 夹具、安全边界与运行计划

- **[已证实] 假 root archive 已生成并由 gzip/CPIO 工具读取。** 正常场景包含普通文件 `/dev/kmsg`（捕获 wrapper 标记）、普通文件 `/dev/console`、字符设备 `/dev/null` major 1 minor 3，以及 QEMU virt UART 的 `/dev/ttyAMA0`。另有 `/dev/kmsg` 缺失/不可打开、`/dev/null` 不可打开的故障夹具。
- **[已证实] 假 `/init.stock` 会写唯一 token `FX3H0_EXEC_TOKEN_20261201`，报告 guest PID、从 bootstrap exec 前采样的 guest 单调时钟差、`/proc/self/fd/{0,1,2}` 映射和 fd 3–63 泄漏检查；它随后保持运行。** 执行后的串口回显还会导出 fake-kmsg 内容。
- **[推断/假设] 预定运行方式为完整 `qemu-system-aarch64` TCG VM，而不是宿主用户态模拟。** VM 不传入 host block、网络或物理设备；`-no-reboot` 禁止 VM 重启；外层 GNU `timeout` 为 10 秒并以 TERM/KILL 结束 QEMU。宿主启动器 `build/seccomp_exec` 在 exec QEMU 前安装 seccomp，拒绝宿主 reboot、kexec、module-load、mount/umount/pivot_root 与现代 mount API；QEMU 自身另启用 `-sandbox on,...`。这套宿主隔离尚未在当前机器执行验证。
- **[推断/假设]** Guest 内只挂载 procfs 供 fake init 检查 fd；这个 mount 发生在 VM 内。QEMU 命令不使用 `-drive`、`-blockdev` 或物理设备透传，因此没有真实块设备可被 guest 写入。该配置能排除本夹具写到宿主磁盘，但不能代替实际 QEMU 运行证据。
- **[已证实]** bootstrap 可选择 0/1/2 全开、全闭或仅 fd 1 关闭，并在 exec 前留存 guest 单调时钟起点。guest seccomp user-notification injector 为延迟 ack、EOF/drop、F_SETFL 失败并挂住 ack、重复 EINTR、dup3 失败、clock_gettime 失败并挂住 ack 提供了独立模式。

### 可重现命令

准备镜像提取、old control、两个 helper ELF 和全部 initramfs：

```bash
cd /home/bruce/kernel_build
./fx3_device_analysis/host-exec-gate-20261201/build_gate.sh
```

具备下面列出的 QEMU/kernel 依赖后运行全套红绿和故障场景：

```bash
cd /home/bruce/kernel_build
QEMU_SYSTEM_AARCH64=/absolute/path/to/qemu-system-aarch64 \
AARCH64_GUEST_KERNEL=/absolute/path/to/generic-arm64-virt-Image \
GATE_TIMEOUT_SECONDS=10 \
./fx3_device_analysis/host-exec-gate-20261201/run_gate.sh
```

**[已观察]** 本轮 `build_gate.sh` 返回 `build_gate_rc=0`。本轮 `run_gate.sh` 原始输出为：

```text
GATE_NOT_RUN: missing prerequisites
  - qemu-system-aarch64 (set QEMU_SYSTEM_AARCH64 if outside PATH)
  - generic AArch64 Linux kernel for QEMU machine virt (set AARCH64_GUEST_KERNEL)
run_gate_rc=77
```

原始退出记录见 `logs/build-gate-exit.txt`、`logs/run-gate-prerequisite.stdout`、`logs/run-gate-prerequisite.rc`。没有产生任何 QEMU 串口运行日志。

### 运行所需的最小前置项

1. **[待提供/待测]** `qemu-system-aarch64`，需支持 `virt`、TCG、`-no-reboot` 和 QEMU `-sandbox` 选项。
2. **[待提供/待测]** 面向 ARM64 QEMU `virt` 的通用 Linux `Image`，启用 initramfs、ELF、procfs、PL011 (`ttyAMA0`) 与 seccomp filter/user notification。Find X3 的 Qualcomm kernel 不是已验证的 `virt` guest kernel，不能直接拿它替代。
3. **[已观察/待满足]** 需重跑 `build_gate.sh` 后再运行 `run_gate.sh`。脚本不安装软件、不接触设备。

## H0/H1 断言状态

| 断言 | 状态 | 本轮证据/边界 |
|---|---|---|
| 从最终 boot image 解出的 wrapper 字节与固定 SHA/长度一致 | **PASS（产物层）** | 21,280 B，SHA-256 精确匹配；`logs/extract-final-wrapper.log`。 |
| wrapper 以 AArch64 静态 ELF 装入 guest 并作为 PID 1 运行 | **未测** | 有静态 ELF 与 guest initramfs；无 AArch64 执行器/kernel。 |
| fake init token 出现、PID 保持 1，证明 exec 转交 | **未测** | fake init 已编译；无串口运行日志。 |
| 旧 wrapper 同夹具超时且 fixed wrapper 成功 exec | **未测** | old control 已从 git 历史重编；两者均未运行。 |
| 正常 ack exec ≤0.5 s | **未测** | helper 会给出 guest `EXEC_DELTA_NS`；无测量值。 |
| 延迟 ack 与无有效 ack/EOF 在 1.5 s 内转交 | **未测** | seccomp user-notification 场景已准备；无运行值。 |
| fd 0/1/2 全开、全闭、部分关闭时映射 `/dev/null` | **未测** | 三种 initramfs 已准备；无运行 fd 表。 |
| exec 后没有 pipe/kmsg/block fd 泄漏，fake-kmsg 有 parent markers | **未测** | helper 和 marker 捕获逻辑已准备；无运行输出。 |
| fd 0–2 不承载块写，且 guest 不触及 host block | **未测（host 设备隔离为夹具设计）** | QEMU 配置不附加 block backend；没有 guest syscall trace，不能声称观察到零 pwrite。 |
| `/dev/kmsg` 缺失/不可打开、无效 `/dev/null` 与 dup3/F_SETFL/clock/EINTR fault | **未测** | initramfs/seccomp fault 场景已准备；无运行输出。 |
| pipe2 创建失败故障注入 | **未覆盖** | 按任务要求不改 wrapper 源，且当前夹具不注入 pipe2 失败；不得计入覆盖。 |

**H0/H1 总结（首次盘点）：[未通过/未完成]。** 这不是 wrapper 的红/绿执行结果；只是通过了输入提取、编译和夹具打包。

> **2026-12-01 追加执行：** 在真实 E4 内核 + QEMU `virt` 中，最终 wrapper 正常
> exec（PID 1、fd 0–2 `/dev/null`、无泄漏），旧 ABI 超时挂起；13/13 场景通过。
> 详见 [VM-GATE.md](VM-GATE.md)。H2 块写行为仍未覆盖，设备启动仍未放行。

## 当前源代码必须修复的 H1 点（只读发现；已在最终 7aea45bd 镜像修复）

- **[已证实] 忽略 `F_SETFL` 返回值**：[init_e4f.c:1160-1169](/home/bruce/kernel_build/fx3_device_analysis/phase2-ufs-e4f-reserve5-20261130/source/init_e4f.c:1160)。若设为 `O_NONBLOCK` 失败且 child 未及时写/关 pipe，随后的 `read` 仍可能阻塞，1 秒循环本身不能限制它。
- **[已证实] EINTR 路径绕过 ack deadline**：[init_e4f.c:1163-1170](/home/bruce/kernel_build/fx3_device_analysis/phase2-ufs-e4f-reserve5-20261130/source/init_e4f.c:1163)。每次 `-EINTR` 都直接 `continue`，不检查时限；重复 EINTR 可无限阻塞于循环。
- **[已证实] 单调时钟错误被压成 0**：[init_e4f.c:338-346](/home/bruce/kernel_build/fx3_device_analysis/phase2-ufs-e4f-reserve5-20261130/source/init_e4f.c:338)。若 `ack_start` 和后续 `now_ms()` 都失败返回 0，`now_ms()-ack_start < 1000` 永远成立，配合 `EAGAIN` 可无限循环。
- **[已证实] 标准 fd 预置失败仍继续**：[init_e4f.c:1060-1072](/home/bruce/kernel_build/fx3_device_analysis/phase2-ufs-e4f-reserve5-20261130/source/init_e4f.c:1060)、调用点 [init_e4f.c:1137-1144](/home/bruce/kernel_build/fx3_device_analysis/phase2-ufs-e4f-reserve5-20261130/source/init_e4f.c:1137)。`/dev/null` open 失败时函数直接返回；`dup3` 失败值被丢弃；调用者不验证结果仍打开 kmsg/pipe 并继续 exec。若标准 fd 未修好，后续 writer 可能落到 0–2。

### 让执行门具备通过条件的最小改动建议

1. **[建议]** 先检查 `/dev/null` open 和每次 `dup3` 结果，并确认 fd 0/1/2 全部指向 null；失败时在打开 kmsg/pipe 前走明确的安全失败路径，不能静默继续。
2. **[建议]** 用 `pipe2(O_NONBLOCK | O_CLOEXEC)` 建立 ack pipe，或在任何读之前验证 F_SETFL 成功；失败时执行受控路径。
3. **[建议]** 把 `now_ms()` 改为显式返回成功/错误状态；时钟失败不得伪装成 0。每次 EINTR/EAGAIN 后都检查 deadline，并限制重试次数，确保超过预算后继续 exec 或按定义安全终止。
4. **[建议]** 执行本夹具的 fake init PID/fd/kmsg 断言，再由独立运行结果更新 H0/H1 表；保持 pipe2 失败为未覆盖，除非另有不改生产源的 syscall 注入方案。

## 文件目录

- `build_gate.sh`：提取最终 wrapper、从历史重建 red control、编译 AArch64 fixture 和 host seccomp launcher、构造测试 initramfs。
- `run_gate.sh`：QEMU TCG VM、host seccomp、无 block/network passthrough、`-no-reboot` 与 10 秒外层 timeout。
- `extract_final_wrapper.py`、`build_initramfs.py`、`verify_run_logs.py`：解包/夹具/结果断言。
- `src/`：fake stock init、PID1 bootstrap、host seccomp launcher 源码。
- `build/`：实际提取 wrapper、历史 red ELF、helper ELF、各场景 initramfs。
- `logs/`：主机盘点、命令输出、哈希、CPIO 检查与未运行原因。

**[已证实]** 本次没有调用 adb、fastboot、EDL，没有接触或复位手机，没有刷写/擦除/格式化，没有改动此独占目录以外文件，也没有 git commit。
