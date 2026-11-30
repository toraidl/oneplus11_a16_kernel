# E4 runner fix2 review verdict

**结论：NO-GO，暂不启动 `ufs-e4-run2`。** 两项原 NO-GO 修复已基本落地，但 preflight 仍未验证完整 stock kernel identity；此外 poll 与 restore 两阶段各自维护 fastboot reboot 计数，整次运行仍可能请求两次 `fastboot reboot`。

## 检查结果

1. **Fastboot handoff grace：状态机及第 27 项自测通过。** `fastboot_poll_decision()` 在首次缺席时记时；grace 内重现会清除该缺席计时，不触发 reboot；之后再次缺席会重新开始计时，连续缺席达到 10 秒后重现才返回 `reappeared`。`fastboot_reboot_requested` 阻止 poll 状态机重复触发；fastboot 从未消失且超过 30 秒时仍有有界的 `initial-stuck` 兜底。第 27 项按“初始 fastboot → 缺席 → 短暂重现 → 再缺席 → 超过 grace → 重现”的序列验证一次触发，并验证后续 fastboot 观察不会再次触发。见 runner 第 1091–1127、1250–1259、1765–1795 行。

2. **捕获分类与 post-check 已采用完整 stock identity，但 preflight 不一致。** `stock_identity_matches()` 检查 kernel release、`uname -v` 中的 `#155`、PEDM00、OP4E5D、kona 和 build `C.3601857-f47121-f4775e`。`classify_capture()` 调用该 helper；`wait_for_stock()` 通过 `classify_capture()` 判断恢复；`post_check()` 也调用同一 helper。没有残留 `stock_kernel_ok` 引用。可是 `preflight()` 第 665–680 行仍分项检查 release、型号、设备、SoC、build，却没有把 `kernel_version` 的 `#155` 纳入必需条件，也没有复用 `stock_identity_matches()`。因此同 release 且其余 Android 属性匹配、但 `uname -v` 不含 `#155` 的候选内核仍可能通过 preflight。应统一复用 helper，并增加“release 相同但 marker 不符时拒绝”的回归断言。

3. **整次运行的 fastboot reboot 次数仍未共享限制。** poll 状态机有 `fastboot_reboot_requested`，但 `wait_for_stock()` 将 `fastboot_rebooted` 重新初始化为 `False`，并能单独执行一次 `fastboot reboot`（第 1272–1282、1331–1335 行）。若 poll 已因真实重现请求 reboot，随后 restore 阶段再次观察到 fastboot，完整 harness 可能再请求一次。当前 self-test 只证明 poll 状态机自身最多触发一次，不覆盖跨阶段总次数。若本轮要求是整次 run 最多一次恢复 reboot，应将计数/门闩贯穿两个阶段，并补跨阶段测试。

4. **写入边界、STOP 和捕获回退：未发现新增问题。** diff 没有新增 `flash`、`erase` 或 `format` 路径；源码仍只有一个 `fastboot boot` 调用，fastboot 命令 allowlist 仍限制在 `devices/boot/reboot/getvar/version`。STOP 检查没有被本次 diff 改动。`cmdline` 等固定路径读取保留 `su -c` 回退；pstore listing 的文件大小逐文件保存到 `name_sizes[name]`，按对应文件名取值，读取失败保留为捕获记录。

5. **离线验证通过。**

   - `PYTHONPYCACHEPREFIX=/tmp/e4-runner-pycache python3 -m py_compile fx3_device_analysis/phase2-ufs-e4-runner-20261130/reviewed_run_ufs_e4.py`：退出码 0。
   - `python3 .../reviewed_run_ufs_e4.py --self-test`：退出码 0，`SELF_TEST_OK checks=27`，第 27 项报告 fastboot handoff grace 只触发一次。
   - 指定 image、SHA 和 tag 的 `--dry-run`：退出码 0，`DRY_RUN_OK (no adb/fastboot was invoked)`；镜像 SHA-256 与请求值一致。

本审查没有调用 adb/fastboot，没有修改 runner，也没有提交。除本 verdict 外，工作区原有改动均保持不动。

## 放行条件

1. 让 preflight 复用完整 stock identity helper，并补上相同 release、错误/缺失 `#155` 的拒绝测试。
2. 明确 fastboot reboot 限制是 poll 阶段还是整次 run；若是整次 run 最多一次，则共享门闩并增加 poll 后进入 restore 的跨阶段测试。
3. 修复后重跑 py_compile、self-test 和同一 image 的 dry-run，再复审。
