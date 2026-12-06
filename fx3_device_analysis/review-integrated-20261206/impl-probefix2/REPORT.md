# `impl-probefix2` (`boot-integrated-9-probefix2.img`) 离线构建与验证报告

- **目标设备**：OPPO Find X3 (`PEDM00` / `SM8250` / Linux `5.15.197`)
- **基线镜像**：`impl-probefix/boot-integrated-8-probefix.img`（SHA-256 `d96486e7c2305166e6d537dcc2241cc24ee1431668f5a6b10fc18266d9fc0f58`，`99,819,520` B）
- **产出镜像**：`impl-probefix2/boot-integrated-9-probefix2.img`（SHA-256 `1a37a10e4fa35e6fe0938ec8657a500f6ac215160ec1af1531808ba420edfd1d`，`99,819,520` B，余量 `843,776` B）
- **变更范围**：相对 `boot-integrated-8-probefix.img` **仅修改 CPIO 内 `fx3-persist.sh` 1 个成员**（`5,071` B → `5,525` B，SHA-256 `50dcb3786273e4c85dc18e50622c4ccfe64893014be8f5e837bcad4f86998e99`），见 `FX3-PERSIST.diff`。

## 1. 改动内容（可观测性前置 + 逐步 `sync`）

1. 在 `mkdir -p "$D"` 与 tmpfs PID 锁（`/dev/.fx3-persist.pid`）之后，**立刻**向 `"$D/boot.txt"` 写入 `=== start ... uptime=... boot=...` 并执行 `sync`（移除原先位于 `modload` 之后的重复 `=== start`）。
2. 新增单调序号辅助函数 `mark()`（每次写入 `$(stamp) seq=$SEQ <stage> uptime=... >> "$D/boot.txt"` 并 `sync`）：
   - `qupbind` 循环前后及每次 `bind` 前后：`stage=qupbind_begin`、`stage=qupbind_pre dev=$n`、`stage=qupbind_post dev=$n rc=$bind_rc`、`stage=qupbind_end attempts=$BOUND`；
   - `modload` 循环前后及每次 `insmod` 前后：`stage=modload_begin`、`stage=insmod_pre mod=$bn`、`stage=insmod_post mod=$bn rc=$ins_rc`、`stage=modload_end`。
3. 判定语义（下一次 `fastboot boot` 后回 stock 读 `boot.txt`）：
   - **有 `=== start` 行**：持久化启动链已打通，最后一条 `seq=...` marker 直接指明卡在哪个 `qupbind` / `insmod`（或已完整通过 `modload_end`）；
   - **无 `=== start` 行**：脚本未被 `fx3-stage4-probe` 启动，直接聚焦探针 `start_persist()` 路径。

## 2. 离线门槛结果

- **CPIO**：**PASS** — `164` 条记录，相对 `boot-integrated-8-probefix.img` 仅 `fx3-persist.sh` 1 个成员变化，`sh -n` 语法校验通过，大小 `5,525` B < `32,768` B 探针缓冲上限。
- **Kernel / DTB / Bootconfig**：**PASS** — 与 `boot-integrated-8-probefix.img` 逐字节一致（Kernel `6f1c834c…`、DTB `82ef44b3…`、footer `93d7907f…`、`msm_kgsl.ko` `a688a055…`）。
- **模块 ABI**：**PASS** — `129/129` active 模块、`GATE1–GATE6` 全部 `0` 错误、`RESULT PASS`（全记录基线诊断保持 `20` 行）。
- **大小**：**PASS** — `99,819,520` B ≤ `100,663,296` B（余量 `843,776` B）。
