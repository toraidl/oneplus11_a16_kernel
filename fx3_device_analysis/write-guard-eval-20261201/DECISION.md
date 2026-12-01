# H5 写边界决策备忘（一页）

日期：2026-12-01  
状态：**H5 未通过；E4g / E4f-r2 继续 STOP。** U（E2c 单页探针）不受 H5 阻塞，但仍需同 boot 身份 gate。

## 为什么需要你决定

E4/E4f 会执行原样 stock `/init.stock`。stock fstab 的 metadata 条目是
`discard,wait,check,formattable,first_stage_mount`，没有 `ro`；正常 stock
4.19 一次启动会挂载 metadata 两次，并且已有两次 E4 前后镜像各变化约
66–67 KB。当前授权只允许 reserve5 尾区，禁止写 metadata/super/userdata/
vbmeta；logger 白名单无法约束 stock init，所以 G/F 不能在现授权下直接跑。

BLKROSET 只能覆盖同一个 bdev，不能覆盖父盘、后续 dm、SCSI/UFS 直通；
dm-linear 只覆盖新映射；改 fstab 会改变 stock 轨迹；mount namespace/
seccomp 无法把路径绑定到某个 LUN。因此没有“一行配置”就能满足 H5。

## 三个选项

### A. 保持严格边界（推荐）

- 先做 U：无分区挂载，只写 reserve5 最后一页 4 KiB，证明身份、写入、回读、回 stock。
- 同时设计 **RAM-only、UFS 请求前生效、fail-closed** 的内核写保护；验证后再做 G/F。
- 代价：多一轮内核 guard 开发和验证；但不需要放宽授权。
- 适合：不想承担 metadata/super 写入风险，接受慢一点。

### B. 明确放宽一次实验的写边界

需要你逐项批准，例如：

- 允许 stock init 在这一次启动中读写 **metadata only**；
- 仍禁止 super/userdata/vbmeta 及其他分区；
- 约定最大写入量/时间窗、实验后同 boot pre/post 采集、失败即 STOP；
- 接受正常 stock 回退时的 metadata 自然写入也属于该次授权。

- 代价：metadata 可能被 fsck/journal 回放修改；写者归属仍难完全证明；
  实验轨迹可能与原 stock 不同。
- 不适合：把“允许 metadata”误当成“允许所有分区”。

### C. 改 fstab/跳过挂载

- 可以让 stock init 不挂 metadata，但会改变 stock 首阶段行为，得到的是
  “受限环境”的结果，不是原样 stock 轨迹；不建议作为 G/F 的主路径。

## 建议

1. 先做 U，拿到“现有 custom-init 写路径”的独立证据。
2. 若你希望尽快看到 stock-init 日志：在 U 通过后，选择 A 的 guard 或 B 的
   明确授权；不要默认放宽。
3. 无论选哪个，正常 stock 回退的 metadata 写入要写入运行约定；实验前
   重新冻结 preimage，实验后同 boot 采集 post + boot_dmesg。

## 需要你回复的最小信息

- 选 A、B 还是 C；
- 若选 B：允许写的分区清单、最大写入量/时间窗、是否允许 fsck/journal 回放；
- 是否同意 U 通过后单独授权一次 G/F。
