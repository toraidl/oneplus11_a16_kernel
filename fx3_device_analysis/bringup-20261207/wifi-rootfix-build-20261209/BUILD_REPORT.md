# Rebuilt `qca_cld3_wlan.ko` with `WLAN_CTRL_NAME=wlan` — Find X3 (PEDM00, SM8250, QCA6390)

Date: 2026-12-09. Offline build only; no device touched, no source tree edited,
nothing committed/pushed. Sources were copied to `build/wlan/` inside this
directory and all artifacts live here.

## Result

Built successfully. The real `/dev/wlan` state-control branch is compiled in
(`qcwlanstate` strings present; absent in shipped module). ABI verification
against the shipped module: vermagic identical, all 471 shipped imports
present with identical CRCs (0 mismatches, 0 missing), 10 new imports all
resolvable (9 from the state-control branch + `get_eng_version`, see below).

| artefact | path | bytes | sha256 |
|---|---|---|---|
| unstripped | `qca_cld3_wlan.ko` (hardlink of `build/wlan/qcacld-3.0/qca_cld3_wlan.ko`) | 655,510,864 | `67f6bed639c018b580f6bb38b0c599b4d2793b5bb9e6e9d2b6c0f4bc6676405d` |
| stripped (`llvm-strip --strip-debug`, as in `stage-vendor.py:92`) | `qca_cld3_wlan.stripped.ko` | 19,488,880 | `a9e57efc36a17f115fa1df85d1e24f6ab680a8cd6307823957099ecfdee11d72` |
| shipped reference | `/home/bruce/vendor-build-20261208/vroot2/vendor/lib/modules/5.15/qca_cld3_wlan.ko` | 16,388,800 | `b6adc3299cb57aa33a765b83185035ffa21960a6f2d755b498682547a81d5b8d` |

The unstripped size is dominated by DWARF from the e5d9 kernel config; the
shipped module was evidently built without full debug info. The stripped
module is the deployable artefact. Full modinfo/sha256/strings evidence:
`logs/verify.txt`.

## Kernel build tree used — deviation from the brief, with evidence

The brief named `oneplus11_a16/kernel_platform/out/kona-thinlto/msm-kernel`.
That tree was **not** used because it does not match the shipped cohort:

- its `utsrelease.h` is `5.15.197-g8b939bbf6d30-dirty` (shipped vermagic:
  `5.15.197-o-g5f6c469e916c-dirty`);
- 37 cfg80211 import CRCs of the shipped wlan module mismatch its
  `Module.symvers` (e.g. `cfg80211_register_netdevice`: shipped
  `0xe6ca31a7` vs msm-kernel symvers `0x11b5d787`, the latter matching its own
  dist `cfg80211.ko`, not the shipped `cfg80211.ko`);
- its `include/net/cfg80211.h` adds a `tx_addr` field before `mld_addr` in
  `struct cfg80211_external_auth_params`, shifting offsets vs the shipped
  (common-tree) `cfg80211.ko` — building against it would be ABI-wrong even
  with CRCs overridden.

Used instead: `/home/bruce/kernel_build/.kernel-sources/e5d9-v8-kernel-out`
(the tree already referenced by `stage-vendor.py:17` and used for the prior
`msm_geni_serial` rebuild):

- `utsrelease.h` = `5.15.197-o-g5f6c469e916c-dirty` — vermagic matches;
- its `Module.symvers` matches **all 379** vmlinux imports of the shipped
  wlan module (0 mismatches; only cnss2/cfg80211 imports are external);
- `include/net/cfg80211.h` is byte-identical to the common tree (no `tx_addr`);
- compiler in its `.config` is the same clang r450784e as the shipped
  module's `.comment`.

No files were written into that tree during the build (verified: 0 files
modified after build start). No `cnss2` rebuild was needed (see symvers below).

## Exact build recipe

Reproducible script: `build.sh` in this directory. Final successful command
(after the fix-ups described under "Attempts"):

```sh
export PATH=/home/bruce/kernel_build/oneplus11_a16/kernel_platform/prebuilts/clang/host/linux-x86/clang-r450784e/bin:$PATH
export KCFLAGS="-D__ANDROID_COMMON_KERNEL__ -UOPLUS_FEATURE_CONN_POWER_MONITOR -I/home/bruce/kernel_build/oneplus11_a16/kernel_platform/msm-kernel/include"
make -C /home/bruce/kernel_build/.kernel-sources/e5d9-v8-kernel-out \
  ARCH=arm64 LLVM=1 LLVM_IAS=1 CROSS_COMPILE=aarch64-linux-gnu- \
  M=$R/build/wlan/qcacld-3.0 modules -j16 \
  WLAN_ROOT=$R/build/wlan/qcacld-3.0 \
  WLAN_COMMON_ROOT=cmn \
  WLAN_COMMON_INC=$R/build/wlan/qcacld-3.0/cmn \
  WLAN_FW_API=$R/build/wlan/fw-api \
  WLAN_PROFILE=qca6390 \
  CONFIG_QCA_CLD_WLAN_PROFILE=qca6390 \
  MODNAME=qca_cld3_wlan \
  DEVNAME=wlan \
  CONFIG_QCA_WIFI_ISOC=0 \
  CONFIG_QCA_WIFI_2_0=1 \
  CONFIG_QCA_CLD_WLAN=m \
  CONFIG_CNSS_QCA6390=y \
  CONFIG_CNSS2=m \
  CONFIG_CNSS_OUT_OF_TREE=y \
  WLAN_PLATFORM_INC=$R/build/wlan/platform/inc \
  WLAN_CTRL_NAME=wlan \
  KBUILD_EXTRA_SYMBOLS="$R/platform-Module.symvers"
# $R = /home/bruce/kernel_build/fx3_device_analysis/bringup-20261207/wifi-rootfix-build-20261209
```

Variable rationale (reconstructed from `qcacld-3.0/Android.mk:132-198`, its
`Makefile`, `configs/qca6390_defconfig`, and the prior RouteB recipe at
`fx3_device_analysis/review-wifi-20261205/wifi-2-routeB/scripts/build-routeB.sh:65-70`,
whose qcacld options this follows):

- `WLAN_CTRL_NAME=wlan` — **the fix**. `Kbuild:4868-4870` turns it into
  `-DWLAN_CTRL_NAME="wlan"`, compiling in the real `qcwlanstate` chrdev/class
  code (`wlan_hdd_main.c:17421ff`) instead of the no-op stub (`:17495ff`).
  Passed as a make variable only; no source edits anywhere.
- `MODNAME=qca_cld3_wlan` — shipped internal module name (also sets
  `MULTI_IF_NAME="qca_cld3_wlan"`, matching shipped firmware-path strings).
  `DEVNAME=wlan` — matches shipped BUILD_TAG `dev:wlan`; cld/cmn ids empty
  because the copy is not a git repo, exactly as in the shipped module.
- `WLAN_PROFILE=qca6390` (+ `CONFIG_QCA_CLD_WLAN_PROFILE=qca6390`) — RouteB
  recipe; `configs/qca6390_defconfig` sets `CONFIG_CNSS_QCA6390=y` itself
  (also passed explicitly per brief) and full qca6390 feature set.
- `CONFIG_CNSS2=m`, `CONFIG_CNSS_OUT_OF_TREE=y`, `WLAN_PLATFORM_INC=…/platform/inc`
  — adds the platform include path (`Kbuild:3514-3515`); cnss2 is an external
  module in the shipped cohort.
- `KCFLAGS=-D__ANDROID_COMMON_KERNEL__ -I<msm-kernel>/include` — RouteB step 5.
  Kernel `-I` paths precede KCFLAGS, so common-tree headers (cfg80211.h etc.)
  win; only headers missing from the common tree are picked up from
  msm-kernel/include (first failure without it:
  `fatal error: 'linux/qcom-iommu-util.h' file not found` from
  `qdf/linux/src/i_qdf_mem.h:62`).
- `-UOPLUS_FEATURE_CONN_POWER_MONITOR` in KCFLAGS — see "Attempts" (3).
- `KBUILD_EXTRA_SYMBOLS=$R/platform-Module.symvers` — generated by
  `extract_symvers.py` from the **shipped** `cnss2.ko`, `cnss_utils.ko`,
  `cnss_prealloc.ko`, `wlan_firmware_service.ko`, `cnss_plat_ipc_qmi_svc.ko`,
  `cnss_nl.ko`, `cfg80211.ko`, `oplus_project.ko` in
  `/home/bruce/vendor-build-20261208/vroot2/vendor/lib/modules/5.15/`
  (359 export lines from `__crc_*` absolute symbols; cross-checked:
  `cnss_get_fw_files_for_target` CRC `0xca965f64` matches the shipped wlan
  import). This is exact for the shipped cohort and avoids rebuilding cnss2.
  Kernel-side symbols come from the e5d9 tree's own `Module.symvers`.

Source copy layout under `build/wlan/`: `qcacld-3.0/` (copy, `cmn` symlink →
`../qca-wifi-host-cmn`), `qca-wifi-host-cmn/` (copy), `fw-api` (symlink to the
original, read-only headers), `platform/inc/` (copy). Original trees verified
clean (`git status` empty for `vendor/qcom/opensource/wlan`).

## Attempts (all offline)

1. **No KCFLAGS, profile=default** — failed in 3 s:
   `fatal error: 'linux/qcom-iommu-util.h' file not found`. Fixed by adopting
   the RouteB KCFLAGS (above) and profile `qca6390`.
2. **KCFLAGS, profile=qca6390, plus `CONFIG_CNSS_GENL=m CONFIG_CNSS_UTILS=m …`** —
   all objects compiled and LTO-linked (68 s), then modpost failed:
   `ERROR: modpost: "get_eng_version" […] undefined!`. `get_eng_version` is
   declared in `<soc/oplus/system/oplus_project.h>` (msm include) and called
   from `qdf_trace.c:4727` (`__qdf_bug`). The shipped module instead carries a
   16-byte **weak stub** definition (`W get_eng_version`, no import). Fix used:
   added shipped `oplus_project.ko` exports to the extra symvers (CRC
   `0x32c694dc`). Behaviour is equivalent — both branches of that call site do
   `WARN_ON(1)` — but `depends` gains `oplus_project` (loaded early, no. 12 in
   the shipped load order, so loadable).
3. **GENL/UTILS still on** — built, but imports gained `cnss_nl`/`cnss_utils`
   symbols (24 extra imports) and `depends` grew to
   `cnss2,cfg80211,oplus_project,cnss_nl,cnss_utils`. Cause:
   `qca6390_defconfig:851-856` converts `CONFIG_CNSS_GENL=m` →
   `CONFIG_CNSS_GENL_MODULE=y`, which enables `-DCNSS_GENL`/`-DCNSS_UTILS`
   (`Kbuild:3627-3633`); the shipped module uses the legacy netlink path
   (`netlink_unicast`, `sock_release`) and imports nothing from
   cnss_nl/cnss_utils. Fix: drop `CONFIG_CNSS_GENL`, `CONFIG_CNSS_UTILS`,
   `CONFIG_WCNSS_MEM_PRE_ALLOC`, `CONFIG_CNSS_PLAT_IPC_QMI_SVC` from the
   qcacld variables (RouteB likewise does not pass them for qcacld).
4. **That build's imports still had 3 extras** — `misc_register`,
   `misc_deregister`, `kobject_uevent`, from the
   `OPLUS_FEATURE_CONN_POWER_MONITOR` block in `wma_features.c`
   (`oplusLpmUeventInit` creating a `/dev/lpm` miscdevice). `Kbuild:195` adds
   `-DOPLUS_FEATURE_CONN_POWER_MONITOR` unconditionally, but the shipped
   module contains no `oplusLpmUeventInit` at all. Fix: `-UOPLUS_FEATURE_CONN_POWER_MONITOR`
   appended via KCFLAGS (later on the compile line than `KBUILD_CPPFLAGS`,
   so it wins) — no source edit.
5. **Final build (recipe above): success, 84 s**, `build rc=0` (`logs/build.log`).

## Verification (vs shipped module)

- **vermagic**: `5.15.197-o-g5f6c469e916c-dirty SMP preempt mod_unload
  modversions aarch64` — identical (unstripped and stripped).
- **name / depends**: `name=qca_cld3_wlan`;
  `depends=cnss2,cfg80211,oplus_project` (shipped: `cnss2,cfg80211` — the only
  addition is `oplus_project`, see attempt 2).
- **`/dev/wlan` branch compiled in**: `strings | grep qcwlanstate` → 2 hits in
  the new module (`qcwlanstate`, `Failed to register qcwlanstate`,
  `wlan_hdd_state %s major(%d) initialized`); 0 in shipped.
- **Imports (CRC)**: shipped 471 imports; new module 481 imports.
  - All 471 shipped imports present with **identical CRCs** (0 mismatches,
    0 missing) — verified by parsing `__versions` (`parse_versions.py`,
    `shipped-imports.json` / `new-imports.json`).
  - 10 new imports, all resolvable with matching CRCs against
    e5d9 `Module.symvers` / shipped-cohort symvers:
    `__class_create`, `alloc_chrdev_region`, `cdev_add`, `cdev_del`,
    `cdev_init`, `class_destroy`, `device_create`, `device_destroy`,
    `unregister_chrdev_region` (state-control branch, expected) and
    `get_eng_version` (oplus_project, see attempt 2).
  - No new unresolved symbols except those 10 (modpost `-e` clean).
- **Exports**: same 851 exported symbols as shipped; 835 CRC-identical,
  16 CRC mismatches (`os_if_spectral_netlink_{init,deinit}`,
  `qdf_dp_trace*`, `qdf_dpt_*`, `wlan_{abort_scan,get_connected_vdev_by_bssid,get_pdev_id_from_vdev_id,util_is_vdev_active,util_is_vdev_in_cac_wait,vdev_is_up}`).
  No other shipped cohort module imports any of these 16 (checked all
  `*.ko` in the shipped `5.15/` dir), so there is no cohort impact; noted as a
  minor residual delta (likely DP-trace/type-expansion differences).
- **scmversion**: new `g0c49c4c126d5-dirty` vs shipped `gf9ca90b15af5-dirty`
  (derived by `setlocalversion` from the surrounding git repo; cosmetic only,
  does not affect vermagic/loading).

## Blockers / risks

- None blocking the build. Known residual risks for the on-device test:
  1. `depends` gains `oplus_project` — must be loaded before wlan (it is:
     early in shipped `modules.load`); `stage-vendor.py` cohort validation
     should be re-run by the coordinator before flashing (it checks exactly
     this CRC/vermagic cohort consistency against e5d9 `vmlinux.symvers`).
  2. 16 export-CRC mismatches listed above (no shipped consumer found).
  3. Stripped size 19.49 MB vs shipped 16.39 MB (extra state-control code +
     config deltas); unstripped artefact is 655 MB due to DWARF — do not ship
     the unstripped file.
  4. `get_eng_version` now calls the real oplus_project implementation
     instead of the shipped weak `return 0` stub; at its only call site both
     branches `WARN_ON(1)`, so no behavioural difference is expected.

## Exact next step

Coordinator-side, on device (not done here): run `stage-vendor.py` validation
with `qca_cld3_wlan.stripped.ko` substituted into the vendor cohort, then a
single reviewed device run: replace `90-qca_cld3_wlan.ko` in the vendor
payload, boot, and check (a) `ls -l /dev/wlan` (real node, not the `/dev/null`
symlink — the `init.fx3-5.15.rc` symlink shim can then be dropped),
(b) HAL no longer logs `Failed to access driver state control param`,
(c) `wlan0` appears. Per the stock-diff report, the HAL error is downstream
of a missing `wlan0` (CNSS2 registration deferral), so this module alone may
not fix the conference-mode failure if hypothesis Q1-2 (CBC deferral) is the
live cause — watch dmesg for `deferred for Calibration` as listed there.
