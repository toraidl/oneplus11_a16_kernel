# E4d 复现

## 输入

- E4 镜像 `phase2-ufs-e4-20261130/candidate/phase2-ufs-e4.img`
  SHA256 `92b7126d...`
- E4 cpio `phase2-ufs-e4-20261130/candidate/initramfs-stock-e4.cpio`
  SHA256 `2a2ab2bb...`
- kernel `5e97d120...`，DTB `76686b73...`，cmdline `638796b8...`
- `fx3kmsg-e4.ko` SHA256 `3ee42414...`

## 重建 fx3kmsg（controlled 5.15 树）

```sh
export PATH=/home/bruce/kernel_build/oneplus11_a16/kernel_platform/prebuilts/clang/host/linux-x86/clang-r450784e/bin:$PATH
make -C /home/bruce/kernel_build/fx3_device_analysis/smmu-handoff-20261130/build/kernel \
  M=$PWD/inputs/fx3kmsg-src ARCH=arm64 LLVM=1 LLVM_IAS=1 \
  CROSS_COMPILE=aarch64-linux-gnu- modules
```

`inputs/fx3kmsg-src/Makefile` 已关闭 KASAN/UBSAN 对该文件的插桩。
期望：`modprobe --dump-modversions fx3kmsg.ko` 的 `module_layout`
为 `0x0222dd63`，且没有 `__asan_*`。

## 重建镜像

```sh
python3 tools/build.py
sha256sum -c SHA256SUMS
```

`tools/build.py` 会校验所有输入 pin、stock init 字节、50 模块保持、
`modules.load` 前两项、`modules.dep`、boot header/cmdline；输出
`candidate/phase2-ufs-e4d.img`。
