# Phase2 ADB R2：f_fs + minimal ADB 通过（2026-11-30）

镜像：`adb_r2/phase2-adb.img`，SHA256
`b182e2fb8a4b798352c171f8058daa02032883edcf4d204729291ea1a3caedbf`。

## Opus 5.5 根因

1. FunctionFS V2 描述符头要求 `hs_count` 在偏移 16；R1 把它放在偏移 39。
   内核读到 `hs_count=1033`，从偏移 20 解析，把 `02 ff` 当描述符，
   在 `ffs_do_single_desc()` 的 default 分支返回 -EINVAL（`f_fs.c:2191`）。
2. `adb_send()` 把 24 B 报头和数据合成一次 USB 传输；AOSP host 要求报头
   单独一次、正好 24 B。R2 拆成两次写。
3. `phase2-exit` 处理完后立即返回，窗口马上结束并走 kexec。

## 实机结果

设备 capture：

```
ADB: step=write_descs rc=66
ADB: step=write_strings rc=26
ADB: step=open_ep1_in rc=1
ADB: step=open_ep2_out rc=2
ADB: step=write_UDC rc=13
ADB: step=verify_UDC rc=0
ADB: gadget result=BOUND
ADB: serve start
ADB: ffs_enabled val=1
ADB: cnxn_version val=16777217
ADB: cnxn_maxdata val=1048576
ADB: open_host_id val=449540
ADB: shell_cmd val=10
ADB: open_host_id val=449543
ADB: shell_cmd val=11
ADB: window exit=requested
ADB: window result=closed
```

主机：

```
adb devices -l
FX3ADB0001             device usb:5-1 transport_id:423

adb -s FX3ADB0001 shell echo hello
hello

adb -s FX3ADB0001 shell phase2-exit
```

runner：`capture_ok=1`、`diagnostic_chain_ok=1`，回 stock #155。

## 结论

- **Phase2 ADB / minimal ADB CONFIRMED**：f_fs 描述符、CNXN、OPEN/WRTE/CLSE、
  `shell:`、双向数据、phase2-exit/kexec 全部通过。
- FFS bulk 走 apps-SMMU SID 0 的 DMA 路径成功；M5c 的 ACM bulk 和这次
  ADB bulk 都验证了当前 SMMU 配置。
- 下一步：Phase2 ICC/SS `phase2-icc.img`（`dafa7e69…`）做 M6 的 qnoc/ICC
  与 SS；多 consumer 时再评估 handoff-SMR。
