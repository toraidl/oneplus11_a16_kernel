# 10 · 分目标导出 vendor 模块和 ROM 安装信息

2026-12-12 · 主题提交 `6448e34889f8a6c884e980a1df87970e362e3edc`，原生 `/root/sm8250_vendor`，`gpt-6-luna`，`max`，无 T3 链接。集成提交见[索引](README.md)。[独立复核摘要及消费清单哈希](10-vendor.json)。

**VERIFIED** 两机分别以 r5 和 v3 的完整 vendor 镜像为唯一归档输入。8T 导出不读取 Find X3 镜像。导出包含模块、五项 modules.*、两条独立的 WCNSS 路径、netmgr、加载脚本及目标 rc。另附原 `init.qcom.rc` 作为导入关系的证据，禁止据此覆盖 ROM 的同名文件。使用内核树 `tools/sm8250/EXPORT_VENDOR.md` 中的 export 和 verify 命令，将 export 的 `rom_consumption_sha256` 独立保留，verify 时通过 `--expected-consumption-sha256` 传回。

| 目标 | 模块目录文件 / ko | 安装树 / 仅作证据 | 回读 | release_ready |
| --- | --- | --- | --- | --- |
| findx3 | 43 / 38 | 48 / 1 | 49 项 | false |
| kebab | 46 / 41 | 51 / 1 | 52 项 | false |

**VERIFIED** 协调者重新核对 101 项哈希、输出模式、源 uid/gid、模式及 SELinux 标签，两份 SHA 与独立绑定文件完全匹配。每份原镜像先用 `extract.erofs -i "$image" -x --only-cfg -o "$fresh"` 获取完整 fs_config 和 file_contexts。分目录运行多次 `-X` 会覆盖同一目录里的之前记录，曾导致误判加载脚本缺失，完整元数据与单独提取的 bin 已消除该疑点。加载脚本为 `0:2000 0750`，标签 `u:object_r:vendor_modinstall-sh_exec:s0`，两份哈希相同。实现者另测未指定目标、8T 输入 r5、跨目标回读、输出目录已存在和文件被修改，均拒绝。

**VERIFIED** 原脚本读 `/proc/version`，仅在 release 完全等于 `5.15.197-o-g5f6c469e916c-dirty` 时 exec modprobe。03b 核心为 `5.15.197-o-g984d79b3c0b0`，不能沿用旧脚本直接验证新内核。两机各 25 个模块同时出现在 load 与 rc 服务请求中，静态交集不能证明运行时重复加载或已正常加载。

**HYPOTHESIS** 在实际切换前，以已验证 KDIR 的 kernel.release 对齐 ROM 端的精确版本判断，并保留其他内核的默认行为。待解决[音频与 MHI CRC](03b-archive-crcs.md)，分别验证服务触发、标签、实际模块和设备回归。此次只导出离线目录，未修改 ROM 构建工作区、生成 vendor.img、刷机或完成 G0。历史脚本也没有被自动改写。
