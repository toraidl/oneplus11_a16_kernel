# WiFi 驱动模块离线比对 — 重编 a9e57efc vs 出厂 b6adc329

日期：2026-12-09。纯宿主机分析，未接触设备。

## 背景

三次启动（wifi2 slot1/slot2、wifi1 回滚 + stock ini）都在
`service_ready`（FW build 101604f8）之后约 20 ms 日志整体停摆，末心跳为
`D1 kworker qdf_wait_for_event_completion [qca_cld3_wlan]` +
PHOENIX `submit_bio_wait`。出厂模块 b6adc329 在 `service_ready` 后
约 180 ms 收到 ready 事件并返回。

## 1. ready 路径符号：两边完全一致

`llvm-nm -a` / `strings -a` 对比：

| 符号 | 出厂 b6adc329 | 重编 a9e57efc |
|---|---|---|
| `init_deinit_ready_event_handler` | ✓ | ✓ |
| `init_deinit_service_ext_ready_event_handler` | ✓ | ✓ |
| `init_deinit_service_ext2_ready_event_handler` | ✓ | ✓ |
| `init_deinit_populate_service_ready_ext(2)_param` | ✓ | ✓ |
| `init_deinit_wakeup_host_wait` | ✓ | ✓ |
| `wma_wait_for_ready_event` | ✓ | ✓ |

所以不是"重编缺了某个 handler"，而是同结构下的协议/服务位/INIT_CMD
内容或时序差异。

## 2. 源码出处（代差 4 年）

- 重编用 `build/wlan/qcacld-3.0`、`qca-wifi-host-cmn` 与
  `/home/bruce/kernel_build/oneplus11_a16/vendor/qcom/opensource/wlan`
  完全一致（`diff -qr` 只差 `.o` 构建产物）。
- 该树来自 OnePlus 11 `CPH2447_16.0.5.1301`（2026-10-29），
  QCOM `LA.VENDOR.13.2.0.R1.11.00.00.925.209`；`fw-api` 也是它
  （`build.sh` 的 `WLAN_FW_API` 符号链接指向该树）。
- PEDM00 的 FW `amss20.bin` 与出厂模块 b6adc329 都是 2022-03-30 代。

结论：host 驱动与 FW 代差约 4 年，ready 事件/INIT_CMD 协商不匹配是
首要嫌疑，与 slot 观察吻合。

## 3. 本机存在同族更老的 OPPO 源码树

`/home/bruce/android_kernel_modules_and_devicetree_oppo_sm8350_findx3pro/vendor/qcom/opensource/wlan`

- Find X3 Pro（sm8350）OPPO 官方树，qcacld + qca-wifi-host-cmn + fw-api 齐全。
- **无条件创建 /dev/wlan**：`core/hdd/src/wlan_hdd_main.c:17830`
  在 `hdd_init` 中直接调用 `wlan_hdd_state_ctrl_param_create()`；
  函数体 17028-17055 用 `WLAN_MODULE_NAME "wlan"`（同文件 207/212 行
  定义）做 `device_create`，`alloc_chrdev_region(..., "qcwlanstate")`。
  不需要 `WLAN_CTRL_NAME` 变量或源码补丁。
- 源码代次接近 2022 出厂模块，ready/INIT_CMD 路径更可能与
  amss20.bin 匹配。

建议：离线 diff 该树与 OnePlus 11 树的 `init_deinit`/`wma` ready 路径；
若更接近出厂语义，用 `qca6390` profile 构建候选模块，先做
import/CRC/vermagic 校验（老树可能缺 e5 内核新符号，按现有
`extract_symvers.py` 流程补），再上机单变量验证。

## 4. 临时可启动状态

当前只要 ini 可读就会楔死；唯一已知可启动状态是 ini 不可读
（11:11 那次 KSU bind 标签错误导致 `request_firmware -13`，probe 提前
退出）。在模块修好前，可把该 KSU bind 重新挂上作为**临时启动开关**
（不是修复），避免每次试验都要刷机并赌重启不卡。

## 5. 其他已核对事实

- 出厂 `depends=cnss2,cfg80211`；重编 `depends=cnss2,cfg80211,oplus_project`
  （`get_eng_version`，见 BUILD_REPORT 尝试 2）。
- 重编多出 `.BTF` 段，是 16.4 MB → 19.5 MB 体积差的主要来源。
- 模块参数（6 个）两边名称与默认值完全相同。
- 重编多出的 undefined 符号集中在 OPLUS `/dev/wlan` 字符设备
  （`alloc_chrdev_region`/`cdev_*`/`class_create`/`device_create`/
  `get_eng_version`）。
