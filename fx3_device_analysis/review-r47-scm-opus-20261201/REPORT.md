# r47 SCM reset: read-only root-cause review (Opus 5.5, 2026-12-01)

Scope: static analysis only. No device, no build, no source edits.
Roots: **E** = `/home/bruce/kernel_build/fx3_device_analysis`,
**K** = `E/r47-kernel-work/kernel`, **R38** = `E/review-dwc3-iommu-sol-20261201/r38-build/kernel`,
**M** = `E/scm-kexec-minimal-repair-v2-20261129/source/qcom-scm` (source of the deployed `qcom-scm.ko`),
**V** = `/home/bruce/android_kernel_oneplus_sm8250` (vendor 4.19.325).

## 0. Verdict (short)

1. **The mainline `qcom_scm` probe is not what resets the device.** Its only SMC, the
   `__get_convention()` INFO call, is register-for-register the same call that the
   project's own `qcom-scm.ko` issues successfully on this firmware in every 5.15 boot
   since r8 (`qcom_scm: convention: smc arm 64`).
2. **Root cause: r47 is the first kernel with `CONFIG_QCOM_SCM=y`.** Patch 0002's Kconfig
   (`QSEECOM`/`QSEE_SHM_BRIDGE` → `select QCOM_SCM`) turned it on. The built-in driver,
   plus patch 0001's built-in `qtee_shmbridge.c`, now **export 36 of the same symbols**
   as the initramfs `qcom-scm.ko` (8eefb6e0). That module is slot 17 of 50 in
   `modules.load` and is loaded at t≈0.94 s. `load_module()` rejects it ("exports
   duplicate symbol", `-ENOEXEC`). Stock first-stage init then hits its strict
   module-load `LOG(FATAL)` → `InitFatalReboot`. This happens about 0.4 s
   **before** UFS/`sdf17` appears (t≈1.34 s), which is why reserve5 is all zero. The
   failure **does not depend on the DT**, so `qcom,scm`→`qcom,scx` cannot fix it.
3. **The "scx boots fully" result is misattributed.** `post2` was **not** produced by the
   r47 kernel. Its banner is `#5 SMP PREEMPT Tue Dec 1 16:21:32` (= r39/r46 Image
   `983e52d0`). The r47 Image `87eb3703` in `r47-scmnomatch.img` reads
   `#11 SMP PREEMPT Tue Dec 1 22:31:10`. In post2, `qcom-scm.ko` also reached
   `__get_convention`, and it only does that when the node's compatible is exactly the
   one string `qcom,scm`, so that boot also had the **original** DTB. post2 is an
   r46.img-equivalent boot. **No r47 kernel has ever reached userspace with any DTB.**
4. **The 64.6 s reboot was host-initiated** (`adbd service requested 'reboot:bootloader'`),
   not a boot-failure policy. It came from the r46 kernel, so it has nothing to do with
   SCM.
5. **Fix (rank 1):** do not build any SCM into the kernel (`CONFIG_QCOM_SCM=n`, as in
   r46). Build QSEECOM/ION as a **module** loaded after `qcom-scm.ko`, on top of that
   module's exported `qcom_scm_qseecom_call()` and `qtee_shmbridge_*`
   (M `qcom_scm.c:2887-2920`, M `qtee_shmbridge.c:143-445`). Keep the original DTB
   byte-identical. Sol's current tree (23:05) still has `CONFIG_QCOM_SCM=y`
   (K `.config:1815`), so it **will fail identically**.

## 1. Evidence timeline (UTC, 2026-12-01)

| Time | Event | Evidence |
|---|---|---|
| 08:21 | r39/r46 Image built: `983e52d0`, banner `#5 … 16:21:32 CST`, **no qcom_scm driver** (0 `qcom_scm` strings; R38 `System.map` has no `qcom_scm_probe`) | `E/review-dwc3-iommu-sol-20261201/r38-build/Image-r39` |
| 13:28 | r46 control: r46 kernel + original DTB `f7686af1` boots; `qcom-scm.ko` loads at 0.94 s, `convention: smc arm 64` | [r46 reserve5-log.txt:713-715](/home/bruce/kernel_build/fx3_device_analysis/e4f-r46-run-20261201T132812Z/post/reserve5-log.txt:713) |
| 14:31 | r47 Image `87eb3703` linked, banner `#11 … 22:31:10 CST`, `CONFIG_QCOM_SCM=y` | `r47.img` payload @4096; [config.diff](/home/bruce/kernel_build/fx3_device_analysis/review-r47-qseecom-impl-20261201/config.diff) |
| 14:38 | pre reserve5 tail (62 MiB+) = all zero (`5647f05e`) | `E/e4f-r47-run-20261201T143805Z/8t/run-20261201T143832Z/oplusreserve5-pre.img` |
| 14:38–14:41 | r47.img (recompiled DTB): `fastboot boot` never reported Finished | [console.log](/home/bruce/kernel_build/fx3_device_analysis/e4f-r47-run-20261201T143805Z/console.log) |
| 14:43 | post: tail still all zero (`5647f05e`), 0 FX3 events | [post/post.log](/home/bruce/kernel_build/fx3_device_analysis/e4f-r47-run-20261201T143805Z/post/post.log) |
| 14:44–14:57 | images built in `/tmp/opencode`: `r47-noscm.img` (K 87eb, DTB 3dd4e998), `test-r46k-r47dtb.img` (K 983e52d0, DTB 3dd4e998), `r47-origdtb.img` (K 87eb, DTB f7686af1), `r47-scmnomatch.img` `ec977fd7` (K 87eb, DTB d4843adb) | file mtimes + header parse (§7) |
| ≤14:59 | some 5.15 boot writes a new tail (boot_magic `0x46583345046305dc`). Banner **#5 16:21:32** = r46 kernel; `qcom-scm.ko` bound a `qcom,scm` node | [post2 reserve5-log.txt:5,715-717](/home/bruce/kernel_build/fx3_device_analysis/e4f-r47-run-20261201T143805Z/post2/reserve5-log.txt:5) |
| +64.6 s of that boot | `adbd service requested 'reboot:bootloader'` → `sys.powerctl=reboot,bootloader` from `/system/bin/reboot` pid 637 | [post2 reserve5-log.txt:6253-6257](/home/bruce/kernel_build/fx3_device_analysis/e4f-r47-run-20261201T143805Z/post2/reserve5-log.txt:6253) |
| 14:59 | post2 collected: 266 events, collector_done=1 | [post-console-2.log](/home/bruce/kernel_build/fx3_device_analysis/e4f-r47-run-20261201T143805Z/post-console-2.log) |
| 15:05–15:08 | Sol edits K `qcom_scm*.c`/`qseecom.c` and relinks. **K's Image is now `9f47906f` (#12), not 87eb3703.** Use the `r47.img` payload as the r47 ground truth. | K `arch/arm64/boot/Image` mtime 23:08 CST |

The post2 attribution was checked three ways:

- **Banner.** post2 line 5 shows `#5 SMP PREEMPT Tue Dec 1 16:21:32 CST 2026`. Every image carrying K `87eb3703` (`r47.img`, `r47-origdtb`, `r47-noscm`, `r47-scmnomatch`) shows `#11 SMP PREEMPT Tue Dec 1 22:31:10 CST 2026`. The two builds have different `.version`, so the banners cannot coincide.
- **Not a stale tail.** post2 is a fresh boot, not leftover data. Its boot_magic differs from r46's (`…0456bf18`), and the per-CPU IRQ counters in the FX3SEL heartbeat lines differ too.
- **The DTB had `qcom,scm`.** `qcom-scm.ko` printed `__get_convention` (post2:716). M `qcom_scm_probe` reaches `__get_convention()` (M `qcom_scm.c:3435`) only after passing the gate at M `:3308-3314`. That gate calls `qcom_scm_controlled_generic_diag()` (M `:3226-3231`), which requires exactly one compatible string, `"qcom,scm"`. The scx DTB has no such node, and the noscm DTB has two strings with status disabled.

## 2. The /firmware/qcom_scm node (original DTB `f7686af1…`)

Decompiled with K `scripts/dtc/dtc -I dtb -O dts` (no recompile):

```
firmware {
        phandle = <0x62f>;
        qcom_scm {
                compatible = "qcom,scm";
        };
        android { … };
};
```

- There is no `reg`, `clocks`/`clock-names`, `qcom,dload-mode`, `qcom,sdi-disable`, `#reset-cells`, `status`, `interrupts`, or `qcom,scm-v1.1`.
- There is no other SCM node, no `/firmware/scm`, and no `qcom,tee-shared-memory-bridge` node. Related nodes do exist: `qseecom@82400000` (`qcom,qseecom`, with `qcom,appsbl-qseecom-support` and `qcom,qsee-reentrancy-support = <2>`), `smcinvoke@87900000`, `qcom,tz-log`, and `restart@c264000` (`qcom,pshold`).
- The string sits at byte offset 428096. The scx patch changes one byte at offset 428104 (1-based, from `cmp -l`): `'m'`→`'x'`.

## 3. Q1: what exactly runs in the mainline probe (r47 `87eb3703`)

Call chain, at `subsys_initcall`, well before PID 1:

```
qcom_scm_init()                      K qcom_scm.c:1373-1377
 └ platform_driver_register → match "qcom,scm" (K :1358, .data = 0 → clks = 0)
   └ qcom_scm_probe()                K :1245-1326
      ├ qcom_scm_find_dload_address  K :1209-1219  → no "qcom,dload-mode" → return 0, no MMIO
      ├ devm_clk_get core/iface/bus  K :1261-1298  → -ENOENT → NULL (clks==0, no error)
      ├ devm_reset_controller_register K :1300-1305 (no hardware access)
      ├ clk_set_rate(NULL, INT_MAX)  K :1308        → 0
      ├ __get_convention()           K :1315 → :119-184
      │   └ __scm_smc_call(NULL, desc, SMC_CONVENTION_ARM_64, &res, atomic=true)  K qcom_scm-smc.c:85-157
      │       └ __scm_smc_do(atomic) → __scm_smc_do_quirk → arm_smccc_smc_quirk   smc.c:40-66
      └ download_mode == false (CONFIG_QCOM_SCM_DOWNLOAD_MODE_DEFAULT unset, no cmdline param)
          → qcom_scm_set_download_mode() NOT called (K :1322-1323)
```

The one SMC the probe issues:

| Reg | Value | Meaning |
|---|---|---|
| x0 | `0xC2000601` | FAST, SMC64, owner SIP(2), svc INFO(6), cmd IS_CALL_AVAIL(1) |
| x1 | `0x00000001` | `QCOM_SCM_ARGS(1)`, one VAL |
| x2 | `0x02000601` | queried FNID = `SCM_SMC_FNID(6,1) \| SIP<<24` |
| x3–x5 | 0 | |
| x6 | 0 | `ARM_SMCCC_QUIRK_QCOM_A6` state |
| x7 | 0 | |

Expected result: a0=0, a1=1, giving `convention: smc arm 64` with no SMC32 fallback. There is no `qcom_scm_get_version` in 5.15, and the probe makes no `SVC_BOOT` or dload calls.

After the probe binds, the next r47 SCM traffic is the built-in qseecom probe at `device_initcall`, still before PID 1 (patch 0002 `qseecom_probe`, 0002 lines 1570-1600):

1. `qtee_shmbridge_init_once` issues `TZ_SHM_BRIDGE_ENABLE` with x0=`0x42000C1C`, then `CREATE` (`0x42000C1E`, 4 VAL) for a 4 MiB pool.
2. `qseecom_query_feature(10)` and `(FEATURE_ID_WHITELIST)` issue `SIP INFO` cmd 3 (`0x42000603`).
3. `qseecom_register_memory_bridges` creates bridges over `qseecom_region` and `qseecom_ta_region`.

**Answer to Q1:** none of these operations is proven to reset the device. The probe's
single SMC is known-good on this firmware (§4). The reset that explains *all* r47 images
is the module-load collision in §5, which is DT-independent and happens at t≈0.94 s.
The qseecom-probe SMCs above only run in the `qcom,scm` variant. They remain unverified,
but they are *not* needed to explain any observation.

## 4. Q2: is the mainline INFO call valid on this firmware? (byte comparison)

| Item | Mainline 5.15 `__get_convention` (K :119-184) | Deployed `qcom-scm.ko` 8eefb6e0 (M :200-265) | Vendor 4.19 `is_scm_armv8` (V `scm.c:270-308`) |
|---|---|---|---|
| Convention tried first | SMC64 | SMC64 | SMC64 |
| x0 | `0xC2000601` | `0xC2000601` | `0x02000601\|0x80000000\|0x40000000 = 0xC2000601` |
| x1 arginfo | `0x1` | `0x1` | `SCM_ARGS(1) = 0x1` |
| x2 | `0x02000601` | `0x02000601` | `0x82000601` (fast bit included in queried ID) |
| x3–x5 | 0 | 0 | 0 |
| x6 | 0 (quirk a6) | 0 (quirk a6) | 0 (`r6`) |
| Interrupted loop | re-enter with x0=1, x6=returned a6 (smc.c:48-56) | same (M smc `__scm_smc_do_quirk`) | re-enter with all returned x0–x6 (V :108-134) |
| Success test | `!ret && a1 == 1` | same | `!ret && ret1` |
| SMC32 fallback | `0x82000601` | same | `0x82000601` |
| Runtime on Find X3 | untested (r47 never booted) | **works**, `convention: smc arm 64` in every 5.15 run r8–r46 | works (stock #155) |

The 1-arg atomic `__scm_smc_call` path is functionally identical between M and K. The only differences are vendor-only HAB/shmbridge branches, which do not apply to a 1-arg fast call with `hab_calling_convention` off. Because the module computes the same register image and succeeds, **the mainline INFO call is valid**. The firmware does not need a different owner, service or arginfo, and it does not reset on this call. The only byte that differs from vendor 4.19 is x2's bit 31, and this firmware accepts the mainline form.

## 5. Root cause: built-in SCM collides with the initramfs `qcom-scm.ko`

How r47 got `CONFIG_QCOM_SCM=y`:

- Patch 0002 adds `config QSEE_SHM_BRIDGE … select QCOM_SCM` and `config QSEECOM … select QCOM_SCM` (0002 lines 9-20 → K `drivers/misc/Kconfig:513-525`). `QCOM_SCM` is a hidden tristate (K `drivers/firmware/Kconfig:205-206`), so a bool `select` forces `=y`.
- Patch 0001 links `qtee_shmbridge.o` into the same built-in object (0001 line 7 → K `drivers/firmware/Makefile:22`).
- R38/r46 had `QCOM_SCM` unset. SCM on every working 5.15 boot came from the **initramfs module** `/lib/modules/5.15/qcom-scm.ko` (sha `8eefb6e0`, `name=qcom_scm`, options `download_mode=0 diag_skip_dload_query=1 diag_skip_kexec_poweroff_actions=1`).

The collision was computed offline from the r46 initramfs `d1a753c3`, which r47 also uses. I took each module's `__ksymtab_*` and intersected it with the `EXPORT_SYMBOL`s of K `drivers/firmware/qcom_scm.c` + `qtee_shmbridge.c` + the newly built-in dma-heaps:

- **Only `qcom-scm.ko` (load index 17/50) collides, with 36 symbols.** They include `qcom_scm_is_available`, `qcom_scm_assign_mem`, `qcom_scm_io_readl/writel`, `qcom_scm_ice_*`, `qcom_scm_pas_*`, `qcom_scm_restore_sec_cfg`, `qcom_scm_qsmmu500_wait_safe_toggle`, `qcom_scm_lmh_*`, `qcom_scm_hdcp_*`, and `qtee_shmbridge_{allocate_shm,free_shm,register,deregister,query,is_enabled}`.
- Against the r46 kernel the collision count is 0.

Kernel behaviour, from K `kernel/module.c`:

1. `load_module` → `complete_formation` (:4232) → `verify_exported_symbols` (:2304-2330) → `pr_err("%s: exports duplicate symbol %s (owned by kernel)")`, returning `-ENOEXEC`.
2. Even without that check, `mod_sysfs_setup` (:4255) would fail with "module is already loaded" (:1876). The built-in driver owns `/sys/module/qcom_scm`, because `download_mode` is a `module_param` (K `qcom_scm.c:22-23`).

Userspace behaviour (stock first-stage init, in the initramfs):

- libmodprobe logs `Failed to insmod '…qcom-scm.ko'`. It is strict when the first-stage console is disabled, and the cmdline has no `androidboot.first_stage_console`.
- first-stage init then reaches `LOG(FATAL) "Failed to load kernel modules"` → `InitFatalReboot`. All three strings are present in the initramfs init binary. AOSP's default fatal target is `bootloader`.
- The project has already seen `InitFatalReboot` on this device (`E/PROGRESS.md:7190`).

Timing fits the observations:

- In the same initramfs, qcom-scm.ko loads at **0.940 s**, while `SDF17_SEEN`/`RESV5_OPEN_OK` arrive at **1.337 s** (post2:2430-2433). The logger starts at 0.826 s but cannot write until sdf17 exists.
- So a fatal at 0.94 s produces "reset in under ~2 s, reserve5 tail all zero", and it does so **for every DTB variant**. That matches `r47-origdtb`, `r47-noscm` ("快速回 stock") and, predicted, `r47-scmnomatch`. The r46 kernel + noscm DTB *hangs* instead: it gets past 0.94 s and then stalls on the bad recompiled DTB.

**Dropping `qcom-scm.ko` and keeping built-in SCM is not viable either.** Its importers need symbols that mainline does not export:

| Module | Imports from `qcom-scm.ko` missing in mainline built-in |
|---|---|
| `secure_buffer.ko` | `qcom_scm_assign_mem_regions` |
| `ufs_qcom.ko` | `qcom_scm_config_set_ice_key`, `qtee_shmbridge_flush_shm_buf`, `qtee_shmbridge_inv_shm_buf` |
| `crypto-qti-tz.ko` | `qcom_scm_clear_ice_key`, `qcom_scm_config_set_ice_key`, `qcom_scm_derive_raw_secret`, `qtee_shmbridge_flush/inv_shm_buf` |
| `arm_smmu`, `pinctrl-msm`, `qcom-pdc`, `eud`, `phy-msm-snps-hs` | names resolve, but with `CONFIG_MODVERSIONS=y` (K `.config:796`) the CRCs come from vendor prototypes, so mismatches are likely |

Without `ufs_qcom` there is no UFS, so no `/vendor` and no reserve5.

## 6. Q3: did patch 0001 break the core SCM path?

No. Patch 0001's hunks touch only:

- `drivers/firmware/Makefile` (add `qtee_shmbridge.o`).
- `qcom_scm.c`: add `#include <soc/qcom/scm-qsee.h>` and new functions inserted after old line 1232 (`qcom_scm_qsee_remap_error`, `qcom_scm_qsee_call`, `scm_call2`, `scm_call2_noretry`, `qcom_scm_qsee_is_available`; 0001 lines 21-99).
- `qcom_scm.h`: one new extern (0001 lines 106-112).
- `qcom_scm-smc.c`: appended `__scm_qsee_smc_do` / `qcom_scm_qsee_smc_call` (0001 lines 128-241).
- New files `qtee_shmbridge.c`, `scm-qsee.h`, `qtee_shmbridge.h`.

It does not change `__scm_smc_do`, `__scm_smc_call`, `__get_convention`, `qcom_scm_probe` or the match table. R38 → K `qcom_scm.c` differs today only by one blank line. Before Sol's 23:05 edit it differed only by the 0001 additions. `qcom-scm-smc.c` is append-only. The probe path is byte-identical to upstream 5.15.197.

The new QSEE transport (0001 lines 150-241) matches vendor V `scm.c:97-144,315-411`:

- x0 = SMC64 STD `owner<<24|svc<<8|cmd|0x40000000`, x1 = arginfo, x2–x4 = args 0–2, x5 = args[3] or the bridge PA when >4 args.
- x6 = 0. Interrupted re-entry feeds back the returned x0–x6, the same as the vendor in/out register asm.
- The shared `qcom_scm_lock` is used, and the EBUSY retry is bounded.

It is not on the probe path. Its first caller is the built-in qseecom probe. What actually broke r47 is the **build-graph side effect**, the `select QCOM_SCM` in 0002 plus the built-in `qtee_shmbridge_*` exports in 0001, not a register-level change.

## 7. Image/DTB identity matrix (parsed from the boot v2 headers)

| Image | sha | Kernel (banner) | DTB | SCM compat | Outcome |
|---|---|---|---|---|---|
| r46.img | b3100b73 | 983e52d0 (#5 16:21:32) | f7686af1 | `qcom,scm` | boots (control) |
| test-r46k-r47dtb.img | 3d9bfaef | 983e52d0 | 3dd4e998 (recompiled) | `qcom,scm-sm8250`,`qcom,scm` disabled | hang (DTB invalid) |
| r47.img | ca90f224 | 87eb3703 (#11 22:31:10) | 5c64b8f3 (recompiled) | sm8250+scm okay | fastboot never Finished |
| r47-noscm.img | 30e215c7 | 87eb3703 | 3dd4e998 | disabled | fast back to stock |
| r47-origdtb.img | 3dce5dd5 | 87eb3703 | f7686af1 | `qcom,scm` | <2 s reset, tail zero |
| r47-scmnomatch.img | ec977fd7 | 87eb3703 | d4843adb | `qcom,scx` | **no valid evidence** (post2 is a #5 kernel) |

All r47 images use initramfs `d1a753c3`, the same one as r46.

## 8. Q4: ranked fixes

### Rank 1 (C): no SCM in the kernel; QSEECOM as a module on top of `qcom-scm.ko`

What changes:

- **Kconfig.** Drop `select QCOM_SCM` from `QSEE_SHM_BRIDGE` and `QSEECOM` (K `drivers/misc/Kconfig:515,521`). Make `QSEECOM` `tristate` with `depends on m`. Drop the built-in `CONFIG_QSEE_SHM_BRIDGE` entirely: the module already provides the bridge. Target result: `.config` with `# CONFIG_QCOM_SCM is not set` and `CONFIG_QSEECOM=m`.
- **Revert patch 0001** from the kernel: K `drivers/firmware/Makefile:22`, `qcom_scm.c`, `qcom_scm-smc.c`, `qtee_shmbridge.c`. Also revert Sol's 23:05 `qcom_scm-smc.c:159-291`.
- **Port `qseecom.c`/`qseecom_mem.c`** (patches 0002–0005) to call `qcom_scm_qseecom_call(fnid, &qseecom_scm_desc, retry)` (M `qcom_scm.c:2887-2920`, which takes the STD convention via `qcom_scm_call`/`_noretry`). Use `qtee_shmbridge_{allocate_shm,free_shm,register,deregister,query,is_enabled,flush_shm_buf,inv_shm_buf}` from M `qtee_shmbridge.c:143-445`. Build against R38 with `KBUILD_EXTRA_SYMBOLS=M/Module.symvers`. Add `qseecom.ko` to `modules.load` **after** `qcom-scm.ko` and `secure_buffer.ko`, and add it to the strict-ABI audit (`fx3.mod_strict_abi=1`, `struct module` size 960).
- **Bridge init.** M's bridge driver only binds `qcom,tee-shared-memory-bridge` (M `qtee_shmbridge.c:589`), and the vendor DTB has no such node, whereas vendor 4.19 enables it unconditionally at `early_initcall` (V `qtee_shmbridge.c:340-413`). Pick one:
  - (i) rebuild `qcom-scm.ko` from M with a module param that enables the bridge without DT. Preferred: one owner of the bridge.
  - (ii) have `qseecom.ko` register a platform device named `shared_memory_bridge`, which binds by name through `platform_match`. `qtee_shmbridge_init` then reads properties from a NULL `of_node`, which is safe but must be reviewed (M `:107-120,451-481`).
- **DTB:** keep the original `dtb-v3e-qos.dtb` unchanged, compatible `qcom,scm`.

Risks:

- The ICE/secure-buffer paths change behaviour once the bridge is enabled, because TZ may then require bridged buffers. Gate the bridge behind the param and test it separately.
- Mainline-style interrupted re-entry in M (x1–x5 original, x6 returned) differs from vendor (all returned). Watch for `QSEOS_RESULT_INCOMPLETE` or hangs on listener calls.
- A module ABI drift risk comes with rebuilding `qcom-scm.ko`. Pin its sha in the build and audit it, as with SCM r1→r2.

First runtime proof:

- The tail shows `qcom-scm.ko` loading at ~0.94 s with `convention: smc arm 64`, followed by `Loaded kernel module …/qseecom.ko`.
- The banner is the new build, not #5. reserve5 has ≥5000 records.
- `FX3COL stat /dev/qseecom` returns success instead of `lstat_errno=2`.
- With the bridge on, there is a bridge-enable success log. `vendor.qseecomd` stays `running` past 13 s.

### Rank 2 (A′): vendor 4.19 transport as a private, renamed built-in backend; mainline compiled out

What changes:

- Keep `CONFIG_QCOM_SCM=n`.
- Port V `scm.c:97-144,270-411` and V `qtee_shmbridge.c` into a QSEE-private file. **Every exported or global symbol must be renamed** (e.g. `fx3_qsee_scm_call2`, `fx3_qtee_shm_*`), and nothing may be exported under `qcom_scm_*`, `qtee_shmbridge_*` or `scm_call2*`.
- Remove the `qcom,scx` gate, so no DT change is needed.
- Check with nm that `vmlinux`'s `__ksymtab` ∩ (exports of all 50 initramfs `.ko`) = ∅.

Risks:

- There are two independent SMC transports with separate mutexes. Concurrent STD calls may return `-12` EBUSY, which is retried.
- **Two bridge owners.** If the private code enables the TZ bridge, `qcom-scm.ko` still believes it is disabled and keeps passing non-bridged buffers (ICE, `assign_mem_regions`).
- The built-in code runs before modules load, so the bridge-enable ordering shifts relative to `secure_buffer`/`ufs_qcom`.

First runtime proof: same as Rank 1, plus no `exports duplicate symbol` and no `Unknown symbol` in the tail.

The approach as currently written (Sol 23:05: mainline built-in, `qcom,scx` gate) does not fix this. `CONFIG_QCOM_SCM=y` (K `.config:1815`) still exports the 36 colliding symbols, so `qcom-scm.ko` still fails. With a scx DTB, the vendor module could not bind even if it loaded.

### Rank 3 (B): "fix" the mainline probe/convention

Not applicable. The probe SMC is valid (§4), and making a mainline built-in SCM work would require deleting `qcom-scm.ko`. That breaks `secure_buffer`, `ufs_qcom` and `crypto-qti-tz` (§5 table), and with them UFS. Reject.

## 9. Q5: the 64.6 s reboot

It is independent of SCM, and it is not a boot-failure policy:

- It occurs in the **r46-kernel** boot that produced post2.
- `adbd` logs `services.cpp:295 adbd service requested 'reboot:bootloader'` (post2:6257), which then drives `/system/bin/reboot` pid 637 → `sys.powerctl='reboot,bootloader'` (post2:6254). That is a host `adb reboot bootloader` issued by the run flow.
- The r46 run's tail ends at 72.97 s with no powerctl, because the logger froze at 510 blocks (r46 FINDING). It says nothing about r47.

## 10. Q6: discriminating experiments

1. **Offline gate (no device; add it to every image build).** Extract the initramfs `.ko` files and take `nm vmlinux | sed -n 's/.* __ksymtab_//p'`.
   - Pass condition: the intersection with each module's `__ksymtab_*` is empty, and no `.ko` `name=` appears in the candidate's `modules.builtin` or among built-in module_param prefixes.
   - Expected results: r46 vmlinux gives 0; any vmlinux like 87eb3703 gives 36 (`qcom-scm.ko`).
   - Also refuse to attribute a run unless the tail banner (`Linux version … #N …`) matches the booted Image's banner.
2. **One device boot (confirms the cause; local build needed).** Use the r47 tree with `CONFIG_QSEECOM=n`, `CONFIG_QSEE_SHM_BRIDGE=n` (which makes `QCOM_SCM=n`) and everything else unchanged, including the built-in DMABUF heaps. Pack it with the original DTB `f7686af1` and initramfs `d1a753c3`.
   - Expected: a normal r46-like boot with a **new** banner, qcom-scm.ko loaded at ~0.94 s, ≥5000 records, collector_done=1.
   - If it still resets in under 2 s with a zero tail, the collision is not the sole cause. In that case, bisect the remaining r47 deltas (DMABUF heaps, qseecom_mem/ION) before touching SCM.
3. Optional, no build: re-boot `r47-scmnomatch.img` (`ec977fd7`) with banner verification.
   - Predicted: under 2 s reset and a zero tail, the same as `r47-origdtb`.
   - This only falsifies the earlier FINDING. Experiment 2 is the more informative boot.

## 11. Corrections to `E/e4f-r47-run-20261201T143805Z/FINDING.md`

- The "r47-scmnomatch boots fully" row is unsupported. post2 is a #5 (r46) kernel with a `qcom,scm` DTB.
- The "卡点是 SCM probe 与 vendor `qcom,scm` 节点的兼容性" conclusion is wrong. The blocker is the duplicate SCM exports versus the initramfs `qcom-scm.ko`, which does not depend on the DT.
- The 64.6 s reboot is host `adb reboot bootloader`, not a boot-failure policy.
- K's `arch/arm64/boot/Image`/`vmlinux` have been overwritten since the run (now `9f47906f`, #12). The `r47.img` payload (`87eb3703`) is the only surviving copy of the tested kernel.

No files other than this report were written; one temporary decompile in `/tmp` was deleted. No commit was made.
