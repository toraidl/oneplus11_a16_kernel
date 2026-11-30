# Phase2 ICC/SS R3 只读仪表离线构建报告

日期：2026-11-30  
任务目录：`/home/bruce/kernel_build/fx3_device_analysis/phase2-icc-r3-20261130/`  
性质：**纯离线构建/静态审计**。未执行 adb、fastboot、su、刷写、启动或任何设备分区操作；未做 git 提交。所有写入均限制在本任务目录。

## 0. 结论

R3 离线构建成功，`tools/audit.py` **61/61** 项检查通过。R3 是在已实机通过的 Phase2 ICC R2 上只替换 initramfs 的 `/init` 形成的只读观测版本；kernel、DTB、cmdline、41 个模块字节、模块顺序、USB 供应链、SMMU、f_fs ADB、ACM fallback、真实 pullup、60 秒 window、phase2-exit/kexec 链路均保持不变。

| 项 | 结果 |
|---|---|
| 镜像 | `candidate/phase2-icc-r3.img` |
| SHA256 | `2c75576bd04ee6a01111e95005c320bb05aae6dc3a827b608ba2fc0c0a58967e` |
| 大小 | 77,660,160 B |
| R2 基线镜像 | `356faeb7297b68c9a83a8bd354ec0822ff537038808aad5dd34d90e26996be62` |
| kernel | `5e97d120678e6f38fb65c334d1e3a7866d92d9263ad7c48401ad4b8c763aebf4`，与 R2 字节相同 |
| DTB | `49a1b51a2cb2b21579fb9fc1d310aef8ec51d82a7b36d77c04d8e60344dc2fef`，与 R2 字节相同 |
| init 源码 | `71fac46724d9e6e88a4794e12b86a51b1b9d4479ef1fcb9ec3b657c6eaad3101`，151,797 B |
| init ELF | `5963ee877c7ea7f50241af452b1ca24313eaac2b466a0e237e18e9f7217ba411`，170,200 B |
| initramfs cpio | `b2c7b8b5fb1982cc4710f0e65b617b0a6a466a6de051440297f555d474ba916f` |
| initramfs cpio.gz | `546feab07b933f13395d2fa351158c851918a2a474d540987495129a1c4cd4ef` |
| 模块 | 41/41 与 R2 字节相同 |
| ABI | 2039 versioned imports；0 mismatch；0 untracked；`module_layout 0x0222dd63` 41/41 |
| 确定性 | audit 内二次构建，image/cpio/gz/init/source 哈希不变 |

## 1. R3 相对 R2 的 init 改动

完整 diff 固定在 `candidate/init-diff-vs-r2.patch`，只有 5 个预期 hunk。audit 确认没有删除或改写任何 `loadrep`、qnoc、DWC3、SMMU、f_fs、ACM、write_UDC 供应链语句。

### 1.1 ICC interconnect_summary 一次性 dump

新增 `phase2_icc_dump_summary()`：

- 读取 `/sys/kernel/debug/interconnect/interconnect_summary`；如路径尚不可见，先执行与 R2 后期诊断相同的 debugfs mount 补全，再尝试打开。
- 用 2 KiB chunk 循环读完整文件，不是单次 4 KiB 截取；第一遍统计总字节和总行数，并最多缓存 65,536 B。
- `<= 64 KiB`：`mode=full`，逐行完整输出；`> 64 KiB`：重新打开并流式过滤，仅输出行内含 `usb`、`dwc3`、`smmu`、`mem`、`ebi`、`ipa` 的行（ASCII 大小写不敏感），避免超长线/超大文件丢证据或刷爆日志。
- 每个内容行前缀均为 `FX3ICC: `；结尾输出 `FX3ICC: lines=N total_lines=M bytes=B`。在 filtered 模式下，`lines=N` 是实际输出的相关行数，`total_lines=M` 是文件总行数。
- `icc_dump_done` 保证整个 boot 只 dump 一次。
- open/read 失败时只打印 `FX3ICC: dump rc=<负数 errno>` 并返回，不 panic、不重试、不阻塞启动。

### 1.2 CNXN 后延迟 2 秒的调用点

`adb_serve()` 主循环记录第一个主机 `CNXN` 的 monotonic 时间；ADB packet pump 仍按原逻辑运行。第一次 `CNXN` 后满 2 秒调用一次 ICC dump，使 USB enumeration、DWC3 runtime resume 及相应 `icc_set_bw()` 有完成窗口。

如果主机在 2 秒内已经发出 `phase2-exit`，循环会在打印 `window exit=requested` 和退出前补做这一次 dump；因此调用仍满足“主机 CNXN 已建立之后、phase2-exit 之前”。若整个 60 秒 window 没有 CNXN，则不 dump。

### 1.3 UDC 实际枚举速度采样

删除 R2 的即时 `FX3P2: udc_speed current=UNKNOWN ...` 观测点。R3 在 `FX3ADB: gadget result=BOUND` 之后、`adb_serve()` 之前：

- 轮询 `/sys/class/udc/a600000.dwc3/current_speed`、`maximum_speed`、`state`；
- 40 次循环、每次 250 ms，睡眠预算 10 秒；
- 内核实际 not-attached 字符串是 `not attached`，同时兼容 ABI 文档中的 `not-attached`；
- 若到达 `configured`，或进入其他非 detached 状态且 current speed 已知，则停止等待；
- 只打印一次：`FX3P2: udc_speed_after current=<speed> maximum=<max> state=<state>`；
- 超时或未 attach 时强制 `current=unknown`，state 取最后读值，继续进入 ADB window，不改变成败判定、不退出。

### 1.4 版本标记

仅把信息性 phase 字符串从 `gadget=functionfs-adb+icc-r2` 改为 `gadget=functionfs-adb+icc-r3`，便于在 pstore 中区分镜像；不影响执行路径。

## 2. 字节级和结构审计

`candidate/evidence/static-checks.json`：61/61 通过。关键结果：

1. boot magic `ANDROID!`、header v2、page 4096 正确；
2. boot image 中 kernel/ramdisk/dtb 三段回读哈希分别等于独立文件；
3. `kernel.Image`、`dtb-v3e.dtb`、`cmdline.txt` 与 R2 字节逐一相等；
4. R2/R3 cpio 条目名与顺序完全一致；除 `init` 外所有 payload 和 metadata 完全一致；`init` metadata 除文件 size 字段外一致；
5. 41 个模块集合相同且逐字节相同；无 `dwc3-no-pullup.ko`；`arm_smmu.ko` 仍为 pin 住 hash `926183900bf8cb83bd56f807644aa60a27546a7086eda1be4b1735241cf04b86`；两个 qnoc 模块 hash 仍为 R2 pin；
6. 模块 ABI：2039 imports、0 mismatch、0 untracked、`0x222dd63` 41/41；
7. init 模块顺序保持 early `arm_smmu` < `gcc-sm8250` < `icc-rpmh` < `qnoc-qos` < `qnoc-kona` < `dwc3-msm`；
8. f_fs ADB、ACM fallback、真实 pullup、60 秒 window、phase2-exit/kexec 均在；
9. 无 D1/D0 `apps_smmu_not_bound` / `DWC3-CHAIN skipped` 分支；
10. 第二次构建字节级确定。

模块逐项 SHA256 见顶层 `evidence.json` 的 `module_hashes`；cpio 对照见 `candidate/evidence/cpio-diff-vs-r2.json`；ABI 细节见 `candidate/evidence/module-abi-audit.json`。

## 3. 设备运行预期锚点（不在本任务执行）

在当前已知的 Bus 005/480M 主机拓扑下，预期：

1. R2 既有锚点继续出现：5 个 qnoc provider、`PDPHY-IIO-GATE PASS`、`SSPHY-WAIT BOUND`、DWC3 bound、`write_UDC rc=13`、`verify_UDC rc=0`、`gadget result=BOUND`；
2. 不再出现旧的 `FX3P2: udc_speed current=UNKNOWN ...`；
3. 应出现一次：`FX3P2: udc_speed_after current=high-speed maximum=super-speed state=configured`。若采样停在 `default`/`addressed` 等非 detached 状态但 speed 已为 `high-speed`，也符合本仪表的停止条件；若 cable/host 未接入，则应为 `current=unknown state=not attached`；
4. 主机 ADB `CNXN` 后约 2 秒应出现一次 `FX3ICC: dump mode=full bytes=<n> total_lines=<n>`；若文件超过 64 KiB 则为 `mode=filtered`；
5. `FX3ICC: ` 行中应能看到 `a600000.ssusb` consumer 行。该 consumer 的 avg/peak 非零是 dwc3 runtime resume 后 `icc_set_bw()` 已走到 interconnect core 的直接证据；
6. 应检查 usb-ddr 聚合路径上的 USB3_0/master usb 与 EBI/DDR 节点、usb-ipa/IPA_CFG 相关节点、ddr-usb/USB3_0 相关节点的 avg/peak 是否非零；
7. 成功路径只出现一次 `FX3ICC: lines=N total_lines=M bytes=B`，不应出现 `FX3ICC: dump rc=<err>`；
8. 若主机仍是 Bus 005 HS-only 端口，`current=high-speed` 是正确结果，不能解释为 SS 失败；SS 只能换到 10000M root hub 端口后另测。

解释边界：`interconnect_summary` 证明 interconnect core 中 request/aggregation 值；它比“provider 注册/no lookup error”更强，但仍不是 RPMh TCS 硬件 trace。若需要证明最后一级 BCM/RPMh 提交，还需独立 trace 证据。

## 4. 回退阶梯

任何 reset/oops/RPMh 错误/DWC3 不绑定/主机不枚举即停止，不自动重试：

1. 首选回退已实机通过 R2：`phase2-icc-r2.img` `356faeb7297b68c9a83a8bd354ec0822ff537038808aad5dd34d90e26996be62`；
2. S2/M4：`s2-iommus.img` `3aacacb2c6323a596da96300d505ba1e3ad4520a82ed44ca138782eade901a6d`；
3. ADB 验证基线：Phase2 ADB R2 `b182e2fb8a4b798352c171f8058daa02032883edcf4d204729291ea1a3caedbf`；
4. M5c ACM 数据面基线：`4863389271b18f4e8813741b79cde790088a458c50e28ad2ad398885e0cb66d3`；
5. 最后回 stock。

## 5. 最大风险

最大风险是“2 秒”只是工程上的时序窗口而不是与 DWC3 runtime resume 的硬同步：若 `icc_set_bw()` 更晚发生、runtime PM 又很快回落，或局部 qnoc 图/同步状态使 aggregate 显示与预期不同，R3 可能仍读到零票。其次是完整 dump 在极端大 summary 下会带来较多 kmsg 行；已用 64 KiB 过滤阈值和一次性 guard 控制，但 pstore 环形缓冲仍可能挤压早期日志。UDC 10 秒轮询是 bounded heuristic，极慢主机枚举会记录 `unknown`，这不代表 gadget 失败。
