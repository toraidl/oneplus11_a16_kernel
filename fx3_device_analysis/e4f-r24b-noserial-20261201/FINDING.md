# E4f-r24b：去掉串口控制台，卡点移到 sysfs

镜像 `590f2f86...`：r23 kernel + r25 marker + cmdline 去掉
`console=ttyMSM0,115200n8 earlycon=msm_geni_serial,0xa90000`
（SWE-2.1 Max 失败前留下的 r24b 假设）。

marker 页：

```
FX3MKR01
6,1479,2162087,-,caller=T1;FX3SEL complete_init sb_begin type=sysfs id=sysfs
```

设备挂死；物理重启后 stock 4.19 返回（boot_id `40c2a5b8...`）。
结论：串口控制台路径不是必要条件；卡点从 tracefs 移到 **sysfs**，
进一步确认是内核侧时序敏感竞态。
