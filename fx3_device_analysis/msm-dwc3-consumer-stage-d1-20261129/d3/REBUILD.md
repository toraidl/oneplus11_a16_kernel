# D3 configfs ACM gadget 重建说明

本目录是 D2 的离线派生包：内核、DTB、模块集合和命令行保持 D2 不变，唯一功能性变化是重新生成 freestanding `init`。构建和审计全部在主机完成；本流程不执行 `adb`、`fastboot`、`su`、刷写或启动。

## 产物

- `d3-gadget.img`：Android boot image v2
  - SHA256: `f697d9c4842bc3069b3542dcba91b8b51a8c7d7fcfda9b6f8cc0def60b97d815`
- `init_kexecfull.c`：生成后的 init 源码
  - SHA256: `783b78774cd3863ffcf02c07e3931d3a980beb6f76e74ad234df8c99dfce124c`
- `init_kexecfull`：aarch64 freestanding init ELF
  - SHA256: `fddc3683de2e14fde94cb9717fca679522c955ea76320e56ddc5fe70e1b28685`
- `initramfs-kcap.cpio.gz`：打包后的 initramfs
  - SHA256: `aac98c78181f41d504a59e1c4cb00aaae2c48a1f65bef01ccaa6f2bf10dc60bf`
- `kernel.Image`：沿用 D2/Arm-B 内核
  - SHA256: `5e97d120678e6f38fb65c334d1e3a7866d92d9263ad7c48401ad4b8c763aebf4`
- `dtb-v3e.dtb`：沿用 D2 DT（`ssusb` 无 `iommus`）
  - SHA256: `44056c1710b3bcc8bf905ef60fd63dab35306d080f7e4ea4dd8f47de950ea7ec`

`kernel-usb-config.txt` 是从 `kernel.Image` 内嵌 IKCONFIG 离线提取的证据：`CONFIG_CONFIGFS_FS=y`、`CONFIG_USB_LIBCOMPOSITE=y`、`CONFIG_USB_CONFIGFS=y`、`CONFIG_USB_CONFIGFS_ACM=y`，因此 ACM configfs 函数不依赖新增模块。

## gadget 配置如何落地

`init` 在加载 `phy-generic.ko`、`redriver.ko`、`eud.ko`、`dwc3-msm.ko` 后，最多等待 12 秒，直到 `/sys/class/udc/a600000.dwc3` 出现；随后通过原始 aarch64 syscall 完成以下 configfs 序列：

1. 如果 `/sys/kernel/config/usb_gadget` 不存在，执行
   `mount("configfs", "/sys/kernel/config", "configfs", 0, NULL)`。
2. `mkdir /sys/kernel/config/usb_gadget/g1`。
3. 写入设备描述符：
   - `idVendor = 0x1d6b`
   - `idProduct = 0x0104`
   - `bcdDevice = 0x0100`
   - `bcdUSB = 0x0200`
4. `mkdir strings/0x409`，并写入：
   - `serialnumber = fx3d3acm0001`
   - `manufacturer = Linux`
   - `product = FX3 D3 ACM Gadget`
5. `mkdir configs/c.1`，写 `MaxPower = 250`。
6. `mkdir functions/acm.usb0`。
7. 用 `symlinkat("/sys/kernel/config/usb_gadget/g1/functions/acm.usb0", AT_FDCWD, "/sys/kernel/config/usb_gadget/g1/configs/c.1/acm.usb0")` 关联 ACM 函数。这里必须使用绝对目标：freestanding init 的工作目录不是 gadget 根目录，若直接写文档示例中的相对形式 `functions/acm.usb0`，`kern_path()` 会按进程 cwd 解析并失败。
8. 写 `UDC = a600000.dwc3` 触发绑定。
9. `nsleep(6)` 等待 host 枚举窗口，然后读回 `UDC` 验证仍是 `a600000.dwc3`。

每个步骤都会输出：

```text
FX3DIAG: GADGET step=<name> rc=<n>
```

其中 `mkdir`/`symlink`/`mount` 成功通常为 `rc=0`；写文件成功通常返回写入字节数；失败为负 errno。`-EEXIST` 仅对重复执行时的目录/链接视为幂等成功。最终只会输出以下两种结果之一：

```text
FX3DIAG: GADGET result=BOUND
FX3DIAG: GADGET result=FAIL
```

`BOUND` 的判定条件是：所有配置步骤成功、`write_UDC` 成功、6 秒后读回的 UDC 名称仍精确等于 `a600000.dwc3`。这只是 gadget 绑定证据；host 端枚举结果仍需在另行授权的设备运行中观察。

## 重建

在主机上执行：

```sh
cd /home/bruce/kernel_build/fx3_device_analysis/msm-dwc3-consumer-stage-d1-20261129
python3 builder/build_d3.py
```

构建器会：

- 校验 Arm-B、SCM-r1、Stage-A-r1 输入哈希；
- 合并 Stage-A init、SCM gate、Arm-B SSPHY 块和 `builder/d3_insert.c`；
- 插入 `builder/d3_gadget_helpers.c`；
- 用既有 clang 命令编译 aarch64 freestanding init；
- 使用 D2 的 DTB 和四个 dwc3 provider 模块重组 initramfs；
- 生成 `d3/d3-gadget.img` 和 `d3/build-provenance.json`。

## 审计

DT/closure/boot-image/gadget 源码契约审计：

```sh
cd /home/bruce/kernel_build/fx3_device_analysis/msm-dwc3-consumer-stage-d1-20261129
python3 builder/audit_d3.py
```

输出：`d3/d3-offline-audit.json`。本次结果：`PASS`（DT `PASS`，closure `PASS`，gadget 静态契约 `PASS`）。

模块 ABI CRC 审计：

```sh
cd /home/bruce/kernel_build/fx3_device_analysis/msm-dwc3-consumer-stage-d1-20261129
python3 builder/audit_module_abi.py \
  d3/initramfs-kcap.cpio.gz \
  --kernel-image d3/kernel.Image \
  --kernel-symvers ../iommu-cma-provider-stage-a-r1-20261129/source/kernel/kernel-Module.symvers \
  --peer-symvers ../iommu-cma-provider-stage-a-r1-20261129/source/kernel/peer-Module.symvers \
  --report d3/d3-module-abi-audit.json
```

本次结果：38 个模块、1905 个导入 CRC 全部匹配；0 个 mismatch，0 个 untracked。

## 边界

- 不修改 `d0`/`d1`/`d2` 文件。
- 不修改任何内核模块；四个 dwc3 provider 模块按 D2 哈希原样复用。
- 不执行设备操作。`builder/reviewed_run_d3.py` 是既有设备运行辅助脚本，本 D3 离线构建未调用它；任何启动、刷写或 host 枚举观察都需要单独授权。
