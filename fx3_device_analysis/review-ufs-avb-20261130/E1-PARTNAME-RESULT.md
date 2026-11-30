# E1 只读分区名采集结果（2026-11-30）

基线镜像：`phase2-ufs-clockfix-20261130/candidate/phase2-ufs-clockfix.img`
`c501ac046fc191f35dcc15865d1530641ce478cf20bbbf62e3c14e34a9c9cd25`

设备日志：
- `exp-boot1/device-logs/usbfix-msm-dwc3-ufs-partnames-20261130/`
- `exp-boot1/device-logs/usbfix-msm-dwc3-ufs-partnames2-20261130/`

方法：不改镜像，ADB 只读 `cat /sys/class/block/<dev>/uevent`，读取内核
`PARTNAME`；未写任何分区。

## 1. LUN / 分区映射

### sda（126 GB，DISKSEQ=33）

| 设备 | PARTNAME | 大小 |
|---|---|---:|
| sda1 | ssd | 8 KB |
| sda2 | persist | 32 MB |
| sda3 | misc | 1 MB |
| sda4 | keystore | 512 KB |
| sda5 | frp | 512 KB |
| sda6 | cache | 448 MB |
| sda7 | **metadata** | 16 MB |
| sda8 | vm-system | 128 MB |
| sda9 | rawdump | 128 MB |
| sda10 | **super** | 10.4 GB |
| sda11 | **userdata** | 106 GB |

### sdb（8 MB）

`sdb1=xbl`，`sdb2=xbl_config`。

### sdd（128 MB）

`sdd1=ALIGN_TO_128K_1`，`sdd2=cdt`，`sdd3=ddr`，`sdd4=mdmddr`，
`sdd5=engineering_cdt`，`sdd6=ocdt`。

### sde（1.06 GB，43 个分区）

关键项：

```
sde1  aop          sde2  tz           sde3  hyp
sde4  modem        sde5  bluetooth    sde6  mdtpsecapp
sde7  mdtp         sde8  abl          sde9  dsp
sde10 keymaster    sde11 boot         sde12 cmnlib
sde13 cmnlib64     sde14 devcfg       sde15 qupfw
sde16 vbmeta_system
sde17 vbmeta_vendor
sde18 vbmeta
sde19 dtbo
sde20 uefisecapp   sde21 multiimgoem sde22 multiimgqti
sde23 vm-linux     sde24 featenabler  sde25 imagefv
sde26 recovery     sde27 oppo_sec     sde28 devinfo
sde29 dip          sde30 apdp         sde31 apdp_full
sde32 msadp        sde33 spunvm       sde34 splash
sde35 limits       sde36 limits-cdsp  sde37 logfs
sde38 logdump      sde39 modemdump    sde40 storsec
sde41 uefivarstore sde42 secdata      sde43 vm-keystore
```

`sdf`（8 MB）无分区。

## 2. 结论

- **CONFIRMED**：`super` = sda10，`metadata` = sda7，`vbmeta*` = sde16/17/18，
  `boot`=sde11，`dtbo`=sde19；不再需要按容量猜。
- **CONFIRMED**：first-stage fstab 需要的 `metadata` 与 `super` 名字都在实际
  GPT/uevent 中存在，之前“名字可能不匹配”的风险降级。
- **CONFIRMED**：`sde33=spunvm` 存在，与 fstab `spunvm_file` 不一致的 SELinux
  上下文问题仍独立存在。
- **UNKNOWN**：这些分区的实际内容签名（super LP magic、metadata ext4、
  vbmeta AVB0）尚未采集；E2/E3 只读 magic 采集是下一步。
- **CONFIRMED**：当前候选 cpio 只有 175 KB 自制 init，没有 stock 2.26 MB
  Android init/fstab/AVB keys；结构上不能执行 first-stage mount。
- **CONFIRMED（更正）**：没有 vendor_boot；stock first-stage ramdisk 已在
  `boot-unpack/ramdisk`（SHA256 `9a1c9875…`），包含真正的 `/fstab.qcom`、
  `/oplus.fstab`、`/avb/*` 和 Android init。

## 3. 下一步

1. E2：只读 `super` sda10 的 LP geometry/metadata（偏移 0/4096）与
   metadata sda7 的 ext4 magic；可用一个小型只读 pread helper，或扩展
   ADB shell 的 `cat` 到定点读取。
2. E3：只读 sde16/17/18 的 `AVB0` 头与 descriptors；确认 vbmeta_system /
   vbmeta_vendor / vbmeta 的 hashtree/hash 内容。
3. E4：把 stock ramdisk 的 `/init`/`fstab`/`oplus.fstab`/`avb` 与 UFS
   clockfix 镜像组合，验证 first-stage mount/switch_root；这是单变量
   ramdisk 实验，不是改分区。
4. 在 E4 前不要声称 first-stage 可用；目前只到“UFS 块设备枚举”。
