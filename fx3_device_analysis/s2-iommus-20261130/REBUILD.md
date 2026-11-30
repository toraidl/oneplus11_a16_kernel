# S2 iommus 包重建说明

日期：2026-11-30
范围：仅主机侧离线构建与审计。**没有执行 adb / fastboot / su / 刷写 / 启动，没有读写任何设备分区。**
输出根目录：`/home/bruce/kernel_build/fx3_device_analysis/s2-iommus-20261130/`

## 1. 目标

在已验证的 S1 基础上只改两件事：

1. **恢复 `soc/ssusb@a600000/iommus`**（S1 的 DT 把它删掉了）；
2. **恢复真实 UDC pullup**（去掉 `dwc3-no-pullup.ko` kprobe 模块）。

其余全部保持 S1 已接受内容：Arm B 内核、SCM gate、Arm B SSPHY 块、Stage-A IOMMU CMA
provider、D2/D3 GDSC 逻辑、早加载的 `qcom,skip-init` 版 `arm_smmu.ko`（在 gcc-sm8250 之前）。

## 2. 钉住的输入

| 输入 | SHA256 |
|---|---|
| Arm B kernel.Image | `5e97d120678e6f38fb65c334d1e3a7866d92d9263ad7c48401ad4b8c763aebf4` |
| S2 DTB（d1e） | `33e261e6895cb986a9edaceb751f7eb707c3bfde2d73e063bf57a4e547c1132d` |
| S1 DTB（d2，对照） | `44056c1710b3bcc8bf905ef60fd63dab35306d080f7e4ea4dd8f47de950ea7ec` |
| Stage-A cpio.gz | `23651fa3c0d5d841f3f75593464aad0a1ad20dd6aa42b222b94c5a90f7718ff3` |
| cmdline | `91fce6a370f0f8d4cba3a7685c3db05a90fae7554498a9d4e19c3024914b1e27` |
| qcom-scm overlay（SCM r1） | `8eefb6e0332de34f04f2bd20c831e03646d9460e9e9bdec137a061675cbae445` |
| arm_smmu.ko（breadcrumb/skip-init） | `926183900bf8cb83bd56f807644aa60a27546a7086eda1be4b1735241cf04b86` |
| d3_insert.c（S2 插入代码的母本） | `b4284ff76a7b876667cd77b7c3ac54d71cc3ca6b48869c345d6c2e3e0f459173` |
| s2_insert.c（本包实际使用） | `3636a1ff32fd542181b1347f5b56eeb517d2db96a26940a456c59adb84fe337f` |
| kernel Module.symvers | `b728e000817dc26692a2a6f2dd69fbd8104a47e83cbbcd764f29a23dd79ea90f` |
| peer Module.symvers | `925ddca2c4bde9d8c9b1e902e74e3119194cc33036a1dfe2164204394b1512ae` |

`build_s2_iommus.py` 在开始前逐项校验上表，任何一项不符即中止。

## 3. 构建

```bash
cd /home/bruce/kernel_build/fx3_device_analysis/s2-iommus-20261130
python3 builder/build_s2_iommus.py
```

产物写入 `s2_iommus/`。构建脚本内置下列硬门禁，任一失败即 `SystemExit`：

- DTB：`ssusb@a600000/iommus` 存在，值为 `000000470000000000000000`，
  phandle `0x47` 解析到 `/soc/apps-smmu@15000000`，`#iommu-cells=2`，
  `qcom,skip-init` 仍在，`dwc3 dr_mode=otg`，`/firmware/qcom_scm` 仍在；
- DTB 对 S1 的结构化 diff 必须恰好是 `+/soc/ssusb@a600000/iommus`，无删除、无改值、节点集不变；
- 模块集必须恰好 39 个，且不含 `dwc3-no-pullup.ko`；
- 打包进去的 `modules/arm_smmu.ko` 必须等于钉住的 skip-init 模块（字节级）；
- init 源码里 early arm_smmu 块唯一、位于 `gcc-sm8250` 之前、内部顺序正确；
- init 源码不得出现 `dwc3-no-pullup`。

## 4. 审计

```bash
python3 builder/audit_s2.py
```

输出 `s2_iommus/evidence/module-abi-audit.json`、`s2_iommus/evidence/static-checks.json`、
`s2_iommus/evidence.json`、`s2_iommus/SHA256SUMS.txt`。审计独立重解 cpio/DTB/boot image，
并重跑 39 个模块的 import CRC 检查。当前 48/48 通过。

## 5. 产物

| 产物 | SHA256 | 大小 |
|---|---|---|
| `s2_iommus/s2-iommus.img` | `3aacacb2c6323a596da96300d505ba1e3ad4520a82ed44ca138782eade901a6d` | 77,488,128 |
| `s2_iommus/kernel.Image` | `5e97d120678e6f38fb65c334d1e3a7866d92d9263ad7c48401ad4b8c763aebf4` | 41,875,968 |
| `s2_iommus/dtb-v3e.dtb` | `33e261e6895cb986a9edaceb751f7eb707c3bfde2d73e063bf57a4e547c1132d` | 572,341 |
| `s2_iommus/initramfs-kcap.cpio.gz` | `db66361549246c5ce4d79990e0fffef74b671397a1aa0c4e2f19167bef1ca7ca` | 35,030,683 |
| `s2_iommus/initramfs-kcap.cpio` | `902ca905dbb08f341ded4c15545f25d3615ac4fc67fcc76a46547919a28de207` | 101,134,900 |
| `s2_iommus/init_kexecfull` | `a2f8013cf30065c8b7ee4fd9d69f89dbaf0373a770a6da2ed60873ae6a6a4969` | 145,088 |
| `s2_iommus/init_kexecfull.c` | `493af7fc6c8987cd2784b32f0f0d498946868bc40b2c2bc31e7a8654526c2281` | 118,346 |
| `s2_iommus/cmdline.txt` | `91fce6a370f0f8d4cba3a7685c3db05a90fae7554498a9d4e19c3024914b1e27` | 344 |

复现性：连续两次执行 `build_s2_iommus.py`，镜像、init 二进制、cpio.gz 的 SHA256 完全一致
（`initramfs` 使用 `mtime=0` 的 gzip，clang 输出确定）。

## 6. 与 S1 的差异

| 维度 | S1 | S2 |
|---|---|---|
| DTB | d2 `44056c17`，无 ssusb iommus | d1e `33e261e6`，+`iommus = <0x47 0 0>` |
| pullup | `dwc3-no-pullup.ko` kprobe 强制返回 0 | 无该模块，真实 pullup |
| 模块数 | 40 | 39 |
| 模块 imports | 2074（1980 kernel + 94 peer） | 2067（1973 kernel + 94 peer） |
| 镜像 | `s1-early.img e15ef163` | `s2-iommus.img 3aacacb2` |

其余（内核、cmdline、SCM gate、SSPHY、IOMMU CMA provider、early arm_smmu 块、GDSC 逻辑）逐字节不变。

## 7. 约束

- **禁止**把本包当作已验证镜像；它只经过离线构建与静态审计。
- 任何设备运行都需外层明确授权；本任务未执行、也不授权任何设备操作。
- 运行前检查清单与回退步骤见 `report.md` 第 8、9 节。
