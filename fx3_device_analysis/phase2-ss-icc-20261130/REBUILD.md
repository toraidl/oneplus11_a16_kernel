# Phase-2 复现与产物校验

全部命令只读源码/DT/日志并做离线构建；**不包含任何设备操作**。

## 1. 计算图闭包与 BCM 行为（只读）

```bash
cd /home/bruce/kernel_build/fx3_device_analysis/phase2-ss-icc-20261130
python3 tools/parse_kona_graph.py > tools/kona-graph.json   # 三条 path 的节点/provider 闭包
python3 tools/parse_kona_bcms.py  > tools/kona-bcms.json    # probe 期 BCM 提交/释放
```

期望：`providers_required = [aggre1_noc, config_noc, gem_noc, mc_virt, system_noc]`，
三条 path 无 `missing_link_targets`。

## 2. DTB

```bash
python3 tools/make_phase2_dtb.py    # d1e.dts -> dtb/phase2-icc.dts -> dtb/phase2-icc.dtb
python3 tools/verify_dtb.py         # 与 S2 DTB 做 FDT 结构 diff（11 项断言）
```

期望：
- `dtb/phase2-icc.dtb` = `aedfb06ba4d727e88e4f221273f073073e8408bd5336445666f641e8775fcac5`
- `added_nodes` 恰好 5 个 `interconnect@*`，`added_props` 恰好 5 条，
  `removed_nodes/removed_props/changed_props` 全为空。

前置事实：`d1e.dts` 用同一 dtc 重新编译可得到与 S2 完全相同的字节
（`33e261e6…`），所以上面的 diff 就是全部语义变化。

## 3. 镜像

```bash
python3 tools/build_phase2.py
```

期望产物：

| 文件 | SHA256 | 大小 |
|---|---|---|
| `candidate/phase2-icc.img` | `dafa7e69813e93ba8c4d23d3b6e24a312a7d95352306ea5619d018d82290dcb7` | 77,643,776 |
| `candidate/dtb-v3e.dtb` | `aedfb06ba4d727e88e4f221273f073073e8408bd5336445666f641e8775fcac5` | 573,543 |
| `candidate/kernel.Image` | `5e97d120678e6f38fb65c334d1e3a7866d92d9263ad7c48401ad4b8c763aebf4` | 41,875,968 |
| `candidate/initramfs-kcap.cpio.gz` | `7d5348c69c5ca812cb3e85612d63beb7289e2ad968d1d7c02aea3095992fb190` | 35,183,553 |
| `candidate/initramfs-kcap.cpio` | `bdf67a5cde09d44582d80a21cbebcff60af671c65f1f393bba7bfeea97b53159` | 101,761,692 |
| `candidate/init_kexecfull` | `3ccd8d5c4d05edf64e818171eee43a148b0ad0926fdcdf52d030177140cd7fd4` | 146,280 |
| `candidate/cmdline.txt` | `91fce6a370f0f8d4cba3a7685c3db05a90fae7554498a9d4e19c3024914b1e27` | 344 |

## 4. 审计

```bash
python3 tools/audit_phase2.py
```

检查项：boot header v2 自洽、kernel/ramdisk/dtb 三段 SHA256、41 模块、
`module_layout 0x0222dd63` 41/41、2039 条 versioned import 0 mismatch / 0 untracked、
DTB 结构 diff 全绿、init 源码顺序、连续两次构建哈希一致。

## 5. 与 S2 的完整 delta

1. DTB：+5 个 `interconnect@*` 节点、+5 条属性（`dtb/phase2-vs-d1e.diff`，84 行）；
2. init：`icc-rpmh.ko` 之后加载 `qnoc-qos.ko`、`qnoc-kona.ko`，并打印
   `FX3P2: icc_providers_bound=N of=4 qnoc_driver=1`；
   `configure_acm_gadget()` 之后打印
   `FX3P2: udc_speed current=… maximum=… state=…`；
3. 模块：+`qnoc-qos.ko`（`47354772…`）、+`qnoc-kona.ko`（`d21d43b2…`）。

**未改动**：kernel.Image、cmdline、`arm_smmu.ko`（`92618390…`）、SCM r1 overlay、
SSPHY、GDSC、early arm_smmu 块、gadget 组合。

## 6. 设备运行

不在本任务范围。任何 `fastboot boot` / 刷写 / 采集都必须由外层授权会话执行，
并按 `report.md` §5.2/§5.3 的锚点与回退阶梯执行。
