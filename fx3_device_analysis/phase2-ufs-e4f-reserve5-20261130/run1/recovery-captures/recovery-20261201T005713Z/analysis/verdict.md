# Find X3 恢复后只读取证判定

- 判定：**A** — tail 与 pre 逐字节相同
- 捕获状态：`complete`；设备同次 boot_id：`True`
- 实际 post slot/count：`3` / `1651`
- pre→post bootcount delta：`1`；窄差异验收：`True`
- tail：[62,64) MiB，`False`；新增 E4f 数据：`False`

## 结果依据

- [62,64) MiB tail 与冻结 preimage 逐字节相同；该结果与 PID1 等待死锁相容，但不能区分早期故障或未建立持久通道。

## 已证实、已观察与边界

### 已证实（文件/字节/解析结果）

- 冻结 preimage 哈希与长度匹配：2f07fb4ead8ca0cddac32462885844c3a4815465c9ae1cdc8003502a6f5a4449 / 67108864 bytes。
- post reserve5 长度为 67108864，SHA-256 为 4876e4fd8641409e51d815d8fb163c736e831ed71a9d2c27048090577ba1d6df。
- reserve5_analyze 将同次 sidecar 唯一绑定到物理 slot 3 / bootcount 1651。
- 窄 relaxed diff valid=True；strict tail-only=False。
- tail parser valid=False；E4f 完整证据链=False。

### 已观察（本次 capture manifest）

- capture manifest 记录 model=PEDM00 device=OP4E5D kernel=4.19.325-perf+ build=C.3601857-f47121-f4775e boot_completed=1 slot_suffix=''。
- pre/post capture boot_id 相同：True；STOP_ALL_TESTS 保持原哈希：True。

### 假设或未知

- 有效 reserve5 日志只能证明保存到尾区的消息，不证明 panic-safe、完整捕获或根因。
- tail boot_magic 是 logger 内部 boot 关联值；除非记录内容含可对齐时间锚点，否则不等价于 Android boot_id。
- tail 相同不能区分 PID1 wait deadlock、早期故障或没有建立持久写入通道。
- slot 属性若空，报告保留 unknown；不推断 A/B slot。

## A–E 决策表

| 分支 | 本次是否匹配 | 判定边界 |
|---|---:|---|
| A. tail 与 pre 逐字节相同 | True | 已恢复的 stock boot 上尾区无变化；PID1 死锁只是相容解释，不能据此排除早期崩溃或无持久通道。 |
| B. 有效 E4f 持久数据 | False | 要求 tail parser valid、LOGGER_READY/SDF17_SEEN/RESV5_OPEN_OK、5.15 来源、无序号缺口及同 tail boot_magic。 |
| C. bootcount/slot 偏移 | False | post count/slot 不符合从 pre 最新记录的一次 stock writer 步进；不套用固定 1651。 |
| D. 无正常 stock 回归 | False | 缺失正常 stock capture 或身份不符；USB 沉默本身不诊断故障原因。 |
| E. 其他 writer 或 partial diff | False | 窄差异之外变化、sidecar extent 不完整，或 tail 新数据不能通过格式/归因门。 |

## 自动验收细节

- analyzer：`0`
- relaxed validator：`0`；SLOT_END：`11079680`
- tail parser：`1`；records/loss/gaps：`0` / `0` / `0`
- strict tail-only diff：`False`；unexpected ranges：`[['0x400000', '0x400001'], ['0xa012a6', '0xa012a7'], ['0xa012c6', '0xa012ee'], ['0xa012f0', '0xa012f2'], ['0xa012f3', '0xa012f4'], ['0xa012f8', '0xa01305'], ['0xa01306', '0xa01307'], ['0xa01308', '0xa01335'], ['0xa01336', '0xa01339'], ['0xa0133d', '0xa01363'], ['0xa01365', '0xa01367'], ['0xa01369', '0xa0136b'], ['0xa0136c', '0xa0136f'], ['0xa01370', '0xa01371'], ['0xa01375', '0xa01377'], ['0xa01379', '0xa0137c'], ['0xa0137d', '0xa0137f'], ['0xa01380', '0xa013a7'], ['0xa013a8', '0xa013aa'], ['0xa013ab', '0xa013dc'], ['0xa013dd', '0xa013e0'], ['0xa013e1', '0xa013e2'], ['0xa013e6', '0xa013ed'], ['0xa013ee', '0xa01407'], ['0xa01408', '0xa0143e'], ['0xa0143f', '0xa01455'], ['0xa01456', '0xa01486'], ['0xa01487', '0xa01492'], ['0xa01493', '0xa014a9'], ['0xa014aa', '0xa014ab'], ['0xa014ad', '0xa014bd'], ['0xa014be', '0xa014c1'], ['0xa014c2', '0xa014c3'], ['0xa014c7', '0xa014ce'], ['0xa014cf', '0xa014fc'], ['0xa014fd', '0xa0151e'], ['0xa0151f', '0xa01542'], ['0xa01543', '0xa01555'], ['0xa01556', '0xa01561'], ['0xa01562', '0xa0156d'], ['0xa0156e', '0xa01584'], ['0xa01585', '0xa01586'], ['0xa01588', '0xa01598'], ['0xa01599', '0xa0159c'], ['0xa0159d', '0xa0159e'], ['0xa015a2', '0xa015a9'], ['0xa015aa', '0xa015c3'], ['0xa015c4', '0xa015cf'], ['0xa015d0', '0xa015f4'], ['0xa015f5', '0xa015fb'], ['0xa015fc', '0xa01629'], ['0xa0162a', '0xa0162e'], ['0xa0162f', '0xa01654'], ['0xa01655', '0xa0166b'], ['0xa0166c', '0xa0166d'], ['0xa0166f', '0xa0167f'], ['0xa01680', '0xa01683'], ['0xa01684', '0xa01685'], ['0xa01689', '0xa01690'], ['0xa01691', '0xa016aa'], ['0xa016ab', '0xa016e1'], ['0xa016e2', '0xa01704'], ['0xa01705', '0xa0172e'], ['0xa0172f', '0xa01745'], ['0xa01746', '0xa01747'], ['0xa01749', '0xa01759'], ['0xa0175a', '0xa0175d'], ['0xa0175e', '0xa0175f'], ['0xa01763', '0xa0176a'], ['0xa0176b', '0xa01784'], ['0xa01785', '0xa017bb'], ['0xa017bc', '0xa0180d'], ['0xa0180e', '0xa01824'], ['0xa01825', '0xa01826'], ['0xa01828', '0xa01838'], ['0xa01839', '0xa0183c'], ['0xa0183d', '0xa0183e'], ['0xa01842', '0xa01849'], ['0xa0184a', '0xa01863'], ['0xa01864', '0xa0189a'], ['0xa0189b', '0xa018b0'], ['0xa018b1', '0xa018ed'], ['0xa018ee', '0xa01904'], ['0xa01905', '0xa01906'], ['0xa01908', '0xa01918'], ['0xa01919', '0xa0191c'], ['0xa0191d', '0xa0191e'], ['0xa01922', '0xa01929'], ['0xa0192a', '0xa01957'], ['0xa01958', '0xa0196a'], ['0xa0196b', '0xa01979'], ['0xa0197a', '0xa0199d'], ['0xa0199e', '0xa019b0'], ['0xa019b1', '0xa019bc'], ['0xa019bd', '0xa019c8'], ['0xa019c9', '0xa019df'], ['0xa019e0', '0xa019e1'], ['0xa019e3', '0xa019f3'], ['0xa019f4', '0xa019f7'], ['0xa019f8', '0xa019f9'], ['0xa019fd', '0xa01a04'], ['0xa01a05', '0xa01a1e'], ['0xa01a1f', '0xa01a55'], ['0xa01a56', '0xa01a7f'], ['0xa01a81', '0xa01a9d'], ['0xa01a9e', '0xa01aa7'], ['0xa01aa8', '0xa01aaa'], ['0xa01aab', '0xa01ac1'], ['0xa01ac2', '0xa01ac3'], ['0xa01ac5', '0xa01ad5'], ['0xa01ad6', '0xa01ad9'], ['0xa01ada', '0xa01adb'], ['0xa01adf', '0xa01ae6'], ['0xa01ae7', '0xa01b00'], ['0xa01b01', '0xa01b37'], ['0xa01b38', '0xa01b5a'], ['0xa01b5b', '0xa01b8d'], ['0xa01b8e', '0xa01ba4'], ['0xa01ba5', '0xa01ba6'], ['0xa01ba8', '0xa01bb8'], ['0xa01bb9', '0xa01bbc'], ['0xa01bbd', '0xa01bbe'], ['0xa01bc2', '0xa01bc9'], ['0xa01bca', '0xa01be3'], ['0xa01be4', '0xa01c1a'], ['0xa01c1b', '0xa01c3e'], ['0xa01c3f', '0xa01c51'], ['0xa01c52', '0xa01c5d']]`

无有效 `SDF17_SEEN`/`RESV5_OPEN_OK` 只能说明当前 postimage 没有证实 E4f 持久通道，不能说明启动没有错误。捕获失败时保留原件并停止；不得自动重试、重启或清除 STOP。
