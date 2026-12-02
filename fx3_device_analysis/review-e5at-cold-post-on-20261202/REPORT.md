# E5at cold DISPLAY_ON build

E5at sends DCS 0x29 from the kernel cold-enable path and keeps the
6-second helper wait for brightness.  It is built from the E5as image
with exactly two newc replacements.

- image: E5at-cold-display-on.img, 61e5d6b2..., 79,908,864 B
- msm_drm.ko: E5ap staged 0001+0003 + revised 0004; e57aacfc...
- fx3-drm-test: E5as helper + revised 0005 (BL_WAIT_MS 6000); 4d96068e...
- other 92 records byte-identical; kernel/DTB/cmdline identical
- offline-gate GATE1-6 PASS; one new import mipi_dsi_dcs_set_display_on
  (CRC 0x9f71cebe), this_module 960, vermagic unchanged
- expected: cold_post_on rc=0 at ~3.3 s, cold_esd_read value=0x9f at
  the ESD check, backlight_wait ready=1 at ~8.2 s, write_errno=0,
  delayed_status rc>0, full bars from ~8.3 s
