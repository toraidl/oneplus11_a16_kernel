# E4f-r45：5.15 早期 ADB 认证成功；第一个 userspace 卡点确认在 TEE/qseecom（2026-12-01）

镜像：`review-adbd-exit-opus-20261201/r40-offline.ggkhPq/r40.img`（r45）
SHA256 `d30425f9ea8a89edc65924248482607c7eda52a1115edb1198e4b7a6b6c1ff15`；
helper `9cd64adf…`；host public key blob `d0b8bb1d…`（8T 自己的 adb key）；
pre reserve5 `d9f0563c…`。

## 结果：ADB 起来了

- r45 由 8T 的 `fastboot boot` 手动引导（脚本在 `fastboot getvar unlocked`
  处卡死，见下），5.15 内核 `5.15.197-o-g5f6c469e916c-dirty #5` 启动。
- 8T host adb 在 1 次轮询内看到 Find X3：
  `7f95dee9 device usb:1-1 product:PEDM00 model:PEDM00 device:OP4E5D`。
- `adb shell` 以 **uid 2000(shell)** 工作；`getprop ro.boot.verifiedbootstate`
  在镜像内是 `orange`（由镜像 cmdline 决定），stock 回退后是 `green`。
- 关键 `FX3ADB` 事件（`post/fx3adb.txt`，126 条）：
  - `preflight_out detail=Android Debug Bridge Daemon version 1.0.41`
  - `preflight_status wait_status=0x0 exited=1 code=0`
  - `adbd_stderr … main.cpp:237 adbd_main device is unlocked, diable auth.`
  - `ffs_ready … ep1/ep2`；`udc_bound detail=a600000.dwc3`
  - `udc_state not attached → default → configured`
  - `adbd_stderr … adb.cpp:430 authentication not required`
  - shell 请求被服务：`id`、`uname -a`、`getprop`、`timeout -k 2 45 sh -s`
    （triage），直到 uptime 18.9 s 仍有 adbd 服务记录。
- **r44 的 adbd exit 1 已修复**：gate 等到 `/linkerconfig/com.android.adbd/ld.config.txt`
  与 `/linkerconfig/apex.libraries.config.txt` 后再 unshare，adbd 不再
  `__linker_error()` 退出。

## 新发现 1：helper 的私有 namespace 里 binderfs 是早照的

- `adbd_stderr` 里有一个 `cmd`（pid 336）崩溃：
  `Binder driver '/dev/binder' could not be opened. Error: 2 … Terminating.`
  `Fatal signal 6 (SIGABRT) … Aborted`。adbd 本体（pid 303）不受影响。
- `/proc/1/mountinfo` 显示 PID 1 的 namespace 里 binderfs 挂在
  `/dev/binderfs`（`0:80 binder … max=1048576`）；helper 的私有快照里
  `/dev/binder -> /dev/binderfs/binder` 是符号链接，但 binderfs 节点不存在
  （快照早于 binderfs mount）。所以 `service list` / `service check` 全部
  exit 124，`cmd` abort；这是 **namespace 快照时序问题**，不是 5.15 系统失败。
- 结论：r46 的 root collector 必须 `setns` 到 **PID 1 的实时 namespace**，
  不能在 helper 的早期快照里读 binder/服务状态。

## 新发现 2：/dev/qseecom 不存在，qseecomd 在重启

- `ls /dev/qseecom` → `No such file or directory`。
- `getprop`：
  - `init.svc.qseecom-service=running`
  - `init.svc.vendor.qseecomd=restarting`
  - `init.svc.vendor.keymaster-4-1=running`
  - `init.svc.keystore2=running`
  - `init.svc.vold=running`
  - `init.svc.logd=running`、`hwservicemanager=running`、`servicemanager=running`
- dmesg（`fx3sel.permissive=1`，shell 可读）：
  - 23.683 s / 24.683 s vold（pid 399，`u:r:vold:s0`）等
    `android.system.keystore2.IKeystoreService/default`；
  - servicemanager 报该 lazy AIDL service 找不到，可能仍在启动。
- 离线核对：5.15 `.config` 是 `# CONFIG_TEE is not set`；
  `drivers/soc/qcom/{Kconfig,Makefile}` 没有 qseecom；
  r36 CPIO 的 `modules.load` 没有 `qseecom.ko`。
  因此 `/dev/qseecom` 不是“晚出现”，是**这个内核根本没有 qseecom/TEE 驱动**。
  vendor qseecomd 等 5 s 超时后 exit 255（r44 已见），keymaster 4.1 →
  keystore2 → vold 全是下游。

## 其它现场

- helper 私有 namespace 的 `/data` 是 1 MB tmpfs；PID 1 的 mountinfo 也是
  同样 tmpfs（`size=1024k`），即真实 userdata 还没挂到 `/data`；`/metadata/vold`
  存在。这与 vold 卡在 late-fs（等 keystore2）一致。
- 实时 triage 在 uptime 19.26 s 启动，wall 时间 08:34:32–08:34:39（约 7 s），
  不是 39 s；ADB 会话至少覆盖到 uptime ~26 s。

## 修正：raw tail 里的完整 init 记录（2026-12-01 追加）

之前只看过滤后的 `FX3ADB` 行，漏掉了 tail 里的 init/kmsg 记录。直接
`strings tail-post.bin` 可以看到同一次启动的完整时间线：

- 9.856 s：`init: wait for '/dev/qseecom' timed out and took 5008ms`，
  `wait_for_file() failed`；
- 9.860–9.896 s：`vendor.qseecomd`（pid 397）启动后
  `exited with status 255`，init 对进程组发 SIGKILL；
- 10.497 s：late-fs；
- 10.506 s：keystore2 启动（pid 430）；
- 10.639 s：`vdc cryptfs mountFstab … /data false`；
- 10.67 s 起：vold（pid 399）反复等
  `android.system.keystore2.IKeystoreService/default`；
- 64.7–66.6 s：init 控制队列被
  `vendor.qti.hardware.perf@2.2::IPerf/default` 的 `interface_start`
  请求刷满，明确 **dropped** 了
  `android.hardware.keymaster@4.0::IKeymasterDevice/default` 和
  `aidl/android.system.keystore2.IKeystoreService/default` 的启动请求。

## 修正：window_end 缺失不等于 85 s 窗口失败

- 2 MB tail 的 logger 头是 `FX3E4LG1`：`disk_block_count=511`、
  `next_head=0`、`next_blocks_written=511`、`mem_seq=5244`；
- 最后一个 ring 块是 page 511（`0x03fff000`），但这一页被
  `FX3MKR01` marker 覆盖；marker 里是一条
  `6,10097,120813124,…FX3SEL hb done`，即 5.15 系统在 **120.813 s**
  仍然存活；
- 最后一条完整 ring 记录在 66.6 s，之后只有 FX3SEL 心跳写 marker 页；
  `window_end`（绑定后 85 s，约 88–89 s）没有留下可解析记录。原因是
  **marker 与 ring 最后一页冲突 + ring 已写满/覆盖**，不能据此判断
  helper 没到窗口结束。首批 510 块能解析出 5,240 条连续记录，但
  整个 tail 的解析结果 `valid=false`，必须在 r46 修掉布局冲突
  （最后一页只留给 marker，ring 用 510 页，writer/parser 同步改版本）。

## 新增候选：init 控制队列被 perf HAL 刷满

perf@2.2 的 `interface_start` 风暴来自 hwservicemanager（pid 346），
init 找不到该服务，队列满后丢弃 keymaster 4.0 和 keystore2 的启动
请求。这与 TEE 缺失是两个独立问题：即使 keystore2 卡在 KeyMint/TEE，
keymaster 4.0 的 compat 启动也会被这个队列问题挡住。r46 必须同时
记录 init 队列状态和 perf HAL 的实际存在性。
- 8T 脚本 `run.sh` 在 `fastboot getvar unlocked` 卡死（`fastboot.bin` 残留），
  之后的 `fastboot boot` 手动执行成功。脚本需要移除或给 getvar 加超时，
  但 **r45 已按一次运行协议跑过，不再重复引导**。

## 结论

- 里程碑：**5.15 + Android 17 userspace 的认证 ADB 首次成功**（uid 2000）。
- 下一个 blocker 排序（待 Sol 复核）：TEE/qseecom 传输缺失 → keymaster/
  keystore2 注册 → vold late-fs/真实 `/data` → boot_completed。
- r46：本地、有界、只读的 root collector（setns 到 PID 1），抓 qseecomd 退出
  原因、keymaster/keystore2 首错、真实 `/data`/FBE、binder 服务表。
- r47：给 5.15 补 qseecom/TEE 通路（优先移植 4.19 vendor 驱动）。

## 证据

- `post/fx3adb.txt`：126 条 FX3ADB 事件（来自 reserve5 tail）
- `post/triage.txt`：UID 2000 只读 triage（19.26 s 起，45 s 预算）
- `post/tail-post.bin`：2 MB tail，`302472cf…`
- `post/oplusreserve5-post.img`：64 MB 全量，`53618bb9…`（在 8T 上）
- `post/identity-post.txt`：stock 4.19 回退身份（boot_id `166402bf…`）
- `post/run.log`、`post/pre.sha256`：8T runner 现场（卡在 getvar 前）
