# Phase2 SMMU readonly 离线复现说明

范围：仅主机侧离线构建/静态审计；不要执行 adb、fastboot、su、刷写或启动；不要做 git 提交。生成物均应位于 `fx3_device_analysis/phase2-smmu-readonly-20261130/`。

## 输入 pin

- R3 镜像：`phase2-icc-r3-20261130/candidate/phase2-icc-r3.img`  
  SHA256 `2c75576bd04ee6a01111e95005c320bb05aae6dc3a827b608ba2fc0c0a58967e`
- R3 initramfs：`phase2-icc-r3-20261130/candidate/initramfs-kcap.cpio`  
  SHA256 `b2c7b8b5fb1982cc4710f0e65b617b0a6a466a6de051440297f555d474ba916f`
- 只读模块：`smmu-readonly-log-20261130/module/arm_smmu.readonly-log.ko`  
  SHA256 `f601511ce615908bcf8138fc01fb80ca37c07e4537207074116ac57ab9745548`
- S2 回退模块 SHA256 `926183900bf8cb83bd56f807644aa60a27546a7086eda1be4b1735241cf04b86`；只读校验，不覆盖。

`tools/build.py` 不编译 kernel、不编译模块、不改 DTB、不改 init。它以 R3 cpio 为 byte-pinned 基座，仅替换 `modules/arm_smmu.ko` payload；gzip 使用 level 9 + mtime 0；boot image 由与 R3 相同的 `tools/pack_boot.py` 按 header v2/page 4096 重打包。

## 复现命令

```bash
cd /home/bruce/kernel_build/fx3_device_analysis/phase2-smmu-readonly-20261130
TMPDIR=$PWD/tmp python3 tools/build.py
TMPDIR=$PWD/tmp python3 tools/audit.py
python3 tools/make_docs.py
sha256sum -c SHA256SUMS
```

说明：`tools/audit.py` 内部会再次执行 `tools/build.py` 并比较前后 artifact hash，因此耗时比单独 build 长；成功时 `candidate/evidence/static-checks.json` 的 `failed` 应为空。本任务中 audit 为 45/45 通过。

## 关键产物

| 产物 | SHA256 | 大小 |
|---|---|---:|
| `candidate/phase2-smmu-readonly.img` | `b9a60d25a3d8c45124410aee2c62dc33f9cc41f1ea6055a62892a13065b7ae75` | 77,672,448 |
| `candidate/initramfs-kcap.cpio` | `13fd9a92c648bd14d4b02322e00591d7722c5cded217d3cccc231d413923ccda` | 101,820,172 |
| `candidate/initramfs-kcap.cpio.gz` | `080006ff02c71eac221f2a27886bd2a5481f0724cd13e9fc0c0af1f2e27fe8a9` | 35,210,648 |
| `candidate/kernel.Image` | `5e97d120678e6f38fb65c334d1e3a7866d92d9263ad7c48401ad4b8c763aebf4` | 41,875,968 |
| `candidate/dtb-v3e.dtb` | `49a1b51a2cb2b21579fb9fc1d310aef8ec51d82a7b36d77c04d8e60344dc2fef` | 573,583 |
| `candidate/cmdline.txt` | `91fce6a370f0f8d4cba3a7685c3db05a90fae7554498a9d4e19c3024914b1e27` | 344 |
| `candidate/modules.dep` | `f2db810fef4507f0c87a9bcdd6e41762af27873103b6c85f7004214502eb31bf` | 1,406 |
| `candidate/init_kexecfull` | `5963ee877c7ea7f50241af452b1ca24313eaac2b466a0e237e18e9f7217ba411` | 170,200 |
| `candidate/init_kexecfull.c` | `71fac46724d9e6e88a4794e12b86a51b1b9d4479ef1fcb9ec3b657c6eaad3101` | 151,797 |

ABI 计数口径：R3 baseline 为 2039（不含 `module_layout`）；本镜像因 pinned 只读模块唯一新增 `vscnprintf` 而为 2040。0 mismatch、0 untracked、`module_layout 0x0222dd63` 41/41。
