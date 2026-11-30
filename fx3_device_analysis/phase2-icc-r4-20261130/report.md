# Phase2 ICC/SS R4 只读 trace 仪表离线构建报告

日期：2026-11-30  
任务目录：`/home/bruce/kernel_build/fx3_device_analysis/phase2-icc-r4-20261130/`  
性质：**纯离线构建/静态审计**。未执行 adb、fastboot、su、刷写、启动或任何设备分区操作；未做 git 提交。所有写入均限制在本任务目录。

## 0. 结论

R4 离线构建成功，`tools/audit.py` **95/95** 项检查通过。R4 是在已实机通过的 Phase2 ICC R3 上只替换 initramfs 的 `/init` 形成的只读 trace 观测版本；kernel、DTB、cmdline、41 个模块字节、模块顺序、USB 供应链、SMMU、f_fs ADB、ACM fallback、真实 pullup、60 秒 window、phase2-exit/kexec 链路均保持不变。

| 项 | 结果 |
|---|---|
| 镜像 | `candidate/phase2-icc-r4.img` |
| SHA256 | `3f7e1d6f03b044953a1607793030dd6e1c20ddabaec586cdf38911841e879b76` |
| 大小 | 77,660,160 B |
| R3 基线镜像 | `2c75576bd04ee6a01111e95005c320bb05aae6dc3a827b608ba2fc0c0a58967e` |
| kernel | `5e97d120678e6f38fb65c334d1e3a7866d92d9263ad7c48401ad4b8c763aebf4`，与 R3 字节相同 |
| DTB | `49a1b51a2cb2b21579fb9fc1d310aef8ec51d82a7b36d77c04d8e60344dc2fef`，与 R3 字节相同 |
| init 源码 | `562ac19f1b95f133c1eaacb6081f700e3c5c60790131820b822861085f3dcdfa`，160,529 B |
| init ELF | `28317949fd5eca9e7fad7c23106cfc62e72424d11a238540015ef22d6914b942`，181,048 B |
| initramfs cpio | `efb46dfe13f5b1824d5189bf5e4cdeee81f715c7a8655ec34504128db066f6ea` |
| initramfs cpio.gz | `f7023232e1c953ecef75c98f0a2f1fafae44a1a77d760744fdadd668152544a1` |
| 模块 | 41/41 与 R3 字节相同 |
| ABI | 2039 versioned imports；0 mismatch；0 untracked；`module_layout 0x0222dd63` 41/41 |
| 确定性 | audit 内二次构建，image/cpio/gz/init/source 哈希不变 |

## 1. R4 相对 R3 的 init 改动

完整 diff 固定在 `candidate/init-diff-vs-r3.patch`。audit 确认删除行只有：两个被替换为组合 dump 的 `phase2_icc_dump_summary();` 调用点和一行 icc-r3 版本字符串；没有任何 `loadrep`、qnoc、DWC3、SMMU、f_fs、ACM、`write_UDC` 供应链语句被删除或改写。

### 1.1 tracefs 初始化

新增 `fx3_trace_select_root()`：

1. 优先使用 `/sys/kernel/tracing`；若 `events` 尚不可见，则尝试在该路径挂载 `tracefs`；
2. 若仍不可用，补挂 `debugfs` 并检查 `/sys/kernel/debug/tracing`；必要时在该 fallback 路径挂载 `tracefs`；
3. 两者都不可用时只打印一次 `FX3TRACE: unavailable`，继续原启动链路，不 panic、不阻塞、不改变 ADB/ACM fallback。

### 1.2 `fx3_trace_start()`

在 `adb_setup_gadget()` 内、`link_ffs_adb` 完成后、`adb_write_str(ADB_GADGET "/UDC", ADB_UDC_NAME "\n")` 的紧邻前一行调用。该位置不早于真实 UDC 写入，覆盖 DWC3 runtime resume 触发的 `icc_set_bw()` 窗口。

启动序列：

- 写 `buffer_size_kb=8192`；失败只记录 `buffer_rc`，不计入 fatal `rc`；
- 以 `O_WRONLY|O_TRUNC` 打开 `trace` 清空 ring buffer；
- 写 `tracing_on=1`；
- 逐个写 1 启用：
  - `events/interconnect/icc_set_bw/enable`
  - `events/interconnect/icc_set_bw_end/enable`
  - `events/interconnect_qcom/bcm_voter_commit/enable`
  - `events/rpmh/rpmh_send_msg/enable`
  - `events/rpmh/rpmh_tx_done/enable`
- 打印 `FX3TRACE: start rc=... root=... buffer_rc=... clear_rc=... on_rc=... ev_*=...`。`rc` 是第一个非 buffer 写失败；全部关键写成功时为 0。

内核源码静态确认：`drivers/interconnect/trace.h` 提供 `icc_set_bw`/`icc_set_bw_end`；`drivers/interconnect/qcom/trace.h` 提供 `bcm_voter_commit`；`drivers/soc/qcom/trace-rpmh.h` 提供 `rpmh_send_msg`/`rpmh_tx_done`。dist 配置含 `CONFIG_TRACING=y`、`CONFIG_EVENT_TRACING=y`、`CONFIG_DEBUG_FS=y`，未启用 function tracer，但 event tracing 可用。

### 1.3 `fx3_trace_dump()`

- 先写 `tracing_on=0`，再打开并读取 `trace`；
- 以 2048 B chunk 流式读取，不把整个 trace 文件放入内存；
- 只输出行内包含 `icc_set_bw`、`bcm_voter_commit`、`rpmh_send_msg`、`rpmh_tx_done` 的 trace 行；`icc_set_bw_end` 因前缀关系也会被 `icc_set_bw` 过滤命中；
- 每个内容行前缀 `FX3TRACE: `；每行最多保留约 960 个 payload 字符，超出加 `...`；
- 内容输出预算 65,536 B，并为 truncated/final 两行保留 192 B；某条相关行无法放入预算时打印 `FX3TRACE: truncated` 并停止读取；
- 结尾打印 `FX3TRACE: lines=N bytes=B total_bytes=T`；
- `fx3_trace_dump_done` 保证整个 boot 只 dump 一次；tracefs 不可用或 trace 打开失败时也会给出 zero summary，不影响启动。

计数定义：`bytes=B` 统计实际输出的过滤行字节（含 `FX3TRACE: ` 前缀；若发生截断也含 `FX3TRACE: truncated`），`total_bytes=T` 统计停止前扫描过的 trace 字节；final summary 行在保留预算内但不计入 B。

### 1.4 调用时机

R3 的 CNXN+2s 逻辑不变。两处原 `phase2_icc_dump_summary();` 改为 `phase2_icc_and_trace_dump();`：

- 首个主机 ADB `CNXN` 后满 2 秒；
- 若 `phase2-exit` 先到，则在打印 `window exit=requested` 前补做。

组合 helper 固定顺序为先 `phase2_icc_dump_summary()`、后 `fx3_trace_dump()`。因此 R3 ICC summary 证据保留，随后立即关闭 tracing 并输出 trace。没有 CNXN 时仍不 dump，与 R3 一致。

### 1.5 版本标记

仅把信息性 phase 字符串从 `gadget=functionfs-adb+icc-r3` 改为 `gadget=functionfs-adb+icc-r4`，便于在 pstore 中区分镜像；不影响执行路径。

## 2. 字节级和结构审计

`candidate/evidence/static-checks.json`：95/95 通过。关键结果：

1. boot magic `ANDROID!`、header v2、page 4096 正确；
2. boot image 中 kernel/ramdisk/dtb 三段回读哈希分别等于独立文件；
3. `kernel.Image`、`dtb-v3e.dtb`、`cmdline.txt` 与 R3 字节逐一相等；
4. R3/R4 cpio 条目名与顺序完全一致；除 `init` 外所有 payload 和 metadata 完全一致；`init` metadata 除文件 size 字段外一致；
5. 41 个模块集合相同且逐字节相同；无 `dwc3-no-pullup.ko`；`arm_smmu.ko` 仍为 pin 住 hash `926183900bf8cb83bd56f807644aa60a27546a7086eda1be4b1735241cf04b86`；两个 qnoc 模块 hash 仍为 R3/R2 pin；
6. 模块 ABI：2039 imports、0 mismatch、0 untracked、`0x222dd63` 41/41；
7. init 模块顺序保持 early `arm_smmu` < `gcc-sm8250` < `icc-rpmh` < `qnoc-qos` < `qnoc-kona` < `dwc3-msm`；
8. f_fs ADB、ACM fallback、真实 pullup、60 秒 window、phase2-exit/kexec 均在；
9. 无 D1/D0 `apps_smmu_not_bound` / `DWC3-CHAIN skipped` 分支；
10. trace start 全源码仅一次，位于 `link_ffs_adb` 后、`write_UDC` 前；trace dump 有一次性 guard；
11. 第二次构建字节级确定。

模块逐项 SHA256 见顶层 `evidence.json` 的 `module_hashes`；cpio 对照见 `candidate/evidence/cpio-diff-vs-r3.json`；ABI 细节见 `candidate/evidence/module-abi-audit.json`。

## 3. 设备运行预期锚点（不在本任务执行）

成功路径预期按时间顺序看到：

1. R3 既有锚点继续出现：5 个 qnoc provider、HSPHY/SSPHY/DWC3 bound、`write_UDC rc=13`、`verify_UDC rc=0`、`gadget result=BOUND`、`udc_speed_after`；
2. 在 `write_UDC` 紧邻前出现一次：  
   `FX3TRACE: start rc=0 root=/sys/kernel/tracing ... ev_icc_set_bw=0 ev_icc_set_bw_end=0 ev_bcm_voter_commit=0 ev_rpmh_send_msg=0 ev_rpmh_tx_done=0`  
   若使用 fallback，`root` 可为 `/sys/kernel/debug/tracing`；`buffer_rc` 非零只表示 8192 KiB per-cpu buffer 设置失败，不应使 `rc` 失败；
3. 首个 ADB CNXN+2s 或 exit 前先出现 R3 的 `FX3ICC: lines=N total_lines=M bytes=B`；
4. 随后出现 trace 行，关键锚点包括：  
   - `FX3TRACE: ... icc_set_bw: path=... dev=a600000.ssusb node=... avg_bw=... peak_bw=... agg_avg=... agg_peak=...`  
   - `FX3TRACE: ... icc_set_bw_end: path=... dev=a600000.ssusb ret=0`  
   - `FX3TRACE: ... bcm_voter_commit: RPMH_ACTIVE_ONLY_STATE cmd_addr=0x... cmd_data=0x... cmd_wait=...`（也可能有 WAKE/SLEEP state）  
   - `FX3TRACE: ... rpmh_send_msg: ... send-msg: tcs(m): ... cmd(n): ... msgid: 0x... addr: 0x... data: 0x... complete: ...`  
   - `FX3TRACE: ... rpmh_tx_done: ... ack: tcs-m: ... addr: 0x... data: 0x...`
5. 结尾恰好一次：`FX3TRACE: lines=N bytes=B total_bytes=T`；正常事件量下不应需要 `FX3TRACE: truncated`；
6. 若 tracefs 不可用，锚点为 `FX3TRACE: unavailable`，后续 `FX3TRACE: lines=0 bytes=0 total_bytes=0`，但 USB/ADB 流程仍应按 R3 继续。

解释边界：`icc_set_bw` 证明 interconnect core request/aggregation；`bcm_voter_commit` 证明 qcom ICC BCM voter 已形成 TCS 提交；`rpmh_send_msg`/`rpmh_tx_done` 才是 RPMh 写命令/完成链路的直接证据。注意当前 msm-kernel `bcm-voter.c` 的 trace loop 每次传同一个 `cmd` 指针，成批命令时多条 `bcm_voter_commit` 可能重复第一条命令；逐命令地址/数据应以 `rpmh_send_msg` 为准。

## 4. 回退阶梯

任何 reset/oops/RPMh 错误/DWC3 不绑定/主机不枚举即停止，不自动重试：

1. 首选回退已实机通过 R3：`phase2-icc-r3.img` `2c75576bd04ee6a01111e95005c320bb05aae6dc3a827b608ba2fc0c0a58967e`；
2. R2：`phase2-icc-r2.img` `356faeb7297b68c9a83a8bd354ec0822ff537038808aad5dd34d90e26996be62`；
3. S2/M4：`s2-iommus.img` `3aacacb2c6323a596da96300d505ba1e3ad4520a82ed44ca138782eade901a6d`；
4. ADB 验证基线：Phase2 ADB R2 `b182e2fb8a4b798352c171f8058daa02032883edcf4d204729291ea1a3caedbf`；
5. M5c ACM 数据面基线：`4863389271b18f4e8813741b79cde790088a458c50e28ad2ad398885e0cb66d3`；
6. 最后回 stock。

## 5. 最大风险

最大风险是 8192 KiB per-cpu trace buffer 在 8 核设备上可能带来显著瞬时内存压力；失败已被设计为非 fatal，但若成功分配仍可能挤占 initramfs 阶段内存。其次是 2 秒窗口不是硬件同步：若 DWC3 runtime resume/ICC vote 很晚发生或 runtime PM 快速回落，trace 可能只捕获部分事件。R3 ICC dump 与 R4 trace dump 合计最坏约 128 KiB kmsg，也可能挤压 pstore 环形缓冲中的早期日志。最后，`bcm_voter_commit` 内核 trace 自身有重复首命令的实现瑕疵，批量 RPMh 地址/数据必须以 `rpmh_send_msg` 和 `rpmh_tx_done` 交叉确认。
