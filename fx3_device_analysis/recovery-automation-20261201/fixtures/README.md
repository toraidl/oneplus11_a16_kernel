# 离线合成夹具

此目录不含设备镜像。`fake_test_pipeline.py` 在 `/tmp` 建临时工作树，将冻结 run1 preimage **复制** 后修改副本，生成稀疏/小块差异 postimage、同 boot sidecar 和有效 2 MiB tail。所有 adb 流量由 `mock_adb.py` 在本机模拟；未调用系统 adb。

Mock 仅接受固定的身份查询和只读 `exec-out su -c cat/ls`。出现 reboot、push、sync、shell 写命令或未知操作会立即失败，并将调用记入 `/tmp` 审计日志。
