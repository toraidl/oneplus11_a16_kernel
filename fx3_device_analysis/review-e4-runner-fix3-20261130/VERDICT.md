# E4 runner final re-review verdict

**结论：GO。** 当前 runner 的 handoff grace、完整 stock identity 和跨阶段 fastboot reboot 门闩已满足要求；没有必须修改后再放行的问题。

## 复核要点

- Preflight 同时校验 `4.19.325-perf+`、`uname -v` 中的 `#155`、`PEDM00`、`OP4E5D`、`kona` 和 build `C.3601857-f47121-f4775e`；离线 fake runner 验证同 release 但 `#154` 会拒绝，`#155` 会接受。
- `classify_capture()` 与 `post_check()` 复用完整 `stock_identity_matches()`，不再以 `uname -r` 单独判定 stock。
- Poll 阶段的 `fastboot_reboot_requested` latch 传入 `wait_for_stock()`；entry、STOP、boot-failure 分支也传入 `fastboot_reboot_used=True`。整次 run 最多一次 fastboot reboot。
- `fastboot boot` 后需连续 10 s 无 fastboot，之后的重现才触发恢复；grace 内短暂重现会重置计时。初始 fastboot 超过 30 s 有界 fallback。
- 仍只有一次 `fastboot boot`；allowlist 拒绝 flash/erase/format/wipe/oem/unlock；STOP 在关键阶段检查；轮询与恢复都有截止时间。

## 离线验证

- `python3 -m py_compile reviewed_run_ufs_e4.py`：通过。
- `python3 reviewed_run_ufs_e4.py --self-test`：`SELF_TEST_OK checks=29`。
- 指定 E4 镜像 SHA256 `92b7126d...5a11237b` 的 `--dry-run`：通过，未调用 adb/fastboot。
- `git diff --check`：通过。

本 verdict 只放行一次 `ufs-e4-run2` 的离线-reviewed harness 执行；不证明 E4 first-stage 或 AVB 已通过。设备执行仍需 STOP/stock 预检和用户已授权的 one-shot 范围。
