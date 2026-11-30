# Phase2 ADB R1 重建说明

日期：2026-11-30  
目录：`/home/bruce/kernel_build/fx3_device_analysis/phase2-adb-20261130/`  
范围：**仅离线构建与审计**。没有执行 adb / fastboot / su / 刷写 / 启动，没有读写设备分区。

## 1. 目标

在 M4 已验证的 S2（apps-SMMU + DWC3 iommus + 真实 pullup）上，用内核**已内建**的
FunctionFS 承载一个最小 userspace ADB server：

- 只替换 S2 `init` 中 `_start` 的 `configure_acm_gadget();` 调用点为 `phase2_adb_start();`
- 插入 `builder/adb_core.c`（协议核心）+ `builder/adb_ffs.c`（FFS/configfs/命令）
- 替换 S2 phase banner
- initramfs 中**除 `/init` 外所有条目逐字节不变**（39 模块、`/rkernel`、`/rinitrd`、dev 节点）
- 内核、DTB、cmdline 逐字节不变；不重编内核

## 2. 钉住输入（构建脚本逐项校验 SHA256）

| 输入 | SHA256 |
|---|---|
| Arm-B `kernel.Image` | `5e97d120678e6f38fb65c334d1e3a7866d92d9263ad7c48401ad4b8c763aebf4` |
| d1e DTB | `33e261e6895cb986a9edaceb751f7eb707c3bfde2d73e063bf57a4e547c1132d` |
| 对照 d2 DTB | `44056c1710b3bcc8bf905ef60fd63dab35306d080f7e4ea4dd8f47de950ea7ec` |
| S2 init 源码 | `493af7fc6c8987cd2784b32f0f0d498946868bc40b2c2bc31e7a8654526c2281` |
| S2 initramfs.cpio | `902ca905dbb08f341ded4c15545f25d3615ac4fc67fcc76a46547919a28de207` |
| S2 镜像（首选回退） | `3aacacb2c6323a596da96300d505ba1e3ad4520a82ed44ca138782eade901a6d` |
| M5 镜像（ACM 回退） | `10cc2b2ff5aaa220aeb1155ea0d95f51d79afb4504ee975b359dcad998f80a83` |
| Stage-A cmdline | `91fce6a370f0f8d4cba3a7685c3db05a90fae7554498a9d4e19c3024914b1e27` |
| `pack_boot.py` | `97aba566d3174a32a45e58e4d5db127d359407b5dc6e3ca7f9845058181e7b9a` |
| kernel `Module.symvers` | `b728e000817dc26692a2a6f2dd69fbd8104a47e83cbbcd764f29a23dd79ea90f` |
| peer `Module.symvers` | `925ddca2c4bde9d8c9b1e902e74e3119194cc33036a1dfe2164204394b1512ae` |
| 受控 `.config` | `2fd02f997518680e6bb585bb2f04d22d438e38e14a8dda4abfac7b2225d01a1a` |

构建同时断言内核侧 FunctionFS：

- `.config` / 内嵌 IKCONFIG：`CONFIG_USB_F_FS=y`、`CONFIG_USB_CONFIGFS_F_FS=y`、`CONFIG_USB_CONFIGFS=y`
- `System.map`：`ffs_fs_type`、`ffs_alloc_inst`、`ffs_func_bind`、`ffs_fs_get_tree`、`ffs_ep0_write`
- `modules.builtin`：`kernel/drivers/usb/gadget/function/usb_f_fs.ko`
- `kernel.Image`：`functionfs`、`FFS_ACTIVE`、`drivers/usb/gadget/function/f_fs.c`

## 3. 构建

```bash
cd /home/bruce/kernel_build/fx3_device_analysis/phase2-adb-20261130
python3 builder/build_phase2_adb.py
```

产物写入 `adb_r1/`：

| 产物 | SHA256 | 大小 |
|---|---|---|
| `phase2-adb.img` | `77bba92b4b6c2c522d71f1dfca8d1561c8546c789f9a93d0df37cb3f25632a3a` | 77,500,416 |
| `kernel.Image` | `5e97d120…` | 41,875,968 |
| `dtb-v3e.dtb` | `33e261e6…` | 572,341 |
| `initramfs-kcap.cpio.gz` | `1ca36a54a6d7428f9677bdfa48f2abc80d046633d2293bcb6d9f188283d8bfed` | 35,041,387 |
| `initramfs-kcap.cpio` | `ca9228fa37aa439d6b70f9cf7acd817ed684c9c34908e059efab139939d1284a` | 101,150,292 |
| `init_kexecfull` | `2af3be73ccee27c4555a60bea6ccdc163f361486b7807932b97e6d39b4a111db` | 160,480 |

连续两次执行，镜像 / init / cpio.gz / init 源码哈希不变。

## 4. 审计

```bash
python3 builder/audit_phase2_adb.py
```

83 项检查，覆盖：

- 输入/输出/boot header v2 回读哈希
- cpio：条目名与 S2 相同、除 `init` 外逐字节相同、39 模块、无 `dwc3-no-pullup.ko`
- 模块 `vermagic` 后缀按 `same_magic()` 语义匹配；S2 实机 `module_load_rc` 39 项 0/-17
- init：AArch64、静态、无未定义符号、`FX3ADB`/`device::`/`FX3ADB0001` 等 marker
- FFS 描述符（66 B）/字符串（26 B）结构逐字段校验，并确认同样字节存在于 init 二进制
- FFS 内核事实：modern strings 解析、epfiles 在 strings 之后创建、`FUNCTIONFS_ENABLE` 在
  set_alt 触发、configfs 实例名分割、`functions/ffs.adb` ↔ mount source `adb`
- **f_fs epfile 没有 `.poll`**（只有 ep0 有）→ 源码必须只 poll ep0 + 非阻塞 pump ep2
- init 源码相对 S2 只删 banner 一行；ACM helper 与 early arm_smmu 原样保留
- 主机协议单元测试（x86-64，同一份 `adb_core.c`）全 PASS

输出：`evidence/static-checks.json`、`evidence/audit-summary.json`、
`evidence/host-protocol-test.{json,log}`、`SHA256SUMS.txt`。

## 5. 主机协议单元测试（离线）

```bash
cc -O2 -Wall -Wextra -o /tmp/test_adb_core builder/test_adb_core.c
/tmp/test_adb_core
```

期望最后一行 `RESULT PASS`。覆盖 CRC 校验值、CNXN、单次 shell、交互 shell、
服务拒绝、Host OKAY 忽略、`phase2-exit`、坏 magic 忽略。

## 6. 主机实机脚本（需授权后运行）

`host/adb_phase2_check.sh`：等待 `18d1:4ee7`/`FX3ADB0001`，执行
`adb devices -l`、`shell echo hello`、`uname`、`id`、`cat /proc/version`、`dmesg`，
最后 `phase2-exit` 提前结束窗口。`bash -n` 已通过；**本任务未运行它**。

## 7. 与 S2 的差异

| 维度 | S2 | R1 |
|---|---|---|
| 内核/DTB/cmdline | — | 逐字节相同 |
| 模块 | 39 | 逐字节相同 |
| init 调用点 | `configure_acm_gadget();` | `phase2_adb_start();`（内部失败回退 ACM） |
| init 新增 | — | 608 条去重源码行（ADB core/ffs + 新调用点/banner） |
| 删除的源码行 | — | 仅 S2 phase banner |
| 镜像 | `3aacacb2…` | `77bba92b…` |

## 8. 约束

- 本包是**未上机验证**的候选；唯一已实机验证的基线是 S2（M4）。
- 任何设备运行都需外层明确授权；本任务未执行、也不授权任何设备操作。
- 运行前检查、日志锚点、失败分层与回退见 `report.md` 第 5–7 节。
