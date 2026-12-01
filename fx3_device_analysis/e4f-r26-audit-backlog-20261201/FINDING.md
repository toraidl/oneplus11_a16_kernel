# E4f-r26：audit_backlog_limit=8192 未改变卡点

镜像 `fcb4f4ff...`：r25 marker + r23 kernel + cmdline
`audit_backlog_limit=8192`。marker 页仍为：

```
6,1463,2059351,-,caller=T1;FX3SEL complete_init sb_begin type=tracefs id=tracefs
```

设备挂死。audit backlog 限值不是决定性因素。
