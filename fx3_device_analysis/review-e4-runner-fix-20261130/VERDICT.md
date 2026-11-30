# E4 runner fix review verdict

**结论：NO-GO，暂不建议启动 `ufs-e4-run2`。** 当前改动修复了 run1 中“fastboot 命令刚返回就把首个 fastboot 轮询当作恢复 fastboot”的直接触发点，但仍有两个会影响 run2 安全恢复与结论可信度的问题，见“必须修复”。本审查没有调用 ADB 或 fastboot，也没有修改 runner。

## 检查结果

1. **首次 fastboot 与触发次数**：`fastboot_poll_decision()` 在观察到 fastboot 缺席之前，不会因首次 fastboot 出现而立即重启；30 秒仍停在 fastboot 时有一个有界的 `initial-stuck` 兜底。`fastboot_reboot_requested` 使 poll 阶段最多触发一次 fastboot reboot。但缺席一次后，任何一次 fastboot 再出现都会立即触发；目前没有 handoff grace period。

2. **循环与写入路径**：新增代码没有新增循环。poll 和 stock restore 都有超时，命令有各自超时；源码仍只有一次 `fastboot boot` 调用，且 fastboot allowlist 仍拒绝 `flash`、`erase`、`format` 等命令。STOP 检查没有被 diff 改动。说明：poll 的 reappearance latch 只限制 poll 阶段；既有的 `wait_for_stock()` 还可能在独立恢复阶段再请求一次 fastboot reboot，因此全流程并非跨阶段共享的“最多一次 reboot”计数。

3. **捕获命令与 pstore**：cmdline、partitions、mounts 和 pstore listing 的 `su -c` 参数是固定路径和固定命令，shell 引号正确；pstore 文件名经白名单正则校验后才拼入固定 `/sys/fs/pstore/` 路径。文件大小用 `name_sizes[name]` 保存和读取，没有依赖残留循环变量；Toybox `ls -la` 的字节大小字段对应 `parts[4]`。读取失败会留下命令返回码/错误文本和 pstore manifest 记录；空 manifest 或权限拒绝都不构成 E4 成功证据，runner 也没有用 pstore 状态判 PASS。

4. **离线验证**：

   - `python3 -m py_compile .../reviewed_run_ufs_e4.py`：通过。
   - `python3 .../reviewed_run_ufs_e4.py --self-test`：通过，`SELF_TEST_OK checks=27`；原 26 项通过，新增第 27 项检查初次 fastboot、缺席、再出现以及 latch。
   - 指定 image、SHA-256、tag 的 `--dry-run`：通过，SHA 与 boot header 校验成功，并明确输出 `DRY_RUN_OK (no adb/fastboot was invoked)`。

   第 27 项**没有覆盖本次审查要求的短暂 handoff 重现 race**：它把首次缺席后的立即重现当成应触发 reboot 的路径，也没有验证 grace window 内不触发。

## 必须修复后再放行

1. **为 fastboot reappearance 加 handoff grace 条件并覆盖自测。** 若 fastboot 在 harness 第一次轮询之前已经短暂消失，`fastboot_absent_after_boot` 会变成 true；同一接口若在内核 USB handoff 时短暂重现，当前代码会把它当成真实恢复并 reboot。建议记录首次缺席时间，并要求超过明确的 grace period 后才把重现视为恢复事件；在 grace 内的重现不得触发。更新 self-test 27 覆盖“首轮前已缺席、grace 内重现不触发、grace 后真实重现只触发一次”。

2. **修复或明确拒绝以 `uname -r` 单独判定 stock restore。** run1 的 preflight boot ID 是 `d40c47e9-ebf9-408f-8a92-7f391c15e09d`，后续 ADB capture 的 boot ID 是 `dac00646-ad87-49db-bfe1-bb1a6d986c0a`，但两者 `uname -r` 都是 `4.19.325-perf+`。当前 `classify_capture()` 仅按 `uname -r` 和 recovery 标记分类，所以 run1 把这次新 boot 判成 `stock-normal`，继而报告 `RESULT: PASS`。这不足以证明启动的是 stock 镜像，也不足以证明已恢复 stock；E4 构建若沿用同一个 release 字符串，run2 可能在候选内核上提前 PASS 并跳过恢复。应加入能区分候选与 stock 的独立构建身份/签名，并据此验证恢复，再允许 PASS。

## run1 证据边界

run1 记录了 `fastboot boot` 成功后 t=0 仍看到 fastboot，紧接着请求 `fastboot reboot`，host log 返回 USB protocol error；随后出现 ADB。该 ADB capture 只证明出现了一个不同 boot ID 的 ADB boot，不能仅凭相同 `uname -r` 判定它是候选还是 stock。pstore listing 返回 `rc=1`、`Permission denied`，manifest 为空；这表示 pstore 未取得，不能解读为无日志或 E4 正常。虽然 run1 的 summary 写了 PASS，这个 PASS 不是 E4 验收，也不是可靠的 stock 恢复证明。

## 放行条件

修复以上两项后，重新运行 py_compile、自测和同一 image 的 dry-run；审阅通过前不执行 run2。当前 dry-run 只验证本地 image/hash/header/STOP/plan，不构成设备行为或 E4 验收。
