# ready / INIT_CMD 路径逐函数 diff — Find X3 Pro 树 vs OnePlus 11 树

日期：2026-12-09。纯宿主机，未接触设备。

对比对象：

- A = `/home/bruce/android_kernel_modules_and_devicetree_oppo_sm8350_findx3pro/vendor/qcom/opensource/wlan`
  （Find X3 Pro / sm8350，Qualcomm 版权到 **2022**）
- B = `/home/bruce/kernel_build/oneplus11_a16/vendor/qcom/opensource/wlan`
  （OnePlus 11 / CPH2447_16.0.5.1301，Qualcomm 版权到 **2023**；即 11:08
  重编模块 a9e57efc 的源码出处）

## 结论摘要

1. **WMI 服务枚举没有位移**：两树共 349 个 `WMI_SERVICE_*` 名称与 index
   完全一致，0 个移位；`WMI_SERVICE_EXT2_MSG = 220` 两树相同。所以
   "FW 上报位图被新枚举解析错位"这个假说**不成立**。
2. **ready 流程结构相同**：两树的 `init_deinit_ready_event_handler` 都是
   提取 FW ABI 版本 → `wmi_check_and_update_fw_version` → 提取 ready 参数
   → MAC/peer 配置 → `info->wmi_ready = TRUE` →
   `init_deinit_wakeup_host_wait()`；service_ready_ext 处理也都是
   "若 `wmi_service_ext2_msg` 置位则等 EXT2，否则发 INIT_CMD"。
3. **但同名函数下面的 WMI 实现差很多**，这是关键：

   | 文件 | A 行数 | B 行数 | diff 行数 |
   |---|---|---|---|
   | `qca-wifi-host-cmn/target_if/init_deinit/src/init_event_handler.c` | 743 | 1242 | 457 |
   | `qca-wifi-host-cmn/target_if/init_deinit/src/service_ready_util.c` | 1083 | 1217 | 136 |
   | `qcacld-3.0/core/wma/src/wma_main.c` | 9740 | 10134 | 1638 |
   | `qcacld-3.0/core/wma/src/wma_dev_if.c` | 5420 | 6273 | 1411 |
   | `qca-wifi-host-cmn/wmi/src/wmi_unified_tlv.c` | 16036 | 21643 | **6737** |
   | `qca-wifi-host-cmn/wmi/src/wmi_unified_api.c` | 3394 | 4113 | 620 |

   `wmi_unified_tlv.c` 增加 35%、改动近 7 千行 —— 同名 ready 函数之下的
   TLV 解析/命令构造已经实质不同。
4. **B 独有**：MLO 全套（`init_deinit_mlo_*`、`mlo_setup_*`）、
   `init_deinit_service_available_handler`（保存 ext service bitmap）、
   ext2 阶段的 `msdu_idx_qtype_map` / `scan_radio_cap` / `twt_cap` 等
   额外 populate 步骤。A 没有这些。
5. **代次**：A 文件版权到 2022，B 到 2023+；A 与 2022-03-30 的出厂模块
   b6adc329、FW amss20.bin 同代，B 是 2026 年 OnePlus 11 树。

## 对候选构建的意义

- 差异不在"数错服务位"，而在 WMI 层实现与 INIT_CMD/TLV 内容，所以
  从 A 构建的方向是对的：它与 FW 同代，协议侧风险最低。
- 但 A 是 sm8350 的树，当前试编已撞 5.15 API 不匹配（pm_qos、
  cfg80211 connect_resp、wlan_if_mgr 头路径等），需要一层前向移植，
  属于纯离线工作，不应占用设备窗口。
- 判别路径仍然成立：先恢复可用（出厂模块版），再离线把 A 移植到
  5.15 并做 import/CRC/vermagic 校验，最后单变量上机。

## 仍未回答的问题

出厂模块"service_ready 后约 180 ms 收到 ready 事件"的那次证据，是否
发生在 ini **可读**（未被 -13 挡住）的启动里？如果那次 ini 仍被 KSU
bind 的 `adb_data_file` 标签挡住，WiFi 根本没上电，就不能用它证明
"出厂模块 + 可读 ini 不楔死"。这一点直接决定出厂模块版刷入后的风险。
