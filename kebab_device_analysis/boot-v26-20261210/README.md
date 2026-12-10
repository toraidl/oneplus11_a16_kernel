# boot-kebab-v26 — VINTF DSDS + USB/MDSS/KGSL/GMU DTB fix + pure-bypass diag (built, offline-verified)

## Root Causes Resolved (VERIFIED on live 8T Recovery + Find X3 boot52 diff)

1. **`keystore2` / `NULL VINTF MANIFEST!: device` stall (v20–v23)**:
   - Live Recovery probe on `50a390b0` confirmed `/odm/etc/vintf/manifest/manifest_telephony_nfc.xml -> /proc/oplusVersion/manifest` and `telephony_manifest.xml -> /proc/oplusVersion/telephony_manifest`.
   - The shared 5.15 kernel (`fs/proc/root.c:297-326`) creates `/proc/oplusVersion/{manifest,telephony_manifest}` only when `fx3.odm_manifest_dsds=1` is present on the kernel cmdline.
   - `pack_boot.py` omitted `fx3.odm_manifest_dsds=1` (public `kernel_sm8250_5.15@6814c9adb` adds it).
2. **`wrapper_v24/v25/v26` zero-log regression**:
   - `wrapper_v24.c` passed `NULL (0)` as `uargs` to `SYS_finit_module`, causing every manual module load (50 core `.ko`s) to fail `-EFAULT` while `rewrite_modules_load()` stripped them from `modules.load`.
   - `scan_kernel_log()` called `SYS_read` on directory `/sys/class/block` (`-EISDIR`), `logcat_dump()` reset `idle_loops` on every kmsg line, and `written` conflated kmsg buffer index with disk offset.
   - Replaced with `wrapper_v26_bypass.c` (evidence-only, not in public repo): pure-bypass PID 1 that performs **zero** manual module loads and **zero** `modules.load` edits, immediately `execve("/init.stock")` after arming a passive logger child (full `SYS_getdents64` loop, `SYS_fsync=82`, ARM64 `O_DIRECTORY=040000`, separate `kbuf` vs linear `20..31 MiB` disk cursor, `CLOCK_MONOTONIC` 10 s `chroot("1/root")` snapshots of `logcat -d -b main,system,crash -t 400` + service/VINTF/USB checks).
3. **Migrated DTB alignment with Find X3 `boot52` (public `kernel_sm8250_5.15@5f5b48db0`)**:
   - All QMP PHYs: 3→2 `qcom,qmp-phy-init-seq` compression + strip trailing `0xffffffff` sentinel (`88e8000` 288 cells, `88eb000` 196 cells + `status="disabled"`).
   - `ssphy@88e8000`: `qcom,qmp-phy-reg-offset` 15→13 entries (`<= USB3_PHY_REG_MAX=14`) and `pipe_clk_ext_src` `<&gcc 1>` → fixed `<&usb3_pipe_clk>` (`0x61b`).
   - `ssusb@a600000`: added `qcom,interconnect-values-nom` / `svs`.
   - `apps-smmu@15000000`: added `qcom,active-only;`.
   - `qcom,smmu_sde_unsec_cb`: `qcom,mdp-only-splash-memory = <0x617>` (`cont_splash_region@9c000000`).
   - `kgsl-3d0@3d00000` / `gmu@3d6a000`: dropped 4.19 `l3_vote` clock and `aop` mboxes; added Kona 5.15 `bus-table-{cnoc,ddr,ddr7,ddr8}` and `qcom,iommu-dma = "disabled"`.
   - Regression gate: `dt_migrate.py` + `fdtoverlay` PASS on both OnePlus 8T (`527,752` B / merged `823,167` B) and Find X3 (`536,317` B / merged `1,144,833` B).

## Built Artifacts (Not Yet Flashed)

| Image | SHA-256 | Size (Headroom) | Mode / Init | Purpose |
|---|---|---|---|---|
| `out/kebab/boot-kebab-v26-pure.img` | `1dc917f6cf117db8b32a3909892b2a4881fcd455ed1dc95ef6819d9cd0a84e4a` | `86,073,344` B (`14.59 MB`) | `Enforcing`, pure `/init` (stock) | **Primary test**: verify VINTF fix unblocks `keystore2` and boots to desktop/ADB |
| `out/kebab/boot-kebab-v26-diag.img` | `c9404b5187f508c9a27b8804c19b786e42fa65b190f7b5370cf1c1b6d234f4f6` | `86,077,440` B (`14.59 MB`) | `Permissive`, `wrapper_v26_bypass` (`94c24422...`) -> `/init.stock` | **Fallback diagnostic**: if `v26-pure` still stalls, dumps kmsg + periodic `logcat` + VINTF/USB probe to `kernel_log` @ 20..31 MiB |

- Migrated DTB: `kona-5.15-kebab.dtb` SHA-256 `b6bad5935842481bdf54e6c0181e0921e00d3757f130423621528f5f0c6d866a` (`527,752` B).
- Shared kernel: `6f1c834c48037d43175b3632437ddc2bf80ec042d2c0438ba2fa2c5cad2247f5`.
- Public kernel repo commits: `5f5b48db0` (`dt_migrate.py`), `6814c9adb` (`pack_boot.py`).
