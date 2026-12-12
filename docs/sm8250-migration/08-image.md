# 08 · 显式指定 arm64 Image

2026-12-12 · 集成提交 `e0e25f48f`，原生任务 `/root/sm8250_boot` 的 `gpt-6-luna`，`max`，无 T3 链接。与实现分支的 `8ba67e4dc` 执行 `git diff --quiet` 返回 0。实现分支误加了 DCO 署名，集成分支已去掉，未替用户认证贡献来源。

**VERIFIED** `--kernel-image` 和 `--donor-boot` 二选一。显式文件必须是至少 64 字节且在偏移 56 处带 arm64 Image 魔数的原始内核。不能从缺失或损坏的 Image 回退到 donor。这里的格式检查不能判定 ABI、完整内核或可启动性。08 使用过渡参数 `--modules-boot`，09 改为显式目录和锁。源码包只在命令明确要求时才使用旧 donor 的 kernel 段。

**VERIFIED** Boot v2 组装时从 kernel、ramdisk、second、recovery_dtbo、dtb 按顺序重新计算 header ID。每段数据后附小端 u32 长度，包括长度为零的段。20 字节 SHA-1 后补 12 字节零，写入头部 [576, 608)。回读比较五段内容、命令行、偏移和 ID，另核对 kernel 的 SHA-256。该 ID 不是镜像签名。

**REPRODUCED** 协调者对 r5、v61 分别调用严格解析器，均因旧 ID 不一致被拒绝。通过归档专用解析器先逐个检查整个容器 SHA-256 与大小，才可读取并报告 `boot_id_valid=false`。对应原 ID 和重算值见 [05 解析数据](05-donors.json)。没有提供跳过检查的命令行开关。两份旧 kernel 以及 03b 构建的原始 Image 均通过 arm64 格式检查。

**VERIFIED** 实现者用 Find X3 的原始输入、r5 的模块来源分别运行显式 donor 和带 arm64 头的占位 Image 预检，输出长度分别为 84525056 与 42504192 字节，均 `image_written=false`。输入与回读的 kernel SHA-256 相同。混用、缺输入、写入别名或已有目标均拒绝。协调者在集成提交复跑以下命令，7 项主机用例均通过。

```bash
bash -n build.sh
python3 -B -m unittest discover -s tools/sm8250 -p 'test_boot_v2.py'
```

**VERIFIED** 两机 stock ramdisk 尾部均为空，默认生成 136 字节 bootconfig。r5 旧尾部为 156 字节且含 `kernel.audit = 0`，新默认值未复刻此设置。没有写出可部署镜像，未操作设备。
