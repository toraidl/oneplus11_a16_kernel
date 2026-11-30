# Phase2 ICC/SS R2 离线复现说明

范围：仅主机侧离线构建/审计；未执行 adb、fastboot、su、刷写或启动；未做 git 提交。所有生成物均在 `fx3_device_analysis/phase2-icc-r2-20261130/`。

## 输入基座

- S2/M4 镜像：`s2-iommus.img` `3aacacb2c6323a596da96300d505ba1e3ad4520a82ed44ca138782eade901a6d`。
- Phase2 ADB R2：`adb_r2/phase2-adb.img` `b182e2fb8a4b798352c171f8058daa02032883edcf4d204729291ea1a3caedbf`，其 init 已包含 f_fs ADB 与 ACM 回退。
- qnoc 模块沿用首候选审计过的同一 5.15 构建产物：`qnoc-qos.ko`、`qnoc-kona.ko`。

## 复现

```bash
cd /home/bruce/kernel_build/fx3_device_analysis/phase2-icc-r2-20261130
python3 tools/make_dtb.py
TMPDIR=$PWD/tmp python3 tools/build.py
TMPDIR=$PWD/tmp python3 tools/audit.py
sha256sum -c SHA256SUMS
```

## 关键产物

| 产物 | SHA256 | 大小 |
|---|---|---:|
| `candidate/phase2-icc-r2.img` | `356faeb7297b68c9a83a8bd354ec0822ff537038808aad5dd34d90e26996be62` | 77,656,064 |
| `candidate/kernel.Image` | `5e97d120678e6f38fb65c334d1e3a7866d92d9263ad7c48401ad4b8c763aebf4` | 41,875,968 |
| `candidate/dtb-v3e.dtb` | `49a1b51a2cb2b21579fb9fc1d310aef8ec51d82a7b36d77c04d8e60344dc2fef` | 573,583 |
| `candidate/initramfs-kcap.cpio.gz` | `ddcd95c6c99d18645cc920426f9a720d1ba8c11ab00000bba0cfc8174e964547` | 35,196,040 |
| `candidate/initramfs-kcap.cpio` | `c499aa32b5387424704d652359900346ea3af32ae97c91ac26feac6edeab4d96` | 101,778,324 |
| `candidate/init_kexecfull` | `7b6419eb6c17cc02e111b16a0416b6c5cc6def73de80c00e2fd4a166c14164cc` | 162,912 |
| `candidate/init_kexecfull.c` | `1c6e6253af448954337f28145130b0a6994a2bc140a86571129c5576bbf602ea` | 144,726 |
| `candidate/cmdline.txt` | `91fce6a370f0f8d4cba3a7685c3db05a90fae7554498a9d4e19c3024914b1e27` | 344 |

审计当前为 38/38 通过：boot header/三段哈希、DT 结构、41 模块 ABI 2039 imports 0 mismatch/0 untracked、`module_layout 0x0222dd63` 41/41、init 顺序、ADB/FFS/ACM、SMMU early、确定性重建。
