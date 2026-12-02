# E5ao cold-takeover run: bind-time abort, not a PLL/CTL hang

Run `e4f-e5ao-run-20261202T090148Z`, image
`db30d1d4a062bbf9bfd8719fc69343829e977fd9818c7d6a76b148a3ac99a63a`
(Sol build: Ergo `msm_drm` quiesce + E5an dispcc + cold-bind helper +
`options msm_drm fx3_cold_takeover=1`). One temporary `fastboot boot`,
no flash, no slot/vbmeta change.

## Device timeline

```
09:01:48  stock verified 4.19.325-perf+ boot_id e15f5f4b
09:02:11  fastboot boot rc=0 (78,036 KB)
09:02:11  no 5.15 ADB, USB not enumerating
09:04:12  STOCK NOT BACK - FORCE RESET requested
09:05     runner ended result.code=6
17:0x     stock recovered after user power reset:
          Android 17, sys.boot_completed=1, 4.19.325-perf+,
          new boot_id aed34e2b-ea98-456c-a3b4-da4bc123b552
```

The 5.15 kernel did boot: reserve5 contains 1,558 records and reaches
`msm_drm` bind at t≈3.09 s. It died in the bind failure path before
userspace/adbd, so the host never saw ADB.

## Reserve5 evidence

Post image 67,108,864 B, sha256
`7c2663b32be7022c7c66df28e09905d008edf6453a2f5a6a4ea3b915f3582d0d`
(pre `97d57c0d…`). Parser: valid, 1,558 records, 63 current blocks,
0 lost, 0 seq gaps. The last record is the uninit call trace:

```
1497  msmdrm_smmu ... FX3SEL MDP-only splash identity mapping verified
1499  FX3SEL E5T ctl_read_before ctl=1
1501  FX3SEL E5T ctl_read_after ctl=1 intf=0x2
1502  FX3SEL E5T splash_route ctl=1 lm=2 dsc=2
1517  FX3SEL E5AM boot_ctl id=1 top=0x20000 route=0x2 start=0x0 wb=0x0 cwb=0x0
1518  FX3SEL E5AM cold_takeover_abort rc=-95
1519  msm_drm ... kms cont_splash config failed.
1520  Unable to handle kernel paging request at virtual address ffffffc008e5b01c
1532  Internal error: Oops: 0000000096000007 [#1] PREEMPT SMP
1538  pc : sde_reglog_log+0x28/0xc8 [msm_drm]
1539  lr : sde_reg_write+0xa0/0xb8 [msm_drm]
1554  sde_hw_sspp_setup_qos_ctrl+0x54/0x64 [msm_drm]
1555  _sde_plane_set_qos_ctrl+0xb4/0x16c [msm_drm]
1556  sde_plane_destroy+0x58/0x9c [msm_drm]
1557  drm_mode_config_cleanup+0x16c/0x3a4
1558  msm_drm_uninit+0x100/0x304 [msm_drm]
```

There is **no** `boot_ctl_stopped`, `boot_pll_on`, `boot_link_dropped`,
`cold_takeover_ready`, or `cold_initial` marker: the abort happens after
the CTL check and before the CTL quiesce / DSI link drop.

## Root causes

### 1. First abort: ping-pong autorefresh op is NULL on Kona (DPU 6.0)

The CTL check itself passed:

- `top=0x20000` = `BIT(17)` (CTL_TOP continue-splash bit)
- `route=0x2` = `BIT(INTF_1 - INTF_0)`
- `start=0x0`, `wb=0x0`, `cwb=0x0`

Then `sde_rm_quiesce_boot_cmd()` looks up the two LMs/ping-pongs and does

```c
if (!pp[i] || !pp[i]->ops.setup_autorefresh)
        return -EOPNOTSUPP;        /* -95 */
```

On Kona, `SDE_PINGPONG_TE` is only set when
`major_version < SDE_HW_MAJOR(SDE_HW_VER_500)`
(`msm/sde/sde_hw_catalog.c:3887`); the hardware is
`SDE_HW_VER_600`. So `_setup_pingpong_ops()` never installs
`setup_autorefresh` (`sde_hw_pingpong.c:472`), and the function
returns `-95` before `sde_hw_ctl_quiesce_boot_cmd()` can print
`boot_ctl_stopped`. On DPU 6.x the TE/autorefresh block lives on the
INTF, not the ping-pong.

### 2. Next latent abort: the PHY is v4.1, not v4.0

`dsi_display_fx3_drop_boot_link()` rejects
`phy->hw.version != DSI_PHY_VERSION_4_0`; Find X3's DT node is
`qcom,dsi-phy-v4.1`. After fixing (1) this would abort with `-95` too.

### 3. Next latent abort: only 4 of 7 DSI0 clocks were released

E5ao carried the E5an dispcc module (`CLK_DONT_HOLD_STATE` on the four
leaf branches only). CCF's `sync_state` also holds the three boot-active
RCG parents (`byte0_clk_src`, `esc0_clk_src`, `pclk0_clk_src`), keeping
`dsi0pll_vco_clk` prepared. The link drop would therefore read
`pll_on=1` and return `-EBUSY` instead of clearing the PLL enable bit.

### 4. Missing Kona INTF TE wiring

Stock 4.19 hardcodes the tear blocks at `0x6e800` (INTF_1) and
`0x6e900` (INTF_2); the 5.15 DTB has no `qcom,sde-intf-tear-irq-off`,
so `SDE_INTF_TE` is not set. That produces the `-110` vblank timeouts,
`autorefresh_busy: invalid params`, and a silently skipped tearcheck on
the first cold frame (already seen in E5al/E5am/E5an).

### 5. Bind-failure path Oops: stale reglog global

`sde_dbg_destroy()` (`msm/sde_dbg.c:2794`) does:

```c
sde_reglog_destroy(sde_dbg_base.reglog);
sde_dbg_base.reglog = NULL;
```

but never clears the global used by `SDE_REG_LOG`,
`sde_dbg_base_reglog`. `msm_drm_uninit()` calls `sde_dbg_destroy()`
and then `drm_mode_config_cleanup()` (`msm_drv.c:506-508`);
`sde_plane_destroy()` writes a QOS register, `sde_reg_write()` calls
`sde_reglog_log()`, which dereferences the freed vmalloc reglog and
faults. This is why any `msm_drm` bind failure kills the boot before
adbd instead of returning to userspace with no display.

## Consequence

The E5ao approach is sound; the abort is a set of deterministic
source-level assumptions that do not hold on Find X3 (Kona DPU 6.x,
PHY v4.1, 7-clock hold, missing TE DT property) plus one pre-existing
uninit bug. The next candidate (E5ap) is the corrected set:

- Neon `0001`: INTF-based autorefresh, PHY v4.0–v4.3.2, Kona
  `0x6e800`/`0x6e900` TE fallback, loud missing-op error, `FX3SEL E5AO`
  markers.
- Neon `0002`: `CLK_DONT_HOLD_STATE` on all seven DSI0 clocks.
- New `0003`: clear `sde_dbg_base_reglog` before freeing the reglog.
- Neon cold-bind helper (guard + clock counts on 9 clocks) and the same
  `options msm_drm fx3_cold_takeover=1`.

No flash was performed; stock boot backup `edc59e6a…` is unchanged.
