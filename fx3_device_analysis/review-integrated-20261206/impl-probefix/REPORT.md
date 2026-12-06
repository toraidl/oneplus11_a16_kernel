# `impl-probefix` (`boot-integrated-8-probefix.img`) 离线构建与验证报告

- **目标设备**：OPPO Find X3 (`PEDM00` / `SM8250` / Linux `5.15.197`)
- **权威规格**：[`review-neon-20261206/ANALYSIS.md`](../review-neon-20261206/ANALYSIS.md) §5 & §6
- **基线镜像**：`review-integrated-20261206/impl-gpl2/boot-integrated-7-gpl2.img`（SHA-256 `dd959a398ae4f0e3d221177b6f95e3100a2f0613c22694779417b7008d820645`，`99,819,520` B）
- **产出镜像**：`review-integrated-20261206/impl-probefix/boot-integrated-8-probefix.img`（SHA-256 `d96486e7c2305166e6d537dcc2241cc24ee1431668f5a6b10fc18266d9fc0f58`，`99,819,520` B，距 `100,663,296` B 上限余量 `843,776` B）
- **执行范围**：纯离线编译、打包与校验；**零内核/DTB/KO 改动，零设备操作，零 Git 提交，未改动 `impl-gpl2/`**。

## 1. 源码修改与静态编译

- **源码**：复制 `impl/tools/stage4-probe-integrated.c`（SHA-256 `340d59070dcb786b61b25516d1147aee8569e7aa6f9ca0bced133875065e8902`）为 `tools/stage4-probe-probefix.c`，按 §5.2 仅作三处修改：
  1. 新增 `persist_script_buf[32768]`、`persist_script_len` 与 `load_ramdisk_persist_script()`，在 `main()` 进入 `poll()` 循环前读取 ramdisk `/fx3-persist.sh`（`O_RDONLY | O_CLOEXEC | O_NOFOLLOW`，读满至 EOF，拒绝 0 字节或 ≥32 KiB 截断；读取失败不中断握手）。
  2. `persist_pid_alive()` 锁路径由 `/data/local/tmp/fx3log/pid` 改为 `/dev/.fx3-persist.pid`，保持 `fscanf` 与 `/proc/<pid>` `stat` 语义。
  3. `start_persist()` 在 `persist_script_len == 0` 时输出 `persist=no_ramdisk_script` 并返回（禁止回退 `/data/local/tmp/fx3log/capture.sh`）；否则原子写入 `/dev/.fx3-persist.sh.tmp`（`0700`）、校验写满并 `close() == 0` 后 `rename` 为 `/dev/.fx3-persist.sh`，`fork()` + `setsid()` 后 `execl("/system/bin/sh", "sh", "/dev/.fx3-persist.sh", NULL)`，失败 `_exit(127)`。
  4. `plant_audio_triggers()` 与 `guard_capacity()` 逐字节保持不变。
- **编译**：NDK r28c `aarch64-linux-android35-clang -static -O2 -Wall -Wextra -Werror`，零警告通过。
- **产物**：`tools/fx3-stage4-probe-probefix`（`2,173,664` B，SHA-256 `185a66e344cd7b4c2acc557b8bd7588135197e340703dbe349060b3bd9ccbddf`），`file` 确认为 `ELF 64-bit LSB executable, ARM aarch64, version 1 (SYSV), statically linked, for Android 35, built by NDK r28c (13676358)`。

## 2. 离线门槛验证结果（§5.4）

| 门槛 | 实测结果 | 状态 |
|---|---|---|
| 探针 `strings` 断言 | 必含 `/dev/.fx3-persist.pid`、`/dev/.fx3-persist.sh`、`/fx3-persist.sh`、`/data/local/tmp/fx3_adsp_start` 全部命中；禁含 `/data/local/tmp/fx3log/pid`、`/data/local/tmp/fx3log/capture.sh`、`fake_capacity` 全部缺失 | **PASS** |
| 镜像头与大小 | `99,819,520` B ≤ `100,663,296` B（余量 `843,776` B）；boot v2 header 除 `ramdisk_size`（`57,210,916` → `57,211,800`）外逐字节一致；bootconfig footer SHA `93d7907f56135fe2f1dd3420a52b3bb32b9a336d6b4ae3213bf34004597d712d` 不变 | **PASS** |
| Kernel & `msm_kgsl.ko` | Kernel SHA `6f1c834c48037d43175b3632437ddc2bf80ec042d2c0438ba2fa2c5cad2247f5`、`msm_kgsl.ko` SHA `a688a05500fd431da5f3591917ac2cdc2e6fcbb6166a3d37f716e1afc476bf1b` 不变 | **PASS** |
| DTB 门槛 | `final-raw.dtb` SHA `82ef44b36743824c407250820c68f49cb8ee2fac105ddb11a58dd37694c22ece` 逐字节一致；`DT-RAW.diff` 与 `DT-EFFECTIVE.diff` 与 `impl-gpl2` 逐字节一致；`gpio-reserved-ranges = <0x1c 0x04 0x28 0x04>;` 在 raw 与 effective DTS 均保留 | **PASS** |
| CPIO 门槛 | 总记录数 `164`（含 `TRAILER!!!`），顺序不变；相对 `boot-integrated-7-gpl2.img` **仅 `fx3-stage4-probe` 1 个成员变化**，其余 `163` 个成员（含 `fx3-persist.sh` `4ba4ea63…`、`tfa98xx.cnt` `3fef1668…`、129 个 active `.ko`）逐字节一致 | **PASS** |
| 模块 ABI 门槛 | `offline-gate.py`：`129/129` active 模块、`8515` `__versions` 条目、`GATE1–GATE6` 全部 `0` 错误、`RESULT PASS`；全记录基线诊断保持 `20` 行（仅预存非活跃 `fx3_override` / `i2c-qcom-geni.ko`） | **PASS** |

## 3. 上机前须知（§6）

- 唯一上机命令：`fastboot -s 7f95dee9 boot /home/bruce/kernel_build/fx3_device_analysis/review-integrated-20261206/impl-probefix/boot-integrated-8-probefix.img`（**绝不 `flash`**）。
- **上机前故意不要删除设备上的 `/data/local/tmp/fx3log/pid`**，以直接验证新探针免疫 `/data` 陈旧 PID 撞号、改用 `/dev/.fx3-persist.pid` 与 `/dev/.fx3-persist.sh` 的核心修复。
