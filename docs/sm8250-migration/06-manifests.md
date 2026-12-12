# 06 · 按目标与分区核对模块清单

2026-12-12 · 原生任务 `/root/sm8250_manifests`，`gpt-6-luna`，`max`，无 T3 链接。主题提交 `f28c321dcf686dfb4185a40ae6429e8cfd71cfc3`。集成提交见[索引](README.md)。

**VERIFIED** 协调者在 [snapshot.json](snapshot.json) 锁定的 r5、v61/v3 四份镜像上复核了快照中的 374 项文件哈希。以每份镜像的 ID 和整个镜像 SHA 调用 `build_manifest` 和 `validate_manifest`，逐条回查快照。两份 boot 另核对 [CPIO 权限和元数据](06-boot-metadata.json)，两份 vendor 另读取 `modules.alias`、`modules.options`、`modules.softdep`。四棵目录一共 380 个文件，其中 360 个 ko 与 20 个控制文件。原快照还包含模块目录之外的六项 Wi-Fi、netmgr 配置。见[逐档统计和控制文件 SHA](06-manifests.json)。

| 归档 | 文件 | 列入 load | 仅列入 dep | 孤立 ko | override | 板级声明 | 声明缺少普通 ko |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| findx3 boot r5 | 148 | 136 | 0 | 1 | 6 | 12 | 125 |
| kebab boot v61 | 143 | 137 | 0 | 1 | 0 | 12 | 126 |
| findx3 vendor r5 | 43 | 25 | 13 | 0 | 0 | 28 | 10 |
| kebab vendor v3 | 46 | 25 | 16 | 0 | 0 | 28 | 13 |

**VERIFIED** 两机均有 `i2c-qcom-geni.ko`，未被 load 或 dep 引用。Find X3 另有 6 个 `fx3_override/` 文件，保持原路径并单列。两份 boot 返回 `VERIFIED_WITH_BASELINE_FINDINGS`，两份 vendor 返回 `VERIFIED`。这里的“仅列入 dep”描述磁盘清单，rc 可以另行请求这些模块。四份板级描述与归档比较均为 `INCOMPLETE`，其中两份 boot 分别遗漏了 124 和 125 个实际列入 load 的模块。不可将简表直接用作完整装包来源。

## 离线复核

对 boot 从已核对整图 SHA 的 ramdisk 提取 `lib/modules/5.15/` 的全部常规文件，保留子路径及原始模式。vendor 用 `extract.erofs -i "$image" -X lib/modules/5.15 -o "$fresh"`，宿主模式仅用于同一目录的漂移检测，Android 模式和标签另从整图元数据读取。将 root 指向该 5.15 目录，lock 设为目录外的新文件。在内核库执行以下命令，最后一条在这些既有板级简表上预期返回 2。

```bash
tool=tools/sm8250/module_manifest.py
python3 -B "$tool" inspect --target "$target" --partition "$part" --root "$root" \
  --source-id "$archive" --source-image "$image" --output "$lock"
python3 -B "$tool" validate --target "$target" --partition "$part" --root "$root" --manifest "$lock"
python3 -B "$tool" board --repo . --target "$target" --partition "$part" --manifest "$lock"
```

**REPRODUCED** 实现者验证了空树、加载行缺依赖表项、依赖环、模式或哈希漂移、锁内顺序或字段篡改均不能通过验证。锁禁止覆盖或写入被扫描目录。调用者仍需核实解包目录确实来自所给镜像，不能从任意自制锁推断来源。此次未执行 G0、打包或设备测试，[音频 CRC 差异](03b-archive-crcs.md) 仍在。
