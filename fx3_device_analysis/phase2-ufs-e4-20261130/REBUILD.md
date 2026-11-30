# E4 stock first-stage 离线重建说明

目录：`/home/bruce/kernel_build/fx3_device_analysis/phase2-ufs-e4-20261130/`

## 输入 pin

构建脚本会强制校验：

```text
boot-unpack/ramdisk                         9a1c9875e9d90678be053c5638713fbbd702324dec002694a87fc74de345631a
firststage initramfs-kcap.cpio              a284878885f08ebb25ec2997c021adfa84f0011c5a7fb17baff526eb60f8a7b7
firststage kernel.Image                     5e97d120678e6f38fb65c334d1e3a7866d92d9263ad7c48401ad4b8c763aebf4
clockfix dtb-v3e-clockfix.dtb               76686b73d53d0820764db9fabea657c5cf82be22fa9be2ab33d65176d200a07b
firststage cmdline.txt                      91fce6a370f0f8d4cba3a7685c3db05a90fae7554498a9d4e19c3024914b1e27
```

## 重建

```bash
cd /home/bruce/kernel_build/fx3_device_analysis/phase2-ufs-e4-20261130
python3 tools/build.py
python3 tools/audit.py
sha256sum -c SHA256SUMS
```

预期核心输出：

```text
candidate/phase2-ufs-e4.img
SHA256 92b7126d507fcca16eda5a138f0165c729526a410f0fb16afcb1a2665a11237b
size 53620736
```

`tools/audit.py` 自己会执行第二次 `tools/build.py` 并比较产物哈希；因此 audit 成功即表示确定性重建通过。depmod 对 staging root 缺少 `modules.order/modules.builtin` 的 warning 是预期现象，已保存在 `candidate/logs/depmod.log`。

## 输出布局

- `candidate/phase2-ufs-e4.img`：Android boot image v2；
- `candidate/initramfs-stock-e4.cpio(.gz)`：stock ramdisk + `/lib/modules/5.15`；
- `candidate/modules.load` / `.dep` / `.alias` / `.softdep`：depmod 与装载元数据；
- `candidate/evidence/static-checks.json`：机读审计总结果；
- `candidate/evidence/dependency-audit.json`：依赖闭包审计；
- `candidate/evidence/module-hashes.json`：模块哈希；
- `evidence.json` 与 `SHA256SUMS`：交付证据和校验清单。

## 严格边界

- 仅离线重建；不要运行 adb/fastboot/su；
- 不要 boot/flash/mount/format/write 任何设备分区；
- 不要 git add/commit/push；
- 不要修改任务目录之外的文件；
- 模块数口径是 pinned cpio 中全部 50 个非 fx3kmsg 模块；若上级要求 49，必须先指定额外排除对象，不能任意删除。
