# E4f-r27：完全去掉 logger 仍然挂死

镜像 `62c3bab3...`：r23 kernel + logger child 不读 `/dev/kmsg`、不写
`sdf17`（只回 ACK 后休眠）。设备未进入 5.15 ADB，挂死；物理重启后
stock 4.19 返回，reserve5 无日志。

结论：**logger 的 sdf17 I/O 不是卡死必要条件**。
