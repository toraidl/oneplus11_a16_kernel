# Phase2 UFS E2 离线复现说明

范围：仅主机侧离线构建/静态审计；不要执行 adb、fastboot、su、刷写或启动；不要做 git 提交。生成物均应位于 `fx3_device_analysis/phase2-ufs-e2-20261130/`。

## 输入基座

- UFS firststage 镜像：`phase2-ufs-firststage-20261130/candidate/phase2-ufs-firststage.img`  
  SHA256 `b05aa1fd15c1e8040c946533dae900a10b178aecfde8ee346ac644d54ab89859`
- UFS firststage initramfs：`phase2-ufs-firststage-20261130/candidate/initramfs-kcap.cpio`  
  SHA256 `a284878885f08ebb25ec2997c021adfa84f0011c5a7fb17baff526eb60f8a7b7`
- UFS firststage init 源码：`phase2-ufs-firststage-20261130/candidate/init_kexecfull.c`  
  SHA256 `e0665c5607a7617e3df50ecc77adc4c7dbc29a1b583437ef6ac2ddc161ff07f6`
- UFS clockfix 镜像：`phase2-ufs-clockfix-20261130/candidate/phase2-ufs-clockfix.img`  
  SHA256 `c501ac046fc191f35dcc15865d1530641ce478cf20bbbf62e3c14e34a9c9cd25`
- clockfix DTB：`phase2-ufs-clockfix-20261130/candidate/dtb-v3e-clockfix.dtb`  
  SHA256 `76686b73d53d0820764db9fabea657c5cf82be22fa9be2ab33d65176d200a07b`

## 复现命令

```bash
cd /home/bruce/kernel_build/fx3_device_analysis/phase2-ufs-e2-20261130
TMPDIR=$PWD/tmp python3 tools/build.py
TMPDIR=$PWD/tmp python3 tools/audit.py
sha256sum -c SHA256SUMS
```

`tools/audit.py` 会做一次确定性 rebuild 并比较 image/cpio/gz/init/source/provenance 哈希；成功时 `failed` 为空。当前审计为 63/63 项通过。

## 当前关键产物

| 产物 | SHA256 | 大小 |
|---|---|---:|
| `candidate/phase2-ufs-e2.img` | `234625dbbc76b49329ff7694c5b0a33ff22e22f44b82894f59b61c8e98ebf134` | 79,388,672 |
| `candidate/kernel.Image` | `5e97d120678e6f38fb65c334d1e3a7866d92d9263ad7c48401ad4b8c763aebf4` | 41,875,968 |
| `candidate/dtb-v3e-clockfix.dtb` | `76686b73d53d0820764db9fabea657c5cf82be22fa9be2ab33d65176d200a07b` | 573,583 |
| `candidate/initramfs-kcap.cpio` | `150f2d8c06671053ab0df3224b60ab7d223b9b7c973869219c1638085ed6ef13` | 107,824,540 |
| `candidate/initramfs-kcap.cpio.gz` | `0ec1934c42ed4d401a1a9181bfe93eae4b10650afbf2a9154d14db37aaa386eb` | 36,925,628 |
| `candidate/init_kexecfull` | `0daa27e4d0bb1ab65c7f0508de068c1eb8e9ca1b3893f6967f25582a6d9a6ef9` | 186,960 |
| `candidate/init_kexecfull.c` | `93ed58b6675b25811b998bdfba18dd1e8496d9b7163a8758068b90ba47ac7c89` | 163,249 |
| `candidate/cmdline.txt` | `91fce6a370f0f8d4cba3a7685c3db05a90fae7554498a9d4e19c3024914b1e27` | 344 |
