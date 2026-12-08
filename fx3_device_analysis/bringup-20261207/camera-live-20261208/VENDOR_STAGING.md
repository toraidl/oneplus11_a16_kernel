# 相机模块并入 vendor 树（暂存，未打包未刷写）2026-12-08

## 基线选择

设备当前 vendor 是 `vendor-modem.img`（`c9ea28a7…`），**已包含** modem 那 7 个
模块与 `init.fx3-5.15.rc` / `fx3-modem-bringup.sh`；而
`coloros_port/build/portrom/images/vendor` 是 stock 树，**不含** modem。

因此以「设备当前 vendor」为基线：`dd /dev/block/dm-1` → 拉到主机 →
`extract.erofs -x` 解包，再加相机模块。

## 产物位置

```
/home/bruce/vendor-build-20261208/vroot/
  vendor/            # 解包出的 vendor 树（含 modem + 相机）
  config/
    vendor_fs_config
    vendor_file_contexts
```

打包（**尚未执行**）：

```sh
cd /home/bruce/coloros_port
bash mk_erofs.sh vendor /home/bruce/vendor-build-20261208/vroot
```

## 已加入的 6 个模块与哈希

| 模块 | SHA-256 |
|---|---|
| `qcom-i2c-pmic.ko` | `5bc60447d2d08576a3fc970afbe833804baf46a92ef7fa8a747b5b2acf1f13dc` |
| `qcom_pm8008-regulator.ko` | `128cd4570370fbd8c9c1d8c5e26ab9dd1e33dcac9521025f7f965a6b7e9811a0` |
| `pm8008-pinctrl-gpio.ko` | `6e11f5157290f2bd82868ffab72266d187f90307178c88470748c8e17aafd607` |
| `camcc-sm8250.ko` | `761bae46793a0c69c9325beb50da5ff831de2c530bd091cbd1ac8bc1b72a3987` |
| `leds-qpnp-flash-v2.ko` | `c67db513461e7cda5f3dd6e1c01a975f48c026eb3234991a9555de86fce92449` |
| `camera.ko` | `71f7e8ebcbdc8313661457bdaf881fbaa9fc183c21171202bf32cae29dafd23e`（已含 4 个 C-PHY/ICP/DT/VFE 补丁，2026-12-08 重建） |

`modules.load` 按依赖顺序追加（i2c-pmic → pm8008-regulator → pm8008-pinctrl →
camcc → leds → camera）；`modules.dep` 追加
`camcc-sm8250.ko:` 与 `camera.ko: leds-qpnp-flash-v2.ko`（其余依赖
`clk-qcom`/`qcom-scm`/`qcom_iommu_util`/`mem_buf_dev` 在 boot ramdisk）。

## 关键坑（已修正）：不要手工改写前缀，改镜像名即可

**第一次重打包（`1b084cae…`）刷入后无法开机**，根因是手工改写
`file_contexts` 前缀导致 SELinux 标签大面积退化：

| 标签 | 原始 `c9ea28a7` | 错误重打包 `1b084cae` |
|---|---|---|
| `same_process_hal_file` | 147 | **1** |
| `vendor_qti_init_shell_exec` | 14 | **0** |
| `vendor_firmware_file` | 61 | 21 |
| `vendor_location_exec` | 7 | 0 |

HAL 库、init 脚本执行域、固件标签全被压成默认 `vendor_file` → init 无法 exec、
HAL/固件不可用 → 内核起不来、掉回 bootloader。

**正确做法**：`extract.erofs` 用镜像文件名作根目录名，所以把源镜像
**命名为 `vendor.img`** 再解包，路径天然是 `/vendor/...`，**不要改任何前缀**。

已验证的新基线：`/home/bruce/vendor-build-20261208/vroot2`
（镜像 `5a0693f0…`，387,334,144 B，标签分布 1945/542/147/61/32/14/7/5/3
与原始一致，13 个模块全在）。旧树已改名 `vroot-LABELS-BROKEN` 防止误用。

## 历史记录：extract.erofs 的路径前缀（错误做法，勿再使用）

`extract.erofs` 用镜像文件名做根目录名（本例为 `vendor-after/`），因此
`vendor_fs_config` 与 `vendor_file_contexts` 里所有路径都带该前缀：

```
vendor-after/lib/modules/5.15/qcom_esoc.ko 0 0 0644
/vendor-after/lib/modules/... u:object_r:vendor_file:s0
```

必须改写否则 `mkfs.erofs` 会按错误路径赋权/打标签：

```sh
sed -i 's|^vendor-after/||'      config/vendor_fs_config
sed -i '/^ /d'                   config/vendor_fs_config
sed -i 's|^/vendor-after/|/|; s|^/vendor-after |/ |' config/vendor_file_contexts
```

## 协调边界

- modem 线程（thread `86958756…`）只改 3 个文本文件，已声明不碰：
  `etc/init/hw/init.fx3-5.15.rc`（`714f06cf…`）、
  `bin/fx3-modem-bringup.sh`（`acd399af…`）、
  `bin/init.class_main.sh`（`6c0ee995…`）。
- 由 modem 线程完成补丁后**一次打包、一次刷写**，避免两次 vendor 刷写。
- 合并后需验证：`lsmod | grep -cE '^camera '` = 1、`/dev/video0/1` 存在、
  `Number of camera devices: 8`、5 条 `Probe success`。

## 打包验证（已跑通，未刷写）

```sh
cd /home/bruce/coloros_port
bash mk_erofs.sh vendor /home/bruce/vendor-build-20261208/vroot
```

- 用时 33 s，产出 `vroot/vendor.img` = 387,325,952 B，
  SHA-256 `f8bf45d68941590d609d3c73501394de8eef79d828273a1443f3074d07d47c6c`
  （比现状 384,393,216 B 增加约 2.9 MB，来自 6 个相机模块压缩后体积）。
- 镜像内条目核对（`extract.erofs -p`）：13 个目标模块全部存在，
  `fsConfig=[/lib/modules/5.15/<m>.ko 0 0 0644]`、
  `seLabel=[u:object_r:vendor_file:s0]` 均正确：
  camera / camcc-sm8250 / qcom-i2c-pmic / qcom_pm8008-regulator /
  pm8008-pinctrl-gpio / leds-qpnp-flash-v2 + modem 七件
  （qcom_esoc、fx3_esoc_subsys_shim、mhi_dev_uci、mhi_pci_generic、
  fx3_rmnet_ctl、fx3_mhi_net、qrtr_mhi）全部保留，无回退。
- 该镜像**仅用于验证打包链**，基带补丁打完后必须重新打包再刷。

注意：`coloros_port/bin/Linux/x86_64` 只有 `extract.erofs` / `mkfs.erofs`，
没有 `fsck.erofs`；结构校验可直接用 `extract.erofs -p -i <img>`。

## 最终镜像（2026-12-08 14:15，待刷）

| 项 | 值 |
|---|---|
| 路径 | `/home/bruce/vendor-build-20261208/vroot2/vendor.img` |
| 大小 | 387,334,144 B |
| SHA-256 | `ac03673bd20b906d021b4712e9b78a4b5755c32bb9665836591f20faae5729ab` |
| 标签分布 | 1945 / 542 / 147 / 61 / 32 / 14 / 7（与基线一致） |
| 相机加载 | 仅 `on property:sys.boot_completed=1` → `exec_start fx3_camera_modules` → `setprop ctl.restart vendor.camera-provider-2-4`；`modules.load` 已无相机条目 |
| 回滚 | `c9ea28a7…`（`/data/local/tmp/fx3/vendor-current.img`） |

刷写与最终回归由基带线程执行。预览出帧（C-PHY 0x95→0x2a）仍待实机确认；
验收方法：间隔 2 s 两次 `screencap` 比对是否变化，并检查
`cam_csiphy_core_cfg` 的 `lane_enable` 是否为 `0x2a`、有无 `sof_freeze`/`CAM_ERR`。
