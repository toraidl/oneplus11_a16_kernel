# E5n single reviewed boot (workstation USB host)

Execute only after stock 4.19 #155 is verified and this exact image is
armed.  One temporary `fastboot boot`; no flash, no partition write
outside the collector's last 2 MiB of `oplusreserve5`.

## Host

The X3 is connected directly to the workstation.  Use
`/home/bruce/platform-tools/{adb,fastboot}` with
`ANDROID_USER_HOME=/tmp/fx3-8t-host-key` and
`ADB_VENDOR_KEYS=/tmp/fx3-8t-host-key/.android/adbkey`, so the 5.15
early adbd accepts the key baked into the r46 helper (public-key hash
`d0b8bb1d8adb59b143fc3c358a5f7ff863f0ae66d70677c41d097b68e4c1c383`).
Keep the normal desktop ADB server out of the way: restart this
server before arming.

## Preflight

1. Stock: `PEDM00` / `OP4E5D`, kona, `4.19.325-perf+`, uname `#155`,
   `sys.boot_completed=1`, root `su -c id` = uid 0, `unlocked`
   (`/proc/cmdline` `androidboot.vbmeta.device_state=unlocked`;
   `ro.boot.*` are userspace-spoofed by resetprop and are not
   authoritative), green/orange verified-boot as reported by the
   bootloader cmdline.
2. Record the stock boot ID and a fresh full `oplusreserve5` read.
   Confirm `readlink -f /dev/block/by-name/oplusreserve5` = `sdf17`
   and size = 67,108,864 B.
3. Archive the previous STOP reason (`e5l-primary-only-hang`) and arm
   `ALLOW_RUN` with the E5n image SHA
   `413c88af6323d838ccf4be5071dc8e183fcbf6e11b875f9594378aa3955fae23`.
4. Set permissive only for the tail clear, clear exactly the last
   2 MiB, save the 64 MiB pre-image and hash, restore enforcing.
5. Start a timestamped USB event log before `adb reboot bootloader`.

## Boot and capture

```sh
timeout 60 fastboot -s "$FS" boot E5n-mdp-aspace.img
```

Count a failed or ambiguous transfer as the attempt.  Watch the USB
endpoint for 120 s.  On first usable 5.15 ADB:

- immediately capture `dmesg`, `uname -a`, `/proc/cmdline`, boot ID,
  `sys.boot_completed`, loaded modules, deferred devices;
- capture `/dev/dri`, `/sys/class/drm/*`, `/sys/class/drm/card0/...`,
  the two `qcom,smmu_sde_*` platform devices with `driver` and
  `iommu_group` links, and the MDP device runtime PM state;
- capture a second dmesg after the collector reports completion.

Do not rebind, unload, modeset or write anything.  Preserve the first
captures.

## Pass criteria

Ordered in the same boot:

1. `probing device qcom,smmu_sde_unsec` + `Created domain mdp_ns,
   secure=0`, and the secure counterpart, before KMS init.
2. `mapped mdp address space`, `sde hardware revision:0x60000000`,
   `cont_splash feature not enabled`, `Initialized msm_drm ...
   for ae00000.qcom,mdss_mdp on minor 0`.
3. `/dev/dri/card0` exists with **zero** connectors; ADB stays usable.
4. No `failed to get aspace`, `Failed to allocate reg dma`, `iommu get
   domain for dev failed`, `failed to enable_s1_translations`,
   `kms hw init failed`, SMMU fault or SLUB BUG.

## Stop and recover

STOP on identity mismatch, failed/ambiguous transfer, lost candidate
USB, no 5.15 ADB by 120 s, translation/KMS error, kernel BUG or
missing card evidence.  Return to stock by normal reboot if reachable,
otherwise the physical power-cycle path.  After stock returns, verify
#155 with a new boot ID, read and hash the full post `oplusreserve5`,
extract/parse the tail, and save pstore if present.  Keep STOP on any
failed or ambiguous run; the rollback endpoint is verified stock #155.
