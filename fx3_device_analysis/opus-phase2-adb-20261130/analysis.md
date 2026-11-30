# Phase2 ADB R1 实机失败分析：FunctionFS `write_descs rc=-22`

日期：2026-11-30
范围：只读源码、日志、报告；未做任何设备操作；只写本目录；未做 git 提交。
输入：

- R1 包：`fx3_device_analysis/phase2-adb-20261130/`（`adb_r1/phase2-adb.img` `77bba92b…`）
- 运行日志：`exp-boot1/device-logs/usbfix-msm-dwc3-phase2-adb-20261130/ffs-capture.bin`（kmsg 1438-1486 行）
- 5.15 源码：`oneplus11_a16/kernel_platform/msm-kernel`
- 4.19 实机已验证的 FFS blob：`exp-boot1/ffs_blobs.h`
- AOSP adb host 源码（`packages/modules/adb` main：`transport.cpp`、`client/transport_usb.cpp`、`client/usb_libusb_device.cpp`）

本目录产物：

| 文件 | 用途 |
|---|---|
| `analysis.md` | 本报告 |
| `ffs_desc_sim.py` / `ffs_desc_sim.log` | 离线复刻 5.15 `__ffs_data_got_descs`/`ffs_do_single_desc`/`__ffs_data_got_strings`，重放 R1 与修复后的 blob |
| `r2-proposed/r2-builder.patch` | 建议的 R2 补丁（3 个文件，60 行），已 `git apply --check` 通过，**未应用** |
| `r2-proposed/a/`、`r2-proposed/b/` | 补丁前后的文件副本 |
| `r2-proposed/b/test_split_writes.c`、`r2-proposed/verify.log` | ADB 报文 USB 分帧测试（R1 FAIL / R2 PASS） |

---

## 0. 结论

| # | 结论 | 状态 |
|---|---|---|
| 1 | `-22` 来自 `ffs_do_single_desc()` 的 `default:` 分支（"unknown descriptor"），[f_fs.c:2191-2194](/home/bruce/kernel_build/oneplus11_a16/kernel_platform/msm-kernel/drivers/usb/gadget/function/f_fs.c:2191)。原因是 **V2 头里的 `hs_count` 放错了位置**：R1 把 `hs_count=3` 放在 FS 描述符**之后**（偏移 39），没有放在头部偏移 16。内核于是把偏移 16 的 `09 04 00 00` 读成 `hs_count=1033`，从偏移 20 开始解析 FS 描述符。第一个"描述符"变成 `bLength=2, bDescriptorType=0xff`（实际是接口描述符里的 `bNumEndpoints=2` 和 `bInterfaceClass=0xff`），被判定为未知类型 → `-EINVAL` | **CONFIRMED** |
| 2 | 与 DWC3 speed、`max_speed`、`wMaxPacketSize=512` **无关**。解析阶段根本没检查 wMaxPacketSize，也没走到 HS 描述符。`write_max_speed rc=11` 是写入 `"high-speed\n"` 共 11 字节，成功 | **CONFIRMED** |
| 3 | descriptors 和 strings **必须分两次** ep0 write（R1 已经这样做，没问题）。66 B **不是** USB 配置描述符，wTotalLength/bNumInterfaces 等由 composite 生成，不存在"不匹配" | **CONFIRMED** |
| 4 | -22 的最小修复只需改描述符字节顺序：把 `hs_count` 的 4 字节移到头部，总长仍为 66 B。**不需要**改 f_fs 源码、DT 或内核。修复后的 blob 与 4.19 实机已验证的 `ffs_blobs.h` **逐字节相同** | **CONFIRMED**（离线复刻 + 字节比对） |
| 5 | **第二个阻断 bug（修了 -22 也拿不到 `adb devices`）**：R1 的 `adb_send()` 把 24 B 报头和 payload 合成一次 ep1 write，也就是一次 USB 传输。AOSP host 两种后端都要求报头单独占一次 bulk 传输，而且长度必须恰好 24 B。所以设备回的 CNXN（24+9=33 B）会被 host 判为读报头失败或溢出，传输被 kick。必须拆成两次 write | **CONFIRMED**（AOSP 源码）；实机表现为 **HYPOTHESIS** |
| 6 | 次要问题：f_fs epfile 的 `O_NONBLOCK` 只在端点未使能前生效。`FUNCTIONFS_ENABLE` 之后，ep2 的 read 会阻塞到 host 发包为止。因此 `phase2-exit` 之后还会再阻塞一次读，60 s deadline 也拦不住 | 阻塞语义 **CONFIRMED**；对窗口/kexec 的影响 **HYPOTHESIS** |

---

## 1. Q1：`write_descs rc=-22` 来自哪个校验

### 1.1 实机日志锚点（CONFIRMED）

`ffs-capture.bin` kmsg（`strings | rg` 第 1454-1460 行）：

```
[19.504822] FX3ADB: step=mount_functionfs rc=0
[19.504842] FX3ADB: step=open_ep0 rc=0
[19.504851] read descriptors                 <- f_fs.c:367 pr_info
[19.504864] FX3ADB: step=write_descs rc=-22
[19.504879] FX3ADB: setup_failed val=4
[19.505008] ffs_data_put(): freeing          <- adb_cleanup() umount
```

出现 `read descriptors` 说明已经通过 [f_fs.c:341-357](/home/bruce/kernel_build/oneplus11_a16/kernel_platform/msm-kernel/drivers/usb/gadget/function/f_fs.c:341)（没有 setup cancel，mutex 拿到了，`len>=16`，`ffs_prepare_buffer` 成功），进入了 `__ffs_data_got_descs()`（[f_fs.c:368](/home/bruce/kernel_build/oneplus11_a16/kernel_platform/msm-kernel/drivers/usb/gadget/function/f_fs.c:368)）。所以 `-22` 是在描述符解析里产生的。解析器的诊断都是 `pr_vdebug`/`pr_debug`，没开 VERBOSE_DEBUG/dyndbg，所以没打印。这和日志里只有 `read descriptors` 一行吻合。

### 1.2 R1 字节逐段解析（CONFIRMED，`ffs_desc_sim.log`）

R1 `adb_descs`（与 init 二进制内嵌字节相同，审计项 `descs_present_in_init_binary`）：

```
off  0: 03 00 00 00 | 42 00 00 00 | 03 00 00 00 | 03 00 00 00
off 16: 09 04 00 00 02 ff 42 01 01                       <- R1 意图：FS 接口
off 25: 07 05 81 02 40 00 00 | 07 05 02 02 40 00 00
off 39: 03 00 00 00                                      <- R1 把 hs_count 放在这里（错误）
off 43: 09 04 00 00 02 ff 42 01 01 | 07 05 81 02 00 02 00 | 07 05 02 02 00 02 00
```

内核按 `include/uapi/linux/usb/functionfs.h:90-105` 的格式读：`magic, length, flags, [eventfd], fs_count, hs_count, ss_count, os_count`，**全部计数都在头部，之后才是 fs_descrs/hs_descrs**。

| 步骤 | 源码 | 读到的值 | 结果 |
|---|---|---|---|
| `length == len` | [f_fs.c:2506](/home/bruce/kernel_build/oneplus11_a16/kernel_platform/msm-kernel/drivers/usb/gadget/function/f_fs.c:2506) | 66 == 66 | 通过 |
| magic | 2509-2531 | 3 = `FUNCTIONFS_DESCRIPTORS_MAGIC_V2` | 通过 |
| flags | 2516-2528 | 3 = HAS_FS \| HAS_HS | 通过 |
| fs_count（偏移 12） | 2551-2561 | 3 | 通过 |
| **hs_count（偏移 16）** | 2551-2561 | **`09 04 00 00` = 1033** | 值错了，但这里不检查 |
| ss_count / os_count | 2552、2562 | flag 未置 → 0 | — |
| `raw_descs` 起点 | 2572 | **偏移 20** | 比 R1 的设想晚了 4 B |
| FS 第 0 个描述符 | `ffs_do_descs` → `ffs_do_single_desc` 2237 | `bLength=0x02, bDescriptorType=0xff` | — |
| `len<2`/`len<length` | 2081、2088 | 46≥2 | 通过 |
| `switch(bDescriptorType)` | 2111 | 0xff 不匹配任何 case（0x21 只对 HID/CCID 有效） | **`default:` → `return -EINVAL`，[f_fs.c:2191-2194](/home/bruce/kernel_build/oneplus11_a16/kernel_platform/msm-kernel/drivers/usb/gadget/function/f_fs.c:2191)** |
| 回传 | 2239-2241 → 2581-2582 `goto error` → 2625 → 368-370 `break` | -22 | `write()` 返回 -22 |

**确切的非法字段**：头部偏移 16-19 本该是 `hs_count`（`03 00 00 00`），R1 在这里放的是 FS 接口描述符的前 4 字节。整个描述符流因此错位 4 B，内核看到的第一个描述符是 `{bLength=2, bDescriptorType=0xff}`。

即使 FS 段侥幸通过，`hs_count=1033` 也必然在 HS 段越界失败（2088）。不过实际走不到那一步。

### 1.3 用户要求的逐字段检查（按**正确**偏移，即修复后布局）

| 字段 | 值 | f_fs 是否校验 | 判定 |
|---|---|---|---|
| **配置描述符**的 bLength/bDescriptorType/wTotalLength/bNumInterfaces/bConfigurationValue/iConfiguration/bmAttributes/bMaxPower | **不在 FFS blob 内** | blob 里出现 `USB_DT_CONFIG` 会直接被拒，见 [f_fs.c:2112-2119](/home/bruce/kernel_build/oneplus11_a16/kernel_platform/msm-kernel/drivers/usb/gadget/function/f_fs.c:2112) | N/A：由 composite `config_buf()` 生成，见 [composite.c:514-563](/home/bruce/kernel_build/oneplus11_a16/kernel_platform/msm-kernel/drivers/usb/gadget/composite.c:514) |
| 　→ composite 生成值 | bLength 9, type 2, wTotalLength = 9+9+7+7 = **32**, bNumInterfaces = **1**（`next_interface_id`）, bConfigurationValue = **1**（`c.1`，configfs.c:752）, iConfiguration = 0, bmAttributes = **0x80**（configfs.c:754 + composite.c:532）, bMaxPower = min(500,500)/2 = **250**（=500 mA，composite.c:504-505） | — | 合法（CONFIRMED 源码；主机实测值 UNKNOWN） |
| 接口 bLength / type | 9 / 4 | 2124 必须 = 9 | OK |
| bInterfaceNumber | 0 | 2127 → `interfaces_count=1`；bind 时 2953 起重映射 | OK |
| bAlternateSetting | 0 | 不校验 | OK |
| bNumEndpoints | 2 | 不校验，后跟 2 个 EP 描述符 | OK |
| class/subclass/protocol | ff/42/01 | 不校验（只用于 HID/CCID 判断） | OK；adb host 指纹 |
| iInterface | 1 | 2128-2129 → `strings_count=1` | OK；strings 提供 1 条 |
| EP1 IN | `07 05 81 02 40 00 00`（FS）/ `07 05 81 02 00 02 00`（HS） | 2137 bLength 必须是 7 或 9；2095 地址低 4 位 ≠0；2288-2293 FS/HS 地址顺序必须一致 | OK：bulk(2)，FS 64 / HS 512，bInterval 0 |
| EP2 OUT | `07 05 02 02 40 00 00`（FS）/ `07 05 02 02 00 02 00`（HS） | 同上 | OK |
| eps/interfaces 跨速率一致 | FS: 2 ep/1 if；HS: 2 ep/1 if | 2587-2594 | OK |
| 末尾残留 | 0 | 2608 | OK |

---

## 2. Q2：与 DWC3 speed / max_speed / wMaxPacketSize 512 的关系

| 问题 | 结论 | 证据 | 状态 |
|---|---|---|---|
| `write_max_speed rc=11` 的含义 | `write()` 返回字节数：`"high-speed\n"` 正好 11 B，写入成功。configfs 用 `strncmp(page,"high-speed",10)` 匹配，得到 `composite.max_speed = gadget_driver.max_speed = USB_SPEED_HIGH` | [configfs.c:343-370](/home/bruce/kernel_build/oneplus11_a16/kernel_platform/msm-kernel/drivers/usb/gadget/configfs.c:343) | CONFIRMED |
| 其他 rc 的含义 | 都是字节数：`0x18d1\n`=7, `FX3ADB0001\n`=11, `fx3\n`=4, `FX3 Phase2 ADB\n`=15, `500\n`=4；最后的 `write_UDC rc=13`（`a600000.dwc3\n`）是 **ACM 回退**（FX3DIAG 前缀）写的，ADB 路径没走到 UDC | kmsg 1439-1478 | CONFIRMED |
| `F_FS_MAX_SPEED` | **5.15 的 f_fs/u_fs.h 里没有这个符号**（grep 无结果）。f_fs 不感知 max_speed，只提供 fs/hs/ss 描述符数组 | `rg MAX_SPEED\|max_speed drivers/usb/gadget/function/{f_fs.c,u_fs.h}` → 0 | CONFIRMED |
| max_speed 的实际下发路径 | UDC bind 时 `usb_gadget_udc_set_speed(udc, min(HIGH, gadget->max_speed))` → `dwc3_gadget_set_speed` 设 `gadget_max_speed=HIGH` | [udc/core.c:1161-1176, 1509](/home/bruce/kernel_build/oneplus11_a16/kernel_platform/msm-kernel/drivers/usb/gadget/udc/core.c:1161)、[dwc3/gadget.c:2956-2965](/home/bruce/kernel_build/oneplus11_a16/kernel_platform/msm-kernel/drivers/usb/dwc3/gadget.c:2956) | CONFIRMED |
| `wMaxPacketSize=512` 会不会被 f_fs 拒绝 | 不会。ep0 解析阶段不看 wMaxPacketSize；`-22` 发生在 HS 段之前 | 2134-2141 只查长度和地址 | CONFIRMED |
| 512 会不会被 DWC3 拒绝 | bind 时 `usb_ep_autoconfig()` 用的是 FS 描述符（64 B），然后恢复原值（[f_fs.c:2916-2946](/home/bruce/kernel_build/oneplus11_a16/kernel_platform/msm-kernel/drivers/usb/gadget/function/f_fs.c:2916)）。DWC3 IN 端点上限 `min(fifo 计算值, 1024)`（gadget.c:3119-3120）；OUT 端点上限为 RxFIFO/3（3162-3168）。HS bulk 必须是 512，与 ACM 在 M5c 用的 HS bulk 512 相同 | M5c ACM HS bulk 已成功 | CONFIRMED（源码），bind 阶段实机 UNKNOWN（R1 没走到 bind） |
| 当前是否 HS | 主机 `Bus 005 Device 039: 1d6b:0104`（ACM 回退）。usb-watch 只记了总线/设备号，**没记 `lsusb -t` 速率** | usb-watch.log 45-68 | 速率 UNKNOWN（M4/M5 按 USB 2.0 记录） |
| 副作用 | `adb_cleanup()` 没有复位 `max_speed`，所以 ACM 回退也是在 `high-speed` 下 bind 的，ACM 仍枚举成功 | adb_ffs.c:475-494 | CONFIRMED |

**结论**：-22 与 speed 无关。**不要**改 wMaxPacketSize 或 max_speed。

---

## 3. Q3：strings 与 descriptors 是否必须分两次 write

| 问题 | 结论 | 证据 | 状态 |
|---|---|---|---|
| 是否必须分两次 | **是**。`ffs_ep0_write` 每次 `write()` 只按当前状态解析一个 blob：`FFS_READ_DESCRIPTORS` 时调 `__ffs_data_got_descs`，成功后转 `FFS_READ_STRINGS`；下一次 write 调 `__ffs_data_got_strings`，然后 `ffs_epfiles_create` → `FFS_ACTIVE` → `ffs_ready` | [f_fs.c:350-397](/home/bruce/kernel_build/oneplus11_a16/kernel_platform/msm-kernel/drivers/usb/gadget/function/f_fs.c:350) | CONFIRMED |
| offset/length 期望 | 不使用文件偏移（`*ptr` 被忽略）。每次 write 的缓冲区从 0 开始：`+0 magic`，`+4 length` **必须等于本次 write 的 len**（descs：2506；strings：2640）；len ≥ 16（354、2638） | — | CONFIRMED |
| 如果合并成 92 B 一次写 | `length(66) != len(92)` → 2506 `-EINVAL` | — | CONFIRMED |
| R1 是否分两次 | 是（adb_ffs.c:556 和 562），顺序正确。strings 那次 write 根本没执行到 | kmsg 没有 `write_strings` | CONFIRMED |
| 66 B 是否被当作配置描述符整体解析 | **否**。它是 FunctionFS V2 blob，`USB_DT_CONFIG` 在 blob 里是禁止的。不存在 wTotalLength/bNumInterfaces 不匹配 | 2112-2119 | CONFIRMED |
| strings 26 B 本身 | 合法：`02 00 00 00 1a 00 00 00 01 00 00 00 01 00 00 00 09 04 46 58 33 20 41 44 42 00`。str_count 1 ≥ needed 1；lang 0x0409；"FX3 ADB\0"；无残留。离线复刻返回 0 | 2628-2753；`ffs_desc_sim.log` | CONFIRMED（离线） |

---

## 4. Q4：最小修复

### 4.1 修复范围

| 项 | 是否需要改 |
|---|---|
| f_fs 源码 / 内核 Image / DT / 模块 / cmdline | **不需要**（CONFIRMED） |
| `builder/adb_ffs.c` 描述符字节顺序 | **需要**：修 -22（CONFIRMED） |
| `builder/adb_core.c` `adb_send()` 拆分报头和 payload | **需要**：否则修了 -22 后 `adb devices` 仍不会出现 `device`（AOSP 源码 CONFIRMED） |
| `builder/adb_ffs.c` `adb_pump_rx()` 在 `want_exit` 后立刻返回 | 建议：让 `phase2-exit` 立即结束窗口 → kexec（HYPOTHESIS 收益） |
| `builder/audit_phase2_adb.py` | 需要：R1 审计在偏移 39 读 `hs_count`，和错误的 blob 自洽，所以 83/83 漏检了 |

补丁：[r2-builder.patch](/home/bruce/kernel_build/fx3_device_analysis/opus-phase2-adb-20261130/r2-proposed/r2-builder.patch)（`git apply --check` 通过，未应用）。

### 4.2 修复后的 descriptors（66 B）

```
03 00 00 00 42 00 00 00 03 00 00 00 03 00 00 00 03 00 00 00   # magic=3 len=66 flags=3 fs_count=3 hs_count=3
09 04 00 00 02 ff 42 01 01                                    # FS  if0 alt0 2ep ff/42/01 iInterface=1
07 05 81 02 40 00 00                                          # FS  EP 0x81 IN  bulk 64
07 05 02 02 40 00 00                                          # FS  EP 0x02 OUT bulk 64
09 04 00 00 02 ff 42 01 01                                    # HS  if0
07 05 81 02 00 02 00                                          # HS  EP 0x81 IN  bulk 512
07 05 02 02 00 02 00                                          # HS  EP 0x02 OUT bulk 512
```

C 数组改动只是把第二个 `3, 0, 0, 0,` 从 FS 描述符后面移到头部：

```c
static const unsigned char adb_descs[] = {
	3, 0, 0, 0, 66, 0, 0, 0, 3, 0, 0, 0,
	3, 0, 0, 0,                /* fs_count */
	3, 0, 0, 0,                /* hs_count  <- moved here */
	9, 4, 0, 0, 2, 0xff, 0x42, 0x01, 1,
	7, 5, 0x81, 2, 64, 0, 0,
	7, 5, 0x02, 2, 64, 0, 0,
	9, 4, 0, 0, 2, 0xff, 0x42, 0x01, 1,
	7, 5, 0x81, 2, 0, 2, 0,
	7, 5, 0x02, 2, 0, 2, 0,
};
```

验证（CONFIRMED，离线）：`ffs_desc_sim.py` 返回 0，得到 `eps_count=2 interfaces_count=1 strings_count=1 raw_descs_length=46`。与 `exp-boot1/ffs_blobs.h` 的 4.19 实机 blob **逐字节相同**（`True`）。R1 与 4.19 blob 从偏移 16 开始不同。

### 4.3 strings（26 B，不变）

```
02 00 00 00 1a 00 00 00 01 00 00 00 01 00 00 00 09 04 46 58 33 20 41 44 42 00
```

### 4.4 ADB 报文分帧（第二处必改）

AOSP host 读包（main 分支）：

- `client/usb_libusb_device.cpp` `LibUsbDevice::Read()`：先用 **24 B 缓冲**做一次 `libusb_bulk_transfer`，要求 `transferred == 24`；再按 `data_length` 读 payload。
- `client/transport_usb.cpp` `UsbReadMessage()`（Linux 上 `CHECK_PACKET_OVERFLOW=1`）：按 max packet（512）读一次，**要求 `n == sizeof(amessage)` = 24**，否则返回 -1。
- 两种后端写包时都把报头和 payload 分开发送；adbd 也一样。

R1 的 `adb_send()` 用一次 `write(ep1, 24+len)`，f_fs 对应生成一个 usb_request，DWC3 发出一个 33 B 的短包。host 读报头时会得到 33 ≠ 24（usb_linux）或 `LIBUSB_ERROR_OVERFLOW`（libusb），然后 `HandleError` → kick。可能的实机表现：`adb devices` 里 `FX3ADB0001 offline`（serial 来自 USB 字符串描述符），或者设备反复出现/消失（HYPOTHESIS）。

R2 改为：

```c
	if (c->io->write(c->io->ctx, b, 24) < 0)
		return -1;
	if (len == 0)
		return 0;
	return c->io->write(c->io->ctx, b + 24, len);
```

`r2-proposed/verify.log`：R1 的 write 长度为 `33,24,30,24` → FAIL；R2 为 `24,9,24,24,6,24` → PASS。原 `test_adb_core.c`（字节流 sink）在 R2 下仍是 `RESULT PASS`。

其他协议点（CONFIRMED，AOSP `transport.cpp`）：

- host `check_header()` 只校验 magic 和 `data_length ≤ max_payload`，不校验 `data_check`。R1 用的是 CRC32（AOSP 实际是字节和），不影响。
- 设备不发 AUTH，host 就不进入认证。

### 4.5 需要重建的产物

只有 initramfs 里的 `init` 变化。kernel.Image、DTB、cmdline、39 个模块、`/rkernel`、`/rinitrd` 全部不变。

1. 外层会话（有写权限）在 `phase2-adb-20261130/` 应用 `r2-builder.patch`。
2. 建议把 `build_phase2_adb.py:38` 的 `OUT = TASK / "adb_r1"` 改为 `adb_r2`，避免覆盖 R1 证据。
3. `python3 builder/build_phase2_adb.py && python3 builder/audit_phase2_adb.py`，得到新的 `init_kexecfull`、`initramfs-kcap.cpio(.gz)`、**`phase2-adb.img`（R2，新 SHA256）**。
4. 建议在审计里加两项：`descs == ffs_blobs.h descs`，以及运行 `opus-phase2-adb-20261130/ffs_desc_sim.py` 的复刻解析。

### 4.6 预期结果（R2 上机后）

| 锚点 | 预期 | 状态 |
|---|---|---|
| `read descriptors` → `FX3ADB: step=write_descs rc=66` | 是 | CONFIRMED（离线复刻） |
| `read strings` → `step=write_strings rc=26` | 是 | CONFIRMED（离线复刻） |
| `open_ep1_in`/`open_ep2_out` rc ≥ 0 | 是（ACTIVE 后 ep1/ep2 存在；ep1 = 0x81 IN，ep2 = 0x02 OUT，[f_fs.c:1930-1936](/home/bruce/kernel_build/oneplus11_a16/kernel_platform/msm-kernel/drivers/usb/gadget/function/f_fs.c:1930)） | CONFIRMED（源码） |
| `link_ffs_adb rc=0` → `write_UDC rc=13` → `verify_UDC rc=0` → `gadget result=BOUND` → `serve start` | 预期 | HYPOTHESIS（bind/autoconfig 首次实机） |
| `FX3ADB: ffs_enabled val=1` | 主机 SET_CONFIGURATION 后出现 | HYPOTHESIS |
| `FX3ADB: cnxn_version val=16777217`（0x01000001）、`cnxn_maxdata val=1048576` | 现代 host 发送的值；R1 报告写的 16777216 应改为 17 | HYPOTHESIS |
| 主机 `lsusb -d 18d1:4ee7` | 出现；`-v` 可见 if ff/42/01、EP 0x81 IN 512、0x02 OUT 512 | HYPOTHESIS |
| `adb devices -l` | `FX3ADB0001  device usb:5-1 transport_id:N`（banner 是 `device::`，没有 product/model 字段） | HYPOTHESIS |
| `adb -s FX3ADB0001 shell echo hello` | 输出 `hello`（无 shell_v2 → legacy `shell:echo hello`） | HYPOTHESIS |
| 结束 | `adb -s FX3ADB0001 shell phase2-exit`；R2 的 pump 修复后应立即出现 `window exit=requested` → kexec | HYPOTHESIS |

---

## 5. Q5：修复后仍无 adb 时的分层定位（单变量顺序）

前提：M5c 已证明 DWC3 → apps-SMMU（SID 0）bulk 双向 DMA 可用（ACM rx=13/tx=20，faults=0）。f_fs 与 ACM 走同一条 `dwc->sysdev` 映射路径。f_fs 单次缓冲 ≤ 4096 B（`ADB_MAXDATA`；OUT 512 对齐后仍 = PAGE_SIZE），**不会**触发 `use_sg`（[f_fs.c:1028](/home/bruce/kernel_build/oneplus11_a16/kernel_platform/msm-kernel/drivers/usb/gadget/function/f_fs.c:1028) 要求 `> PAGE_SIZE`），所以与 ACM 一样是线性 kmalloc 缓冲（CONFIRMED 源码）。

按层逐级判定，每层只需要看上一层通过后的**一个**新锚点：

| 层 | 判据（通过） | 失败时归因 | 单变量动作 |
|---|---|---|---|
| L0 ep0 解析 | `write_descs rc=66`、`write_strings rc=26` | blob 格式 | 先离线跑 `ffs_desc_sim.py`；必须与 4.19 blob 一致 |
| L1 bind | `write_UDC rc≥0`、`verify_UDC rc=0`，dmesg 无 `ffs_func_bind`/`usb_ep_autoconfig` 错误 | f_fs ↔ DWC3 端点分配 | 只换回 ACM（同镜像回退路径）确认 UDC 健康 |
| L2 主机枚举 | 主机 `dmesg` 显示 `new high-speed USB device … idVendor=18d1, idProduct=4ee7`；`lsusb -t` 480M；`lsusb -v` 的接口/端点正确 | 描述符 / 速率 | 记录 `lsusb -t`（R1 runner 没记速率）；若不出现但 ACM 出现 → 回 L1 |
| L3 SET_CONFIGURATION | `FX3ADB: ffs_enabled` | `ffs_func_set_alt`/`usb_ep_enable` | — |
| L4 OUT bulk（host → dev） | `FX3ADB: cnxn_version` | ep2 方向/DMA | 对照 SMMU fault 计数；ACM 同路径已通，优先怀疑 ep 映射 |
| L5 IN bulk + 分帧（dev → host） | `adb devices` 显示 `device`（不是 `offline`） | 报头分帧 / ep1 方向 | host `ADB_TRACE=usb,transport,packets adb server nodaemon`。出现 `READ failed at header LIBUSB_ERROR_OVERFLOW` 或 `unexpected header length` 就是 §4.4 的 bug |
| L6 认证 | 不出现 `unauthorized` | 设备不发 AUTH，host 不会进入认证；若出现，说明 host 侧有别的设备或旧 key 状态 | `adb kill-server` 后重测 |
| L7 服务 | `FX3ADB: open_host_id` + `shell_cmd`，host 输出 `hello` | legacy shell / 流控 | 如果 host 要求 shell_v2，在 CNXN banner 补 features（不在 R2） |
| L8 SMMU | 窗口前后 `Unhandled arm-smmu context fault` 计数不变 | f_fs 缓冲的 IOVA 翻译 | 与 M5c 的 faults=0 基线对比 |

**建议的上机顺序**：

1. **R2**：一次性包含描述符修复和分帧修复。两处都是源码层面 CONFIRMED 的确定性缺陷，日志锚点 L0/L4/L5 足以区分它们。不建议为了"单变量"专门跑一次只修描述符的镜像，那一定卡在 L5，浪费一次上机。
2. 若 L2 失败：保持 R2 不变，只在主机加 `lsusb -t`/`dmesg -w` 记录。
3. 若 L4 通过而 L5 失败：抓 host `ADB_TRACE`。
4. 回退：
   - 镜像内：setup/bind 失败自动走 `configure_acm_gadget()`（本次已证明有效，枚举 `1d6b:0104`）。
   - 镜像外：M5c `m5_acm120/m5-acm120.img`（`48633892…`，ACM 双向已验证），或 S2 `s2-iommus.img`（`3aacacb2…`）。
   - 最终兜底：stock boot。

### 5.1 窗口/看门狗相关风险

- **阻塞读（CONFIRMED）**：`ffs_epfile_io` 只在 `!epfile->ep` 时对 `O_NONBLOCK` 返回 `-EAGAIN`（[f_fs.c:968-978](/home/bruce/kernel_build/oneplus11_a16/kernel_platform/msm-kernel/drivers/usb/gadget/function/f_fs.c:968)）。使能后会 `wait_for_completion_interruptible`（1092）。所以 `adb_pump_rx` 在 ENABLE 之后会阻塞在 ep2 read，直到 host 发包，60 s deadline 不生效。
- **影响（HYPOTHESIS）**：host 不发包时，init 会一直阻塞，直到 `wdchild` 在 170 s 执行 `LINUX_REBOOT_CMD_RESTART`（init_kexecfull.c:29）。那样走的是重启，不是 kexec，FFS reader 取证链可能缺失。
- **缓解**：
  - R2 已让 `phase2-exit` 在 `adb_feed` 后立即返回。
  - 操作上：主机测完 `echo` 立刻发 `adb shell phase2-exit`。
  - 如需彻底解决（R3，可选）：用 `rt_sigaction(SIGALRM, handler, 不带 SA_RESTART)` + `setitimer`，让阻塞的 read 返回 `-EINTR`（f_fs 会 dequeue 请求，1092-1111）。

---

## 6. CONFIRMED / HYPOTHESIS / UNKNOWN 汇总

**CONFIRMED**

- `-22` = `ffs_do_single_desc` `default:` 分支（f_fs.c:2191-2194），由偏移 16 处缺少 `hs_count` 导致 4 B 错位（第一个"描述符" `02 ff`）。
- 与 max_speed、wMaxPacketSize、DWC3 无关；`write_max_speed rc=11` 是成功写入 11 B。
- desc/strings 必须分两次 write，R1 已经这样做；66 B 不是配置描述符。
- 修复后的 66 B 离线解析通过，与 4.19 实机 blob 逐字节相同；strings 26 B 合法。
- 不需要改内核、f_fs、DT、模块。
- AOSP host 要求报头单独 24 B 一次 bulk 传输；R1 `adb_send` 违反这一点。
- f_fs epfile 的 O_NONBLOCK 在使能后无效（会阻塞）。
- f_fs 的 ADB 缓冲 ≤ PAGE_SIZE，不走 SG，与 ACM 是同一条 DMA 路径。
- R1 审计用了同样错误的偏移（39），所以没发现问题。

**HYPOTHESIS**

- R2 的 UDC bind/autoconfig、ENABLE、CNXN、`adb devices` 为 `device`、`shell echo hello` 均成功。
- 不修分帧时的实机表现（offline 或反复重连）。
- 本机 adb 37.0.1 与 AOSP main 的分帧/校验行为一致；host 使用的 CNXN 版本是 0x01000001。
- 阻塞读导致窗口超时后由看门狗重启。

**UNKNOWN**

- 实机 USB 速率（runner 没记录 `lsusb -t`）。
- 5.15 f_fs bulk 在 apps-SMMU 上的首次实机翻译（预期与 ACM 同路径可行）。
- 实际 Image（common `g5f6c469e916c`）中 f_fs.c 的确切行号。解析逻辑是上游稳定代码，而且 `read descriptors` 日志与复刻结果吻合；本文行号取自 msm-kernel 树。

---

## 7. 中文总结（约 200 字）

-22 的确切原因：R1 的 FunctionFS V2 描述符头少了位于偏移 16 的 `hs_count`，这 4 字节被错放到 FS 描述符之后（偏移 39）。内核从偏移 20 开始解析，第一个"描述符"成了 `bLength=2/bDescriptorType=0xff`，在 f_fs.c:2191-2194 的 `default` 分支返回 -EINVAL。这和 max_speed、wMaxPacketSize 512、DWC3 都无关。

最小修复：把 `hs_count` 移回头部，总长仍为 66 B，修复后与 4.19 实机 blob 逐字节相同。同时必须让 `adb_send` 分两次写报头和 payload，否则 host 读报头失败，拿不到 `device` 状态。只需重建 init/initramfs/镜像，不动内核/DT。

最不确定点：R2 首次实机的 f_fs bind 与 bulk 数据面，以及 ep2 阻塞读对 60 s 窗口和 kexec 的影响。
