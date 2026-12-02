# E5t: primary DSI connector milestone - PASS

Image `E5t-dsi-primary.img`
`37dcd0fabe9839de99f73e7e3eabcdbdb596bdd4f0f4bb288ae9c35c30d24b9e`.
`msm_drm.ko` `cda298ee…`; E5s `arm_smmu.ko` `e4d0216d…` and DTB
`8a3ff3f6…` carried byte-for-byte.  One temporary `fastboot boot`;
5.15 ADB up at 03:54:09 and the phone returned to stock #155 cleanly
(boot ID `c7c48424-9fd5-4bf0-b89e-66e415e04f4e`).

## Result

The primary DSI path completed every E5T boundary in order:

```text
2.606  FX3SEL E5T panel_vote_before samsung S6E3HC3 dsc cmd mode panel
2.691  FX3SEL E5T panel_vote_after rc=0
2.691  FX3SEL E5T panel_bind_before qcom,mdss_dsi_oplus20061_samsung_1440_3216_dsc_cmd_dvt_id07
2.779  FX3SEL E5T panel_bind_after rc=0
2.779  Successfully bind display panel '...dvt_id07'
2.780  bound soc:qcom,dsi-display-primary
2.786  FX3SEL E5T ctl_read_before ctl=1
2.871  FX3SEL E5T ctl_read_after ctl=1 intf=0x2
2.871  FX3SEL E5T splash_route ctl=1 lm=2 dsc=2
2.886  FX3SEL E5T splash_gdsc_before
2.971  FX3SEL E5T splash_gdsc_after rc=0
2.971  FX3SEL E5T splash_irq_before
3.059  dsi-ctrl-0: IRQ 457 registered
3.059  FX3SEL E5T splash_irq_returned
3.059  FX3SEL E5T splash_clocks_before
3.147  FX3SEL E5T splash_clocks_after rc=0
3.147  FX3SEL E5T brightness_handoff_before
3.235  FX3SEL E5T brightness_handoff_after
3.236  Initialized msm_drm 1.4.0 20130625 for ae00000.qcom,mdss_mdp on minor 0
```

- `dsi_phy0`/`dsi_phy1` and `dsi-ctrl-0`/`dsi-ctrl-1` probed;
  only the primary display was bound (secondary, writeback and DP
  skipped).
- `/dev/dri/card0`, `renderD128`, `sde-crtc-0..5`;
  `/sys/class/drm/card0-DSI-1` exists and its status is **connected**
  (exactly one connector).
- The E5s unsecure child/group is intact; no `msm_smmu_fault`, no
  `msm_gem_free_object` WARN, no `component_del` block, no `deinit_v1`
  Oops, no kernel BUG/WARNING from the display path (the only WARNING
  in the boot is the unrelated unprivileged-eBPF Spectre message).
- Collector: 9,566 records, valid, no display fault burst.

## Caveat

This is the **primary DSI connector milestone**, not a full UI/scanout
proof.  The run did not capture `/sys/class/drm/card0-DSI-1/modes`, a
real modeset/commit, a frame/TE event or visible-output observation.
The panel was voted, bound and handed the firmware splash route;
whether Android/userspace performed a first real commit is not
established.  Record scanout/UI separately.

E5l's primary-only hang is resolved by the E5s SMMU/splash/unwind
fixes plus the E5t primary-DSI and encoder/TX-GEM fixes.  E5t is
accepted for the primary connector milestone; further work uses a new
image, not a rerun of E5t.
