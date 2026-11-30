# E4f postimage 运行与验收手册

**本手册是未来一次性设备运行的步骤模板；本次实现/审计没有执行其中任何 adb、fastboot 或设备命令。**每次运行都必须另行授权、重新确认设备身份，并保存原始采集物。不得把条件放宽成 `[0,0x1401000)` 的任意变化掩码。

## 通过条件

本次冻结的 preimage 是 64 MiB，SHA256 为 `2f07fb4ead8ca0cddac32462885844c3a4815465c9ae1cdc8003502a6f5a4449`，pre bootcount 为 1650。若使用它，唯一接受一次 stock boot 后 bootcount 为 1651、物理 slot 为 `1651 % 8 = 3`。

只有以下范围可以变化：

```text
[0x00400000, 0x00400028)  PHOENIX2.0 kernel header 的 40 bytes
[0x00a01000, SLOT_END)    slot 3 内同次 boot 的 stock writer extent
[0x03e00000, 0x04000000)  E4f 自有 2 MiB tail
```

`SLOT_END` 必须由这次 post image 配对的 `/proc/boot_dmesg` 通过 `reserve5_analyze.py` 得到。其余所有字节必须相同：整个 UEFI 区、header padding、其他七个 slot、slot3 的 active writer bound 之后区域及空区都不允许变化。若换了 preimage，重新算 bootcount/slot/end；不可沿用上面固定的 1651/slot3。

本放宽验收只适用于恰好一次 stock boot。pre/post header magic 必须是 `PHOENIX2.0`，bootcount 必须恰好增加 1，目标 slot 必须有同次 stock `4.19.325-perf+` 与 `log number:[slot / 8]` 证据，必须有唯一 final same-boot writer bound，E4f tail parser 必须 valid。任何一项失败都 NO-GO；不要扩大 allowlist。

## 运行前

1. 在不触碰设备的 host 上验证冻结输入：

   ```bash
   cd /home/bruce/kernel_build/fx3_device_analysis/phase2-ufs-e4f-reserve5-20261130
   sha256sum -c preimage/SHA256SUMS
   stat -c '%s %n' preimage/oplusreserve5-pre.img
   ```

   应为 67,108,864 bytes，并与上述 hash 一致。preimage 不符就停下，用新 preimage 与新 bootcount 重做计划。

2. 单独授权后，记录 serial、model、当前 build、boot_id、时间和操作人；确认目标仍为本次审查对应设备。创建独立 `RUN` 目录，保存命令原文、退出码和所有 raw output。此处的已知 serial `7f95dee9` 只是历史模板，不能替代运行前身份确认。

3. 单次临时启动，不刷写：

   ```bash
   fastboot boot /home/bruce/kernel_build/fx3_device_analysis/phase2-ufs-e4f-reserve5-20261130/candidate/phase2-ufs-e4f.img
   ```

   等待实验流程按预期返回 stock Android。不得重复 boot 或额外重启来补证；验收要求本次 pre/post 之间只有一次 stock boot。

## Stock return 后采集

设备回到 stock Android 后，同一 boot 中分别一次性采集 reserve5 和 `/proc/boot_dmesg`，保存原始文件及命令退出码：

```sh
RUN=/path/to/authorized-e4f-run
adb -s 7f95dee9 exec-out su -c 'cat /dev/block/sdf17' > "$RUN/oplusreserve5-post.img"
adb -s 7f95dee9 exec-out su -c 'cat /proc/boot_dmesg' > "$RUN/proc-boot_dmesg-post.raw"
```

post image 必须恰为 67,108,864 bytes。保留原始 image/sidecar，不要先抽尾区、改写或过滤；记录 serial/model/build/boot_id，并计算三个文件的 hash。post capture 失败、长度错误或 boot_id 不明时 STOP，不要用后续 boot 的 sidecar 替换。

**如果没有 `SDF17_SEEN` / `RESV5_OPEN_OK`，结论是“没有建立或没有证实持久 channel”，不是“没有启动错误”。**无记录可能表示 UFS/sdf17 尚未可用、logger 未确认或持久写入失败；不能据此判定 E4 无错误。

## 计算 SLOT_END 并验证窄差异

1. 用 stock analyzer 绑定 post image 与同次 `/proc/boot_dmesg`：

   ```sh
   PRE=/home/bruce/kernel_build/fx3_device_analysis/phase2-ufs-e4f-reserve5-20261130/preimage/oplusreserve5-pre.img
   POST="$RUN/oplusreserve5-post.img"
   SIDE="$RUN/proc-boot_dmesg-post.raw"
   ANALYSIS="$RUN/reserve5-analysis"
   python3 /home/bruce/kernel_build/fx3_device_analysis/reserve5-tools/reserve5_analyze.py \
     --pre "$PRE" --post "$POST" --post-sidecar "$SIDE" --out "$ANALYSIS"
   ```

2. 只有 analyzer 中唯一的 post slot 对应预期 bootcount，且 boundary 标记 `upper_bound_is_final_writer_bound` 为 true 时，才能取 `SLOT_END`：

   ```sh
   SLOT_END=$(python3 -c 'import json,sys; r=json.load(open(sys.argv[1])); s=[x for x in r["inputs"]["post"]["slots"] if x["physical_slot"]==3]; assert len(s)==1, "expected exactly one post slot 3"; x=s[0]; assert x["bootcount"]==1651, "post bootcount={} expected 1651".format(x["bootcount"]); b=x["active_boundary"]; assert b.get("upper_bound_is_final_writer_bound"), "no final same-boot writer bound"; print(b["end_exclusive_upper_bound"])' "$ANALYSIS/report.json")
   printf 'SLOT_END=%s\n' "$SLOT_END" | tee "$RUN/slot-end.txt"
   ```

   若 preimage 已刷新，先把 `physical_slot == 3` 和 bootcount 1651 改为该次 pre/post 实际推导值；前提仍是 post-pre 正好为 1。

3. 执行 review 提供的窄 allowlist validator：

   ```sh
   VALIDATOR=/home/bruce/kernel_build/fx3_device_analysis/review-reserve5-ownership-20261130/validate_relaxed_diff.py
   python3 "$VALIDATOR" "$PRE" "$POST" --slot-end "$SLOT_END" \
     -o "$RUN/relaxed-diff.json" | tee "$RUN/relaxed-diff.stdout.json"
   ```

   退出码必须为 0 且 JSON 中 `valid` 为 true。宽泛 mask、UEFI 区变化、header padding 变化、非目标 slot 变化、bound 之后 slot3 变化，任何一个都判 NO-GO。

## E4f tail parser

提取 tail 到独立文件；输入 post image 保持只读：

```sh
dd if="$POST" of="$RUN/oplusreserve5-tail-62_64.bin" \
  bs=4096 skip=15872 count=512 status=none
test "$(stat -c %s "$RUN/oplusreserve5-tail-62_64.bin")" = 2097152
python3 /home/bruce/kernel_build/fx3_device_analysis/phase2-ufs-e4f-reserve5-20261130/tools/parse_reserve5_log.py \
  "$RUN/oplusreserve5-tail-62_64.bin" -o "$RUN/e4f-tail-parse" \
  | tee "$RUN/e4f-tail-parse.stdout.json"
```

检查 `valid=true`、header/block CRC 与 commit 均通过、boot_magic 一致，并查看 CLI/JSON 的 `lost_count`、`seq_gap_count`、`seq_gap_missing_records`。功能性持久证据至少需要 `LOGGER_READY` 和 `RESV5_OPEN_OK`；`LOGGER_ARMED_UNCONFIRMED` 不能当 logger 已确认。tail 没有 `FX3E4LG1`、坏 CRC/commit 或缺 `RESV5_OPEN_OK` 都不能判为成功。

## 结果矩阵

| 观察结果 | 分类 | 后续动作 |
|---|---|---|
| preimage hash/size 不符，或 post 长度不为 64 MiB | 输入/采集无效 | STOP；保留原件，重做计划，不做归因 |
| 没有 `SDF17_SEEN` 或 `RESV5_OPEN_OK` | 无已证实持久 channel | 标记 inconclusive；这不等于没有启动错误 |
| `LOGGER_ARMED_UNCONFIRMED`、fork/pipe 错误，且无有效 tail | logger 未确认 | 标记 inconclusive；不把空 tail 解读为无日志 |
| tail parser 无效、CRC/commit 错、boot_magic 不一致或缺 `RESV5_OPEN_OK` | E4f 持久日志验收失败 | STOP；保存 raw image/sidecar/parser 输出，不重跑覆盖证据 |
| bootcount delta 非 1、slot 错、无唯一 SLOT_END、sidecar 不同 boot | stock writer 归因不成立 | relaxed diff NO-GO；不放宽 mask |
| `validate_relaxed_diff.py` 非零或 `valid=false` | 未授权区有变化 | NO-GO；保留完整 raw evidence，先审变更范围 |
| parser 有效且有 logger/open markers，窄 diff 通过 | 条件性 postimage 验收通过 | 只证明本次 best-effort 持久日志与窄变化边界；不单独证明根因或 panic-safe |

本手册实现的是 follow-up 的“40-byte header + 一个 same-boot-bound slot + E4f tail”条件性验收。若实验要求数学意义上的 tail-only diff，应停止本路径并单独审核、授权 follow-up 所述 no-OPLUS-writer harvest 镜像；不得在本次授权下擅自改用该镜像。
