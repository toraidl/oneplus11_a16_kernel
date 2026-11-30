# Phase2 ICC/SS R3 离线复现说明

范围：仅主机侧离线构建/静态审计；不要执行 adb、fastboot、su、刷写或启动；不要做 git 提交。生成物均应位于 `fx3_device_analysis/phase2-icc-r3-20261130/`。

## 输入基座

- 已实机通过 R2 镜像：`phase2-icc-r2-20261130/candidate/phase2-icc-r2.img`  
  SHA256 `356faeb7297b68c9a83a8bd354ec0822ff537038808aad5dd34d90e26996be62`
- R2 initramfs：`phase2-icc-r2-20261130/candidate/initramfs-kcap.cpio`  
  SHA256 `c499aa32b5387424704d652359900346ea3af32ae97c91ac26feac6edeab4d96`
- R2 init 源码：`phase2-icc-r2-20261130/candidate/init_kexecfull.c`  
  SHA256 `1c6e6253af448954337f28145130b0a6994a2bc140a86571129c5576bbf602ea`
- kernel/DTB/cmdline 直接复用 R2 candidate 字节，不重新生成 DT，不重编 kernel，不重编模块。

`tools/build.py` 会先校验上述 pin，再从 R2 init 源码应用固定变换：加入 FX3ICC dump helper、CNXN+2s 调用点、UDC 10 秒 post-BOUND 采样和 icc-r3 版本字符串。initramfs 以 R2 cpio 为基座，只替换 `/init` payload。

## 复现命令

```bash
cd /home/bruce/kernel_build/fx3_device_analysis/phase2-icc-r3-20261130
TMPDIR=$PWD/tmp python3 tools/build.py
TMPDIR=$PWD/tmp python3 tools/audit.py
sha256sum -c SHA256SUMS
```

说明：`tools/audit.py` 内部会做一次确定性 rebuild 并比较前后哈希，因此耗时比单独 build 长；成功时应输出 `failed: []`，共 61/61 项通过。

## 关键产物

| 产物 | SHA256 | 大小 |
|---|---|---:|
| `candidate/phase2-icc-r3.img` | `2c75576bd04ee6a01111e95005c320bb05aae6dc3a827b608ba2fc0c0a58967e` | 77,660,160 |
| `candidate/kernel.Image` | `5e97d120678e6f38fb65c334d1e3a7866d92d9263ad7c48401ad4b8c763aebf4` | 41,875,968 |
| `candidate/dtb-v3e.dtb` | `49a1b51a2cb2b21579fb9fc1d310aef8ec51d82a7b36d77c04d8e60344dc2fef` | 573,583 |
| `candidate/initramfs-kcap.cpio.gz` | `546feab07b933f13395d2fa351158c851918a2a474d540987495129a1c4cd4ef` | 35,200,315 |
| `candidate/initramfs-kcap.cpio` | `b2c7b8b5fb1982cc4710f0e65b617b0a6a466a6de051440297f555d474ba916f` | 101,785,612 |
| `candidate/init_kexecfull` | `5963ee877c7ea7f50241af452b1ca24313eaac2b466a0e237e18e9f7217ba411` | 170,200 |
| `candidate/init_kexecfull.c` | `71fac46724d9e6e88a4794e12b86a51b1b9d4479ef1fcb9ec3b657c6eaad3101` | 151,797 |
| `candidate/cmdline.txt` | `91fce6a370f0f8d4cba3a7685c3db05a90fae7554498a9d4e19c3024914b1e27` | 344 |

审计覆盖：boot header v2 三段哈希、kernel/DTB/cmdline 与 R2 字节相等、cpio 仅 `/init` payload 改变、41 模块集合和字节相同、ABI 2039 imports 0 mismatch/0 untracked、`module_layout 0x0222dd63` 41/41、init 观测逻辑、ADB/ACM/SMMU/USB 顺序保持、确定性重建。
