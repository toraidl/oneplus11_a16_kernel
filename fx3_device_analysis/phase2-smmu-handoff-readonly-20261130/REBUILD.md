# phase2-smmu-handoff-readonly 离线复现说明

范围：仅主机侧离线合并、构建、打包和静态审计；不要执行 adb、fastboot、su、刷写或启动；不要做 git 提交。所有生成物均应位于 `/home/bruce/kernel_build/fx3_device_analysis/phase2-smmu-handoff-readonly-20261130/`。

## 输入 pin

- R3 镜像：`phase2-icc-r3-20261130/candidate/phase2-icc-r3.img`  
  SHA256 `2c75576bd04ee6a01111e95005c320bb05aae6dc3a827b608ba2fc0c0a58967e`
- handoff 模块：`smmu-handoff-20261130/module/arm_smmu.ko`  
  SHA256 `6d00a28bbb9b45f3c130c4b9c4180adaa286af4b8344e8a47d8a3e7d0ecab423`
- handoff patch：`smmu-handoff-20261130/patch/arm-smmu-handoff-scan.patch`  
  SHA256 `631e01ca35973d566a592df51d4d795e4c3decb08f837f7178afb49637a81808`
- readonly 模块：`smmu-readonly-log-20261130/module/arm_smmu.ko`  
  SHA256 `f601511ce615908bcf8138fc01fb80ca37c07e4537207074116ac57ab9745548`
- readonly patch：`smmu-readonly-log-20261130/patch/arm-smmu-readonly-log.patch`  
  SHA256 `0d2c5526ee30a8c60c28015cfc364767030fdf7e96703083779a940c566cd355`
- S2/R3 回退 `arm_smmu.ko` SHA256 `926183900bf8cb83bd56f807644aa60a27546a7086eda1be4b1735241cf04b86`，只读校验，不覆盖。

## 复现命令

```bash
cd /home/bruce/kernel_build/fx3_device_analysis/phase2-smmu-handoff-readonly-20261130
./build-arm-smmu.sh
TMPDIR=$PWD/tmp python3 tools/build.py
TMPDIR=$PWD/tmp python3 tools/audit.py
sha256sum -c SHA256SUMS
```

说明：

1. `build-arm-smmu.sh` 只写本任务目录内的 `build/kernel` 副本；使用 clang r450784e、`Module.symvers` 与 peer symvers pin 重建合并模块。
2. `tools/build.py` 不重编 kernel、不改 DTB/cmdline/init；它以 R3 cpio 为 byte-pinned 基座，只替换 `modules/arm_smmu.ko` payload，gzip level 9 + `mtime=0`，再以 boot header v2/page 4096 重打包。
3. `tools/audit.py` 会执行第二次 boot 构建并比较哈希；本任务最终结果为 82/82 通过、`failed=[]`、deterministic rebuild=true。

## 关键产物

- 合并 patch：`patch/arm-smmu-handoff-readonly.patch`  
  SHA256 `baa417865fb8616927eaf3c0bb53e2aa8c77b4e6e2e224bde4dc35ffe9c26aff`
- 合并模块：`module/arm_smmu.ko`  
  SHA256 `44d9364f93449e8ad61c12b0b5e0c6b4961383e0f10d7ff42fa18c79dc78621e`
- boot image：`candidate/phase2-smmu-handoff-readonly.img`  
  SHA256 `8f1f47a89ab639ac361a85042ef6fff2d16f814be965687f4958d470a47b6cb5`
