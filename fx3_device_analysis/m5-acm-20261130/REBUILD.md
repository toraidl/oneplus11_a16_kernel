# M5 重建说明（`msm-dwc3-m5-acm`）

日期：2026-11-30  
任务目录：`/home/bruce/kernel_build/fx3_device_analysis/m5-acm-20261130/`

本包是 **纯离线** 构建：无 adb/fastboot/su、无刷写/启动、无设备分区读写。
M5 = S2（apps-SMMU iommus + 真实 UDC pullup）+ 设备侧 configfs ACM ttyGS0 echo
+ 主机侧 `acm_probe.py` + 窗口内 IOMMU/SMMU 诊断。

---

## 0. 环境

| 项 | 值 |
|---|---|
| 主机 | Linux x86_64 |
| Python | `python3`（标准库；无 pyserial 依赖） |
| init 编译器 | `…/oneplus11_a16/kernel_platform/prebuilts/clang/host/linux-x86/clang-r450784e/bin/clang` |
| 目标 | `--target=aarch64-linux-gnu -fuse-ld=lld -nostdlib -static` |
| 内核配置工具 | `…/kernel_platform/common/scripts/extract-ikconfig` |
| 设备操作 | **无** |

M5 不重新编译内核模块；39 个模块与 S2 完全相同，来自已钉住的 Stage-A / D1 包。
构建脚本只重新汇编 freestanding `init`、重打 initramfs、重打 boot image。

---

## 1. 固定输入（构建脚本逐项校验 SHA256）

| 输入 | SHA256 |
|---|---|
| Arm-B `kernel.Image` | `5e97d120678e6f38fb65c334d1e3a7866d92d9263ad7c48401ad4b8c763aebf4` |
| Stage-A `dtb-v3e.dtb` | `712f5f1e832b36b7c69c485deec35020d06d704e89106230b2f7935ac12420e0` |
| SCM-r1 `dtb-v3e.dtb` | `2544c3edd70d34b3e461eea624eddddf3cf5fcb37e5055b4d588a10099cc9611` |
| d1e DTB（M5 使用） | `33e261e6895cb986a9edaceb751f7eb707c3bfde2d73e063bf57a4e547c1132d` |
| S1 d2 DTB（对比） | `44056c1710b3bcc8bf905ef60fd63dab35306d080f7e4ea4dd8f47de950ea7ec` |
| Stage-A `initramfs-kcap.cpio.gz` | `23651fa3c0d5d841f3f75593464aad0a1ad20dd6aa42b222b94c5a90f7718ff3` |
| `cmdline.txt` | `91fce6a370f0f8d4cba3a7685c3db05a90fae7554498a9d4e19c3024914b1e27` |
| kernel `Module.symvers` | `b728e000817dc26692a2a6f2dd69fbd8104a47e83cbbcd764f29a23dd79ea90f` |
| peer `Module.symvers` | `925ddca2c4bde9d8c9b1e902e74e3119194cc33036a1dfe2164204394b1512ae` |
| arm_smmu skip-init `.ko` | `926183900bf8cb83bd56f807644aa60a27546a7086eda1be4b1735241cf04b86` |
| qcom-scm overlay | `8eefb6e0332de34f04f2bd20c831e03646d9460e9e9bdec137a061675cbae445` |
| S2 插入片段 | `s2-iommus-20261130/builder/s2_insert.c` = `3636a1ff…` |
| S2 init 源 | `493af7fc6c8987cd2784b32f0f0d498946868bc40b2c2bc31e7a8654526c2281` |
| d3 gadget helper | `c77a4b1ab0e5053b085ce076931a12bfc0a16236a32046c88889d417070f55a3` |
| M5 insert | `56ab76f241a66c8a36e2a25011f883a401edd9dad10c6bc8ead602b68c46c2fb` |
| M5 ACM helper 片段 | `98d73948edea541a17b053aedf5be46a5e984955a4bca583a79e2606cdff1768` |
| 主机探针 | `bb6d6f72e9251815c1f56b80978ccf2889f29d1ed6c8a83ad482be17915f9b61` |
| S2 回退镜像 | `3aacacb2c6323a596da96300d505ba1e3ad4520a82ed44ca138782eade901a6d` |

> 正确路径：S2 源码在 `s2-iommus-20261130/builder/`，不是
> `msm-dwc3-consumer-stage-d1-20261129/builder/s2_insert.c`（该文件不存在）。

---

## 2. 构建

```bash
cd /home/bruce/kernel_build/fx3_device_analysis/m5-acm-20261130
python3 builder/build_m5_acm.py
```

输出目录：`m5_acm/`

| 文件 | 说明 |
|---|---|
| `m5-acm.img` | **最终启动镜像** |
| `kernel.Image` | Arm-B 内核（原样复制） |
| `dtb-v3e.dtb` | d1e DTB（原样复制） |
| `cmdline.txt` | Stage-A cmdline（原样复制） |
| `init_kexecfull.c` | 合并后的 freestanding init 源码 |
| `init_kexecfull` | 编译后的 init |
| `m5_gadget_helpers.c` | d3 helper + M5 片段的派生结果（供审计） |
| `initramfs-kcap.cpio(.gz)` | 重打的 initramfs |
| `modules.dep` | 原样复制 |
| `build-provenance.json` | 全部输入/产物哈希与检查 |
| `logs/` | 编译、打包、ikconfig、构建日志 |

单次构建成功时退出码 0；任一断言失败会打印 `FAIL: …` 并以非 0 退出。

关键断言（摘要）：

- S2 init 源哈希固定；M5 相对 S2 只少 `nsleep(6);` 和旧 banner 两行；
- `m5_insert.c` 相对 `s2_insert.c` 只改最后 banner 一行；
- helper 派生只改 `nsleep(6)` 一行并插入 M5 片段；
- 39 模块、arm_smmu 钉住、qcom-scm overlay、无 dwc3-no-pullup；
- DTB iommus/phandle/skip-init/dr_mode/qcom_scm；
- 受控内核 `CONFIG_DEVTMPFS=n`、ACM/U_SERIAL=y、IOMMU_DEBUGFS=n；
- ACM 阻塞上限 40 s ≤ 45 s；
- `/dev/kmsg` 安全网与 `dev/kmsg` cpio 条目；
- 镜像/init/cpio 哈希写入 provenance。

---

## 3. 复现性

```bash
python3 builder/repro_check.py
```

连续两次执行 `build_m5_acm.py`，比较 10 个确定性产物：

`m5-acm.img`、`init_kexecfull`、`init_kexecfull.c`、`initramfs-kcap.cpio`、
`initramfs-kcap.cpio.gz`、`dtb-v3e.dtb`、`kernel.Image`、`cmdline.txt`、
`m5_gadget_helpers.c`、`build-provenance.json`。

成功输出 `deterministic: true`、`different: {}`，并写
`m5_acm/evidence/repro-build.json`。

本次结果：

```
m5-acm.img        10cc2b2ff5aaa220aeb1155ea0d95f51d79afb4504ee975b359dcad998f80a83
init_kexecfull    906e8f8f06c23ff1310d8e6eebfa765bb96932514ff1cd245a16ce8793b65541
cpio.gz           d4e416de439968dd0f925280c8a42d6818312be67ae70e81be9ea15ad5defbab
```

---

## 4. 主机脚本自测

```bash
python3 builder/test_acm_probe_pty.py
```

- pty 模拟设备：probe 写 `FX3-ACM-PING\n`，对端回 `FX3ACM:…` → pass；
- 无设备：`ffff:ffff --wait 0.5` → skip、退出 2。

结果写 `m5_acm/evidence/acm-probe-pty.json`、
`acm-probe-no-device.json`、`acm-probe-self-test.json`。

真实主机用法：

```bash
python3 acm_probe.py --json-out /tmp/m5-acm-probe.json
```

成功：`status=pass`、`match=true`、`received_ascii` 含
`FX3ACM:FX3-ACM-PING`，退出 0。退出码见 `report.md` 第 4.5 节。

---

## 5. 审计

```bash
python3 builder/audit_m5.py
```

审计独立于 builder，重新解析 cpio/镜像/DTB，重跑模块 import-CRC 审计，
检查受控内核配置、S2 最小差异、ACM 时间预算、主机脚本与两次构建记录。
输出：

- `m5_acm/evidence/module-abi-audit.json`
- `m5_acm/evidence/static-checks.json`
- `m5_acm/evidence.json`
- `m5_acm/SHA256SUMS.txt`

本次结果：`120/120` 通过，`module_count=39`、`0 mismatch`、
`module_layout=0x0222dd63`、`all_import_crcs_match=true`、
`deterministic=true`。

---

## 6. 关键产物哈希（本次构建）

| 产物 | SHA256 | 大小 |
|---|---|---|
| `m5-acm.img` | `10cc2b2ff5aaa220aeb1155ea0d95f51d79afb4504ee975b359dcad998f80a83` | 77,504,512 |
| `init_kexecfull` | `906e8f8f06c23ff1310d8e6eebfa765bb96932514ff1cd245a16ce8793b65541` | 168,048 |
| `init_kexecfull.c` | `eabe620ac7c0b1ecdd1a41dbbe729a42da4a9ea08bbee81549133373edf7768b` | 135,376 |
| `initramfs-kcap.cpio` | `b99a48371182499eed507d624d4c3ef7b15d06d624d1578c51538d8a336b7c8f` | 101,157,860 |
| `initramfs-kcap.cpio.gz` | `d4e416de439968dd0f925280c8a42d6818312be67ae70e81be9ea15ad5defbab` | 35,047,047 |
| `dtb-v3e.dtb` | `33e261e6895cb986a9edaceb751f7eb707c3bfde2d73e063bf57a4e547c1132d` | 572,341 |
| `kernel.Image` | `5e97d120678e6f38fb65c334d1e3a7866d92d9263ad7c48401ad4b8c763aebf4` | 41,875,968 |
| `m5_gadget_helpers.c` | `abc522d17355fb61181ac69399babe74d0b0df9200bfadf9cf9d6764336f459b` | 23,230 |
| `acm_probe.py` | `bb6d6f72e9251815c1f56b80978ccf2889f29d1ed6c8a83ad482be17915f9b61` | 14,822 |

---

## 7. 校验

```bash
cd /home/bruce/kernel_build/fx3_device_analysis/m5-acm-20261130
sha256sum -c m5_acm/SHA256SUMS.txt
```

`SHA256SUMS.txt` 中的路径相对任务目录（`m5_acm/…`、`builder/…`、`report.md` 等），
覆盖 `m5_acm/` 下的确定性产物、`builder/`、`dtb/`、`acm_probe.py`、`report.md`、
`REBUILD.md`；不包含 `logs/`、`__pycache__`。

## 8. 注意事项

1. **不要**在本任务目录内执行任何设备命令；构建/审计脚本不含 adb/fastboot/su。
2. 镜像只用于外层授权的设备会话；回退镜像是 S2 `3aacacb2…`。
3. 若修改 `builder/m5_insert.c`、`builder/m5_acm_helpers.c`、`acm_probe.py` 或
   `builder/build_m5_acm.py` 的固定输入，必须同步更新 `EXPECTED` 中的哈希，并重跑
   `repro_check.py` 与 `audit_m5.py`；否则构建会按设计失败。
4. `m5_acm/logs/` 不参与 `SHA256SUMS.txt`；其余产物（含 evidence）参与。
5. 本包不修改 S2 的 SMMU/DT/pullup/SCM/SSPHY；若 M5 数据面失败，先回 S2，不要在本包
   继续改 SMMU。
