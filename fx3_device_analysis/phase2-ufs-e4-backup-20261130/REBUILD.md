# 只读备份复现命令（stock 4.19 root ADB）

以下命令只读；`dd` 输出到主机，不写设备分区。设备序列号按当前机器替换。

```sh
D=fx3_device_analysis/phase2-ufs-e4-backup-20261130
mkdir -p "$D"

adb -s 7f95dee9 exec-out su -c \
  'dd if=/dev/block/by-name/metadata bs=4096 count=4096 2>/dev/null' \
  > "$D/metadata.img"

adb -s 7f95dee9 exec-out su -c \
  'dd if=/dev/block/by-name/super bs=4096 count=2048 2>/dev/null' \
  > "$D/super-lp-first8MiB.img"

for n in vbmeta vbmeta_system vbmeta_vendor; do
  adb -s 7f95dee9 exec-out su -c \
    "dd if=/dev/block/by-name/$n bs=4096 count=16 2>/dev/null" \
    > "$D/$n.img"
done

adb -s 7f95dee9 exec-out su -c \
  'dd if=/dev/block/by-name/boot bs=4096 count=24576 2>/dev/null' \
  > "$D/boot.img"

adb -s 7f95dee9 exec-out su -c \
  'dd if=/dev/block/by-name/dtbo bs=4096 count=6144 2>/dev/null' \
  > "$D/dtbo.img"

(cd "$D" && sha256sum *.img > SHA256SUMS)
```

解析：

```sh
AVB=oneplus11_a16/kernel_platform/prebuilts/kernel-build-tools/linux-x86/bin/avbtool
"$AVB" info_image --image "$D/vbmeta.img"
"$AVB" info_image --image "$D/vbmeta_system.img"
"$AVB" info_image --image "$D/vbmeta_vendor.img"
"$AVB" info_image --image "$D/boot.img"
dumpe2fs -h "$D/metadata.img"
```

注意：`avbtool verify_image` 对这三个独立的 vbmeta 分区会报签名失败；
这是本次记录的事实（既有 unlocked/verification-disabled 基线），
不要通过改写 vbmeta 去“修复”。
