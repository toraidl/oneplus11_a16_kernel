# Phase2 UFS first-stage 离线复现说明

范围：仅主机侧离线构建/静态审计；不要执行 adb、fastboot、su、刷写或启动；不要做 git 提交。生成物均应位于 `fx3_device_analysis/phase2-ufs-firststage-20261130/`。

## 输入基座

- R3 镜像：`phase2-icc-r3-20261130/candidate/phase2-icc-r3.img`  
  SHA256 `2c75576bd04ee6a01111e95005c320bb05aae6dc3a827b608ba2fc0c0a58967e`
- R3 initramfs：`phase2-icc-r3-20261130/candidate/initramfs-kcap.cpio`  
  SHA256 `b2c7b8b5fb1982cc4710f0e65b617b0a6a466a6de051440297f555d474ba916f`
- R3 init 源码：`phase2-icc-r3-20261130/candidate/init_kexecfull.c`  
  SHA256 `71fac46724d9e6e88a4794e12b86a51b1b9d4479ef1fcb9ec3b657c6eaad3101`
- UFS 模块：`ufs-firststage-20261130/out/modules/` 中 9 个核心模块；`boot_mode.ko` 只用于 pin 验证，明确排除。

## 复现命令

```bash
cd /home/bruce/kernel_build/fx3_device_analysis/phase2-ufs-firststage-20261130
TMPDIR=$PWD/tmp python3 tools/build.py
TMPDIR=$PWD/tmp python3 tools/audit.py
sha256sum -c SHA256SUMS
```

`tools/audit.py` 会做一次确定性 rebuild 并比较 image/cpio/gz/init/source/provenance 哈希；成功时 `failed` 为空，57/57 项通过。

## 关键产物

| 产物 | SHA256 | 大小 |
|---|---|---:|
| `candidate/phase2-ufs-firststage.img` | `b05aa1fd15c1e8040c946533dae900a10b178aecfde8ee346ac644d54ab89859` | 79,384,576 |
| `candidate/kernel.Image` | `5e97d120678e6f38fb65c334d1e3a7866d92d9263ad7c48401ad4b8c763aebf4` | 41,875,968 |
| `candidate/dtb-v3e.dtb` | `49a1b51a2cb2b21579fb9fc1d310aef8ec51d82a7b36d77c04d8e60344dc2fef` | 573,583 |
| `candidate/initramfs-kcap.cpio` | `a284878885f08ebb25ec2997c021adfa84f0011c5a7fb17baff526eb60f8a7b7` | 107,813,436 |
| `candidate/initramfs-kcap.cpio.gz` | `267b59ed66cf1520b45329e9c6b4e0e611b62dae3f1194ef173080cbf677d136` | 36,923,901 |
| `candidate/init_kexecfull` | `c1670702f7e1310bfbb48a0a16fec818cd29fb4e61611de7e4f653cb43e9f992` | 175,856 |
| `candidate/init_kexecfull.c` | `e0665c5607a7617e3df50ecc77adc4c7dbc29a1b583437ef6ac2ddc161ff07f6` | 156,134 |
| `candidate/cmdline.txt` | `91fce6a370f0f8d4cba3a7685c3db05a90fae7554498a9d4e19c3024914b1e27` | 344 |

