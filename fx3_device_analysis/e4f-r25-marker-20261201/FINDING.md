# E4f-r25：同步 marker 页，真实最后 marker = tracefs

镜像 `45674772...`：r23 kernel + r25 wrapper（logger 一看到 `FX3SEL`
就 pwrite+fsync 到 reserve5 最后一页 0x3FFF000，绕过 4 KB 块缓冲）。

marker 页：

```
FX3MKR01
6,1461,1987576,-,caller=T1;FX3SEL complete_init sb_begin type=tracefs id=tracefs
```

设备挂死。marker 页是可靠通道；该时序下 commit 卡在 **tracefs**
`sb_begin`，无 `sb_end`。
