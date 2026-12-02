# E5ai solution: helper-only next iteration, plus a conditional clock patch

The next boot needs **no kernel, module or DTB change**. The hang-prevention guard and the discriminating sequence are both in user space. A one-flag dispcc patch (K1) is staged for the iteration *after* E5ai, and only if E5ai's `S2_idle` snapshot confirms the clock hold. Do not build K1 before that.

## Patch set for E5ai

| File | Change |
|---|---|
| [fx3-drm-test.c](fx3-drm-test.c) | Full replacement for the E5ag helper (marker prefix `FX3SEL E5AI`). |
| [init-r46-drm.c](init-r46-drm.c) | E5ag init with exactly one line changed: `FX3SEL E5AG_INIT ` → `FX3SEL E5AI_INIT ` (line 1294). The fd pinning, the mknod, the `/fx3-drm-test` path and the execveat argv are unchanged. |

### Helper changes and why

1. **Fatal-dump guard, applied before any commit** (REPORT rank 1).
   - Opens debugfs. It uses `/sys/kernel/debug` if `dri/0/debug` exists there. Otherwise it creates a private `debugfs` mount at `/fx3dbg`, keeps a directory fd, then runs `umount2(MNT_DETACH)` and `rmdir`.
   - Checks that `dri/0/name` contains `msm_drm`.
   - Writes `0` to `dri/0/debug/enable` (SDE evtlog mask) and to `dri/0/debug/panic`, then reads both back.
   - With `enable=0`, `sde_dbg_dump()` returns at its first check ([sde_dbg.c:1487](/home/bruce/kernel_build/fx3_device_analysis/review-e5t-dsi-build-20261202/src/display-drivers/msm/sde_dbg.c:1487)). This removes the register/debug-bus dump and the `"panic"` call. `panic=0` independently disables `panic()` in `_sde_dump_array` ([line 1370](/home/bruce/kernel_build/fx3_device_analysis/review-e5t-dsi-build-20261202/src/display-drivers/msm/sde_dbg.c:1370)).
   - If the debugfs guard fails, it registers `DRM_EVENT_SDE_HW_RECOVERY` (0x80000007) on the connector through `DRM_IOCTL_MSM_REGISTER_EVENT` (`DRM_UNLOCKED`, connector objects allowed). This sets `recovery_events_enabled`, so the timeout path sends an event instead of panicking, and switches the dump to devcoredump.
     - This fallback changes kickoff semantics: `sde_crtc_reset_hw` returns `-EAGAIN`.
     - It therefore also disables B2.
   - If neither guard is verified, the helper logs `guard_stop no_commit=1` and makes **no commit**.
   - It always registers `DRM_EVENT_PANEL_DEAD` so ESD failures appear as `vendor_event type=0x80000006`.
2. **A at the active splash mode** (Q3).
   - The helper logs the full initial mode and every connector mode, and marks the index of the identical timing (`initial_mode_match`).
   - It requires `fb=0` and `mode_valid=1`, then builds both dumb buffers at `initial.mode` size and runs `SETCRTC` with `initial.mode` unchanged.
   - There is no fallback mode.
3. **B1 immediately after A returns** (target: less than 15 ms). The encoder is still in the ON resource state, so no DSI clock restart happens. `since_a_ms` is logged.
4. **Idle gap** of 1.5 s, followed by the `S2_idle` snapshot.
5. **B2** flips back to the A buffer. It runs only if the debugfs guard is verified, `FX3_B2_ENABLE=1`, and the time since A is at most 3000 ms (so it stays clear of the first ESD check at about A + 5 s).
6. **Snapshots**, taken at `S0_pre_a`, `S1_after_b1`, `S2_idle`, `S3_after_b2` and `S4_post_esd` (A + 6.5 s):
   - `/proc/interrupts` lines matching `msm_drm|mdss|dsi|sde|MDSS`, with per-IRQ totals;
   - debugfs `clk_rate`, `clk_prepare_count` and `clk_enable_count` for `dsi0pll_vco_clk`, `dsi0_phy_pll_out_{dsi,byte}clk`, `pclk0` src/branch, `byte0` src/branch, `byte0_intf`, `esc0` and `mdp`;
   - one read of `dispcc state_synced`.
7. **No vblank sampling.** The DRM fd stays open (master held, FB scanned out) until 45 s. The worker exits at 50 s. The supervisor and heartbeat are as in E5ag.

### Build (offline; already verified once in this directory)

```bash
D=fx3_device_analysis/review-e5ai-devin-opus-20261202
B=fx3_device_analysis/review-e5af-drm-vblank-20261202   # drm/ uapi headers
CC=/home/bruce/android-sdk/ndk/28.2.13676358/toolchains/llvm/prebuilt/linux-x86_64/bin/aarch64-linux-android35-clang
"$CC" -static -O2 -Wall -Wextra -Werror -I"$B" "$D/fx3-drm-test.c" -o "$D/work/fx3-drm-test"
# Conservative variant (never re-enters idle exit):
"$CC" -static -O2 -Wall -Wextra -Werror -DFX3_B2_ENABLE=0 -I"$B" "$D/fx3-drm-test.c" -o "$D/work/fx3-drm-test-nob2"
"$CC" -nostdlib -static -fno-pie -fno-builtin -fno-stack-protector \
  -Wl,-e,_start -Wl,--build-id=none -O2 -Wall -Wextra -Werror \
  "$D/init-r46-drm.c" -o "$D/work/init-drm"
```

These compiled cleanly here (no warnings with `-Werror`) to:

| ELF | SHA-256 |
|---|---|
| `work/fx3-drm-test` | `5cea4cb117dc14179cf6516832d692f5d8d3966780a05d39d5758a45fbb45e50` |
| `work/fx3-drm-test-nob2` | `2523681809f0d965f709027ca1365875d98f2c2b0ec8a4149b0c9d96ee2ed44d` |
| `work/init-drm` | `90d0087e369220b3c481333af19df6366168912228c8a9859036fbf7594aaf28` |

Source hashes: `fx3-drm-test.c` `ae481f95…49606`, `init-r46-drm.c` `e85c97d7…7e5b`. Rebuilds may differ if the toolchain path changes.

### Packaging and gate (for the coordinator; not done here)

1. Start from the E5ag image `b480129913d7…8ea8e`. Use the existing ramdisk editor ([edit-initramfs.py](/home/bruce/kernel_build/fx3_device_analysis/review-r47-qseecom-module-20261201/tools/edit-initramfs.py)) to replace **only** the `init` and `fx3-drm-test` members with the ELFs above. Keep member modes, owners and order.
2. Read back and verify:
   - kernel `Image-r47m` is unchanged (`e1b813fd…`);
   - DTB is `8a3ff3f6…`;
   - the cmdline hash is unchanged (`737a83ca…`);
   - `msm_drm.ko` is `cda298ee…`;
   - all other members are byte-identical.
3. Run [offline-gate.py](/home/bruce/kernel_build/fx3_device_analysis/review-r47-qseecom-module-20261201/tools/offline-gate.py) and require `RESULT PASS`.
4. Record the new image SHA-256 in a new `ALLOW_RUN`.

**Approval needed:** the helper performs two debugfs writes and one private debugfs mount. The E5ag plan said "no debugfs write". This departure is intentional: it is the hang guard.

### Expected markers (happy path)

| Phase | Marker |
|---|---|
| Init | `FX3SEL E5AI_INIT card_ready …`, `helper_fds …` |
| Start | `build b2_enable=1 idle_gap_ms=1500`, `task_start role=watch/worker …` |
| Guard | `debugfs source=… fd_ok=1`, `guard_debugfs … enable=0 panic=0 ok=1`, `register_event … event=0x80000006 rc=0`, `guard_result debugfs=1 recovery_event=0` |
| Mode | `initial_mode name=<splash> …`, `conn_mode …` ×N, `initial_mode_match index=<k>` |
| Buffers | `buffer frame=A … size=<hd>x<vd>`, `buffer frame=B …` |
| Snapshot | `irq tag=S0_pre_a …`, `clk tag=S0_pre_a name=dsi0pll_vco_clk rate=<splash VCO> …` |
| A | `setcrtc_begin frame=A … mode=<splash>`, `setcrtc_result frame=A rc=0 … dur_ms=<n>` |
| B1 | `flip_begin frame=B1 … since_a_ms=<small>`, `flip_result frame=B1 rc=0`, `flip_event frame=B1 cookie=0x4535414900000001 …` |
| Idle | `clk tag=S2_idle …` |
| B2 | `flip_begin frame=B2 …`, then either `flip_event frame=B2 …` or `flip_event_timeout frame=B2` |
| Result | `kms_result a=1 b1_event=1 b2_event=<0/1> guard_debugfs=1 guard_event=0` |
| ESD | `vendor_event type=0x80000006 …` (if the ESD worker declares dead), `clk tag=S4_post_esd …` |
| Lifetime | `cleanup_done ret=0` at about 45 s, `worker_exit`, `worker_reaped … code=0` at about 50 s |

Kernel lines that **must be absent**: `reg-dump logging time`, `debug-bus logging time`, `Kernel panic`. Any of these means the guard failed. Kernel lines that are diagnostic, interpreted in TEST-PLAN: `handle DSI FIFO underflow`, `PLL turned on before configuring PHY`, `rcg didn't update`, `wr_ptr_irq wait failed`, `kickoff timed out`.

## Conditional patch K1, for E5aj after E5ai and only if confirmed

Precondition from E5ai, all of the following:
- `S2_idle` shows `dsi0pll_vco_clk prepare≥1` (and/or `disp_cc_mdss_pclk0_clk enable≥1`) while the encoder is idle;
- `dispcc_state_synced value=0`;
- B2 reproduces `PLL turned on…` and the RCG WARN.

Patch: [0001-dispcc-sm8250-do-not-hold-dsi0-link-branches.patch](0001-dispcc-sm8250-do-not-hold-dsi0-link-branches.patch), against [review-r47msg-display-stagea-20261202/src/clocks/dispcc-sm8250.c](/home/bruce/kernel_build/fx3_device_analysis/review-r47msg-display-stagea-20261202/src/clocks/dispcc-sm8250.c). It adds `CLK_DONT_HOLD_STATE` to `disp_cc_mdss_byte0_clk`, `disp_cc_mdss_byte0_intf_clk`, `disp_cc_mdss_esc0_clk` and `disp_cc_mdss_pclk0_clk`, the same flag the vendor already uses on the MDP/AHB branches.

Why this is the minimal fix:
- `clk_core_hold_state()` will no longer take a framework reference on the DSI0 link chain.
- The DSI client's own votes become the only users, so `vco_7nm_unprepare` runs at the first idle power collapse as `mdss_pll` expects. That clears `handoff_resources` and `pll_on`.
- The next clock-on goes through `vco_7nm_prepare` → `dsi_pll_enable`, which re-locks the PLL.
- The splash itself is unaffected: the hardware stays on until the DSI driver's splash votes are dropped, and `clk_disable_unused` ran before modules loaded.

Alternative, if K1 is undesirable: make dispcc's `sync_state` fire by identifying the unbound consumer (`/sys/devices/platform/soc/af00000.qcom,dispcc/consumer:*`, `devices_deferred`). That is a DT/driver-binding change, so it is larger.

K1 does **not** fix the separate missing RDPTR/WRPTR problem. Keep the E5ai guard in the helper for every display run until WR_PTR and frame-done IRQs are proven.

K1 build/gate, if approved:
1. Rebuild only `dispcc-sm8250.ko` with the stage-A build recipe.
2. Check its vermagic/CRC against the r47m kernel with `offline-gate.py`.
3. Replace only that ramdisk member.
4. Read back the image.
5. Use a new `ALLOW_RUN`.

Expected E5aj difference: at B2, no `PLL turned on before configuring PHY`, no RCG WARN, and `S2_idle` with `dsi0pll_vco_clk prepare=0`.

## Not proposed

- Changing `panic_timeout`, `softlockup_panic` or the cmdline. That is an extra variable, and an auto-reboot would hide evidence.
- Patching `msm_drm.ko` to drop the panic. The user-space guard is sufficient and reversible.
- Forcing a mode change or DMS in the next boot.
