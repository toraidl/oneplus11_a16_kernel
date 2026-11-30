# Phase2 ICC/SS R4′（r4p）trace 窗口修正离线构建报告

日期：2026-11-30  
任务目录：`/home/bruce/kernel_build/fx3_device_analysis/phase2-icc-r4p-20261130/`  
性质：**纯离线构建/静态审计**。未执行 adb、fastboot、su、刷写、启动或任何设备分区操作；未做 git 提交。所有任务写入均限制在本任务目录。

## 0. 结论

R4′ 离线构建成功，`tools/audit.py` **129/129** 项检查通过。R4′ 以实机已通过 ADB/ICC、但 trace 起点过晚的 R4 为基座，只对 initramfs 的 `/init` 做单变量时序修正和 cmd-db 只读映射增强：kernel、DTB、cmdline、41 个模块字节、模块顺序、USB 供应链、SMMU、f_fs ADB、ACM fallback、真实 pullup、60 秒 window、phase2-exit/kexec 链路均保持 R4 字节/逻辑不变。

| 项 | 结果 |
|---|---|
| 镜像 | `candidate/phase2-icc-r4p.img` |
| SHA256 | `41b177932f1f82ed43eade604bb841d21cc0884c0a6dfc72a7fcc44c10b7ceea` |
| 大小 | 77,660,160 B |
| R4 基座镜像 | `3f7e1d6f03b044953a1607793030dd6e1c20ddabaec586cdf38911841e879b76` |
| R3 基线镜像 | `2c75576bd04ee6a01111e95005c320bb05aae6dc3a827b608ba2fc0c0a58967e` |
| kernel | `5e97d120678e6f38fb65c334d1e3a7866d92d9263ad7c48401ad4b8c763aebf4`，与 R4/R3 字节相同 |
| DTB | `49a1b51a2cb2b21579fb9fc1d310aef8ec51d82a7b36d77c04d8e60344dc2fef`，与 R4/R3 字节相同 |
| cmdline | `91fce6a370f0f8d4cba3a7685c3db05a90fae7554498a9d4e19c3024914b1e27`，与 R4/R3 字节相同 |
| init 源码 | `011920191da2fbb114ccdbad2aff0d6040a2cb5325fc14517a2c249ea4145b35`，163,536 B |
| init ELF | `02de37ed32e9c2dbb5955ce424992cf80c50dfe5447de3e472c3ced6d4bbaa20`，184,616 B |
| initramfs cpio | `f76de0a67620356c93518c5781cbf06dec0f9e1dc7f7a291323ddd2f8d29fa63` |
| initramfs cpio.gz | `1ae64018f345cf080e0a4207ce1edd050faed33db1606b679c1134b14b3f1678` |
| 模块 | 41/41 与 R4/R3 字节相同 |
| ABI | 2039 versioned imports；0 mismatch；0 untracked；`module_layout 0x0222dd63` 41/41 |
| 确定性 | audit 内二次构建，image/cpio/gz/init/source/patch 哈希不变 |

## 1. R4′ 相对 R4 的 init 改动

完整 diff 固定在 `init-diff-vs-r4.patch`（`candidate/init-diff-vs-r4.patch` 是同字节副本）。audit 重新生成 R4→R4′ source diff 并与 patch 逐字节比较通过；patch 中没有添加/删除任何 `loadrep`、qnoc、DWC3、SMMU、f_fs、ACM、`write_UDC` 供应链语句。

### 1.1 唯一时序变量：trace start 前移

R4 在 `adb_setup_gadget()` 内、`write_UDC` 紧邻前调用 `fx3_trace_start()`，实机时间为 19.517 s；但 qnoc provider 注册约 15.802–15.804 s、apps-SMMU 关键窗口约 15.810 s、DWC3 low-power exit 约 16.497 s，所以 R4 只有 trace 表头。

R4′ 已删除 `adb_setup_gadget()` 中的该调用，helper 本体保留；生成的 init 中唯一调用现在位于：

```c
loadrep("/modules/icc-rpmh.ko");
fx3_trace_start();
/* qnoc-qos must precede qnoc-kona ... */
loadrep("/modules/qnoc-qos.ko");
```

因此 trace 在 qnoc provider 注册前开启，DWC3 和 apps-SMMU 的 ICC/RPMh 窗口仍在之后发生。`fx3_trace_start();` 全源码恰好一次；`adb_setup_gadget()` 中不再出现该调用，`link_ffs_adb` → `write_UDC` → `verify_UDC` 顺序不变。

### 1.2 标准 trace enable 顺序

`fx3_trace_start()` 现在按以下顺序执行：

1. `buffer_size_kb=8192`；失败仍只记录 `buffer_rc`，不作为 fatal `rc`；
2. `tracing_on=0`，新增 `off_rc` 记录；
3. 以 `O_WRONLY|O_TRUNC` 打开 `trace` 清空 ring buffer；
4. 逐个写 1 启用五个 event：
   - `events/interconnect/icc_set_bw/enable`
   - `events/interconnect/icc_set_bw_end/enable`
   - `events/interconnect_qcom/bcm_voter_commit/enable`
   - `events/rpmh/rpmh_send_msg/enable`
   - `events/rpmh/rpmh_tx_done/enable`
5. 最后 `tracing_on=1`。

启动日志仍为一行 `FX3TRACE: start rc=... root=... buffer_rc=... clear_rc=... on_rc=... ev_*...`，R4′ 在 `buffer_rc` 后增加 `off_rc`。`rc` 覆盖 off/clear/五个 event/on 的第一个失败；buffer 失败仍非 fatal。tracefs 选择逻辑不变：优先 `/sys/kernel/tracing`，fallback `/sys/kernel/debug/tracing`，不可用只打印 `FX3TRACE: unavailable`。

### 1.3 新增 FX3CMDB 一次性 dump

新增 `fx3_cmddb_dump()`：

- 只读打开 `/sys/kernel/debug/cmd-db`；该文件由内核 `cmd_db_debugfs_dump` 提供，条目文本格式为 `0x%05x: ID [aux]`；
- 使用固定 `char chunk[2048]` 以 2 KiB 块流式读取，不把整个文件放入内存；
- 每个内容行逐行加前缀 `FX3CMDB: `；不可打印字符替换为 `?`，过长行加 `...`；
- 内容输出预算为 32,768 B，并为 `truncated` 和 final summary 保留 192 B；溢出时打印 `FX3CMDB: truncated` 并停止；
- 结尾打印 `FX3CMDB: lines=N bytes=B total_bytes=T`；
- 文件不存在或打不开时打印 `FX3CMDB: unavailable`，随后给 zero summary；不 sleep、不 ppoll、不重试、不阻塞、不影响启动链路；
- `fx3_cmddb_dump_done` 保证整 boot 只 dump 一次。

计数定义：`bytes=B` 统计实际输出的内容行字节（含 `FX3CMDB: ` 前缀；若截断也含 `FX3CMDB: truncated`），不含 final summary；`total_bytes=T` 统计停止前已从 cmd-db 读取的字节。final summary 在保留预算内输出，因此总 `FX3CMDB` 输出仍低于 32,768 B。

调用点没有新增任何 ADB 状态机分支：只在原 `phase2_icc_and_trace_dump()` 内追加 `fx3_cmddb_dump()`，顺序为：

```c
phase2_icc_dump_summary();
fx3_trace_dump();
fx3_cmddb_dump();
```

所以触发时机与 R3 的 FX3ICC dump、R4 的 FX3TRACE dump 完全相同：首个主机 ADB `CNXN` 后满 2 秒，或 `phase2-exit` 先到时在 `window exit=requested` 前补做。

### 1.4 phase 标记

仅把信息性 phase 字符串从 `gadget=functionfs-adb+icc-r4` 改为 `gadget=functionfs-adb+icc-r4p`，便于在 pstore 中区分镜像；不影响执行路径。

## 2. 字节级和结构审计

`candidate/evidence/static-checks.json`：129/129 通过。关键结果：

1. boot magic `ANDROID!`、header v2、page 4096 正确；
2. boot image 中 kernel/ramdisk/dtb 三段回读哈希分别等于独立文件；
3. `kernel.Image`、`dtb-v3e.dtb`、`cmdline.txt` 与 R4 和 R3 candidate 字节逐一相等；
4. R4/R4′ cpio 条目名与顺序完全一致；除 `init` 外所有 payload 和 metadata 完全一致；`init` metadata 除文件 size 字段外一致；相对 R3，非 init payload/metadata 也同样一致；
5. 41 个模块集合相同且逐字节相同；无 `dwc3-no-pullup.ko`；`arm_smmu.ko` 仍为 pin 住 hash `926183900bf8cb83bd56f807644aa60a27546a7086eda1be4b1735241cf04b86`；两个 qnoc 模块 hash 仍为 R4/R3 pin；
6. 模块 ABI：2039 imports、0 mismatch、0 untracked、`0x222dd63` 41/41；
7. init 模块顺序保持 `qcom_rpmh` < early `arm_smmu` < `gcc-sm8250` < `icc-bcm-voter` < `icc-rpmh` < `fx3_trace_start()` < `qnoc-qos` < `qnoc-kona` < `dwc3-msm`；
8. f_fs ADB、ACM fallback、真实 pullup、60 秒 window、phase2-exit/kexec 均在；
9. 无 D1/D0 `apps_smmu_not_bound` / `DWC3-CHAIN skipped` 分支；
10. trace start 全源码仅一次，位于 `icc-rpmh` 后、`qnoc-qos` 前；trace dump 和 cmd-db dump 均有一次性 guard；
11. 第二次构建字节级确定，包括 image/cpio/gz/init/source/patch。

模块逐项 SHA256 见顶层 `evidence.json` 的 `module_hashes`；cpio 对照见 `candidate/evidence/cpio-diff-vs-r4.json` 和 `candidate/evidence/cpio-diff-vs-r3.json`；ABI 细节见 `candidate/evidence/module-abi-audit.json`。

## 3. 设备运行预期锚点（不在本任务执行）

成功路径预期按时间顺序看到：

1. R3/R4 既有锚点继续出现：5 个 qnoc provider、HSPHY/SSPHY/DWC3 bound、`write_UDC rc=13`、`verify_UDC rc=0`、`gadget result=BOUND`、`udc_speed_after`；
2. `FX3TRACE: start rc=0 ... off_rc=0 ... ev_icc_set_bw=0 ev_icc_set_bw_end=0 ev_bcm_voter_commit=0 ev_rpmh_send_msg=0 ev_rpmh_tx_done=0` 应出现在 `qnoc-qos/qnoc-kona` 加载前，因而早于 qnoc provider 注册约 15.8 s；不应再出现 R4 的 19.517 s 晚启动窗口。`root` 可为 `/sys/kernel/tracing` 或 fallback `/sys/kernel/debug/tracing`；
3. `icc_set_bw` 应包含 `a600000.ssusb` 三条 NOMINAL 请求，预期 avg/peak 组合为 `1,000,000/1,250,000`、`0/2400`、`0/40000`；还应看到 `15000000.apps-smmu` 的 tag3 `0/1000`；
4. `rpmh_send_msg` 在本 boot 预期只出现 AMC/ACTIVE-only。keepalive BCM 的 data 预期 `0x2FA03E80`（bit29 valid，x=y=16000）；每个 VCD 最后一条带 commit 位时预期 `0x6FA03E80`（bit30 commit 外加 bit29 valid）；
5. 每个 AMC 请求应有对应 `rpmh_tx_done`；不应出现 `Error sending AMC RPMH requests`；
6. `FX3CMDB` 应给出 BCM 名称到 RPMh 地址的映射，用于解释 `rpmh_send_msg addr`。主机侧已有 `cmddb-device.hex` 静态参考显示的候选映射为：`MC0=0x50000`、`SH0=0x50004`、`SH4=0x50014`、`SN0=0x50028`、`SN7=0x50044`、`CN0=0x50074`、`SN11=0x500a4`；实机以 FX3CMDB dump 为准；
7. 结尾应恰好一次 `FX3CMDB: lines=N bytes=B total_bytes=T`；若 cmd-db debugfs 不存在，非致命锚点是 `FX3CMDB: unavailable` 加 zero summary；
8. 结尾应恰好一次 `FX3TRACE: lines=N bytes=B total_bytes=T`；若事件量超过 64 KiB 输出预算，可出现 `FX3TRACE: truncated`，但位于窗口最前面的 qnoc/USB 事件应优先保留。

### 解释边界

- `bcm_voter_commit` 只记录 `cmd[0]`：msm-kernel `qcom_icc_bcm_log()` 虽然按 count 循环，但每次把同一个 `cmd` 指针传给 tracepoint。因此不要把 `bcm_voter_commit` 的条数当作 BCM 个数或逐 BCM 值；逐命令地址/数据必须以 `rpmh_send_msg` 为准。
- WAKE/SLEEP batch 在 `rpmh_write_batch()` 中先进 cache；在 `lpm_levels.sleep_disabled=1` 的本次 boot 下不会到低功耗 flush，所以 trace 预期只应看到 AMC/ACTIVE-only。
- 严格说，`0x2fa03e80`/`0x6fa03e80` 是 BCM TCS **data** 编码，不是 cmd-db 中的地址。FX3CMDB 提供的是 `addr`（如 `0x50028`）到 BCM 名称（如 `SN0`）的映射；data 需要按 valid/commit/x/y bitfield 单独解码。

## 4. 回退阶梯

任何 reset/oops/RPMh 错误/DWC3 不绑定/主机不枚举即停止，不自动重试：

1. 已实机通过 ADB/ICC 的 R4：`phase2-icc-r4.img` `3f7e1d6f03b044953a1607793030dd6e1c20ddabaec586cdf38911841e879b76`；
2. R3：`phase2-icc-r3.img` `2c75576bd04ee6a01111e95005c320bb05aae6dc3a827b608ba2fc0c0a58967e`；
3. R2：`phase2-icc-r2.img` `356faeb7297b68c9a83a8bd354ec0822ff537038808aad5dd34d90e26996be62`；
4. S2/M4：`s2-iommus.img` `3aacacb2c6323a596da96300d505ba1e3ad4520a82ed44ca138782eade901a6d`；
5. ADB 验证基线：Phase2 ADB R2 `b182e2fb8a4b798352c171f8058daa02032883edcf4d204729291ea1a3caedbf`；
6. M5c ACM 数据面基线：`4863389271b18f4e8813741b79cde790088a458c50e28ad2ad398885e0cb66d3`；
7. 最后回 stock。

## 5. 最大风险

最大风险是观测窗口前移后，`rpmh_send_msg` 不再只覆盖 USB 附近几秒，而会覆盖 qnoc 注册后的更多启动流量；64 KiB FX3TRACE 过滤输出预算或 8 MiB per-cpu ring buffer 仍可能溢出/截断。由于关键 qnoc/USB 事件位于窗口最前，截断通常优先损失后续事件，但不能保证完整。其次是 8192 KiB per-cpu buffer 在 8 核设备上有瞬时内存压力；失败为非 fatal，但成功分配仍可能挤占 initramfs 阶段内存。FX3CMDB 本身只读且有 32 KiB cap，主要风险是超大 dump 被截断或 cmd-db debugfs 缺失导致只能得到 `unavailable`，不影响 ADB/ICC 主链路。
